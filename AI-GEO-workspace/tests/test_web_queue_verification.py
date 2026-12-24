"""Isolated browser-verification queue tests with no provider interaction."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import test_workspace

import app
import projects
from config import PLATFORMS, default_platform
from engine import Runner, create_batch
from page_guard import PAGE_GUARD_RESULTS
from storage import db, get_web_verification_holds, hold_web_verification, ident, init, records, set_meta


class VerificationQueueTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        runtime = self.enterContext(TemporaryDirectory(prefix='geo-queue-guard-test-'))
        self.enterContext(patch.object(projects, 'HOME', Path(runtime)))
        init(seed=False)

    def make_task(self, pid, text, channel='web'):
        set_meta('platform:' + pid, {
            **default_platform(pid), 'ready': True, 'channel': channel, 'composer': '#input',
            'send_key': 'Enter', 'new_chat_selector': '#new',
        })
        batch = create_batch([text], [pid], 'visibility', ident())
        return next(task for task in records('tasks') if task['batch_id'] == batch['batch_id'])

    def open_fixture_page(self, runner, pid):
        page = SimpleNamespace(url=PLATFORMS[pid]['url'], is_closed=lambda: False)
        runner.browser.pages[pid] = page
        return page

    async def test_post_send_hold_preserves_conversation_and_only_skips_blocked_web_jobs_after_restart(self):
        runner = Runner()
        original = self.make_task('qwen', '第一次千问任务')
        with db() as connection:
            connection.execute("UPDATE tasks SET status='running' WHERE id=?", (original['id'],))
        hold = PAGE_GUARD_RESULTS['security_verification']
        conversation = PLATFORMS['qwen']['url'] + 'chat/fixture'

        async def blocked_send(pid, cfg, prompt, mode, on_sent, on_attempt):
            on_attempt()
            on_sent()
            # In production this hold is set during the read-only DOM guard.
            hold_web_verification(pid)
            return {
                'page_guard_code': hold['code'], 'capture_issue': hold['message'],
                'conversation_url': conversation, 'answer': '', 'screenshot': '',
                'matched': False, 'done': False, 'note': 'fixture',
            }

        self.open_fixture_page(runner, 'qwen')
        with patch.object(runner.browser, 'send', new=AsyncMock(side_effect=blocked_send)) as sender:
            self.assertTrue(await runner.execute(original))
        sender.assert_awaited_once()

        qwen_web = self.make_task('qwen', '排队中的千问网页任务')
        qwen_api = self.make_task('qwen', '独立的 API 通道任务', channel='api')
        other_web = self.make_task('doubao', '其他平台的网页任务')
        init(seed=False)
        restarted = Runner()
        self.open_fixture_page(restarted, 'doubao')
        self.assertIn('qwen', restarted.snapshot()['verification_holds'])
        with patch.object(restarted, 'execute', new=AsyncMock()) as execute:
            await restarted.tick()
            self.assertEqual({call.args[0]['id'] for call in execute.await_args_list},
                             {qwen_api['id'], other_web['id']})
        stored = {task['id']: task for task in records('tasks')}
        self.assertEqual(stored[qwen_web['id']]['status'], 'queued')
        self.assertEqual(stored[original['id']]['status'], 'sent')
        self.assertTrue(stored[original['id']]['sent_at'])
        metrics = json.loads(stored[original['id']]['metrics'])
        self.assertEqual(metrics['conversation_url'], conversation)
        self.assertEqual(metrics['page_guard_code'], 'security_verification')

    async def test_releasing_a_hold_cannot_resubmit_a_draft_already_filled_by_the_runner(self):
        from browser_bridge import preparation_block
        from storage import clear_web_verification
        runner = Runner()
        original = self.make_task('doubao', '这条草稿可能已被手动发送')
        self.open_fixture_page(runner, 'doubao')
        error = preparation_block('composer_draft', '按钮还没就绪。')
        error.draft_filled = True
        with patch.object(runner.browser, 'send', new=AsyncMock(side_effect=error)):
            await runner.execute(original)
        self.assertEqual(get_web_verification_holds()['doubao']['code'], 'composer_draft')
        self.assertEqual(get_web_verification_holds()['doubao']['draft_stage'], 'after_fill')
        clear_web_verification('doubao')
        with patch.object(runner, 'execute', new=AsyncMock()) as execute:
            await runner.tick()
            execute.assert_not_awaited()
        saved = records('tasks')[0]
        self.assertEqual(saved['status'], 'waiting_setup')
        self.assertIsNone(saved['sent_at'])
        self.assertIn('若已手动发送', saved['note'])
        evidence = json.loads(saved['metrics'])['execution_error']
        self.assertTrue(evidence['draft_filled'])
        self.assertFalse(evidence['retry_safe'])
        async with self.http_client(runner) as client:
            path = '/api/tasks/' + saved['id'] + '/retry'
            self.assertEqual((await client.post(path)).status_code, 409)
            self.assertEqual((await client.post(path, json={'confirmed_unsent': False})).status_code, 409)
            self.assertEqual(records('tasks')[0]['status'], 'waiting_setup')
            self.assertEqual((await client.post(path, json={'confirmed_unsent': True})).status_code, 200)
            self.assertEqual(records('tasks')[0]['status'], 'queued')

    async def test_repeated_preparation_problem_holds_only_the_affected_platform(self):
        from browser_bridge import preparation_block
        for code in ('composer_draft', 'new_chat_blocked'):
            with self.subTest(code=code):
                from storage import clear_web_verification
                clear_web_verification('doubao')
                runner = Runner()
                original = self.make_task('doubao', code)
                self.open_fixture_page(runner, 'doubao')
                with patch.object(runner.browser, 'send', new=AsyncMock(side_effect=preparation_block(code,'请检查专用窗口'))):
                    await runner.execute(original)
                self.assertEqual(get_web_verification_holds()['doubao']['code'], code)
                saved = next(t for t in records('tasks') if t['id'] == original['id'])
                self.assertEqual(saved['status'], 'queued')
                self.assertIsNone(saved['sent_at'])
                with patch.object(runner,'execute',new=AsyncMock()) as send:
                    await runner.tick()
                    send.assert_not_awaited()

    def http_client(self, runner):
        self.enterContext(patch.object(app, 'runner', runner))
        self.enterContext(patch.object(app, 'active_project_id', 'default'))
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app),
                                 base_url='http://127.0.0.1:8020', headers=test_workspace.HEADERS)

    async def test_platform_check_is_independent_of_both_pause_switches(self):
        from storage import get_meta, get_web_dispatch_paused
        runner = Runner()
        self.make_task('doubao', 'first')
        self.make_task('doubao', 'second')
        self.make_task('qwen', 'held')
        self.make_task('deepseek', 'api', channel='api')
        hold_web_verification('qwen', 'new_chat_blocked')
        set_meta('web_dispatch_paused', True)
        set_meta('settings', {**get_meta('settings'), 'paused': True})
        hold_web_verification('doubao', 'composer_draft')
        before = records('tasks')
        runner.browser.inspect = AsyncMock(return_value=dict(open=True, code='ready', composer_editable=True,
                                                            composer_empty=True, generation_active=False))
        runner.browser.send = AsyncMock()
        async with self.http_client(runner) as client:
            counts = (await client.get('/api/health')).json()['queue']['web_queued_by_platform']
            self.assertEqual(counts, {'doubao': 2, 'qwen': 1})
            path = '/api/platforms/doubao/verification-resume'
            reply = (await client.post(path)).json()
            self.assertTrue(reply['resumed'])
            self.assertEqual(reply['web_queued'], 2)
            self.assertIn('网页任务仍暂停', reply['message'])
            self.assertIn('总队列仍暂停', reply['message'])
            self.assertTrue(get_web_dispatch_paused())
            self.assertFalse((await client.post(path)).json()['resumed'])
            runner.browser.inspect.assert_awaited_once()
            dispatch = (await client.post('/api/platform-browser/resume')).json()
            self.assertEqual((dispatch['web_queued'], dispatch['held_web_queued']), (3, 1))
            self.assertIn('总队列仍暂停', dispatch['message'])
            self.assertFalse(get_web_dispatch_paused())
            self.assertTrue(get_meta('settings')['paused'])
            self.assertEqual(list(get_web_verification_holds()), ['qwen'])
        runner.browser.send.assert_not_awaited()
        self.assertEqual(records('tasks'), before)

    async def test_busy_unclear_and_superseded_checks_cannot_clear_protection(self):
        runner = Runner()
        hold_web_verification('doubao', 'composer_draft')
        ready = dict(open=True, code='ready', composer_editable=True, composer_empty=True)
        async with self.http_client(runner) as client:
            path = '/api/platforms/doubao/verification-resume'
            for state, reason in [({'generation_active': True}, '还在生成'), ({'composer_empty': None}, '无法确认'),
                                  ({'composer_empty': False}, '未发送内容')]:
                runner.browser.inspect = AsyncMock(return_value={**ready, **state})
                response = await client.post(path)
                self.assertEqual(response.status_code, 409)
                self.assertIn(reason, response.json()['detail'])
                self.assertIn('doubao', get_web_verification_holds())

            def changed(*args, **kwargs):
                hold_web_verification('doubao', 'security_verification')
                return ready
            runner.browser.inspect = AsyncMock(side_effect=changed)
            self.assertEqual((await client.post(path)).status_code, 409)
            self.assertEqual(get_web_verification_holds()['doubao']['code'], 'security_verification')

    async def test_unconfirmed_attempt_is_not_auto_requeued_after_draft_release(self):
        from browser_bridge import preparation_block
        from storage import clear_web_verification
        runner = Runner()
        task = self.make_task('doubao', 'attempted once')
        self.open_fixture_page(runner, 'doubao')
        async def unconfirmed(pid, cfg, prompt, mode, on_sent, on_attempt):
            on_attempt()
            raise preparation_block('composer_draft', '发送未确认')
        runner.browser.send = AsyncMock(side_effect=unconfirmed)
        await runner.execute(task)
        self.assertEqual(get_web_verification_holds()['doubao']['draft_stage'], 'after_attempt')
        clear_web_verification('doubao')
        await runner.tick()
        self.assertEqual(records('tasks')[0]['status'], 'uncertain')
        runner.browser.send.assert_awaited_once()

    async def test_explicit_resume_rechecks_open_page_and_never_sends(self):
        runner = Runner()
        self.make_task('qwen', '等待本人验证的千问任务')
        hold_web_verification('qwen')
        page = self.open_fixture_page(runner, 'qwen')
        ready = PAGE_GUARD_RESULTS['ready']
        clean = {'composer_found': True, 'composer_editable': True, 'composer_empty': True}
        page.evaluate = AsyncMock(side_effect=[
            ready, clean,                                     # A routine inspection cannot clear the hold.
            PAGE_GUARD_RESULTS['security_verification'],      # The challenge is still visible.
            None,                                             # The scanner failed to confirm a page state.
            ready, {**clean, 'composer_editable': False},
            ready, {**clean, 'composer_empty': False},
            ready, clean,
        ])
        page.goto = AsyncMock()
        with (
            patch.object(app, 'runner', runner),
            patch.object(app, 'active_project_id', 'default'),
            patch.object(runner.browser, 'connect', new=AsyncMock()) as connect,
            patch.object(runner.browser, 'send', new=AsyncMock()) as sender,
        ):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app.app), base_url='http://127.0.0.1:8020',
                headers=test_workspace.HEADERS,
            ) as client:
                ordinary = await client.post('/api/platforms/qwen/inspect')
                self.assertEqual(ordinary.status_code, 200, ordinary.text)
                self.assertIn('qwen', get_web_verification_holds())
                url = '/api/platforms/qwen/verification-resume'
                for _ in range(4):
                    response = await client.post(url)
                    self.assertIn(response.status_code, (200, 409), response.text)
                    self.assertFalse(response.json().get('resumed'))
                    self.assertIn('qwen', get_web_verification_holds())
                response = await client.post(url)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertTrue(response.json()['resumed'])
        self.assertEqual(page.evaluate.await_count, 10)
        page.goto.assert_not_awaited()
        connect.assert_not_awaited()
        sender.assert_not_awaited()
        self.assertNotIn('qwen', get_web_verification_holds())
        self.assertEqual(records('tasks')[0]['status'], 'queued')
