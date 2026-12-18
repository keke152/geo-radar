"""Make a paused, portable JUNHE_HOME snapshot without importing the desktop app.

Stop writes before the final cutover. SQLite backup is consistent per database,
not across databases. Verify the untouched directory before starting GEO Radar.
"""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import shutil
import sqlite3
import stat


MANIFEST = 'transfer-manifest.json'
REGISTRY = 'projects.sqlite3'
WORKSPACE = 'workspace.sqlite3'


def _check_path(path):
    """Reject redirections, including Windows junctions and hard-linked files."""
    if '..' in path.parts:
        raise ValueError('路径不能包含上级目录 ..')
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            break
        if (stat.S_ISLNK(info.st_mode) or
                getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or
                (stat.S_ISREG(info.st_mode) and info.st_nlink > 1)):
            raise ValueError(f'拒绝使用链接路径：{part}')
        if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
            raise ValueError(f'路径不是普通文件或目录：{part}')
    return path


def _home(path):
    path = _check_path(Path(path).expanduser().absolute())
    if not path.is_dir():
        raise ValueError(f'找不到数据目录：{path}')
    return path


def _backup(source, target):
    _check_path(source)
    sidecars = [source.with_name(source.name + ext) for ext in ('-wal', '-shm', '-journal')]
    for file in sidecars:
        _check_path(file)
    before = source.stat()
    # Opening a closed WAL database with mode=ro alone creates WAL/SHM files.
    # A live WAL must instead be read normally, including committed WAL frames.
    closed = not any(file.exists() for file in sidecars)
    uri = source.as_uri() + '?mode=ro' + ('&immutable=1' if closed else '')
    target.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(uri, uri=True)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
        dst.execute('PRAGMA journal_mode=DELETE')
    if closed and (source.stat().st_mtime_ns != before.st_mtime_ns or any(p.exists() for p in sidecars)):
        raise ValueError('导出期间源库发生变化，请停止写入后重新导出')


def _open_copy(path):
    _check_path(path)
    conn = sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True)
    try:
        if conn.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
            raise ValueError(f'SQLite 快速检查失败：{path}')
        return closing(conn)
    except BaseException:
        conn.close()
        raise


def _registry(home):
    with _open_copy(home / REGISTRY) as conn:
        ids = [row[0] for row in conn.execute('SELECT id FROM projects ORDER BY id')]
        active = conn.execute("SELECT value FROM project_state WHERE key='active'").fetchone()
        if not active or active[0] not in ids or 'default' not in ids:
            raise ValueError('项目注册表缺少默认项目或当前项目')
        for pid in ids:
            if not isinstance(pid, str) or not re.fullmatch(r'default|[a-f0-9]{32}', pid):
                raise ValueError('项目编号无效')
        return ids, active[0]


def _folder(pid):
    return Path() if pid == 'default' else Path('projects', pid)


def _meta(conn, key):
    row = conn.execute('SELECT value FROM meta WHERE key=?', (key,)).fetchone()
    if not row or not isinstance(row[0], str) or not isinstance(value := json.loads(row[0]), dict):
        raise ValueError(f'项目缺少有效的 {key} 配置')
    return value


def _pause_copy(path):
    with closing(sqlite3.connect(path)) as conn, conn:
        if conn.execute("SELECT 1 FROM tasks WHERE status='running' LIMIT 1").fetchone():
            raise ValueError('存在执行中的任务，请等待完成并停止写入后再导出')
        settings = _meta(conn, 'settings')
        settings['paused'] = True
        conn.execute("UPDATE meta SET value=? WHERE key='settings'", (json.dumps(settings, ensure_ascii=False),))
        conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES ('web_dispatch_paused','true')")


def _screenshots(conn):
    for name, in conn.execute("SELECT DISTINCT screenshot FROM tasks WHERE screenshot<>''"):
        if not isinstance(name, str) or not re.fullmatch(r'[a-f0-9]{32}\.png', name):
            raise ValueError('截图文件名无效')
        yield Path('screenshots', name)


