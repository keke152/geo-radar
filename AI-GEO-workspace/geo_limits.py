"""Transient limits for the optional small-server profile. Never change saved settings."""
import asyncio
import os
from config import PLATFORMS
from storage import db, get_web_verification_holds
import geo_memory


def enabled():
    return (os.getenv("GEO_SERVER_MODE") in ("api", "web")
            and os.getenv("GEO_LOW_MEMORY") == "1")


def live_contexts(browser):
    return {pid: context for pid, context in browser.contexts.items()
            if any(not p.is_closed() for p in context.pages)}


def window_limit():
    # Multi-window desktop access is opt-in. Job concurrency remains one.
    return 2 if os.getenv("GEO_WINDOW_LIMIT") == "2" else 1


def window_issue(browser, pid):
    opened = live_contexts(browser)
    if pid in opened or not opened:
        return ""
    if len(opened) >= window_limit():
        return f"已打开 {len(opened)} 个平台。请切换到已有窗口，或保存草稿后关闭其中一个。"
    minimum = int(os.getenv("GEO_RESERVE_MIB", "320")) + 448
    free = geo_memory.available_mib()
    if free is None or free < minimum:
        return f"打开第二个平台需要至少 {minimum} MiB 可用内存。请稍后再试或关闭不用的窗口。"
    return ""


class ServerLimits:
    def __init__(self):
        self.reserve = int(os.getenv("GEO_RESERVE_MIB", "320"))
        self.free = None
        self.blocked = False
        self.owners = {}
        self.note = ""
        self.operators = 0
        self.pinned = None
        self.protected = {}
        self.opened = set()
        self.ready = set()

    def measure(self):
        self.free = geo_memory.available_mib()
        # A small dead band prevents repeated pause/resume at the threshold.
        if self.free is not None:
            self.blocked = self.free < self.reserve + (64 if self.blocked else 0)

    def status(self):
        return {"reserve_mib": self.reserve, "available_mib": self.free,
                "memory_wait": self.blocked, "note": self.note, "platform": self.pinned,
                "window_limit": window_limit(), "protected": list(self.protected)}

    def track(self, browser, task):
        if task["channel"] != "web":
            return False
        pid = task["platform"]
        context = live_contexts(browser).get(pid)
        return context is None or self.owners.get(pid) is context

    def finished(self, browser, task, tracked):
        if task["channel"] != "web":
            return
        pid = task["platform"]
        context = live_contexts(browser).get(pid)
        self.owners.pop(pid, None)
        if context is None:
            return
        with db() as conn:
            row = conn.execute("SELECT status,reviewed FROM tasks WHERE id=?", (task["id"],)).fetchone()
        if row and row["status"] == "completed" and row["reviewed"] == 1:
            if tracked:
                self.owners[pid] = context
        else:
            # Keep the original conversation. A second, independent platform can still work.
            self.protected[pid] = context
            self.ready.discard(pid)

    def retain(self, pid, context):
        # Explicitly selecting an already open window transfers it to the operator.
        if context is not None and self.owners.get(pid) is context:
            self.owners.pop(pid)

    async def prepare(self, runner):
        if runner.active_jobs or runner.active or runner.web_closing or self.operators:
            return False
        self.measure()
        self.note = ""
        opened = live_contexts(runner.browser)
        for mapping in (self.owners, self.protected):
            for pid, ctx in list(mapping.items()):
                if opened.get(pid) is not ctx:
                    mapping.pop(pid)
        with db() as conn:
            queued = {r[0] for r in conn.execute("""SELECT DISTINCT platform FROM tasks
                      WHERE status='queued' AND channel='web' AND deleted_at IS NULL""")}
            held = set(get_web_verification_holds(conn))
        for pid, ctx in list(self.owners.items()):
            if pid in queued or pid in held:
                continue
            runner.web_closing = True
            try:
                await asyncio.wait_for(runner.browser.release_completed(pid, ctx), timeout=8)
                opened.pop(pid, None)
            except Exception:
                self.protected[pid] = ctx
            finally:
                self.owners.pop(pid, None)
                runner.web_closing = False
        self.opened = set(opened)
        self.ready = self.opened - self.protected.keys() - held
        self.pinned = next(iter(opened), None)
        if opened and not (queued & self.ready):
            names = "、".join(PLATFORMS[p]["name"] for p in opened)
            self.note = names + "窗口已保留。请核对回答、验证或草稿后关闭对应专用窗口。"
        if self.blocked:
            self.note = "可用内存不足，暂缓新任务。恢复到 " + str(self.reserve + 64) + " MiB 后继续。"
        return not self.blocked

    def accepts(self, row):
        return row["channel"] != "web" or not self.opened or row["platform"] in self.ready
