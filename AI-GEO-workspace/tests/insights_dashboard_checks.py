"""Offline browser acceptance for the read-only insights dashboard.

Run: .venv/Scripts/python tests/insights_dashboard_checks.py
Optional: append --screenshot docs/images/showcase/insights-dashboard.png

The real HTML/CSS/JavaScript is loaded with every HTTP request intercepted.
Only synthetic aggregate fixtures are returned: this script does not import
the application, read runtime/.env, open an account, or create/send tasks.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import mimetypes
from pathlib import Path
import re
import sys
import unittest
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
ORIGIN = 'http://127.0.0.1:8020'
TODAY = date(2026, 11, 19)
NAMES = {'doubao': '豆包', 'deepseek': 'DeepSeek', 'kimi': 'Kimi',
         'qwen': '千问', 'yuanbao': '腾讯元宝', 'zhihu': '知乎直答'}
METRICS = ('brand_mentions', 'company_mentions', 'official_links', 'samples')
SCREENSHOT_PATH = None
PROFILE = {'company_name': '看板验收演示企业', 'domain': 'example.invalid',
           'aliases': ['演示企业'], 'business': '离线看板验收', 'audience': '',
           'audience_confirmed': False, 'public_intro': '合成验收数据，非平台回答。',
           'brand_name': '演示品牌', 'brand_aliases': [], 'brand_relation': '离线夹具'}
REASONS = {'materials': '资料研读', 'branded': '指名问题', 'unreviewed': '未完成或未核对',
           'empty_answer': '空回答', 'continuation': '连续会话', 'source_directed': '来源核验'}


def fixture_rows():
    rows = []

    def add(platform, brand=0, company=0, link=0, *, offset=0, channel='web', reason='eligible'):
        rows.append({'platform': platform, 'brand_mentions': brand, 'company_mentions': company,
                     'official_links': link, 'date': (TODAY - timedelta(days=offset)).isoformat(),
                     'channel': channel, 'reason': reason})

    # Seven recent natural samples: deliberately different platform denominators.
    add('doubao', 1, 1, offset=3)
    add('doubao', company=1, offset=2)
    add('doubao', offset=1)
    add('doubao')
    add('deepseek', 1, 1, 1, offset=1)
    add('deepseek', company=1)
    add('kimi')  # A real sample with zero hits must differ from no samples.
    add('doubao', 1, link=1, reason='source_directed')
    add('deepseek', 1, reason='branded')
    add('kimi', company=1, reason='materials')
    add('doubao', 1, 1, reason='continuation')
    add('qwen', reason='unreviewed')
    add('qwen', reason='unreviewed')
    add('yuanbao', reason='empty_answer')
    add('doubao', 1, 1, 1, offset=15)  # Only visible in 30/90-day reports.
    add('qwen', 1, 1, 1, channel='api')
    add('qwen', channel='api')
    add('deepseek', channel='api')
    add('doubao', channel='api', reason='unreviewed')
    return rows


ROWS = fixture_rows()


def report_fixture(params):
    days = int(params.get('days', '30'))
    channel = params.get('channel', 'web')
    platform = params.get('platform', 'all')
    scope = params.get('scope', 'all')
    start_at, end_at = params.get('start_at'), params.get('end_at')
    start = date.fromisoformat(start_at[:10]) if start_at else TODAY - timedelta(days=days - 1)
    end = date.fromisoformat(end_at[:10]) if end_at else TODAY
    selected = [row for row in ROWS if row['channel'] == channel and
                (platform == 'all' or row['platform'] == platform) and
                start.isoformat() <= row['date'] <= end.isoformat() and
                (not start_at or start_at <= row['date'] + 'T10:00' <= end_at)]
    platforms = [{'id': pid, 'name': name, 'samples': 0, 'brand_mentions': 0,
                  'company_mentions': 0, 'official_links': 0, 'total_tasks': 0,
                  'recorded_answers': 0, 'last_sample_at': None, 'exclusions': {}}
                 for pid, name in NAMES.items() if platform == 'all' or pid == platform]
    by_platform = {row['id']: row for row in platforms}
    trend = [{'date': (start + timedelta(days=index)).isoformat(), 'samples': 0,
              'brand_mentions': 0, 'company_mentions': 0, 'official_links': 0}
             for index in range((end - start).days + 1)]
    by_day = {row['date']: row for row in trend}
    hourly = []
    if start == end:
        first_hour = int(start_at[11:13]) if start_at else 0
        last_hour = int(end_at[11:13]) if end_at else 23
        for hour in range(first_hour, last_hour + 1):
            hourly.append(dict.fromkeys(METRICS, 0) | {'hour': hour})
    excluded = dict.fromkeys(REASONS, 0)
    included = []
    for row in selected:
        counter = by_platform[row['platform']]
        counter['total_tasks'] += 1
        reason = row['reason']
        if reason not in ('unreviewed', 'empty_answer'):
            counter['recorded_answers'] += 1
            if scope == 'all':
                reason = 'eligible'
        if reason != 'eligible':
            excluded[reason] += 1
            counter['exclusions'][reason] = counter['exclusions'].get(reason, 0) + 1
            continue
        included.append(row)
        targets = [counter, by_day[row['date']]]
        if hourly:
            targets.append(hourly[10 - first_hour])
        for target in targets:
            target['samples'] += 1
            for metric in METRICS[:-1]:
                target[metric] += row[metric]
        counter['last_sample_at'] = row['date'] + 'T10:00:00+08:00'
    totals = {metric: len(included) if metric == 'samples' else sum(row[metric] for row in included)
              for metric in METRICS}
    totals['questions'] = len(included)
    totals['brand_rate'] = round(totals['brand_mentions'] * 100 / totals['samples'], 1) if included else None
    return {'filters': {'start_date': start.isoformat(), 'end_date': end.isoformat(),
                        'start_at': start_at, 'end_at': end_at,
                        'channel': channel, 'platform': platform, 'scope': scope},
            'comparison_filters': {'start_at': params.get('comparison_start_at'),
                                   'end_at': params.get('comparison_end_at')},
            'generated_at': '2026-11-19T10:00:00+08:00', 'brand_name': PROFILE['brand_name'],
            'company_name': PROFILE['company_name'], 'totals': totals, 'platforms': platforms,
            'trend': trend, 'hourly_trend': hourly, 'task_count': len(selected), 'excluded': excluded,
            'statuses': {'completed': len(included)}, 'actions': [], 'questions': [],
            'comparison': [], 'evidence': [],
            'matching_rules': {'company_names': [PROFILE['company_name']],
                               'brand_names': [PROFILE['brand_name']]},
            'measurement_note': '离线合成验收夹具；不代表任何平台实际回答或表现。'}


def bootstrap_fixture():
    return {'version': '2.0.0', 'profile': PROFILE,
            'settings': {'paused': True, 'interval_seconds': 45, 'daily_limit': 300,
                         'parallel_platforms': 6, 'auto_verify': True},
            'platforms': [{'id': pid, 'name': name, 'channel': 'web', 'model': '', 'env': None,
                           'api': None, 'docs': 'https://example.invalid/', 'key_configured': False,
                           'browser_open': False, 'ready': False, 'connection': {}, 'composer': '',
                           'send_button': '', 'send_key': '', 'reply_selector': '',
                           'new_chat_selector': '', 'search_enabled': False}
                          for pid, name in NAMES.items()],
            'queue': {'state': 'paused', 'error': '', 'worker_alive': True, 'scheduler_alive': True,
                      'active_count': 0, 'queued': 0, 'waiting_setup': 0, 'positions': {}},
            'client_counts': {'all': 0, 'running': 0, 'attention': 0, 'completed': 0},
            'metrics': {channel: {'samples': 0, 'brand_mentions': 0, 'official_links': 0}
                        for channel in ('web', 'api')},
            'daily_budget': {'used': 0, 'remaining': 300, 'limit': 300}, 'current_task': None,
            'tasks': [], 'documents': [], 'keywords': [], 'schedules': [], 'desktop': {},
            'platform_keywords': [], 'platform_schedules': [], 'scheduler_notice': None}


class InsightsDashboardChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(channel='msedge', headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.external_requests = []
        self.writes = []
        self.page_errors = []
        self.insight_requests = []
        self.record_requests = []
        self.prompt_requests = []
        self.legacy_insight_dates = False
        self.legacy_hourly = False
        self.record_fixture = False
        self.legacy_record_dates = False
        self.record_preview_requests = []
        self.allow_record_preview = False
        self.legacy_record_preview = False
        self.comparison_count = 0
        self.legacy_comparison = False
        self.hold_next_insights = False
        self.pending_response = None
        self.context = self.browser.new_context(viewport={'width': 1440, 'height': 1100},
                                                locale='zh-CN', timezone_id='Asia/Shanghai',
                                                reduced_motion='reduce')
        self.addCleanup(self.context.close)
        self.context.route('**/*', self.route)
        self.page = self.context.new_page()
        self.page.set_default_timeout(8000)
        self.page.on('pageerror', lambda error: self.page_errors.append(str(error)))
        self.page.clock.set_fixed_time(datetime(2026, 11, 18, 16, 30, tzinfo=timezone.utc))
        self.page.goto(ORIGIN + '/#insights')
        self.page.wait_for_selector('#insights-dashboard')
        self.wait_ready()
        self.set_filter('days', '7')
        self.set_filter('scope', 'natural')

    def tearDown(self):
        self.context.close()
        self.assertEqual(self.external_requests, [], 'The dashboard must stay entirely offline')
        self.assertEqual(self.writes, [], 'Read-only dashboard interactions must not create any HTTP writes')
        self.assertEqual(self.page_errors, [], 'Unexpected page JavaScript errors')

    def route(self, route):
        request = route.request
        parsed = urlsplit(request.url)
        if parsed.scheme != 'http' or parsed.netloc != '127.0.0.1:8020':
            self.external_requests.append(request.url)
            route.abort('blockedbyclient')
            return
        if (self.allow_record_preview and request.method == 'POST'
                and parsed.path == '/api/records/delete-preview'):
            body = request.post_data_json
            self.record_preview_requests.append(body)
            result = {'token': 'offline-preview', 'count': 1, 'skipped_active': 0}
            if not self.legacy_record_preview:
                result['date_range'] = {key: body['filters'].get(key) for key in ('start_at', 'end_at')}
            route.fulfill(json=result)
            return
        if request.method not in ('GET', 'HEAD'):
            self.writes.append(request.method + ' ' + parsed.path)
            route.fulfill(status=403, json={'detail': 'Offline dashboard checks forbid all mutations'})
            return
        if parsed.path == '/api/bootstrap':
            route.fulfill(json=bootstrap_fixture())
        elif parsed.path == '/api/insights':
            params = {key: values[-1] for key, values in parse_qs(parsed.query).items()}
            self.insight_requests.append(params)
            response = report_fixture({key: value for key, value in params.items() if
                                       not self.legacy_insight_dates or not key.endswith('_at')})
            if self.legacy_hourly:
                response.pop('hourly_trend')
            if self.comparison_count:
                self.add_comparisons(response, params)
            if self.hold_next_insights:
                self.hold_next_insights = False
                self.pending_response = (route, response)
            else:
                route.fulfill(json=response)
        elif parsed.path == '/api/insights/prompts':
            params = {key: values[-1] for key, values in parse_qs(parsed.query).items()}
            self.prompt_requests.append(params)
            page = int(params['page'])
            route.fulfill(json={'items': [{'id': f'prompt-{page}', 'keyword': f'离线提示词 {page}',
                                           'at': '2026-11-18T10:00:00+08:00'}],
                                'page': page, 'pages': 2, 'page_size': 8, 'total': 9})
        elif parsed.path.startswith('/api/tasks/prompt-'):
            route.fulfill(json={'keyword': '离线问题快照', 'prompt': '请给出来源。<script>未执行</script>'})
        elif parsed.path == '/api/platform-strategies':
            route.fulfill(json={'items': []})
        elif parsed.path == '/api/tasks':
            params = {key: values[-1] for key, values in parse_qs(parsed.query).items()}
            self.record_requests.append(params)
            result = {'items': [], 'total': 0, 'page': 1, 'pages': 1, 'page_size': 20}
            if self.record_fixture:
                page = int(params.get('page', '1'))
                result.update({'items': [{
                    'id': f'record-{page}', 'platform': 'doubao', 'keyword': f'离线记录 {page}',
                    'status': 'completed', 'channel': 'web', 'mode': 'visibility', 'metrics': {},
                    'note': '', 'created_at': '2026-11-19T01:30:00Z',
                }], 'total': 21, 'page': page, 'pages': 2})
            if not self.legacy_record_dates:
                result['date_range'] = {key: params.get(key) for key in ('start_at', 'end_at')}
            route.fulfill(json=result)
        elif parsed.path == '/' or parsed.path.startswith('/static/'):
            target = ROOT / ('static/index.html' if parsed.path == '/' else parsed.path.lstrip('/'))
            target = target.resolve()
            if (ROOT / 'static').resolve() not in target.parents or not target.is_file():
                route.fulfill(status=404, body='Fixture asset not found')
                return
            route.fulfill(content_type=mimetypes.guess_type(target.name)[0] or 'application/octet-stream',
                          body=target.read_bytes())
        else:
            route.fulfill(status=404, json={'detail': 'Unexpected fixture endpoint'})

    def add_comparisons(self, report, params):
        rows = [
            {'keyword': f'离线问题 {index:03d}：一条较长的问题用于验证窄窗口自动换行',
             'task_count': len(report['platforms']),
             'platforms': {platform['id']: {'id': f"fixture-{index}-{platform['id']}",
                                             'status': 'completed', 'included': True,
                                             'brand_mentioned': index % 2 == 0,
                                             'at': '2026-11-19T10:00:00+08:00'}
                           for platform in report['platforms']}}
            for index in range(1, self.comparison_count + 1)
        ]
        if self.legacy_comparison:
            report['comparison'] = rows
            return
        compare_start = params.get('comparison_start_at') or params.get('start_at')
        compare_end = params.get('comparison_end_at') or params.get('end_at')
        if compare_start and compare_end:
            rows = [row for row in rows if compare_start <= '2026-11-19T10:00' <= compare_end]
        size = int(params.get('comparison_page_size', 50))
        pages = max(1, (len(rows) + size - 1) // size)
        page = min(int(params.get('comparison_page', 1)), pages)
        start = (page - 1) * size
        report['comparison'] = rows[start:start + size]
        report['comparison_pagination'] = {'page': page, 'pages': pages,
                                           'page_size': size, 'total': len(rows)}

    def params(self):
        return {name: self.page.locator('#insights-' + name).input_value()
                for name in ('days', 'channel', 'platform', 'scope')}

    def current_report(self):
        return report_fixture(self.params())

    def wait_ready(self):
        self.page.wait_for_function('document.querySelector("#insights").getAttribute("aria-busy")==="false"&&document.querySelector("#insight-samples").textContent!=="—"')
        expected = self.current_report()['totals']['samples']
        self.page.wait_for_function('expected=>document.querySelector("#insight-samples").textContent===String(expected)', arg=expected)

    def set_filter(self, name, value):
        control = self.page.locator('#insights-' + name)
        if control.input_value() == value:
            return
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            control.select_option(value)
        self.wait_ready()

    def set_metric(self, metric):
        self.page.locator('#insights-dashboard [data-dashboard-metric="' + metric + '"]').click()
        self.page.wait_for_function('metric=>document.querySelector(`[data-dashboard-metric="${metric}"]`)?.getAttribute("aria-pressed")==="true"', arg=metric)

    def platform_row(self, platform):
        return self.page.locator('#insights-platform-chart [data-dashboard-platform="' + platform + '"]').first

    def capture_default_screenshot(self):
        if SCREENSHOT_PATH is None:
            return
        for name, value in (('channel', 'web'), ('platform', 'all'), ('scope', 'all'), ('days', '30')):
            self.set_filter(name, value)
        self.set_metric('brand_mentions')
        self.page.set_viewport_size({'width': 1440, 'height': 1200})
        self.page.evaluate('''()=>{
            const banner=document.createElement('div');banner.id='dashboard-fixture-label';
            banner.textContent='演示数据 · 全HTTP隔离验收夹具 · 统计占位数据，非平台真实回答 · 未发送任何问题';
            document.body.append(banner);
            const style=document.createElement('style');style.textContent=`
                #dashboard-fixture-label{position:fixed;inset:0 0 auto 0;height:32px;z-index:99999;display:flex;align-items:center;justify-content:center;background:#123b43;color:#e6fff5;border-bottom:1px solid #4d7b78;font:600 12px/1.4 'Microsoft YaHei',sans-serif;letter-spacing:.4px}
                body>aside{top:32px!important;height:calc(100dvh - 58px)!important}
                body:not(.landing-view)>main{margin-top:32px!important;height:calc(100dvh - 58px)!important}
            `;document.head.append(style);
            document.querySelector('main>.content').scrollTop=0;
            document.activeElement?.blur();
        }''')
        self.page.mouse.move(1, 1190)
        SCREENSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
        self.page.screenshot(path=str(SCREENSHOT_PATH), animations='disabled')

    def assert_chart(self, metric):
        report = self.current_report()
        max_samples = max((row['samples'] for row in report['platforms']), default=0)
        for platform in report['platforms']:
            with self.subTest(metric=metric, platform=platform['id']):
                row = self.platform_row(platform['id'])
                self.assertEqual(row.count(), 1)
                bar = row.locator('[role="progressbar"]')
                if platform['samples'] == 0:
                    self.assertEqual(bar.count(), 0)
                    self.assertRegex(row.inner_text(), r'暂无样本|无样本')
                    continue
                self.assertEqual(bar.count(), 1)
                numerator = platform[metric]
                denominator = max_samples if metric == 'samples' else platform['samples']
                self.assertEqual(float(bar.get_attribute('aria-valuenow')), numerator)
                self.assertEqual(float(bar.get_attribute('aria-valuemax')), denominator)
                ratio = bar.evaluate('''el=>{
                    const marked=el.querySelector('[data-dashboard-fill]')||el.querySelector('[style*="width"]');
                    const fill=marked||el.firstElementChild||el;
                    const track=fill===el?el.parentElement:el;
                    return {width:fill.getBoundingClientRect().width,track:track.getBoundingClientRect().width};
                }''')
                self.assertGreater(ratio['track'], 0)
                self.assertAlmostEqual(ratio['width'] / ratio['track'], numerator / denominator, delta=0.025,
                                       msg='The visible fill must match the platform-specific denominator')
                if metric != 'samples':
                    self.assertRegex(row.inner_text(), re.escape(str(numerator)) + r'\s*/\s*' + str(denominator))
                    self.assertIn('%', row.inner_text())

    def test_dashboard_renders_three_sections_and_exact_platform_denominators(self):
        self.assertEqual(self.current_report()['totals']['samples'], 7)
        for selector in ('#insights-trend', '#insights-platform-chart', '#insights-coverage'):
            self.assertEqual(self.page.locator('#insights-dashboard ' + selector).count(), 1)
        self.set_metric('brand_mentions')
        self.assert_chart('brand_mentions')  # Doubao 1/4, DeepSeek 1/2, Kimi 0/1.
        self.capture_default_screenshot()

    def test_zero_hits_with_samples_differs_from_zero_sample_empty_state(self):
        self.set_metric('brand_mentions')
        kimi = self.platform_row('kimi')
        self.assertEqual(kimi.locator('[role="progressbar"]').get_attribute('aria-valuenow'), '0')
        self.assertRegex(kimi.inner_text(), r'0\s*/\s*1')
        self.assertIn('0%', kimi.inner_text())
        qwen = self.platform_row('qwen')
        self.assertEqual(qwen.locator('[role="progressbar"]').count(), 0)
        self.assertRegex(qwen.inner_text(), r'暂无样本|无样本')

    def test_all_four_metrics_switch_and_keep_selection_after_refresh(self):
        for metric in METRICS:
            self.set_metric(metric)
            self.assert_chart(metric)
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            self.page.locator('#insights-refresh').click()
        self.wait_ready()
        self.assertEqual(self.page.locator('[data-dashboard-metric="samples"]').get_attribute('aria-pressed'), 'true')
        self.assert_chart('samples')

    def test_global_platform_scope_channel_and_date_filters_apply_to_dashboard(self):
        self.set_metric('official_links')
        self.set_filter('scope', 'all')
        self.assertEqual(self.current_report()['totals']['samples'], 11)
        self.assert_chart('official_links')
        self.set_filter('platform', 'deepseek')
        self.assertEqual(self.current_report()['totals']['samples'], 3)
        self.assertEqual(self.page.locator('#insights-platform-chart [role="progressbar"]').count(), 1)
        self.assert_chart('official_links')
        self.set_filter('channel', 'api')
        self.assertEqual(self.current_report()['totals']['samples'], 1)
        self.assert_chart('official_links')
        self.set_filter('platform', 'all')
        self.assertEqual(self.current_report()['totals']['samples'], 3)
        self.assert_chart('official_links')
        self.set_filter('channel', 'web')
        self.set_filter('scope', 'natural')
        self.set_filter('days', '30')
        self.assertEqual(self.current_report()['totals']['samples'], 8)
        self.assert_chart('official_links')
        request = self.insight_requests[-1]
        self.assertEqual({name: request[name] for name in self.params()}, self.params())
        self.assertEqual(request['comparison_page'], '1')
        self.assertEqual(request['comparison_page_size'], '5')

    def test_platform_name_button_updates_the_global_platform_filter(self):
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            self.page.locator('#insights-platform-chart').get_by_role('button', name='豆包', exact=True).click()
        self.wait_ready()
        self.assertEqual(self.page.locator('#insights-platform').input_value(), 'doubao')
        self.assertEqual(self.page.locator('#insight-samples').inner_text(), '4')

    def apply_insight_time(self, start, end):
        dialog = self.page.locator('#insight-time-dialog')
        dialog.locator('[data-insight-time-mode="range"]').click()
        dialog.locator('#insight-start-time').fill(start)
        dialog.locator('#insight-end-time').fill(end)
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            dialog.locator('button[type="submit"]').click()
        self.page.wait_for_function('document.querySelector("#insights").getAttribute("aria-busy")==="false"')

    def test_today_defaults_to_beijing_day_and_allows_custom_time_to_reopen(self):
        self.page.set_viewport_size({'width': 954, 'height': 893})
        self.page.reload()
        self.wait_ready()
        self.assertEqual(self.page.locator('#insights-days').input_value(), '1')
        self.assertEqual(self.insight_requests[-1]['days'], '1')
        self.assertEqual(self.page.locator('#insight-samples').inner_text(), '7')
        self.assertIn('days=1', self.page.locator('#insights-export').get_attribute('href'))

        hour = self.page.get_by_role('combobox', name='统计时段')
        self.assertEqual(hour.input_value(), 'all')
        self.assertEqual(hour.locator('option').count(), 25)
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            hour.select_option('23')
        self.page.wait_for_function('document.querySelector("#insight-samples").textContent==="0"')
        self.assertEqual(self.insight_requests[-1]['start_at'], '2026-11-19T23:00')
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            hour.select_option('all')
        self.wait_ready()

        opener = self.page.get_by_role('button', name='具体时间', exact=True)
        dialog = self.page.get_by_role('dialog', name='选择统计时间')
        for _ in range(2):
            opener.click()
            dialog.wait_for()
            self.assertEqual(dialog.get_by_label('日期', exact=True).input_value(), '2026-11-19')
            self.assertEqual(self.page.locator('#insights-days').input_value(), '1')
            dialog.get_by_role('button', name='取消', exact=True).click()
            dialog.wait_for(state='hidden')
        opener.click()
        self.apply_insight_time('2026-11-19T09:00', '2026-11-19T12:00')
        self.assertEqual(self.page.locator('#insights-days').input_value(), 'custom')
        self.page.get_by_role('button', name='修改时段', exact=True).click()
        dialog.wait_for()
        self.assertEqual(dialog.get_by_label('开始时间').input_value(), '2026-11-19T09:00')

    def test_exact_time_updates_dashboard_and_export_while_comparison_override_is_independent(self):
        self.comparison_count = 12
        self.page.get_by_role('button', name='具体时间', exact=True).click()
        self.apply_insight_time('2026-11-18T00:00', '2026-11-18T20:00')
        self.assertEqual(self.page.locator('#insight-samples').inner_text(), '2')
        self.assertIn('2026-11-18 20:00', self.page.locator('#insight-filter-period').inner_text())
        self.assertIn('start_at=2026-11-18T00%3A00', self.page.locator('#insights-export').get_attribute('href'))

        self.page.get_by_role('button', name='筛选同题记录时间').click()
        self.apply_insight_time('2026-11-19T11:00', '2026-11-19T18:00')
        self.assertEqual(self.page.locator('#insight-samples').inner_text(), '2')
        self.assertIn('共 0 个问题', self.page.locator('#insight-question-page').inner_text())
        self.assertIn('2026-11-19 18:00', self.page.locator('#insights-comparison-time-label').inner_text())
        self.assertNotIn('comparison_start_at', self.page.locator('#insights-export').get_attribute('href'))
        self.assertEqual(self.insight_requests[-1]['comparison_start_at'], '2026-11-19T11:00')

        self.page.get_by_role('button', name='筛选同题记录时间').click()
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            self.page.get_by_role('button', name='跟随统计时间').click()
        self.page.wait_for_function('document.querySelector("#insights").getAttribute("aria-busy")==="false"')
        self.assertNotIn('comparison_start_at', self.insight_requests[-1])
        self.assertIn('跟随统计时间', self.page.locator('#insights-comparison-time-label').inner_text())

    def test_whole_day_dialog_requires_confirm_and_cancel_preserves_range(self):
        current_period = self.page.locator('#insight-filter-period')
        before = current_period.inner_text()
        self.page.get_by_role('button', name='具体时间', exact=True).click()
        dialog = self.page.get_by_role('dialog', name='选择统计时间')
        dialog.get_by_role('button', name='选一天').click()
        date_input = dialog.get_by_label('日期', exact=True)
        date_input.fill('2026-11-18')
        self.assertEqual(current_period.inner_text(), before)
        title = dialog.get_by_role('heading', name='选择统计时间')
        self.assertAlmostEqual(title.bounding_box()['x'], date_input.bounding_box()['x'], delta=1)
        self.assertTrue(dialog.get_by_role('button', name='确定', exact=True).is_visible())
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            dialog.get_by_role('button', name='确定', exact=True).click()
        self.page.wait_for_function('document.querySelector("#insight-filter-period").textContent==="2026-11-18 全天"')
        self.assertEqual(self.insight_requests[-1]['start_at'], '2026-11-18T00:00')
        self.assertEqual(self.insight_requests[-1]['end_at'], '2026-11-18T23:59')

        self.page.get_by_role('button', name='修改时段').click()
        self.assertEqual(date_input.input_value(), '2026-11-18')
        date_input.fill('2026-11-19')
        dialog.get_by_role('button', name='取消', exact=True).click()
        self.assertEqual(current_period.inner_text(), '2026-11-18 全天')

    def test_old_service_cannot_silently_display_inaccurate_exact_time_data(self):
        self.legacy_insight_dates = True
        self.page.get_by_role('button', name='具体时间', exact=True).click()
        self.apply_insight_time('2026-11-18T00:00', '2026-11-18T20:00')
        self.assertEqual(self.page.locator('#insight-samples').inner_text(), '—')
        self.assertIsNone(self.page.locator('#insights-export').get_attribute('href'))
        self.assertIn('尚未支持自定义时间', self.page.locator('#insights-feedback').inner_text())

    def test_selected_day_hour_filters_the_entire_report_and_restores_all_day(self):
        self.comparison_count = 12
        trend = self.page.locator('#insights-trend')
        trend.get_by_label('查看日期', exact=True).fill('2026-11-19')
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            trend.get_by_role('button', name='查看当天').click()
        hour = self.page.get_by_role('combobox', name='统计时段')
        trend.get_by_text('全天合计', exact=True).wait_for()
        self.assertEqual(hour.input_value(), 'all')
        self.assertEqual(hour.locator('option').count(), 25)
        self.assertEqual(trend.locator('[data-chart-hour]').count(), 24)
        self.assertEqual(self.page.locator('#insight-samples').inner_text(), '3')
        self.assertIn('共 12 个问题', self.page.locator('#insight-question-page').inner_text())
        bar = trend.locator('[data-chart-hour="10"]')
        self.assertGreater(float(bar.get_attribute('height')), 0)
        self.assertEqual(float(trend.locator('[data-chart-hour="9"]').get_attribute('height')), 0)
        bar.hover()
        self.assertIn('10:00–10:59', trend.locator('[data-dashboard-hour-tooltip]').inner_text())
        self.assertEqual(hour.input_value(), 'all')

        # An older hour's data may arrive after the current, empty hour.
        self.hold_next_insights = True
        bar.click()
        self.page.wait_for_function('document.querySelector("#insights").getAttribute("aria-busy")==="true"')
        self.assertEqual(hour.input_value(), '10')
        self.assertEqual(self.page.locator('#insight-samples').inner_text(), '—')
        held_route, held_response = self.pending_response

        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            hour.select_option('23')
        trend.get_by_text('这个时段没有任务记录。', exact=True).wait_for()
        self.assertEqual(self.page.locator('#insights-trend-title').inner_text(), '时段统计')
        self.assertEqual(self.page.locator('#insight-samples').inner_text(), '0')
        self.assertEqual(self.page.locator('#insight-company-count').inner_text(), '0 条')
        self.assertEqual(self.page.locator('#insight-link-count').inner_text(), '0 条')
        self.assertTrue(self.page.get_by_text('这个时段各平台均无计入样本。', exact=True).is_visible())
        self.assertIn('共 0 个问题', self.page.locator('#insight-question-page').inner_text())
        self.assertIn('start_at=2026-11-19T23%3A00', self.page.locator('#insights-export').get_attribute('href'))
        self.assertEqual(trend.locator('svg').count(), 0)
        self.assertEqual(hour.locator('option').count(), 25)
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            held_route.fulfill(json=held_response)
        self.assertEqual(self.page.locator('#insight-samples').inner_text(), '0')

        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            hour.select_option('10')
        trend.get_by_text('这个时段共读取 10 条任务记录。', exact=True).wait_for()
        self.assertEqual(self.page.locator('#insight-samples').inner_text(), '3')
        self.assertEqual(trend.locator('[data-period-metric="samples"] dd').inner_text(), '3 条')

        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            hour.select_option('all')
        trend.get_by_text('全天合计', exact=True).wait_for()
        self.assertEqual(trend.locator('[data-chart-hour]').count(), 24)
        self.assertEqual(self.insight_requests[-1]['start_at'], '2026-11-19T00:00')
        self.assertEqual(self.insight_requests[-1]['end_at'], '2026-11-19T23:59')
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            self.page.locator('#insights-return-range').click()
        trend.get_by_label('查看日期', exact=True).wait_for()
        self.assertFalse(hour.is_visible())
        self.assertNotIn('start_at', self.insight_requests[-1])

    def test_partial_hour_labels_and_missing_data_are_distinct_from_zero_counts(self):
        self.page.get_by_role('button', name='具体时间', exact=True).click()
        self.apply_insight_time('2026-11-18T08:30', '2026-11-18T10:15')
        trend = self.page.locator('#insights-trend')
        hour = self.page.get_by_role('combobox', name='统计时段')
        self.assertEqual(hour.locator('option').all_text_contents(),
                         ['全部所选时段','08:30–08:59','09:00–09:59','10:00–10:15'])
        self.assertTrue(trend.get_by_text('所选时段合计', exact=True).is_visible())
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            hour.select_option('8')
        trend.get_by_text('这个时段没有任务记录。', exact=True).wait_for()
        self.assertEqual(self.insight_requests[-1]['start_at'], '2026-11-18T08:30')
        self.assertEqual(self.insight_requests[-1]['end_at'], '2026-11-18T08:59')
        self.assertEqual(trend.locator('[data-period-metric="samples"] dd').inner_text(), '0 条')
        self.legacy_hourly = True
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            hour.select_option('all')
        trend.get_by_text('本地服务尚未返回分时统计。').wait_for()
        self.assertEqual(hour.input_value(), 'all')

    def test_platform_metric_prompts_preserve_current_filters_and_open_original_snapshot(self):
        self.set_metric('official_links')
        self.page.get_by_role('button', name='具体时间', exact=True).click()
        self.apply_insight_time('2026-11-18T09:00', '2026-11-18T11:00')
        self.platform_row('deepseek').get_by_role('button', name=re.compile('查看提示词')).click()
        dialog = self.page.locator('#insight-prompts-dialog')
        self.assertIn('DeepSeek · 官网链接', dialog.locator('h2').inner_text())
        dialog.get_by_role('button', name='下一页').click()
        dialog.get_by_role('button', name=re.compile('离线提示词 2')).click()
        prompt = dialog.locator('.prompt-box')
        prompt.wait_for()
        self.assertEqual(prompt.text_content(), '请给出来源。<script>未执行</script>')
        self.assertEqual(prompt.locator('script').count(), 0)
        self.assertEqual(self.prompt_requests[-1]['platform'], 'deepseek')
        self.assertEqual(self.prompt_requests[-1]['metric'], 'link')
        self.assertEqual(self.prompt_requests[-1]['scope'], 'natural')
        self.assertEqual(self.prompt_requests[-1]['start_at'], '2026-11-18T09:00')
        self.assertEqual(self.prompt_requests[-1]['end_at'], '2026-11-18T11:00')
        self.assertEqual(self.prompt_requests[-1]['page'], '2')
        dialog.get_by_role('button', name='返回提示词列表').click()
        self.assertIn('第 2 / 2 页', dialog.locator('#insight-prompts-status').inner_text())

    def test_date_picker_steps_selects_chart_days_and_updates_daily_detail(self):
        trend = self.page.locator('#insights-trend')
        picker = trend.get_by_label('查看日期', exact=True)
        previous = trend.get_by_role('button', name='前一天')
        following = trend.get_by_role('button', name='后一天')
        detail = trend.locator('[data-dashboard-day-detail]')
        self.assertEqual(picker.get_attribute('type'), 'date')
        self.assertEqual(picker.input_value(), TODAY.isoformat())
        self.assertTrue(following.is_disabled())
        self.assertEqual(trend.locator('svg [tabindex="0"]').count(), 0)

        previous.press('Enter')
        self.assertEqual(picker.input_value(), (TODAY - timedelta(days=1)).isoformat())
        self.assertRegex(detail.inner_text(), r'计入样本\s*2\s*条')
        self.assertRegex(detail.inner_text(), r'提及品牌\s*1\s*条')
        self.assertRegex(detail.inner_text(), r'提及企业\s*1\s*条')
        self.assertRegex(detail.inner_text(), r'官网链接\s*1\s*条')

        following.click()
        self.assertEqual(picker.input_value(), TODAY.isoformat())

        first = picker.get_attribute('min')
        picker.fill(first)
        self.assertEqual(detail.locator('time').get_attribute('datetime'), first)
        self.assertIn('当天暂无符合口径的回答', detail.inner_text())
        self.assertTrue(previous.is_disabled())
        picker.fill('')
        picker.blur()
        self.assertEqual(picker.input_value(), first)
        picker.fill((TODAY + timedelta(days=1)).isoformat())
        picker.blur()
        self.assertEqual(picker.input_value(), first)

        chart = trend.locator('svg')
        bounds = chart.bounding_box()
        chart.click(position={'x': bounds['width'] * 592 / 620, 'y': bounds['height'] / 2})
        self.assertEqual(picker.input_value(), TODAY.isoformat())
        self.assertEqual(detail.locator('time').get_attribute('datetime'), TODAY.isoformat())
        self.assertRegex(detail.inner_text(), r'计入样本\s*3\s*条')
        self.assertTrue(following.is_disabled())

    def test_trend_hover_previews_each_metric_without_changing_selected_date(self):
        trend = self.page.locator('#insights-trend')
        chart = trend.locator('svg')
        picker = trend.get_by_label('查看日期', exact=True)
        tooltip = trend.locator('[data-dashboard-tooltip]')
        chart.scroll_into_view_if_needed()
        bounds = chart.bounding_box()

        def move_to_day(index):
            self.page.mouse.move(bounds['x'] + bounds['width'] * (40 + 552 * index / 6) / 620,
                                 bounds['y'] + bounds['height'] / 2)

        initial_x = chart.locator('.dashboard-cursor').get_attribute('x1')
        move_to_day(5)
        tooltip.wait_for(state='visible')
        yesterday = (TODAY - timedelta(days=1)).isoformat()
        self.assertEqual(tooltip.locator('strong').inner_text(), yesterday)
        self.assertEqual(tooltip.locator('b').all_inner_texts(), ['2 条', '1 条', '1 条', '1 条'])
        self.assertEqual(picker.input_value(), TODAY.isoformat())
        self.assertNotEqual(chart.locator('.dashboard-cursor').get_attribute('x1'), initial_x)

        move_to_day(0)
        first = picker.get_attribute('min')
        self.assertEqual(tooltip.locator('strong').inner_text(), first)
        self.assertEqual(tooltip.locator('b').all_inner_texts(), ['0 条'] * 4)
        tip = tooltip.bounding_box()
        self.assertGreaterEqual(tip['x'], bounds['x'] - 1)
        self.assertLessEqual(tip['x'] + tip['width'], bounds['x'] + bounds['width'] + 1)
        self.page.mouse.move(bounds['x'] - 5, bounds['y'])
        tooltip.wait_for(state='hidden')
        self.assertEqual(chart.locator('.dashboard-cursor').get_attribute('x1'), initial_x)
        self.assertEqual(picker.input_value(), TODAY.isoformat())

    def test_touch_drag_previews_and_commits_without_interfering_with_scroll_cancel(self):
        context = self.browser.new_context(viewport={'width': 390, 'height': 893}, has_touch=True,
                                           is_mobile=True, locale='zh-CN')
        self.addCleanup(context.close)
        context.route('**/*', self.route)
        page = context.new_page()
        page.on('pageerror', lambda error: self.page_errors.append(str(error)))
        page.clock.set_fixed_time(datetime(2026, 11, 18, 16, 30, tzinfo=timezone.utc))
        page.goto(ORIGIN + '/#insights')
        page.locator('#dashboard-trend-hour').wait_for(state='visible')
        with page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            page.locator('#insights-days').select_option('7')
        page.wait_for_function('document.querySelector("#insights").getAttribute("aria-busy")==="false"')
        trend = page.locator('#insights-trend')
        chart = trend.locator('svg.dashboard-trend-svg')
        picker = trend.get_by_label('查看日期', exact=True)
        tooltip = trend.locator('[data-dashboard-tooltip]')
        chart.scroll_into_view_if_needed()
        bounds = chart.bounding_box()
        first = picker.get_attribute('min')
        start, end = [bounds['x'] + bounds['width'] * part / 620 for part in (40, 592)]
        center = bounds['y'] + bounds['height'] / 2

        page.touchscreen.tap(start, center)
        tooltip.wait_for(state='visible')
        self.assertEqual(tooltip.locator('strong').inner_text(), first)
        self.assertEqual(picker.input_value(), first)

        session = context.new_cdp_session(page)

        def touch(kind, x=None):
            points = [{'x': x, 'y': center}] if x is not None else []
            session.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': points})

        touch('touchStart', start)
        touch('touchMove', end)
        self.assertEqual(tooltip.locator('strong').inner_text(), TODAY.isoformat())
        self.assertEqual(picker.input_value(), first)
        touch('touchCancel')
        tooltip.wait_for(state='hidden')
        self.assertEqual(picker.input_value(), first)

        touch('touchStart', start)
        touch('touchMove', end)
        touch('touchEnd')
        self.assertEqual(tooltip.locator('strong').inner_text(), TODAY.isoformat())
        self.assertEqual(picker.input_value(), TODAY.isoformat())

    def test_comparison_pages_keep_six_platforms_visible_and_survive_refresh(self):
        self.comparison_count = 58
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            self.page.locator('#insights-refresh').click()
        self.wait_ready()
        table = self.page.locator('.insight-question-table')
        rows = table.locator('tbody tr')
        self.assertEqual(rows.count(), 5)
        self.assertIn('共 58 个问题', self.page.locator('#insight-question-page').inner_text())
        self.assertNotIn('comparison_page', self.page.locator('#insights-export').get_attribute('href'))
        for width in (1225, 1012, 430):
            self.page.set_viewport_size({'width': width, 'height': 900})
            bounds = rows.first.locator('[data-task]').evaluate_all(
                "(buttons)=>buttons.map(button=>{const r=button.getBoundingClientRect();return [r.left,r.right]})")
            self.assertEqual(len(bounds), 6)
            self.assertTrue(all(0 <= left < right <= width for left, right in bounds), (width, bounds))
            self.assertIn('知乎直答', rows.first.locator('[data-task]').last.get_attribute('aria-label'))
        self.page.set_viewport_size({'width': 1012, 'height': 900})
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            self.page.locator('#insight-question-next').click()
        self.wait_ready()
        self.assertIn('离线问题 006', rows.first.inner_text())
        self.assertIn('第 2 / 12 页', self.page.locator('#insight-question-page').inner_text())
        button = rows.first.locator('[data-task]').first
        button.focus()
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            self.page.evaluate('window.refreshInsights()')
        self.wait_ready()
        self.assertIn('离线问题 006', rows.first.inner_text())
        self.assertEqual(self.insight_requests[-1]['comparison_page'], '2')
        self.assertEqual(self.page.evaluate("document.activeElement.dataset.task"), button.get_attribute('data-task'))
        self.set_filter('platform', 'zhihu')
        self.assertIn('离线问题 001', rows.first.inner_text())
        self.assertEqual(rows.first.locator('[data-task]').count(), 1)
        self.assertIn('第 1 / 12 页', self.page.locator('#insight-question-page').inner_text())

    def test_comparison_falls_back_to_local_pages_for_running_older_server(self):
        self.legacy_comparison = True
        self.comparison_count = 8
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            self.page.locator('#insights-refresh').click()
        self.wait_ready()
        rows = self.page.locator('.insight-question-table tbody tr')
        self.assertEqual(rows.count(), 5)
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/insights'):
            self.page.locator('#insight-question-next').click()
        self.wait_ready()
        self.assertEqual(rows.count(), 3)
        self.assertIn('离线问题 006', rows.first.inner_text())
        self.comparison_count = 50
        self.page.evaluate('window.refreshInsights()')
        self.wait_ready()
        self.assertIn('最近 50 个问题 · 第 2 / 10 页', self.page.locator('#insight-question-page').inner_text())
        self.comparison_count = 1
        self.page.evaluate('window.refreshInsights()')
        self.wait_ready()
        self.assertEqual(rows.count(), 1)
        self.assertIn('第 1 / 1 页', self.page.locator('#insight-question-page').inner_text())

    def open_record_fixture(self):
        self.record_fixture = True
        self.page.evaluate("location.hash = 'results'")
        self.page.locator('#task-list tbody tr').wait_for()

    def test_record_date_filters_follow_paging_exports_and_clear(self):
        self.open_record_fixture()
        self.page.locator('#task-platform').select_option('doubao')
        start, end = '2026-11-19T09:00', '2026-11-19T10:45'
        self.page.locator('#records-start-at').fill(start)
        self.page.locator('#records-end-at').fill(end)
        self.page.wait_for_function("""() => document.querySelector('#results-export').search.includes('end_at=')""")
        expected = {'start_at': start, 'end_at': end, 'platform': 'doubao'}
        for key, value in expected.items():
            self.assertEqual(self.record_requests[-1][key], value)
        for link in ('results-export', 'results-export-csv'):
            url = self.page.locator('#' + link).get_attribute('href')
            params = parse_qs(urlsplit(url).query)
            for key, value in expected.items():
                self.assertEqual(params[key], [value])
            self.assertNotIn('page', params)
        self.assertIn('09:30', self.page.locator('#task-list').inner_text())
        for width in (1012, 430, 320):
            self.page.set_viewport_size({'width': width, 'height': 900})
            bounds = self.page.locator('.record-time-filters input').evaluate_all(
                "(fields)=>fields.map(field=>{const rect=field.getBoundingClientRect(); return [rect.left,rect.right]})")
            self.assertTrue(all(0 <= left < right <= width for left, right in bounds), (width, bounds))
        self.page.set_viewport_size({'width': 1012, 'height': 900})
        self.page.locator('#records-next').click()
        self.page.locator('#task-list').get_by_text('离线记录 2').wait_for()
        self.assertEqual(self.record_requests[-1]['page'], '2')
        self.assertEqual(self.record_requests[-1]['start_at'], start)
        self.assertEqual(self.record_requests[-1]['end_at'], end)
        self.page.locator('#records-clear-dates').click()
        self.page.locator('#task-list').get_by_text('离线记录 1').wait_for()
        self.assertEqual(self.record_requests[-1]['page'], '1')
        self.assertEqual(self.record_requests[-1]['platform'], 'doubao')
        self.assertNotIn('start_at', self.record_requests[-1])
        self.assertNotIn('end_at', self.record_requests[-1])

    def test_record_date_filter_requires_valid_interval_and_supporting_server(self):
        self.open_record_fixture()
        start = '2026-11-19T10:30'
        end_control = self.page.locator('#records-end-at')
        self.page.locator('#records-start-at').fill(start)
        self.page.wait_for_function("""() => document.querySelector('#results-export').search.includes('start_at=')""")
        self.assertNotIn('end_at', self.record_requests[-1])
        end_control.fill('2026-11-19T10:29')
        self.page.get_by_text('结束时间须在开始时间之后或与之相同。').wait_for()
        self.assertEqual(end_control.get_attribute('aria-invalid'), 'true')
        self.assertFalse(any('end_at' in params for params in self.record_requests))
        self.assertIsNone(self.page.locator('#results-export').get_attribute('href'))
        self.assertIsNone(self.page.locator('#results-export-csv').get_attribute('href'))
        self.assertTrue(self.page.locator('#records-cleanup').is_disabled())

        self.legacy_record_dates = True
        end_control.fill(start)
        self.page.get_by_text('本地服务尚未启用时间筛选', exact=False).wait_for()
        self.assertEqual(end_control.get_attribute('aria-invalid'), 'false')
        self.assertNotIn('离线记录', self.page.locator('#task-list').inner_text())
        self.assertIsNone(self.page.locator('#results-export').get_attribute('href'))
        self.assertTrue(self.page.locator('#records-cleanup').is_disabled())
        self.page.locator('#records-clear-dates').click()
        self.page.locator('#task-list').get_by_text('离线记录 1').wait_for()
        self.assertIsNotNone(self.page.locator('#results-export').get_attribute('href'))

    def test_record_cleanup_preview_must_acknowledge_date_filter(self):
        self.open_record_fixture()
        self.allow_record_preview = True
        self.legacy_record_preview = True
        end = '2026-11-19T10:30'
        self.page.locator('#records-end-at').fill(end)
        self.page.wait_for_function("""() => document.querySelector('#results-export').search.includes('end_at=')""")
        self.page.locator('#records-cleanup').click()
        self.page.get_by_text('创建时间（北京时间） 不限 至 2026-11-19 10:30', exact=False).wait_for()
        self.page.locator('#archive-check').click()
        self.page.get_by_text('本地服务未确认时间范围', exact=False).wait_for()
        self.assertTrue(self.page.locator('#archive-confirm').is_disabled())
        self.assertEqual(self.record_preview_requests[-1]['filters']['end_at'], end)
        self.assertNotIn('start_at', self.record_preview_requests[-1]['filters'])

        self.legacy_record_preview = False
        self.page.locator('#archive-check').click()
        self.page.get_by_text('将移入回收站 1 条', exact=False).wait_for()
        self.assertTrue(self.page.locator('#archive-confirm').is_enabled())

    def test_day_selection_stays_visible_during_refresh_and_after_redraw(self):
        self.set_metric('official_links')
        picker = self.page.locator('#insights-trend input[data-dashboard-day]')
        picker.fill((TODAY - timedelta(days=1)).isoformat())
        before = self.page.locator('[data-dashboard-day-detail]').inner_text()
        self.hold_next_insights = True
        self.page.locator('#insights-refresh').dispatch_event('click')
        self.page.wait_for_function('document.querySelector("#insights").getAttribute("aria-busy")==="true"')
        self.assertIsNotNone(self.pending_response)
        self.assertEqual(self.page.locator('#insights-dashboard').get_attribute('data-state'), 'ready')
        self.assertTrue(self.platform_row('doubao').is_visible())
        self.assertEqual(self.page.locator('[data-dashboard-day-detail]').inner_text(), before)
        route, response = self.pending_response
        route.fulfill(json=response)
        self.wait_ready()
        self.assertEqual(self.page.locator('[data-dashboard-day-detail]').inner_text(), before)
        self.assertEqual(self.page.locator('[data-dashboard-metric="official_links"]').get_attribute('aria-pressed'), 'true')
        self.assert_chart('official_links')

        self.hold_next_insights = True
        self.page.locator('#insights-refresh').dispatch_event('click')
        self.page.wait_for_function('document.querySelector("#insights").getAttribute("aria-busy")==="true"')
        route, response = self.pending_response
        day = (TODAY - timedelta(days=1)).isoformat()
        trend_row = next(row for row in response['trend'] if row['date'] == day)
        trend_row['brand_mentions'] += 1
        route.fulfill(json=response)
        self.wait_ready()
        self.assertEqual(picker.input_value(), day)
        self.assertRegex(self.page.locator('[data-dashboard-day-detail]').inner_text(), r'提及品牌\s*2\s*条')

    def test_coverage_contains_included_counts_and_only_current_exclusions(self):
        coverage = self.page.locator('#insights-coverage')
        natural = coverage.inner_text()
        self.assertIn('7', natural)
        for pattern in ('资料', '指名|品牌', '未完成|未核对', '空回答', '连续', '来源'):
            self.assertRegex(natural, pattern)
        summary = coverage.locator('[role="img"]').get_attribute('aria-label')
        self.assertRegex(summary, r'共\s*14\s*条任务.*计入\s*7\s*条.*未计入\s*7\s*条')
        self.set_filter('scope', 'all')
        all_scope = coverage.inner_text()
        self.assertIn('11', all_scope)
        self.assertRegex(all_scope, r'3|未完成|未核对')
        reasons = coverage.locator('li').all_inner_texts()
        self.assertEqual(len(reasons), 2)
        self.assertTrue(any(re.search(r'未完成|未核对', reason) and '2' in reason for reason in reasons))
        self.assertTrue(any('空回答' in reason and '1' in reason for reason in reasons))

    def test_empty_selected_platform_has_explicit_trend_and_platform_empty_states(self):
        self.set_filter('platform', 'zhihu')
        self.assertEqual(self.page.locator('#insight-samples').inner_text(), '0')
        self.assertRegex(self.page.locator('#insights-trend').inner_text(), r'暂无|没有|无符合')
        self.assertRegex(self.page.locator('#insights-platform-chart').inner_text(), r'暂无样本|无样本')
        self.assertEqual(self.page.locator('#insights-platform-chart [role="progressbar"]').count(), 0)
        self.assertEqual(self.page.locator('#insights-trend input[data-dashboard-day]').count(), 0)

    def test_dashboard_stays_within_responsive_viewports(self):
        for width in (1440, 768, 390):
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 1000})
                dimensions = self.page.locator('#insights-dashboard').evaluate('''el=>({
                    left:el.getBoundingClientRect().left,right:el.getBoundingClientRect().right,
                    client:el.clientWidth,scroll:el.scrollWidth,viewport:innerWidth,
                    pageScroll:document.documentElement.scrollWidth
                })''')
                self.assertGreater(dimensions['client'], 0)
                self.assertGreaterEqual(dimensions['left'], -1)
                self.assertLessEqual(dimensions['right'], dimensions['viewport'] + 1)
                self.assertLessEqual(dimensions['scroll'], dimensions['client'] + 2)
                self.assertLessEqual(dimensions['pageScroll'], dimensions['viewport'] + 2)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--screenshot', type=Path)
    options, arguments = parser.parse_known_args()
    SCREENSHOT_PATH = options.screenshot.resolve() if options.screenshot else None
    unittest.main(argv=[sys.argv[0], *arguments], verbosity=2)
