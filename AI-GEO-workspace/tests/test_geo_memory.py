from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import geo_memory


MIB = 1024 * 1024


class MemoryTests(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(TemporaryDirectory()))
        self.proc = base / "proc"
        self.groups = base / "sys/fs/cgroup"
        self.enterContext(patch.object(geo_memory, "_PROC", self.proc))
        self.enterContext(patch.object(geo_memory, "_CGROUP", self.groups))
        self.enterContext(patch.object(geo_memory.sys, "platform", "linux"))

    @staticmethod
    def write(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(value) + "\n", encoding="utf-8")

    def v2(self, group, limit, usage):
        self.write(self.groups / group / "memory.max", limit)
        self.write(self.groups / group / "memory.current", usage)

    def test_host_available_not_free_and_floor_to_whole_mib(self):
        self.write(self.proc / "meminfo", "MemFree: 1 kB\nMemAvailable:    65535 kB")
        self.assertEqual(geo_memory.available_mib(), 63)
        self.v2("", 1024 * MIB, 10 * MIB)
        self.assertEqual(geo_memory.available_mib(), 63)

    def test_v2_ancestor_may_be_tighter_than_leaf(self):
        self.write(self.proc / "meminfo", "MemAvailable: 1048576 kB")
        self.write(self.proc / "self/cgroup", "0::/system.slice/geo.service")
        self.v2("system.slice/geo.service", 500 * MIB, 128 * MIB)
        self.v2("system.slice", 2048 * MIB, 2000 * MIB)
        self.assertEqual(geo_memory.available_mib(), 48)
        self.v2("system.slice", "max", 2000 * MIB)
        self.assertEqual(geo_memory.available_mib(), 372)

    def test_v2_no_host_counter_or_membership(self):
        self.v2("", 50 * MIB, 25 * MIB + 1)
        self.assertEqual(geo_memory.available_mib(), 24)
        self.v2("", 50 * MIB, 52 * MIB)
        self.assertEqual(geo_memory.available_mib(), 0)

    def test_v1_hybrid_and_unlimited(self):
        self.write(self.proc / "self/cgroup", "0::/\n4:cpu:/unrelated\n1:memory,other:/service")
        folder = self.groups / "memory/service"
        self.write(folder / "memory.limit_in_bytes", 256 * MIB)
        self.write(folder / "memory.usage_in_bytes", 201 * MIB)
        self.assertEqual(geo_memory.available_mib(), 55)
        self.write(folder / "memory.limit_in_bytes", (1 << 63) - 4096)
        self.assertIsNone(geo_memory.available_mib())

    def test_bad_or_incomplete_readings(self):
        self.assertIsNone(geo_memory.available_mib())
        self.write(self.proc / "meminfo", "MemAvailable: -5 kB")
        self.write(self.groups / "memory.max", MIB)
        self.assertIsNone(geo_memory.available_mib())
        self.v2("", "max", 0)
        self.assertIsNone(geo_memory.available_mib())
        self.write(self.proc / "meminfo", "MemAvailable: 2048 kB")
        self.v2("", MIB, "-1")
        self.assertEqual(geo_memory.available_mib(), 2)
        with patch.object(Path, "read_text", side_effect=PermissionError):
            self.assertIsNone(geo_memory.available_mib())

    def test_namespace_parent_cannot_escape_visible_root(self):
        self.write(self.proc / "self/cgroup", "0::/../outside")
        self.v2("", 100 * MIB, 5 * MIB)
        self.v2("../outside", 1, 1)
        self.assertEqual(geo_memory.available_mib(), 95)

    def test_other_operating_systems_do_not_probe_proc(self):
        with patch.object(geo_memory.sys, "platform", "win32"), patch.object(Path, "read_text") as read:
            self.assertIsNone(geo_memory.available_mib())
            read.assert_not_called()
