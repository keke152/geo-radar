"""Offline browser checks for compact daily plans with up to 30 questions per platform.

Run: .venv/Scripts/python tests/schedule_plan_checks.py
All HTTP requests are intercepted. Schedules exist only in the in-memory fixture.
"""
from collections import Counter
import mimetypes
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from insights_dashboard_checks import NAMES, ORIGIN, ROOT, bootstrap_fixture


class SchedulePlanChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(channel='msedge', headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.previews = []
        self.saved_plans = []
        self.unexpected = []
        self.page_errors = []
        self.hold_preview = False
        self.pending_preview = None
        self.context = self.browser.new_context(service_workers='block')
        self.addCleanup(self.context.close)
        self.context.route('**/*', self.route)
        self.page = self.context.new_page()
        self.page.set_default_timeout(8000)
        self.page.on('pageerror', lambda error: self.page_errors.append(str(error)))
        self.page.goto(ORIGIN + '/#schedule')
        self.wait_for_schedule()

    def tearDown(self):
        self.assertEqual(self.unexpected, [])
        self.assertEqual(self.page_errors, [])

    def route(self, route):
        request = route.request
        parsed = urlsplit(request.url)
        method = request.method
        path = parsed.path
        headers = {'X-Workspace-Project': 'default'}
        if f'{parsed.scheme}://{parsed.netloc}' != ORIGIN:
            self.unexpected.append((method, path))
            route.abort('blockedbyclient')
        elif path == '/api/platform-schedules/preview' and method == 'POST':
            body = request.post_data_json
            self.previews.append(body)
            if body['topic'] == '蓝禾（演示品牌）' and body['goal'] == 'discovery':
                route.fulfill(status=422, headers=headers, json={
                    'detail': '自然发现选题不能带企业、品牌或官网提示，请改选品牌信息核对'
                })
                return
            items = [
                {'platform': platform, 'text': f'{NAMES[platform]}离线验收问题 {index}', 'goal': body['goal']}
                for platform in body['platforms']
                for index in range(1, body['count_per_platform'] + 1)
            ]
            result = {'count': len(items), 'items': items, 'routing': 'per_platform'}
            if self.hold_preview:
                self.pending_preview = route, result
            else:
                route.fulfill(json=result, headers=headers)
        elif path == '/api/platform-schedules' and method == 'POST':
            plan = {**request.post_data_json, 'id': f'fixture-plan-{len(self.saved_plans) + 1}'}
            self.saved_plans.append(plan)
            route.fulfill(json={'id': plan['id'], 'message': '离线计划已保存'}, headers=headers)
        elif method not in ('GET', 'HEAD'):
            self.unexpected.append((method, path))
            route.fulfill(status=403, json={'detail': 'Only mocked plan writes are allowed'})
        elif path == '/api/projects':
            route.fulfill(json={'active_project_id': 'default',
                                'projects': [{'id': 'default', 'name': '计划离线验收项目'}]})
        elif path == '/api/bootstrap':
            fixture = bootstrap_fixture()
            fixture['version'] = '2.1.0'
            route.fulfill(json=fixture, headers=headers)
        elif path == '/api/platform-strategies':
            route.fulfill(json={'items': []}, headers=headers)
        elif path == '/api/platform-schedules':
            route.fulfill(json={'items': self.saved_plans, 'legacy_items': []}, headers=headers)
        elif path == '/' or path.startswith('/static/'):
            target = ROOT / ('static/index.html' if path == '/' else path.lstrip('/'))
            target = target.resolve()
            if (ROOT / 'static').resolve() in target.parents and target.is_file():
                route.fulfill(content_type=mimetypes.guess_type(target.name)[0] or 'application/octet-stream',
                              body=target.read_bytes())
            else:
                route.fulfill(status=404, body='Offline asset not found')
        else:
            route.fulfill(status=404, json={'detail': 'Unexpected offline fixture endpoint'})

    def wait_for_schedule(self):
        self.page.wait_for_function('window.WorkspaceProjects?.state.id === "default" && Boolean(data)')
        expect(self.page.locator('#schedule-platforms input')).to_have_count(len(NAMES))
        expect(self.page.locator('#schedule-form')).to_be_visible()

    def prepare(self, platforms, count):
        self.page.locator('#schedule-topic').fill('离线选题')
        self.page.locator('#schedule-count').select_option(str(count))
        for platform in NAMES:
            choice = self.page.locator(f'#schedule-platforms input[value="{platform}"]')
            choice.set_checked(platform in platforms)

    def generate(self, count):
        self.page.locator('#schedule-build').click()
        expect(self.page.locator('#schedule-plan-feedback')).to_contain_text(f'已生成 {count} 条')
        expect(self.page.locator('#schedule-plan-items .platform-plan-card')).to_have_count(1)

    def next_question_page(self, times=1):
        for _ in range(times):
            self.page.locator('#schedule-draft-next').click()

    def save(self):
        with self.page.expect_response(
            lambda response: urlsplit(response.url).path == '/api/platform-schedules'
            and response.request.method == 'POST'
        ):
            self.page.locator('#schedule-form button[type="submit"]').click()
        expect(self.page.locator('#schedule-plan-feedback')).to_contain_text('已保存')

    def test_schedule_offers_1_to_30_and_batch_still_offers_1_to_5(self):
        for selector, maximum in (('#schedule-count', 30), ('#plan-count', 5)):
            values = self.page.locator(f'{selector} option').evaluate_all(
                'options => options.map(option => Number(option.value))'
            )
            self.assertEqual(values, list(range(1, maximum + 1)))

    def test_edit_restore_and_save_30_questions_without_enabling_plan(self):
        self.prepare(['doubao'], 30)
        self.generate(30)
        self.assertEqual(self.previews[-1]['count_per_platform'], 30)
        self.assertEqual(self.previews[-1]['platforms'], ['doubao'])
        self.assertEqual(self.saved_plans, [])
        add = self.page.locator('#schedule-plan-items [data-plan-add="doubao"]')
        rows = self.page.locator('#schedule-plan-items textarea')
        expect(rows).to_have_count(5)
        expect(rows.first).to_have_value('豆包离线验收问题 1')
        self.next_question_page(5)
        expect(rows.first).to_have_value('豆包离线验收问题 26')
        expect(self.page.locator('#schedule-draft-next')).to_be_disabled()
        expect(add).to_be_disabled()
        self.page.locator('#schedule-plan-items [data-plan-remove]').last.click()
        expect(rows).to_have_count(4)
        expect(add).to_be_enabled()
        add.click()
        expect(rows).to_have_count(5)
        expect(add).to_be_disabled()
        rows.last.fill('编辑后的第 30 条离线问题')

        self.page.reload()
        self.wait_for_schedule()
        expect(self.page.locator('#schedule-count')).to_have_value('30')
        expect(rows.first).to_have_value('豆包离线验收问题 1')
        self.next_question_page(5)
        expect(rows.last).to_have_value('编辑后的第 30 条离线问题')
        expect(self.page.locator('#schedule-enabled')).not_to_be_checked()
        self.save()
        plan, = self.saved_plans
        self.assertEqual(len(plan['items']), 30)
        self.assertEqual({row['platform'] for row in plan['items']}, {'doubao'})
        self.assertEqual(plan['items'][-1]['text'], '编辑后的第 30 条离线问题')
        self.assertFalse(plan['enabled'])
        expect(self.page.locator('#schedule-list')).to_contain_text('30 条问题')

    def test_six_platforms_save_180_platform_specific_questions(self):
        self.prepare(NAMES, 30)
        self.generate(180)
        picker = self.page.locator('#schedule-draft-platform')
        expect(picker.locator('option')).to_have_count(6)
        expect(self.page.locator('#schedule-plan-items [data-plan-add]')).to_be_disabled()
        picker.select_option('zhihu')
        expect(self.page.locator('#schedule-plan-items textarea')).to_have_count(5)
        expect(self.page.get_by_role('textbox', name='知乎直答第1个问题')).to_have_value('知乎直答离线验收问题 1')
        expect(self.page.locator('#schedule-plan-items [data-plan-add]')).to_be_disabled()
        self.save()
        plan, = self.saved_plans
        self.assertEqual(Counter(row['platform'] for row in plan['items']),
                         {platform: 30 for platform in NAMES})
        self.assertEqual(len({row['text'] for row in plan['items']}), 180)
        self.assertFalse(plan['enabled'])
        card = self.page.locator('#schedule-list .snapshot-plan')
        expect(card).to_contain_text('180 条问题 · 6 个平台')
        expect(card.get_by_role('button', name='启用')).to_be_visible()
        expect(card.get_by_role('button', name='删除计划')).to_be_visible()
        region = card.locator('.snapshot-plan-questions')
        expect(region).to_be_hidden()
        expect(region.locator('li')).to_have_count(0)

        card.locator('summary').press('Enter')
        expect(region).to_be_visible()
        expect(region.locator('li')).to_have_count(180)
        expect(region.locator('li').last).to_contain_text(plan['items'][-1]['text'])
        self.assertTrue(region.evaluate('(node) => node.clientHeight < node.scrollHeight'))
        scroll_top = region.evaluate('(node) => { node.focus(); node.scrollTop = 160; return node.scrollTop; }')
        self.assertGreater(scroll_top, 0)

        plan['enabled'] = True
        with self.page.expect_response(
            lambda response: urlsplit(response.url).path == '/api/platform-schedules'
            and response.request.method == 'GET'
        ):
            self.page.locator('#schedule-refresh').evaluate('(button) => button.click()')
        expect(card.get_by_role('button', name='暂停')).to_be_visible()
        expect(region).to_be_focused()
        self.assertEqual(region.evaluate('(node) => node.scrollTop'), scroll_top)
        card.locator('summary').press('Enter')
        expect(region).to_be_hidden()

    def test_hidden_invalid_question_selects_platform_and_page(self):
        self.prepare(['doubao', 'deepseek'], 6)
        self.generate(12)
        picker = self.page.locator('#schedule-draft-platform')
        picker.select_option('deepseek')
        self.next_question_page()
        invalid = self.page.get_by_role('textbox', name='DeepSeek第6个问题')
        invalid.fill('？！')
        picker.select_option('doubao')
        expect(invalid).to_have_count(0)

        self.page.locator('#schedule-form button[type="submit"]').click()
        expect(picker).to_have_value('deepseek')
        expect(self.page.locator('#schedule-draft-position')).to_contain_text('共 6 条')
        expect(invalid).to_be_focused()
        expect(invalid).to_have_attribute('aria-invalid', 'true')
        self.assertEqual(self.saved_plans, [])

        invalid.fill('修改后的 DeepSeek 问题')
        expect(invalid).not_to_have_attribute('aria-invalid', 'true')
        self.save()
        plan, = self.saved_plans
        self.assertEqual(len(plan['items']), 12)
        self.assertEqual(plan['items'][-1]['text'], '修改后的 DeepSeek 问题')

    def test_brand_topic_offers_explicit_brand_check_and_generates_without_saving(self):
        self.prepare(['doubao', 'deepseek'], 30)
        self.page.locator('#schedule-topic').fill('蓝禾（演示品牌）')
        self.page.locator('#schedule-goal').select_option('discovery')
        self.page.locator('#schedule-enabled').check()
        status = self.page.locator('#schedule-plan-feedback')
        action = self.page.get_by_role('button', name='改为品牌信息核对并生成')
        expect(action).to_be_hidden()

        self.page.locator('#schedule-build').click()
        expect(status).to_contain_text('当前主题含本项目的')
        expect(action).to_be_visible()
        expect(self.page.locator('#schedule-goal')).to_have_value('discovery')
        expect(self.page.locator('#schedule-plan-items textarea')).to_have_count(0)
        self.assertEqual(self.saved_plans, [])

        action.click()
        expect(self.page.locator('#schedule-goal')).to_have_value('brand_check')
        expect(status).to_contain_text('已生成 60 条分平台问题')
        expect(action).to_be_hidden()
        expect(self.page.locator('#schedule-plan-items textarea')).to_have_count(5)
        expect(self.page.locator('#schedule-draft-platform option')).to_have_count(2)
        expect(self.page.locator('#schedule-enabled')).to_be_checked()
        original, switched = self.previews
        self.assertEqual(switched, {**original, 'goal': 'brand_check'})
        self.assertEqual(self.saved_plans, [])

    def test_late_preview_cannot_replace_edited_question_count(self):
        self.prepare(['doubao'], 30)
        self.hold_preview = True
        with self.page.expect_request(lambda request: urlsplit(request.url).path == '/api/platform-schedules/preview'):
            self.page.locator('#schedule-build').click()
        expect(self.page.locator('#schedule-build')).to_be_disabled()
        expect(self.page.locator('#schedule-plan-feedback')).to_have_text('正在生成分平台方案…')
        expect(self.page.locator('#schedule-plan-items')).to_have_attribute('aria-busy', 'true')
        self.page.locator('#schedule-count').select_option('29')
        route, result = self.pending_preview
        route.fulfill(json=result, headers={'X-Workspace-Project': 'default'})
        expect(self.page.locator('#schedule-build')).to_be_enabled()
        expect(self.page.locator('#schedule-plan-feedback')).to_contain_text('已保留最新输入')
        expect(self.page.locator('#schedule-count')).to_have_value('29')
        expect(self.page.locator('#schedule-plan-items textarea')).to_have_count(0)
        self.assertEqual(self.saved_plans, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
