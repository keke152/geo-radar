"""One server, one worker and one project store, accessed through loopback.

Explicit --home prevents a missing volume from silently starting a demo brand.
This entry point never installs a service, changes firewall rules or moves data.
"""
import argparse
from contextlib import closing, ExitStack
from tempfile import TemporaryDirectory
from importlib.util import find_spec
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import socket
import sys


def inspect_store(home):
    def connect(path):
        return closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5))

    registry = home / "projects.sqlite3"
    if registry.resolve() != registry:
        raise ValueError("项目注册表不能经由链接重定向")
    with connect(registry) as conn:
        if conn.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("项目注册表校验失败")
        projects = [item[0] for item in conn.execute("SELECT id FROM projects")]
        active = conn.execute("SELECT value FROM project_state WHERE key='active'").fetchone()
        if not active or active[0] not in projects or "default" not in projects:
            raise ValueError("项目注册表不完整，请检查迁移数据目录")
    totals = {"projects":len(projects), "tasks":0, "articles":0, "enabled_plans":0, "paused_projects":0}
    web_platforms = set()
    totals.update(active_web_questions=0, active_api_questions=0)
    for project in projects:
        if not re.fullmatch(r"default|[a-f0-9]{32}", project):
            raise ValueError("项目编号无效")
        folder = home if project == "default" else home / "projects" / project
        path = folder / "workspace.sqlite3"
        if path.resolve() != path:
            raise ValueError("项目数据路径不能经由链接重定向")
        with connect(path) as conn:
            if conn.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise ValueError("项目数据库校验失败")
            profile = conn.execute("SELECT value FROM meta WHERE key='profile'").fetchone()
            settings = conn.execute("SELECT value FROM meta WHERE key='settings'").fetchone()
            if not profile or not settings or not isinstance(json.loads(profile[0]), dict):
                raise ValueError("项目缺少品牌资料或队列配置")
            options = json.loads(settings[0])
            if not isinstance(options, dict) or type(options.get("paused")) is not bool:
                raise ValueError("项目队列配置无效")
            totals["paused_projects"] += int(options["paused"])
            totals["tasks"] += conn.execute("SELECT count(*) FROM tasks WHERE deleted_at IS NULL").fetchone()[0]
            totals["enabled_plans"] += conn.execute("SELECT count(*) FROM platform_schedules WHERE enabled=1").fetchone()[0]
            if project == active[0]:
                # Count the configured plan size, not a promise of dispatch (limits and rotation apply).
                channels = {}
                for raw, in conn.execute("SELECT items FROM platform_schedules WHERE enabled=1"):
                    rows = json.loads(raw)
                    if not isinstance(rows, list):
                        raise ValueError("计划内容无效")
                    for item in rows:
                        pid = item.get("platform") if isinstance(item, dict) else None
                        if not isinstance(pid, str) or not pid:
                            raise ValueError("计划缺少平台")
                        if pid not in channels:
                            record = conn.execute("SELECT value FROM meta WHERE key=?", ("platform:" + pid,)).fetchone()
                            cfg = json.loads(record[0]) if record else None
                            if not isinstance(cfg, dict) or cfg.get("channel") not in ("api", "web"):
                                raise ValueError("计划所用平台未配置有效通道")
                            channels[pid] = cfg["channel"]
                        totals["active_" + channels[pid] + "_questions"] += 1
                        if channels[pid] == "web":
                            web_platforms.add(pid)
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='content_studio_articles'").fetchone():
                totals["articles"] += conn.execute("SELECT count(*) FROM content_studio_articles").fetchone()[0]
    totals["active_web_platforms"] = sorted(web_platforms)
    return totals


def preview_copy(home, target):
    """Keep startup schema initialization and any incidental writes away from the handoff."""
    def snapshot(relative):
        path = home / relative
        if path.resolve() != path:
            raise ValueError("预览时检测到项目路径变更")
        dest = target / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as src, \
                closing(sqlite3.connect(dest)) as dst:
            src.backup(dst)

    snapshot("projects.sqlite3")
    with closing(sqlite3.connect(target / "projects.sqlite3")) as registry:
        ids = [r[0] for r in registry.execute("SELECT id FROM projects")]
    for pid in ids:
        if not re.fullmatch(r"default|[a-f0-9]{32}", pid):
            raise ValueError("项目编号无效")
        folder = Path() if pid == "default" else Path("projects") / pid
        snapshot(folder / "workspace.sqlite3")


