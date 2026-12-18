#!/usr/bin/env python3
"""Read-only Linux host summary. Run with python3 -IBS deploy/ecs_check.py (3.6+)."""
import os
import re
import shutil
import subprocess
import sys


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as stream:
            return stream.read(65536)
    except OSError:
        return ""


def _os_name():
    # Do not source shell code or print free-text fields from the host.
    values = {}
    for line in _read("/etc/os-release").splitlines():
        key, _, value = line.partition("=")
        values[key] = value.strip("'\"")
    names = {"alinux": "Alibaba Cloud Linux", "ubuntu": "Ubuntu", "debian": "Debian",
             "centos": "CentOS", "rhel": "Red Hat Enterprise Linux", "rocky": "Rocky Linux"}
    name = names.get(values.get("ID"))
    if not name:
        return "Linux（发行版未识别）"
    version = values.get("VERSION_ID", "")
    return name + (" " + version if re.fullmatch(r"[0-9]{1,2}(?:\.[0-9]{1,4}){0,2}", version) else "")


def _resources():
    arch = os.uname().machine
    if arch not in ("x86_64", "aarch64", "i686", "armv7l", "ppc64le", "riscv64"):
        arch = "架构未识别"
    try:
        cpus = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        cpus = os.cpu_count()
    memory = {}
    for line in _read("/proc/meminfo").splitlines():
        match = re.fullmatch(r"(MemTotal|MemAvailable|SwapTotal|SwapFree):\s+([0-9]{1,16})\s+kB\s*", line)
        if match:
            memory[match[1]] = int(match[2]) // 1024
    def mib(key):
        return "{} MiB".format(memory[key]) if key in memory else "未知"
    try:
        disk = "{:.2f} GiB".format(shutil.disk_usage(".").free / 1024 ** 3)
    except OSError:
        disk = "未知"
    return [
        "系统  {} · {} · 可用逻辑 CPU 数 {}".format(_os_name(), arch, cpus or "未知"),
        "内存  可用 {} / 总量 {}".format(mib("MemAvailable"), mib("MemTotal")),
        "Swap  空闲 {} / 总量 {}".format(mib("SwapFree"), mib("SwapTotal")),
        "当前目录所在磁盘可用空间  " + disk,
    ]


# The studio uses JSON1 and the store requires UPSERT (SQLite 3.24+).
# Test with an in-memory database only. No pip, venv creation or user site hooks.
SQLITE_PROBE = """SELECT json_extract('[1]', '$[0]'), json_group_array(value),
                 json_group_object(key, value) FROM json_each('[1]')"""
_PROBE = "query = " + repr(SQLITE_PROBE) + "\n" + """
import sys
flags = []
for name in ('venv', 'ensurepip', 'sqlite3'):
    try:
        module = __import__(name)
        if name == 'sqlite3':
            if module.sqlite_version_info < (3, 24, 0):
                raise ValueError()
            db = module.connect(':memory:')
            try:
                db.execute(query).fetchone()
            finally:
                db.close()
        flags.append('1')
    except Exception:
        flags.append('0')
print('%d.%d.%d ' % sys.version_info[:3] + ''.join(flags))
"""


def _interpreters():
    seen = set()
    names = ("python3.12", "python3.11", "python3.13", "python3.14", "python3.15", "python3")
    for path in [sys.executable] + [shutil.which(name) for name in names]:
        if not path or os.path.realpath(path) in seen:
            continue
        seen.add(os.path.realpath(path))
        try:
            result = subprocess.run([path, "-IBS", "-c", _PROBE], stdin=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=4)
        except (OSError, subprocess.TimeoutExpired):
            continue
        # Keep diagnostic output, paths and banners from child processes private.
        match = re.fullmatch(rb"(3\.([0-9]{1,2})\.[0-9]{1,3}) ([01]{3})", result.stdout.strip())
        if result.returncode == 0 and match and int(match[2]) >= 11:
            yield match[1].decode("ascii"), match[3].decode("ascii")


def _yes(flag):
    return "有" if flag else "未检测到"


def report():
    if not sys.platform.startswith("linux"):
        return "此脚本需在目标 Linux 服务器上运行。"
    lines = ["GEO Radar · 服务器只读预检"] + _resources()
    lines.append("systemd  PID 1 {} · systemctl {}".format(
        "为 systemd" if _read("/proc/1/comm").strip() == "systemd" else "未确认",
        _yes(shutil.which("systemctl"))))
    candidates = list(_interpreters())
    for version, flags in candidates:
        status = " · ".join(name + " " + ("通过" if flag == "1" else "未通过")
                            for name, flag in zip(("venv", "ensurepip", "SQLite"), flags))
        lines.append("Python {}  {}".format(version, status))
    if not candidates:
        lines.append("未找到可验证的 Python 3.11+，请检查当前解释器及 PATH。")
    ready = any(flags == "111" for _, flags in candidates)
    display = os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")
    edge = shutil.which("microsoft-edge") or shutil.which("microsoft-edge-stable")
    lines.append("网页环境  当前会话图形显示变量 {} · Edge 命令 {}".format(_yes(display), _yes(edge)))
    lines.append("工作台与 API  " + ("可继续验证依赖、数据和 API 配置。" if ready else
                                "请先准备含 venv、ensurepip 和 SQLite 3.24+（支持 JSON）的 Python 3.11+。"))
    lines.append("网页任务  " + ("请在服务器图形桌面实际打开 Edge，手动登录平台后逐一验证。" if display and edge else
                            "当前未确认桌面和 Edge 条件。若通过 SSH 检查，请在图形桌面会话中复查。"))
    lines.append("本次仅检查环境，不验证登录、网络、内存峰值或计划执行。API 模式不会执行网页任务。")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.stdout.buffer.write((report() + "\n").encode("utf-8"))
