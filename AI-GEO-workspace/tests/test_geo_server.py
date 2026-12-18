"""Server preparation checks with real loopback listeners and temporary stores."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, ProxyHandler, Request

import test_workspace
import projects
import storage
from geo_server import inspect_store

ROOT = Path(__file__).resolve().parents[1]
CLI = [sys.executable, "-X", "utf8", str(ROOT / "geo_server.py")]
fetch = build_opener(ProxyHandler({})).open


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def launch(home, action, *options):
    number = port()
    base = "http://127.0.0.1:" + str(number)
    source = ["--home", str(home)] if home is not None else []
    with subprocess.Popen(CLI + [action, *source, "--port", str(number), *options],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf8") as child:
        try:
            for _ in range(180):
                if child.poll() is not None:
                    raise RuntimeError(child.stdout.read())
                try:
                    with fetch(base + "/api/health", timeout=2) as res:
                        health = json.load(res)
                    break
                except URLError:
                    time.sleep(.1)
            else:
                raise TimeoutError("Local server did not start")
            yield base, health
        finally:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=10)


class GeoServerTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(projects, "HOME", self.home))
        self.enterContext(patch.dict(os.environ, {"TMP":str(self.home), "TEMP":str(self.home),
                                                 "TMPDIR":str(self.home)}))
        storage.init({"brand_name":"示例品牌 A"}, seed=False)
        projects.list_projects("示例品牌 A")
        other = projects.new_project("示例品牌 B", {"brand_name":"示例品牌 B"})
        for pid in ("default", other["id"]):
            with projects.project_scope(pid):
                storage.set_meta("settings", {**storage.get_meta("settings"), "paused":True})
        self.pid = other["id"]
        projects.set_active(self.pid)

    def check_blocked(self, url, code):
        request = Request(url, data=b"{}", headers={**test_workspace.HEADERS, "X-Workspace-Project":self.pid,
                                                    "Content-Type":"application/json"})
        with self.assertRaises(HTTPError) as err:
            fetch(request, timeout=5)
        self.assertEqual(err.exception.code, code)
        err.exception.close()

    def test_enabled_question_channels_only_in_active_project(self):
        with projects.project_scope(self.pid):
            first = storage.get_meta('platform:deepseek')
            storage.set_meta('platform:deepseek', {**first, 'channel':'api'})
            with storage.db() as db:
                for active in (0, 1):
                    db.execute("""INSERT INTO platform_schedules
                        (id,time,items,mode,conversation_mode,enabled,created_at,updated_at)
                        VALUES(?,'09:30',?,'visibility','fresh',?,?,?)""",
                        (storage.ident(), json.dumps([{'platform':'deepseek'}, {'platform':'doubao'},
                                                      {'platform':'doubao'}]), active, storage.now(), storage.now()))
        report = inspect_store(self.home)
        self.assertEqual(report['active_api_questions'], 1)
        self.assertEqual(report['active_web_questions'], 2)
        self.assertEqual(report['active_web_platforms'], ['doubao'])
        projects.set_active('default')
        self.assertEqual(inspect_store(self.home)['active_web_questions'], 0)

    def test_preview_uses_private_copies_and_disables_dispatch(self):
        def checksums():
            return {p:hashlib.sha256(p.read_bytes()).digest() for p in self.home.rglob("*.sqlite3")}
        before = checksums()
        self.assertEqual(inspect_store(self.home)["paused_projects"], 2)
        with launch(self.home, "preview") as (base, state):
            self.assertEqual(state["server_mode"], "preview")
            self.assertEqual(state["active_project_id"], self.pid)
            self.assertFalse(state["queue"]["worker_alive"])
            self.assertFalse(state["queue"]["scheduler_alive"])
            self.check_blocked(base + "/api/projects", 403)
            with fetch(Request(base + "/api/content-studio/operations", headers={"X-Workspace-Project":self.pid})) as res:
                self.assertEqual(json.load(res)["brand"], "示例品牌 B")
        self.assertEqual(before, {p:hashlib.sha256(p.read_bytes()).digest() for p in before})

    def test_api_runs_scheduler_but_never_resumes_web(self):
        with launch(self.home, "run") as (base, state):
            self.assertEqual(state["server_mode"], "api")
            self.assertTrue(state["queue"]["worker_alive"])
            self.assertTrue(state["queue"]["scheduler_alive"])
            self.assertTrue(state["queue"]["web_dispatch_paused"])
            self.check_blocked(base + "/api/platform-browser/resume", 409)
            again = subprocess.run(CLI + ["run","--home",str(self.home),"--port",str(port())],
                                   capture_output=True, encoding="utf8", timeout=8)
            self.assertNotEqual(again.returncode, 0)
            self.assertIn("未启动第二个队列", again.stderr)

    def test_taken_port_fails_before_lifespan(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            sock.listen()
            result = subprocess.run(CLI + ["run", "--home", str(self.home), "--port", str(sock.getsockname()[1])],
                                    capture_output=True, encoding="utf8", timeout=10)
        self.assertEqual(result.returncode, 2)
        self.assertIn("未启动队列", result.stderr)
        self.assertNotIn("application startup", result.stderr.lower())

    def test_demo_stays_separate_from_existing_store(self):
        with patch.dict(os.environ, {"JUNHE_HOME": str(self.home)}):
            with launch(None, "preview", "--demo") as (base, state):
                self.assertEqual(state["active_project_id"], "default")
                self.assertFalse(state["queue"]["worker_alive"])
                self.assertFalse(state["queue"]["scheduler_alive"])
                self.check_blocked(base + "/api/projects", 403)
                with fetch(base + "/api/content-studio/operations") as response:
                    result = json.load(response)
                self.assertEqual(result["brand"], "预览品牌")
                self.assertEqual(result["signals"]["reviewed"], 0)
        self.assertEqual(projects.read_active(), self.pid)
        for args in (["run","--demo"], ["preview","--demo","--home",str(self.home)]):
            result = subprocess.run(CLI + args, capture_output=True, timeout=8)
            self.assertEqual(result.returncode, 2)

    def test_opt_in_limits_apply_to_live_server_process_without_changing_profile(self):
        with launch(self.home, "run", "--low-memory", "--reserve-mib", "400") as (_, state):
            self.assertEqual(state["queue"]["parallel_limit"], 1)
            self.assertEqual(state["queue"]["server_limits"]["reserve_mib"], 400)
        with projects.project_scope(self.pid):
            self.assertEqual(storage.get_meta("settings")["parallel_platforms"], 6)

    def test_missing_volume_is_not_created(self):
        absent = self.home / "missing"
        command = subprocess.run(CLI + ["check","--home",str(absent)], capture_output=True, timeout=8)
        self.assertNotEqual(command.returncode, 0)
        self.assertFalse(absent.exists())
