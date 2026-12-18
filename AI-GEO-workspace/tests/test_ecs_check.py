"""Offline checks, no real ECS connection or service startup."""
import ast
from pathlib import Path
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from deploy import ecs_check as check


class ServerPreflight(unittest.TestCase):
    def test_python36_syntax(self):
        ast.parse(Path(check.__file__).read_text(encoding="utf-8"), feature_version=(3, 6))
        ast.parse(check._PROBE, feature_version=(3, 6))

    def sample(self, files=None, flags=(), edge=False, display=False):
        with patch.object(check.sys, "platform", "linux"), \
                patch.object(check.os, "uname", return_value=SimpleNamespace(machine="x86_64"), create=True), \
                patch.object(check.os, "sched_getaffinity", return_value={1, 2}, create=True), \
                patch.object(check, "_read", side_effect=lambda name: (files or {}).get(name, "")), \
                patch.object(check, "_interpreters", return_value=flags), \
                patch.object(check.shutil, "disk_usage", return_value=SimpleNamespace(free=4 * 1024 ** 3)), \
                patch.object(check.shutil, "which", return_value="/home/private/edge" if edge else None), \
                patch.object(check.os, "getenv", return_value="100.75.0.7:1" if display else None):
            return check.report()

    def test_linux_with_graphical_session(self):
        lines = self.sample({
            "/etc/os-release": 'ID="alinux"\nVERSION_ID="3.2104"\nPRETTY_NAME="private"\n',
            "/proc/meminfo": "MemTotal: 2097152 kB\nMemAvailable: 786432 kB\nSwapFree: 0 kB\nSwapTotal: 0 kB\n",
            "/proc/1/comm": "systemd\n",
        }, [("3.12.4", "111")], edge=True, display=True)
        for item in ("Alibaba Cloud Linux 3.2104", "x86_64", "CPU 数 2", "768 MiB / 总量 2048 MiB",
                     "空闲 0 MiB / 总量 0 MiB", "4.00 GiB", "PID 1 为 systemd", "手动登录", "可继续验证依赖"):
            self.assertIn(item, lines)
        self.assertNotIn("private", lines)
        self.assertNotIn("100.75.0.7", lines)

    def test_unknown_fields_and_ssh(self):
        body = self.sample({"/etc/os-release": "ID=alinux\nVERSION_ID=100.75.0.7\n"})
        self.assertIn("可用 未知", body)
        self.assertNotIn("100.75.0.7", body)
        self.assertIn("未找到可验证的 Python", body)
        self.assertIn("SSH", body)
        self.assertIn("API 模式不会执行网页任务", body)

    def test_missing_sqlite(self):
        report = self.sample(flags=[("3.11.9", "110")])
        self.assertIn("SQLite 未通过", report)
        self.assertNotIn("可继续验证依赖", report)

    def test_local_interpreter_only_returns_validated_fields(self):
        results = [SimpleNamespace(returncode=0, stdout=row)
                   for row in (b"3.6.8 111", b"3.12.4 101", b"3.11.5 111\nprivate")]
        with patch.object(check.shutil, "which", side_effect=["p12", "p12", "p11", None, None, None]), \
                patch.object(check.subprocess, "run", side_effect=results) as run:
            self.assertEqual(list(check._interpreters()), [("3.12.4", "101")])
            self.assertEqual(run.call_count, 3)
            for args, kwargs in run.call_args_list:
                self.assertEqual(args[0][1:], ["-IBS", "-c", check._PROBE])
                self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
                self.assertGreater(kwargs["timeout"], 0)

    def test_real_in_memory_sqlite_probe(self):
        result = subprocess.run([check.sys.executable, "-IBS", "-c", check._PROBE],
                                check=True, stdout=subprocess.PIPE, timeout=8)
        self.assertTrue(result.stdout.strip().endswith(b" 111"))
        broken = check._PROBE.replace("json_each(", "missing_json_function(")
        result = subprocess.run([check.sys.executable, "-IBS", "-c", broken],
                                check=True, stdout=subprocess.PIPE, timeout=8)
        self.assertTrue(result.stdout.strip().endswith(b" 110"))

    def test_non_linux_stops_before_checks(self):
        with patch.object(check.sys, "platform", "win32"), patch.object(check, "_read") as read:
            self.assertIn("目标 Linux", check.report())
            read.assert_not_called()
