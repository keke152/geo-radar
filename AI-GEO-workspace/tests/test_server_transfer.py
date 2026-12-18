"""Standalone tests. No application imports, service startup or real HOME access."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

import server_transfer as transfer


OTHER = '1' * 32
PNG = 'a' * 32 + '.png'
DB = 'workspace.sqlite3'


class ServerTransferTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='geo-transfer-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.home = self.root / 'source #1'
        self.out = self.root / 'server'
        self.other = Path('projects', OTHER)
        for folder in (self.home, self.home / self.other):
            (folder / 'screenshots').mkdir(parents=True)
            (folder / 'screenshots' / PNG).write_bytes(folder.name.encode())
            (folder / 'screenshots' / ('b' * 32 + '.png')).write_bytes(b'unreferenced')
            for name in ('.env', 'logs', 'browser-profile'):
                (folder / name).write_bytes(b'private')
            with closing(sqlite3.connect(folder / DB)) as conn, conn:
                conn.executescript("""
                    PRAGMA journal_mode=WAL;
                    CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
                    INSERT INTO meta VALUES ('settings','{"paused":false,"daily_limit":99}'), ('profile','{}');
                    CREATE TABLE tasks(status TEXT, screenshot TEXT, deleted_at TEXT);
                    INSERT INTO tasks VALUES ('queued','',''), ('completed','','archived');
                    UPDATE tasks SET deleted_at=NULL WHERE status='queued';
                    CREATE TABLE schedules(enabled INTEGER, last_day TEXT);
                    INSERT INTO schedules VALUES (1,'2026-12-14');
                    CREATE TABLE platform_schedules(enabled INTEGER, last_day TEXT);
                    INSERT INTO platform_schedules VALUES (1,'2026-12-15');
                    CREATE TABLE platform_schedule_runs(day TEXT, queued INTEGER);
                    INSERT INTO platform_schedule_runs VALUES ('2026-12-15',2);
                """)
                conn.execute("UPDATE tasks SET screenshot=? WHERE status='completed'", (PNG,))
        with closing(sqlite3.connect(self.home / 'projects.sqlite3')) as conn, conn:
            conn.executescript("""
                CREATE TABLE projects(id TEXT PRIMARY KEY);
                INSERT INTO projects VALUES ('default');
                CREATE TABLE project_state(key TEXT PRIMARY KEY, value TEXT);
            """)
            conn.execute('INSERT INTO projects VALUES (?)', (OTHER,))
            conn.execute("INSERT INTO project_state VALUES ('active',?)", (OTHER,))

    def cli(self, *args):
        command = [sys.executable, '-B', transfer.__file__, *args]
        result = subprocess.run(command, check=True, capture_output=True, cwd=self.root)
        return json.loads(result.stdout)

    def test_cli_round_trip_preserves_history_and_only_pauses_copies(self):
        before = {p: p.read_bytes() for p in self.home.rglob('*') if p.is_file()}
        totals = self.cli('export', '--home', self.home, '--out', self.out)
        self.assertEqual(self.cli('verify', '--home', self.out), totals)
        self.assertEqual(totals['projects'], 2)
        self.assertEqual(totals['paused_projects'], 2)
        self.assertEqual(totals['queued'], 2)
        self.assertEqual(totals['archived'], 2)
        self.assertEqual(before, {p: p.read_bytes() for p in self.home.rglob('*') if p.is_file()})
        self.assertEqual({p.relative_to(self.out) for p in self.out.rglob('*') if p.is_file()},
                         {Path(DB), self.other / DB, Path('projects.sqlite3'), Path(transfer.MANIFEST)})
        with closing(sqlite3.connect(self.out / 'projects.sqlite3')) as conn:
            self.assertEqual(conn.execute("SELECT value FROM project_state WHERE key='active'").fetchone(), (OTHER,))
        for folder in (self.out, self.out / self.other):
            with closing(sqlite3.connect(folder / DB)) as conn:
                meta = dict(conn.execute('SELECT key,value FROM meta'))
                self.assertEqual(json.loads(meta['settings']), {'paused': True, 'daily_limit': 99})
                self.assertEqual(meta['web_dispatch_paused'], 'true')
                self.assertEqual(conn.execute('SELECT * FROM schedules').fetchall(), [(1, '2026-12-14')])
                self.assertEqual(conn.execute('SELECT * FROM platform_schedules').fetchall(), [(1, '2026-12-15')])
                self.assertEqual(conn.execute('SELECT * FROM platform_schedule_runs').fetchall(), [('2026-12-15', 2)])

    def test_committed_wal_included_uncommitted_excluded(self):
        with closing(sqlite3.connect(self.home / DB)) as writer:
            writer.execute('CREATE TABLE content_studio_articles(id TEXT)')
            writer.execute("INSERT INTO content_studio_articles VALUES ('committed')")
            writer.commit()
            writer.execute("INSERT INTO content_studio_articles VALUES ('pending')")
            self.assertTrue((self.home / (DB + '-wal')).is_file())
            self.assertEqual(transfer.export(self.home, self.out)['articles'], 1)
        self.assertEqual(transfer.verify(self.out)['articles'], 1)

    def test_screenshots_stay_with_their_project_and_are_hashed(self):
        totals = self.cli('export', '--home', self.home, '--out', self.out, '--screenshots')
        self.assertEqual(totals['screenshots'], 2)
        for folder in (self.out, self.out / self.other):
            self.assertEqual(list((folder / 'screenshots').iterdir()), [folder / 'screenshots' / PNG])
            self.assertEqual((folder / 'screenshots' / PNG).read_bytes(),
                             (self.home / folder.relative_to(self.out)).name.encode())
        (self.out / 'screenshots' / PNG).write_bytes(b'tampered')
        with self.assertRaises(ValueError):
            transfer.verify(self.out)

    def test_missing_screenshot_reported(self):
        (self.home / 'screenshots' / PNG).unlink()
        totals = transfer.export(self.home, self.out, screenshots=True)
        self.assertEqual((totals['screenshots'], totals['missing_screenshots']), (1, 1))

    def test_refuses_running_jobs_without_changing_source(self):
        with closing(sqlite3.connect(self.home / self.other / DB)) as conn, conn:
            conn.execute("UPDATE tasks SET status='running' WHERE status='queued'")
        with self.assertRaisesRegex(ValueError, '执行中'):
            transfer.export(self.home, self.out)
        self.assertFalse(self.out.exists())
        with closing(sqlite3.connect(self.home / self.other / DB)) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM tasks WHERE status='running'").fetchone(), (1,))

    def test_existing_or_nested_destination_refused(self):
        self.out.mkdir()
        marker = self.out / 'keep.txt'
        marker.write_text('keep')
        with self.assertRaises(FileExistsError):
            transfer.export(self.home, self.out)
        self.assertEqual(marker.read_text(), 'keep')
        with self.assertRaises(ValueError):
            transfer.export(self.home, self.home / 'nested')

    def test_verify_refuses_extra_files_or_modified_database(self):
        transfer.export(self.home, self.out)
        extra = self.out / '.env'
        extra.write_bytes(b'extra')
        with self.assertRaises(ValueError):
            transfer.verify(self.out)
        extra.unlink()
        with closing(sqlite3.connect(self.out / DB)) as conn, conn:
            conn.execute("UPDATE platform_schedules SET last_day='changed'")
        with self.assertRaises(ValueError):
            transfer.verify(self.out)

    def test_invalid_project_or_screenshot_paths(self):
        with closing(sqlite3.connect(self.home / DB)) as conn, conn:
            conn.execute("UPDATE tasks SET screenshot='../.env'")
        with self.assertRaises(ValueError):
            transfer.export(self.home, self.out, screenshots=True)
        self.assertFalse(self.out.exists())
        with closing(sqlite3.connect(self.home / 'projects.sqlite3')) as conn, conn:
            conn.execute("INSERT INTO projects VALUES ('../outside')")
        with self.assertRaises(ValueError):
            transfer.export(self.home, self.out)
        self.assertFalse(self.out.exists())

    def test_reject_hardlinked_screenshot(self):
        shot = self.home / 'screenshots' / PNG
        shot.unlink()
        shot.hardlink_to(self.home / '.env')
        with self.assertRaises(ValueError):
            transfer.export(self.home, self.out, screenshots=True)
        self.assertFalse(self.out.exists())

    def test_reject_directory_link(self):
        linked = self.root / 'redirect'
        if sys.platform == 'win32':
            # Junctions do not require the Create Symbolic Links privilege.
            import _winapi
            _winapi.CreateJunction(str(self.home), str(linked))
        else:
            linked.symlink_to(self.home, target_is_directory=True)
        with self.assertRaises(ValueError):
            transfer.export(linked, self.out)
        self.assertFalse(self.out.exists())


if __name__ == '__main__':
    unittest.main()
