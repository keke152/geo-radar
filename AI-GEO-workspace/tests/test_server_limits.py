"""Isolated dispatch and safe handoff tests for the low-memory server option."""
import asyncio
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import test_workspace
import engine
import geo_limits
import projects
import storage
from browser_bridge import NeedsSetup
from config import PLATFORMS, default_platform


class LimitTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        home = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(projects, "HOME", Path(home)))
        self.enterContext(patch.dict(os.environ, {"GEO_SERVER_MODE":"web", "GEO_LOW_MEMORY":"1",
                                                "GEO_RESERVE_MIB":"320"}))
        self.memory = self.enterContext(patch("geo_memory.available_mib",return_value=640))
        storage.init(seed=False)
        storage.set_meta("settings", {**storage.get_meta("settings"), "paused":False, "parallel_platforms":6})
        runner = self.runner = engine.Runner()
        self.browser = runner.browser
        self.browser.profile_saved = lambda pid: True
        self.calls = []
        self.contexts = []
        self.confirmed = True
        for pid in ("doubao", "deepseek"):
            storage.set_meta("platform:"+pid, {**default_platform(pid), "ready":True, "channel":"web",
                              "composer":"textarea", "new_chat_selector":"#new", "send_key":"Enter"})
        async def execute(task):
            pid = task["platform"]
            self.calls.append(pid)
            if not self.browser.contexts.get(pid):
                self.open(pid)
            storage.update_task(task["id"], status="completed" if self.confirmed else "sent",
                                reviewed=int(self.confirmed), answer="模拟回答")
            runner.active_web.discard(task["id"])
            runner.active.pop(task["id"],None)
        runner.execute = execute

    def open(self, pid):
        page = SimpleNamespace(is_closed=lambda:False, url=PLATFORMS[pid]["url"],
                evaluate=AsyncMock(side_effect=[{"code":"ready"},
                    {"composer_empty":True,"composer_editable":True,"generation_active":False},
                    {"composer_has_draft":False}]))
        context = SimpleNamespace(pages=[page],close=AsyncMock())
        self.browser.contexts[pid] = context
        self.browser.pages[pid] = page
        self.contexts.append(context)
        return context

    def queue(self,*ids):
        with storage.db() as conn:
            for pid in ids:
                conn.execute("""INSERT INTO tasks
                  (id,batch_id,platform,channel,mode,keyword,prompt,status,created_at,updated_at)
                  VALUES(?,?,?,'web','visibility','问题','问题','queued',?,?)""",
                  (storage.ident(),storage.ident(),pid,storage.now(),storage.now()))

    async def tick(self):
        await self.runner.tick()
        if self.runner.active_jobs:
            await asyncio.gather(*list(self.runner.active_jobs.values()))

    async def test_platform_grouping_cooldown_and_reclaim(self):
        self.queue("doubao","deepseek","doubao")
        await self.tick()
        self.assertEqual(self.calls,["doubao"])
        self.runner.next_by_platform["doubao"] = 10**12
        await self.tick()
        self.assertEqual(self.calls,["doubao"])
        self.runner.next_by_platform.clear()
        await self.tick()
        self.assertEqual(self.calls,["doubao","doubao"])
        await self.tick()
        self.assertEqual(self.calls,["doubao","doubao","deepseek"])
        self.contexts[0].close.assert_awaited_once()
        await self.tick()
        self.contexts[1].close.assert_awaited_once()
        self.assertFalse(self.browser.contexts)
        self.assertEqual(self.runner.snapshot()["parallel_limit"],1)
        self.assertEqual(storage.get_meta("settings")["parallel_platforms"],6)

    async def test_api_only_leaves_web_plans_for_web_server(self):
        with storage.db() as conn:
            conn.execute("""INSERT INTO schedules VALUES('old','00:00','[]','["doubao"]',
                         'visibility',1,'',?)""", (storage.now(),))
            conn.execute("""INSERT INTO platform_schedules VALUES('new','00:00',
                         '[{"platform":"deepseek"},{"platform":"doubao"}]',
                         'visibility','fresh',1,'',?,?)""", (storage.now(), storage.now()))
        with patch("engine.create_batch") as old, patch("engine.create_targeted_batch") as new:
            with patch.dict(os.environ, {"GEO_SERVER_MODE":"api"}):
                await self.runner.schedule_tick()
                old.assert_not_called()
                new.assert_not_called()
                with storage.db() as conn:
                    for table in ("schedules", "platform_schedules"):
                        self.assertEqual(conn.execute("SELECT last_day FROM "+table).fetchone()[0], "")
                storage.set_meta("platform:deepseek", {**storage.get_meta("platform:deepseek"), "channel":"api"})
                await self.runner.schedule_tick()
                new.assert_called_once()
                old.assert_not_called()
                storage.set_meta("platform:deepseek", {**storage.get_meta("platform:deepseek"), "channel":"web"})
            await self.runner.schedule_tick()
            old.assert_called_once()
            self.assertEqual(new.call_count, 2)

    async def test_full_schedule_in_one_context_at_a_time(self):
        platforms = ["doubao", "deepseek", "qwen", "yuanbao", "zhihu"]
        for pid in platforms:
            storage.set_meta("platform:"+pid, {**default_platform(pid), "ready":True, "channel":"web",
                              "composer":"textarea", "new_chat_selector":"#new", "send_key":"Enter"})
        self.queue(*(platforms * 30))
        for _ in range(150):
            await self.tick()
            self.assertEqual(len(self.browser.contexts), 1)
        await self.tick()
        self.assertEqual(self.calls, [pid for pid in platforms for _ in range(30)])
        self.assertEqual(len(self.contexts), 5)
        self.assertFalse(self.browser.contexts)
        self.assertEqual(self.runner.snapshot()["queued"], 0)
        with storage.db() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM tasks WHERE status='completed'").fetchone()[0], 150)

    async def test_low_memory_waits_without_claiming(self):
        self.queue("deepseek")
        self.memory.return_value = 319
        await self.tick()
        self.assertTrue(self.runner.snapshot()["server_limits"]["memory_wait"])
        self.assertEqual(self.runner.snapshot()["queued"],1)
        self.memory.return_value = 383
        await self.tick()
        self.assertFalse(self.calls)
        self.memory.return_value = 384
        await self.tick()
        self.assertEqual(self.calls,["deepseek"])

    async def test_manual_and_unconfirmed_windows_are_not_reclaimed(self):
        ctx = self.open("doubao")
        self.queue("doubao","deepseek")
        await self.tick()
        await self.tick()
        ctx.close.assert_not_awaited()
        self.assertEqual(self.calls,["doubao"])
        await self.browser.close("doubao")
        self.confirmed = False
        await self.tick()
        await self.tick()
        self.contexts[-1].close.assert_not_awaited()
        self.assertTrue(self.runner.snapshot()["server_limits"]["note"])

    async def test_draft_is_never_closed_or_retried(self):
        self.queue("doubao","deepseek")
        await self.tick()
        page = self.browser.pages["doubao"]
        page.evaluate.side_effect = [{"code":"ready"},
            {"composer_empty":True,"composer_editable":True,"generation_active":False},
            {"composer_has_draft":True}]
        await self.tick()
        await self.tick()
        self.assertEqual(page.evaluate.await_count,3)
        self.contexts[0].close.assert_not_awaited()
        self.assertEqual(self.calls,["doubao"])
        self.assertFalse(self.runner.web_closing)

    async def test_verification_keeps_window_and_holds_queue(self):
        self.queue("doubao","deepseek")
        await self.tick()
        self.browser.pages["doubao"].evaluate.side_effect = [{"code":"security_verification"}]
        await self.tick()
        self.contexts[0].close.assert_not_awaited()
        self.assertEqual(self.runner.snapshot()["queued"],1)
        self.assertIn("doubao",storage.get_web_verification_holds())

    async def test_additional_tab_or_operator_keeps_window(self):
        self.queue("doubao","deepseek")
        await self.tick()
        self.runner.limits.operators += 1
        await self.tick()
        self.runner.limits.operators -= 1
        self.contexts[0].pages.append(SimpleNamespace(is_closed=lambda:False))
        await self.tick()
        self.contexts[0].close.assert_not_awaited()
        self.assertEqual(self.calls,["doubao"])
        with self.assertRaises(NeedsSetup):
            await self.browser.connect("deepseek")

    async def test_two_windows_hold_only_unconfirmed_one(self):
        with patch.dict(os.environ, {"GEO_WINDOW_LIMIT":"2"}):
            a = self.open("doubao")
            self.assertTrue(geo_limits.window_issue(self.browser, "deepseek"))
            self.memory.return_value = 880
            self.assertFalse(geo_limits.window_issue(self.browser, "deepseek"))
            b = self.open("deepseek")
            self.assertTrue(geo_limits.window_issue(self.browser, "qwen"))
            self.assertFalse(geo_limits.window_issue(self.browser, "doubao"))
            self.queue("doubao", "doubao", "deepseek")
            self.confirmed = False
            await self.tick()
            self.confirmed = True
            await self.tick()
            await self.tick()
            self.assertEqual(self.calls, ["doubao", "deepseek"])
            status = self.runner.snapshot()
            self.assertEqual(status["parallel_limit"], 1)
            self.assertEqual(status["server_limits"]["protected"], ["doubao"])
            self.assertEqual(status["server_limits"]["window_limit"], 2)
            a.close.assert_not_awaited()
            b.close.assert_not_awaited()
            await self.browser.close("doubao")
            await self.browser.close("deepseek")
            await self.tick()
            self.assertEqual(self.calls, ["doubao", "deepseek", "doubao"])

    async def test_two_simultaneous_opens_cannot_exceed_limit(self):
        self.open("doubao")
        self.memory.return_value = 900
        async def launch(pid):
            await asyncio.sleep(0)
            return self.open(pid)
        with patch.dict(os.environ, {"GEO_WINDOW_LIMIT":"2"}), patch.object(self.browser, "_connect", launch):
            results = await asyncio.gather(self.browser.connect("deepseek"), self.browser.connect("qwen"), return_exceptions=True)
            self.assertEqual(sum(isinstance(r, NeedsSetup) for r in results), 1)
            self.assertEqual(len(self.browser.contexts), 2)

    async def test_desktop_and_preview_unchanged(self):
        for mode in ("","preview"):
            with patch.dict(os.environ, {"GEO_SERVER_MODE":mode}):
                runner=engine.Runner()
                self.assertIsNone(runner.limits)
                self.assertEqual(runner.snapshot()["parallel_limit"],6)
        with patch.dict(os.environ, {"GEO_SERVER_MODE":"api","GEO_LOW_MEMORY":"0"}):
            self.assertFalse(geo_limits.enabled())