def web_environment():
    if sys.platform == "win32":
        edge = any((Path(os.environ.get(key, "")) / "Microsoft/Edge/Application/msedge.exe").is_file()
                   for key in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"))
        display = os.environ.get("SESSIONNAME", "").lower() != "services"
    else:
        edge = bool(shutil.which("microsoft-edge") or shutil.which("microsoft-edge-stable"))
        display = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    return {"edge_detected":edge, "desktop_hint":display}


def main():
    parser = argparse.ArgumentParser(description="GEO Radar 服务器入口，监听本机回环地址")
    parser.add_argument("action", choices=("check","preview","run"))
    parser.add_argument("--home", type=Path, help="迁移后的数据目录")
    parser.add_argument("--demo", action="store_true", help="仅限 preview，临时空白品牌，不读取迁移数据")
    parser.add_argument("--port", type=int, default=8020)
    parser.add_argument("--web", action="store_true", help="在有图形桌面的服务器上启用 Edge")
    parser.add_argument("--low-memory", action="store_true", help="限制同时执行的任务数，并检查空闲网页和剩余内存")
    parser.add_argument("--reserve-mib", type=int, default=320, help="低内存模式暂停派发阈值，默认 320 MiB")
    args = parser.parse_args()
    if args.reserve_mib < 1:
        parser.error("可用内存阈值必须大于 0")
    if not 1 <= args.port <= 65535:
        parser.error("端口范围为 1–65535")
    if sys.version_info < (3, 11):
        parser.error("请使用 Python 3.11 或更高版本，推荐 3.12")
    from deploy.ecs_check import SQLITE_PROBE
    try:
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.execute(SQLITE_PROBE).fetchone()
    except sqlite3.Error:
        parser.error("当前 Python 的 SQLite 缺少 JSON 功能，未启动服务")
    if sqlite3.sqlite_version_info < (3, 24, 0):
        parser.error("当前 Python 需要 SQLite 3.24 或更高版本，未启动服务")
    if args.demo and (args.action != "preview" or args.home is not None or args.web):
        parser.error("--demo 仅限空白预览，不能同时指定数据目录或网页执行")
    if not args.demo:
        if args.home is None:
            parser.error("需要 --home 指向迁移后的数据目录，或使用 preview --demo 预览空白项目")
        home = args.home.expanduser().resolve()
        if not home.is_dir():
            parser.error("找不到数据目录。请先使用 server_transfer.py 生成迁移目录")
        if home == (Path(__file__).resolve().parent / "runtime").resolve() and args.action != "check":
            parser.error("请使用独立的服务器数据目录，避免与桌面程序同时调度")
    missing = [m for m in ("fastapi","uvicorn","httpx","multipart","dotenv","playwright","markdown_it")
               if find_spec(m) is None]
    if not args.web and "playwright" in missing:
        missing.remove("playwright")
    if missing:
        source = "requirements.txt" if args.web else "requirements-server.txt"
        parser.error("请先安装 " + source + "，缺少 " + ", ".join(missing))
    if args.demo:
        with TemporaryDirectory(prefix="geo-demo-") as demo:
            print("空白预览 · 临时项目 · 无调度和发送", flush=True)
            return serve(args, Path(demo), parser)
    try:
        state = inspect_store(home)
    except (sqlite3.Error, ValueError, OSError) as exc:
        parser.error("迁移数据检查失败，未启动后台。"+str(exc))
    env = web_environment()
    if args.low_memory:
        from geo_memory import available_mib
        state.update(low_memory=True, reserve_mib=args.reserve_mib, available_mib=available_mib())
    print(json.dumps({**state, **env}, ensure_ascii=False), flush=True)
    if state["active_web_questions"] and not args.web:
        print("当前品牌的启用计划含 %d 条网页问题，涉及 %d 个平台。仅 API 模式跳过纯网页计划，混合计划仍会入队。执行网页问题需要图形桌面、Edge 和 --web。"
              % (state["active_web_questions"], len(state["active_web_platforms"])), file=sys.stderr)
    if args.web and not all(env.values()):
        parser.error("未检测到 Edge 或图形桌面，请检查服务器桌面会话。无桌面时去掉 --web")
    if args.action == "check":
        return
    with ExitStack() as stack:
        if args.action == "preview":
            target = Path(stack.enter_context(TemporaryDirectory(prefix="geo-preview-")))
            preview_copy(home, target)
            home = target
        elif not os.access(home, os.W_OK):
            parser.error("当前服务账号无法写入数据目录")
        serve(args, home, parser)


def serve(args, home, parser):
    preview = args.action == "preview"
    os.environ["GEO_LOW_MEMORY"] = "1" if args.low_memory else "0"
    os.environ["GEO_RESERVE_MIB"] = str(args.reserve_mib)
    os.environ["JUNHE_HOME"] = str(home)
    os.environ["GEO_SERVER_MODE"] = "preview" if preview else ("web" if args.web else "api")
    os.environ["JUNHE_DISABLE_WORKER"] = "1" if preview else "0"
    os.environ["JUNHE_BROWSER_HEADLESS"] = "0"
    if args.demo:
        from storage import init, set_meta, get_meta
        init({"brand_name": "预览品牌", "company_name": "示例企业", "business": "办公用品"}, seed=False)
        set_meta("settings", {**get_meta("settings"), "paused": True})
    from desktop_service import InstanceLock
    import uvicorn

    lock = InstanceLock()
    if not lock.acquire():
        parser.error("该目录已有运行中的 GEO 服务，未启动第二个队列")
    try:
        # Uvicorn normally starts lifespan (and therefore dispatch) before binding.
        # Hold the same listening socket throughout startup to avoid a check/bind race.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            if os.name != "nt":
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                listener.bind(("127.0.0.1", args.port))
                listener.listen()
            except OSError:
                parser.error(f"本机端口 {args.port} 不可用，未启动队列。请检查端口占用或指定 --port")
            config = uvicorn.Config("app:app", host="127.0.0.1", port=args.port, workers=1, ws="none",
                                    loop="asyncio", proxy_headers=False, access_log=False)
            server = uvicorn.Server(config)
            print("GEO Radar · " + os.environ["GEO_SERVER_MODE"] + " · http://127.0.0.1:" + str(args.port) + "/#operations", flush=True)
            server.run(sockets=[listener])
            if not server.started:
                parser.error("服务未完成启动，请检查日志")
    finally:
        lock.release()


if __name__ == "__main__":
    main()