def _counts(conn):
    _meta(conn, 'profile')
    web = conn.execute("SELECT value FROM meta WHERE key='web_dispatch_paused'").fetchone()
    if _meta(conn, 'settings').get('paused') is not True or web != ('true',):
        raise ValueError('迁移副本的队列未暂停')
    if conn.execute("SELECT 1 FROM tasks WHERE status='running' LIMIT 1").fetchone():
        raise ValueError('迁移副本有执行中的任务')
    articles = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='content_studio_articles'").fetchone()
    return {
        'tasks': conn.execute('SELECT count(*) FROM tasks WHERE deleted_at IS NULL').fetchone()[0],
        'archived': conn.execute('SELECT count(*) FROM tasks WHERE deleted_at IS NOT NULL').fetchone()[0],
        'queued': conn.execute("SELECT count(*) FROM tasks WHERE deleted_at IS NULL AND status='queued'").fetchone()[0],
        'articles': conn.execute('SELECT count(*) FROM content_studio_articles').fetchone()[0] if articles else 0,
        'enabled_plans': conn.execute('SELECT count(*) FROM platform_schedules WHERE enabled=1').fetchone()[0],
        'screenshots': 0, 'missing_screenshots': 0,
    }


def _digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _manifest(home, screenshots):
    # Derive every path from the validated registry and tasks, never the manifest.
    ids, active = _registry(home)
    files = {REGISTRY: _digest(home / REGISTRY)}
    projects = {}
    for pid in ids:
        folder = _folder(pid)
        db = folder / WORKSPACE
        with _open_copy(home / db) as conn:
            files[db.as_posix()] = _digest(home / db)
            counts = projects[pid] = _counts(conn)
            if screenshots:
                for relative in _screenshots(conn):
                    path = _check_path(home / folder / relative)
                    if path.is_file():
                        files[(folder / relative).as_posix()] = _digest(path)
                        counts['screenshots'] += 1
                    else:
                        counts['missing_screenshots'] += 1
    totals = {key: sum(row[key] for row in projects.values()) for key in projects['default']}
    totals.update(projects=len(ids), paused_projects=len(ids))
    return {'format': 1, 'include_screenshots': screenshots, 'active': active,
            'projects': projects, 'totals': totals, 'sha256': files}


def verify(home):
    home = _home(home)
    manifest = _check_path(home / MANIFEST)
    expected = json.loads(manifest.read_text(encoding='utf-8'))
    if not isinstance(expected, dict) or type(expected.get('include_screenshots')) is not bool:
        raise ValueError('迁移清单格式无效')
    actual = _manifest(home, expected['include_screenshots'])
    if actual != expected:
        raise ValueError('迁移清单、记录数或 SHA-256 不匹配，请检查传输完整性')
    allowed = set(actual['sha256']) | {MANIFEST}
    folders = {parent.as_posix() for name in allowed for parent in Path(name).parents}
    pending = [home]
    while pending:
        for path in pending.pop().iterdir():
            _check_path(path)
            name = path.relative_to(home).as_posix()
            if path.is_dir() and name in folders:
                pending.append(path)
            elif not path.is_file() or name not in allowed:
                raise ValueError(f'迁移目录存在清单外的文件或目录：{name}')
    return actual['totals']


def export(home, out, screenshots=False):
    home = _home(home)
    out = _check_path(Path(out).expanduser().absolute())
    if out.is_relative_to(home):
        raise ValueError('导出目录必须位于源目录之外')
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    try:
        _backup(home / REGISTRY, out / REGISTRY)
        ids, _ = _registry(out)
        for pid in ids:
            source, target = home / _folder(pid), out / _folder(pid)
            _backup(source / WORKSPACE, target / WORKSPACE)
            _pause_copy(target / WORKSPACE)
            if screenshots:
                with _open_copy(target / WORKSPACE) as conn:
                    for name in _screenshots(conn):
                        path = _check_path(source / name)
                        if path.is_file():
                            (target / name).parent.mkdir(exist_ok=True)
                            shutil.copyfile(path, target / name)
        manifest = _manifest(out, screenshots)
        (out / MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding='utf-8')
        return verify(out)
    except BaseException:
        if _check_path(out).resolve() == out:
            shutil.rmtree(out)
        raise


def main():
    parser = argparse.ArgumentParser(description='GEO Radar 服务器迁移。最终导出前请先停止源端写入。')
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('export', help='创建独立的服务器数据目录')
    create.add_argument('--home', required=True, type=Path, help='源端 JUNHE_HOME')
    create.add_argument('--out', required=True, type=Path, help='尚不存在的目标目录')
    create.add_argument('--screenshots', action='store_true', help='附带任务引用的现有 PNG 截图')
    check = commands.add_parser('verify', help='首次启动前核对迁移目录')
    check.add_argument('--home', required=True, type=Path, help='导出的 JUNHE_HOME')
    args = parser.parse_args()
    try:
        totals = verify(args.home) if args.command == 'verify' else export(args.home, args.out, args.screenshots)
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(totals))


if __name__ == '__main__':
    main()
