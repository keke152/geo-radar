"""Read Linux memory headroom, including limits on this process's cgroup."""

from pathlib import Path
import sys


_MIB = 1024 * 1024
_PROC = Path("/proc")
_CGROUP = Path("/sys/fs/cgroup")


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        return ""


def _number(text: str) -> int | None:
    # Exclude "max", negative values and malformed kernel counters.
    if len(text) <= 20 and text.isascii() and text.isdecimal():
        return int(text)
    return None


def _groups():
    """Yield the current group and its visible ancestors on standard Linux mounts."""
    paths = {}
    for line in _read(_PROC / "self/cgroup").splitlines():
        fields = line.split(":", 2)
        if len(fields) != 3:
            continue
        hierarchy, controllers, name = fields
        if hierarchy == "0" and not controllers:
            version = 2
        elif "memory" in controllers.split(","):
            version = 1
        else:
            continue
        # A group outside the visible namespace can appear as /../...
        if name.startswith("/") and ".." not in name.split("/") and "\\" not in name:
            paths[version] = name.lstrip("/")

    # A container can expose only its own root and no membership file.
    for version, name in (paths or {2: "", 1: ""}).items():
        root = _CGROUP if version == 2 else _CGROUP / "memory"
        group = root / name
        while group.is_relative_to(root):
            yield version, group
            if group == root:
                break
            group = group.parent


def available_mib() -> int | None:
    """Return the smallest observed headroom in whole MiB, or None if unknown.

    MemAvailable accounts for reclaimable host pages. For finite cgroup caps,
    use the conservative limit minus current usage, including charged cache.
    """
    if sys.platform != "linux":
        return None
    candidates = []
    for line in _read(_PROC / "meminfo").splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[0] == "MemAvailable:" and fields[2] == "kB":
            kib = _number(fields[1])
            if kib is not None:
                candidates.append(kib * 1024)
            break

    for version, group in _groups():
        if version == 2:
            cap, used = "memory.max", "memory.current"
        else:
            cap, used = "memory.limit_in_bytes", "memory.usage_in_bytes"
        limit = _number(_read(group / cap))
        # Unbounded v1 groups expose a page-aligned LONG_MAX value.
        if limit is None or (version == 1 and limit >= 1 << 60):
            continue
        usage = _number(_read(group / used))
        if usage is not None:
            candidates.append(max(0, limit - usage))

    return min(candidates) // _MIB if candidates else None
