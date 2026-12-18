"""Exercise bulk platform-window controls with disposable data and mocked pages."""
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import httpx
import test_workspace

import app
import projects
import storage
from config import PLATFORMS, default_platform
from engine import Runner, create_batch


CLOSE_ALL = '/api/platform-browser/close-all'
RESUME = '/api/platform-browser/resume'


class ClosePlatformBrowserTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        runtime = self.enterContext(TemporaryDirectory(prefix='geo-platform-close-test-'))
        self.enterContext(patch.object(projects, 'HOME', Path(runtime)))
        storage.init(seed=False)
        self.runner = Runner()
        self.enterContext(patch.object(app, 'runner', self.runner))
        self.enterContext(patch.object(app, 'active_project_id', 'default'))

    async def asyncSetUp(self):
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app.app), base_url='http://127.0.0.1:8020',
            headers=test_workspace.HEADERS,
        ))

    def opened_platform(self, pid, *, draft=False):
        page = SimpleNamespace(
            url=PLATFORMS[pid]['url'], is_closed=lambda: False,
            evaluate=AsyncMock(return_value={
                'composer_found': True, 'composer_editable': True,
                'composer_empty': not draft, 'composer_has_draft': draft,
            }),
        )
        context = SimpleNamespace(pages=[page], close=AsyncMock())
        self.runner.browser.pages[pid] = page
        self.runner.browser.contexts[pid] = context
        return context, page

    def make_task(self, pid, text, channel):
        storage.set_meta('platform:' + pid, {
            **default_platform(pid), 'ready': True, 'channel': channel, 'composer': '#input',
            'send_key': 'Enter', 'new_chat_selector': '#new',
        })
        batch = create_batch([text], [pid], 'visibility', storage.ident())
        return next(task for task in storage.records('tasks') if task['batch_id'] == batch['batch_id'])

    async def test_closes_owned_contexts_and_preserves_work_and_profiles(self):
        qwen, _ = self.opened_platform('qwen')
        doubao, _ = self.opened_platform('doubao')
        self.make_task('qwen', 'Fixture queued web task', 'web')
        initial_tasks = storage.records('tasks')
        storage.hold_web_verification('qwen')
        profile = projects.project_home() / 'browser-profiles' / 'qwen' / 'Default'
        profile.mkdir(parents=True)
        (profile / 'marker.txt').write_text('saved profile', encoding='utf-8')

        response = await self.client.post(CLOSE_ALL)

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['closed'], 2)
        qwen.close.assert_awaited_once()
        doubao.close.assert_awaited_once()
        self.assertEqual(self.runner.browser.contexts, {})
        self.assertEqual(self.runner.browser.pages, {})
        self.assertEqual((profile / 'marker.txt').read_text(encoding='utf-8'), 'saved profile')
        self.assertEqual(storage.records('tasks'), initial_tasks)
        self.assertTrue(storage.get_web_dispatch_paused())
        self.assertTrue(Runner().snapshot()['web_dispatch_paused'])

        repeated = await self.client.post(CLOSE_ALL)
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertEqual(repeated.json()['closed'], 0)
        qwen.close.assert_awaited_once()
        doubao.close.assert_awaited_once()

        resumed = await self.client.post(RESUME)
        self.assertEqual(resumed.status_code, 200, resumed.text)
        self.assertIn('qwen', storage.get_web_verification_holds())

    async def test_close_failure_keeps_failed_context_managed_for_retry(self):
        qwen, _ = self.opened_platform('qwen')
        doubao, _ = self.opened_platform('doubao')
        qwen.close.side_effect = OSError('fixture close failure')

        response = await self.client.post(CLOSE_ALL)

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['closed'], 1)
        self.assertIn(PLATFORMS['qwen']['name'], response.json()['message'])
        self.assertEqual(self.runner.browser.contexts, {'qwen': qwen})
        self.assertEqual(set(self.runner.browser.pages), {'qwen'})
        self.assertTrue(storage.get_web_dispatch_paused())

        qwen.close.side_effect = None
        retry = await self.client.post(CLOSE_ALL)
        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(retry.json()['closed'], 1)
        self.assertEqual(qwen.close.await_count, 2)
        doubao.close.assert_awaited_once()
        self.assertEqual(self.runner.browser.contexts, {})

    async def test_draft_in_secondary_tab_prevents_all_windows_closing(self):
        other, _ = self.opened_platform('doubao')
        context, primary = self.opened_platform('qwen')
        secondary = SimpleNamespace(
            url=primary.url, is_closed=lambda: False,
            evaluate=AsyncMock(return_value={
                'composer_found': True, 'composer_editable': True,
                'composer_empty': False, 'composer_has_draft': True,
            }),
        )
        context.pages.append(secondary)

        response = await self.client.post(CLOSE_ALL)

        self.assertEqual(response.status_code, 409, response.text)
        context.close.assert_not_awaited()
        other.close.assert_not_awaited()
        secondary.evaluate.assert_awaited()
        self.assertFalse(storage.get_web_dispatch_paused())

    async def test_active_web_job_prevents_close_without_touching_page(self):
        context, page = self.opened_platform('qwen')
        task = self.make_task('qwen', 'Fixture active web task', 'web')
        storage.update_task(task['id'], status='running')
        self.runner.active[task['id']] = 'qwen'
        self.runner.active_web.add(task['id'])

        response = await self.client.post(CLOSE_ALL)

        self.assertEqual(response.status_code, 409, response.text)
        page.evaluate.assert_not_awaited()
        context.close.assert_not_awaited()
        self.assertFalse(storage.get_web_dispatch_paused())

    async def test_pauses_web_dispatch_only_until_explicit_resume(self):
        web = self.make_task('qwen', 'Fixture pending web task', 'web')
        api = self.make_task('deepseek', 'Fixture pending API task', 'api')
        original = await self.client.post(CLOSE_ALL)
        self.assertEqual(original.status_code, 200, original.text)
        self.assertEqual(original.json()['closed'], 0)

        with patch.object(self.runner, 'execute', new=AsyncMock()) as execute:
            await self.runner.tick()
            execute.assert_awaited_once()
            self.assertEqual(execute.await_args.args[0]['id'], api['id'])
            self.assertEqual({task['id']: task['status'] for task in storage.records('tasks')}[web['id']],
                             'queued')

        result = await self.client.post(RESUME)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertFalse(storage.get_web_dispatch_paused())
        self.opened_platform('qwen')
        with patch.object(self.runner, 'execute', new=AsyncMock()) as execute:
            await self.runner.tick()
            execute.assert_awaited_once()
            self.assertEqual(execute.await_args.args[0]['id'], web['id'])

    async def test_new_manual_web_batch_releases_only_the_bulk_close_pause(self):
        storage.hold_web_verification('qwen')
        storage.set_meta('settings', {**storage.get_meta('settings'), 'paused': True})
        requests = (
            ('/api/platform-batches', {'items': [{'platform': 'qwen', 'text': 'Manual platform question'}]}),
            ('/api/batches', {'platforms': ['qwen'], 'keywords': ['Manual legacy question']}),
        )
        for endpoint, body in requests:
            with self.subTest(endpoint=endpoint):
                self.assertEqual((await self.client.post(CLOSE_ALL)).status_code, 200)
                reply = await self.client.post(endpoint, json={
                    **body, 'mode': 'visibility', 'request_key': storage.ident(),
                })
                self.assertEqual(reply.status_code, 200, reply.text)
                self.assertTrue(reply.json()['resumed_web_dispatch'])
                self.assertFalse(storage.get_web_dispatch_paused())
                self.assertTrue(storage.get_meta('settings')['paused'])
                self.assertIn('qwen', storage.get_web_verification_holds())

    async def test_replay_api_only_and_invalid_submissions_keep_web_queue_paused(self):
        endpoint = '/api/platform-batches'
        manual = {'request_key': storage.ident(), 'items': [{'platform': 'qwen', 'text': 'One web question'}]}
        self.assertEqual((await self.client.post(endpoint, json=manual)).status_code, 200)
        self.assertEqual((await self.client.post(CLOSE_ALL)).status_code, 200)
        replay = await self.client.post(endpoint, json=manual)
        self.assertTrue(replay.json()['reused'])
        self.assertTrue(storage.get_web_dispatch_paused())

        storage.set_meta('platform:deepseek', {**default_platform('deepseek'), 'channel': 'api'})
        api_only = await self.client.post(endpoint, json={
            'request_key': storage.ident(), 'items': [{'platform': 'deepseek', 'text': 'One API question'}],
        })
        self.assertEqual(api_only.status_code, 200, api_only.text)
        self.assertFalse(api_only.json()['resumed_web_dispatch'])
        self.assertTrue(storage.get_web_dispatch_paused())

        rejected = await self.client.post(endpoint, json={
            'request_key': storage.ident(), 'items': [{'platform': 'qwen', 'text': ' '}],
        })
        self.assertEqual(rejected.status_code, 422, rejected.text)
        self.assertTrue(storage.get_web_dispatch_paused())

        create_batch(['Legacy plan question'], ['qwen'], 'visibility', 'schedule:' + storage.ident())
        self.assertTrue(storage.get_web_dispatch_paused())
        self.assertEqual(len(storage.records('tasks')), 3)

    async def test_requires_local_authorization_and_matching_active_project(self):
        context, _ = self.opened_platform('qwen')
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app.app), base_url='http://127.0.0.1:8020',
        ) as unauthenticated:
            for path in (CLOSE_ALL, RESUME):
                self.assertEqual((await unauthenticated.post(path)).status_code, 403)
        for path in (CLOSE_ALL, RESUME):
            stale = await self.client.post(path, headers={'X-Workspace-Project': 'a' * 32})
            self.assertEqual(stale.status_code, 409, stale.text)
        context.close.assert_not_awaited()
        self.assertFalse(storage.get_web_dispatch_paused())

    async def test_close_serializes_concurrent_browser_actions(self):
        context, page = self.opened_platform('qwen')
        checking = asyncio.Event()
        release = asyncio.Event()

        async def check_draft(*args, **kwargs):
            checking.set()
            await release.wait()
            return {'composer_has_draft': False, 'composer_empty': True}

        page.evaluate.side_effect = check_draft
        with patch.object(self.runner.browser, 'connect', new=AsyncMock()) as connect:
            closing = asyncio.create_task(self.client.post(CLOSE_ALL))
            try:
                await asyncio.wait_for(checking.wait(), timeout=2)
                for path in (CLOSE_ALL, RESUME, '/api/platforms/qwen/connect', '/api/platform-batches', '/api/batches'):
                    conflict = await self.client.post(path)
                    self.assertEqual(conflict.status_code, 409, conflict.text)
                connect.assert_not_awaited()
                context.close.assert_not_awaited()
            finally:
                release.set()
                completed = await closing
        self.assertEqual(completed.status_code, 200, completed.text)
        self.assertFalse(self.runner.web_closing)
        context.close.assert_awaited_once()

    async def test_pause_is_scoped_to_the_active_project(self):
        other = projects.new_project('Second fixture project')
        result = await self.client.post(CLOSE_ALL)
        self.assertEqual(result.status_code, 200, result.text)
        with projects.project_scope(other['id']):
            self.assertFalse(storage.get_web_dispatch_paused())
        self.assertTrue(storage.get_web_dispatch_paused())
