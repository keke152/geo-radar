"""Offline Edge checks for the task overview time filter.

Run with .venv/Scripts/python tests/overview_time_checks.py.
"""
from datetime import datetime, timezone
import mimetypes
import unittest
from urllib.parse import parse_qsl, urlsplit

from playwright.sync_api import expect, sync_playwright

from insights_dashboard_checks import ORIGIN, ROOT, bootstrap_fixture


GROUPS = ('all', 'running', 'attention', 'completed')


def task_row(index, day, minute, status, platform, keyword):
    return {'id': f'fixture-task-{index}', 'platform': platform, 'keyword': keyword,
            'status': status, 'channel': 'web', 'mode': 'visibility', 'metrics': {},
            'note': '', 'created_at': f'2026-11-{day}T09:{minute:02d}:12+08:00'}


TASKS = [
    *(task_row(index, 25, 30 + index, 'completed', 'doubao', f'昨日样本 {index:02d}')
      for index in range(16)),
    task_row(16, 25, 31, 'waiting_setup', 'doubao', '昨日待核验内容'),
    task_row(17, 25, 31, 'queued', 'qwen', '昨日其他平台'),
    task_row(18, 26, 30, 'queued', 'qwen', '今日任务'),
    task_row(19, 26, 31, 'completed', 'doubao', '今日样本'),
]


class OverviewTimeChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        cls.browser = cls.playwright.chromium.launch(channel='msedge', headless=True)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.requests = []
        self.errors = []
        self.unexpected = []
        self.legacy = False
        self.context = self.browser.new_context(viewport={'width': 1440, 'height': 900},
                                                locale='zh-CN', timezone_id='Asia/Shanghai')
        self.addCleanup(self.context.close)
        self.context.route('**/*', self.route)
        self.page = self.context.new_page()
        self.page.set_default_timeout(8000)
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))
        self.page.clock.set_fixed_time(datetime(2026, 11, 26, 8, tzinfo=timezone.utc))
        self.page.goto(ORIGIN + '/#overview')
        self.dialog = self.page.get_by_role('dialog', name='选择任务时间')
        self.count = self.page.locator('#client-list-count')
        expect(self.count).to_have_text('20 条 · 第 1 / 2 页')

    def test_one_draft_does_not_label_the_whole_queue_as_drafts(self):
        labels = self.page.evaluate("""() => {
          const saved = data.queue;
          try {
            data.queue = {verification_holds:{doubao:{code:'composer_draft'}}};
            const task = {platform:'doubao',channel:'web',status:'queued',metrics:{}};
            const labels = [taskStatusLabel(task), taskWaitDescription(task)];
            task.status='waiting_setup';
            labels.push(taskStatusLabel(task));
            data.queue.verification_holds={};
            task.metrics.execution_error={retry_safe:true};
            task.note='发送按钮不可用，请检查登录/额度或重新识别；本次尚未发送问题';
            labels.push(taskWaitDescription(task));
            task.platform='yuanbao';
            task.note='验证页面';
            task.metrics={page_guard_code:'security_verification', execution_error:{draft_filled:true,retry_safe:false}};
            return [...labels,taskStatusLabel(task),taskWaitDescription(task)];
          } finally { data.queue = saved; }
        }""")
        self.assertIn('排队中', labels[0])
        self.assertIn('依次执行', labels[1])
        self.assertEqual(labels[2], '待处理草稿')
        self.assertIn('请勿重试', labels[3])
        self.assertEqual(labels[4], '待核对草稿')
        self.assertIn('若已手动发送，请勿重试', labels[5])

    def tearDown(self):
        self.assertEqual(self.errors, [])
        self.assertEqual(self.unexpected, [])

    def route(self, route):
        request = route.request
        url = urlsplit(request.url)
        if f'{url.scheme}://{url.netloc}' != ORIGIN or request.method not in ('GET', 'HEAD'):
            self.unexpected.append(request.url)
            route.abort('blockedbyclient')
            return
        if url.path == '/api/bootstrap':
            fixture = bootstrap_fixture()
            fixture['daily_budget']['used'] = 2
            fixture['client_counts'] = dict(zip(GROUPS, (20, 2, 1, 17)))
            route.fulfill(json=fixture)
        elif url.path == '/api/tasks':
            params = dict(parse_qsl(url.query))
            self.requests.append(params)
            start, end = params.get('start_at'), params.get('end_at')
            scoped = [task for task in TASKS
                      if (not start or start <= task['created_at'][:16])
                      and (not end or task['created_at'][:16] <= end)
                      and (not params.get('platform') or task['platform'] == params['platform'])
                      and params.get('q', '') in task['keyword']]
            grouped = {'all': scoped,
                       'running': [task for task in scoped if task['status'] == 'queued'],
                       'attention': [task for task in scoped if task['status'] == 'waiting_setup'],
                       'completed': [task for task in scoped if task['status'] == 'completed']}
            matched = grouped[params.get('group', 'all')]
            size = int(params['page_size'])
            pages = max(1, (len(matched) + size - 1) // size)
            page = min(int(params.get('page', '1')), pages)
            first = (page - 1) * size
            payload = {'items': matched[first:first + size], 'total': len(matched), 'page': page,
                       'pages': pages, 'page_size': size, 'date_range': {'start_at': start, 'end_at': end}}
            if params.get('include_group_counts') and not self.legacy:
                payload['group_counts'] = {name: len(items) for name, items in grouped.items()}
            route.fulfill(json=payload)
        elif url.path == '/api/platform-strategies':
            route.fulfill(json={'items': []})
        elif url.path == '/' or url.path.startswith('/static/'):
            asset = (ROOT / ('static/index.html' if url.path == '/' else url.path[1:])).resolve()
            if (ROOT / 'static').resolve() in asset.parents and asset.is_file():
                route.fulfill(content_type=mimetypes.guess_type(asset.name)[0], body=asset.read_bytes())
            else:
                route.fulfill(status=404)
        else:
            route.fulfill(status=404)

    def open_time(self, mode):
        self.page.locator('#client-task-time').click()
        self.dialog.locator('.client-time-options label').get_by_text(mode, exact=True).click()

    def check_counts(self, expected):
        expect(self.page.locator('.client-summary strong')).to_have_text([str(value) for value in expected])
        expect(self.page.locator('.client-tabs em')).to_have_text([str(value) for value in expected])

    def test_yesterday_updates_cards_badges_and_page_with_platform_and_search(self):
        expect(self.page.locator('#client-today')).to_have_text('2')
        self.open_time('昨天')
        expect(self.count).to_have_text('20 条 · 第 1 / 2 页')
        self.dialog.get_by_role('button', name='确定').click()
        expect(self.count).to_have_text('18 条 · 第 1 / 2 页')
        expect(self.page.locator('#client-created-label')).to_have_text('范围内创建')
        expect(self.page.locator('#client-task-time-context')).to_contain_text('2026-11-25 00:00 至 23:59')
        self.check_counts((18, 1, 1, 16))
        self.page.get_by_role('button', name='下一页').click()
        expect(self.count).to_have_text('18 条 · 第 2 / 2 页')
        self.page.get_by_label('筛选任务平台').select_option('doubao')
        expect(self.count).to_have_text('17 条 · 第 1 / 2 页')
        self.check_counts((17, 0, 1, 16))
        self.page.get_by_role('searchbox', name='搜索任务').fill('待核验')
        expect(self.count).to_have_text('1 条 · 第 1 / 1 页')
        self.check_counts((1, 0, 1, 0))
        self.page.get_by_role('tab', name='已完成 0').click()
        expect(self.count).to_have_text('0 条 · 第 1 / 1 页')
        expect(self.page.get_by_text('当前筛选暂无任务')).to_be_visible()
        self.check_counts((1, 0, 1, 0))

    def test_custom_range_validates_and_dialog_fits_narrow_viewport(self):
        self.page.set_viewport_size({'width': 360, 'height': 740})
        self.open_time('自选时间')
        start = self.dialog.get_by_label('开始时间')
        end = self.dialog.get_by_label('结束时间')
        start.fill('2026-11-25T09:30')
        end.fill('2026-11-25T09:29')
        self.dialog.get_by_role('button', name='确定').click()
        expect(self.dialog.get_by_role('alert')).to_contain_text('结束时间')
        expect(self.dialog).to_be_visible()
        self.assertEqual(self.dialog.evaluate('node => node.scrollWidth'), self.dialog.evaluate('node => node.clientWidth'))
        self.assertAlmostEqual(self.dialog.get_by_role('heading').bounding_box()['x'],
                               start.bounding_box()['x'], delta=1)
        end.fill('2026-11-25T09:30')
        self.dialog.get_by_role('button', name='确定').click()
        expect(self.count).to_have_text('1 条 · 第 1 / 1 页')
        self.check_counts((1, 0, 0, 1))
        self.assertEqual(self.requests[-1]['start_at'], '2026-11-25T09:30')
        self.assertEqual(self.requests[-1]['end_at'], '2026-11-25T09:30')
        self.open_time('全部时间')
        self.dialog.get_by_role('button', name='取消').click()
        expect(self.count).to_have_text('1 条 · 第 1 / 1 页')
        expect(self.page.locator('#client-task-time')).to_have_text('自选时间')

    def test_older_service_reads_remaining_groups_with_identical_time_bounds(self):
        self.legacy = True
        self.open_time('昨天')
        self.dialog.get_by_role('button', name='确定').click()
        expect(self.count).to_have_text('18 条 · 第 1 / 2 页')
        self.check_counts((18, 1, 1, 16))
        short = [request for request in self.requests if request['page_size'] == '1']
        self.assertEqual({request['group'] for request in short}, set(GROUPS) - {'all'})
        self.assertTrue(all(request['start_at'] == '2026-11-25T00:00'
                            and request['end_at'] == '2026-11-25T23:59' for request in short))


if __name__ == '__main__':
    unittest.main()
