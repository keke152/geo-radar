"""Offline browser acceptance for daily work reports.

Run: .venv/Scripts/python tests/daily_report_checks.py
Optional: --screenshot docs/images/daily-report.png

All HTTP requests are intercepted. Only synthetic report fixtures are used;
the application, runtime, account profiles and provider services are not read.
The sole allowed write is the mocked daily-note PUT endpoint.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import mimetypes
from pathlib import Path
import sys
import unittest
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright

from insights_dashboard_checks import ROOT, ORIGIN, PROFILE, bootstrap_fixture, report_fixture


TODAY = '2026-11-24'
YESTERDAY = '2026-11-23'
EMPTY_DAY = '2026-11-22'
SCREENSHOT_PATH = None
ACTIVITY = {'created': 12, 'sent': 9, 'sent_questions': 6, 'reviewed': 7,
            'waiting_setup': 2, 'answer_unconfirmed': 3}
VISIBILITY = {'samples': 7, 'brand_mentions': 4, 'company_mentions': 5,
              'official_links': 2}


def daily_fixture(day, notes):
    active = day == TODAY
    activity = ACTIVITY if active else ({'created': 3, 'sent': 2, 'sent_questions': 1, 'reviewed': 1,
                                        'waiting_setup': 0, 'answer_unconfirmed': 1}
                                       if day == YESTERDAY else dict.fromkeys(ACTIVITY, 0))
    visibility = VISIBILITY if active else ({'samples': 1, 'brand_mentions': 0,
                                            'company_mentions': 1, 'official_links': 0}
                                           if day == YESTERDAY else dict.fromkeys(VISIBILITY, 0))
    platforms = ([{'id': 'doubao', 'name': '豆包', 'created': 8, 'sent': 6,
                   'reviewed': 5, 'samples': 5, 'brand_mentions': 3},
                  {'id': 'deepseek', 'name': 'DeepSeek', 'created': 4, 'sent': 3,
                   'reviewed': 2, 'samples': 2, 'brand_mentions': 1}]
                 if active else ([{'id': 'kimi', 'name': 'Kimi', 'created': 3,
                                    'sent': 2, 'reviewed': 1, 'samples': 1,
                                    'brand_mentions': 0}] if day == YESTERDAY else []))
    return {'date': day, 'project': {key: PROFILE[key] for key in ('brand_name', 'company_name')},
            'activity': deepcopy(activity), 'visibility': deepcopy(visibility),
            'joint_mentions': {
                'answers': 3 if active else 0, 'full_name_answers': 2 if active else 0,
                'unique_questions': 2 if active else 0,
                'examples': [
                    {'task_id': 'fixture-a', 'platform': 'doubao', 'channel': 'web',
                     'company_full_name': True, 'company_in_prompt': False, 'title': '谁在运营这个品牌？'},
                    {'task_id': 'fixture-b', 'platform': 'deepseek', 'channel': 'api',
                     'company_full_name': False, 'company_in_prompt': True, 'title': '售后服务由谁负责？'},
                ] if active else [],
            },
            'platforms': platforms,
            'highlights': ([{'title': '合成验收问题，未发送到平台', 'platform': '豆包',
                             'status': 'completed'}] if active else []),
            'notes': deepcopy(notes.get(day, {'work': '', 'next_steps': ''})),
            'measurement_note': '离线验收：按北京时间归日，回答按发送日及当前核对状态统计。'}


class DailyReportChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(channel='msedge', headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.notes = {TODAY: {'work': '已保存的今日工作', 'next_steps': '已保存的下一步'},
                      YESTERDAY: {'work': '昨天的独立工作', 'next_steps': '昨天的下一步'}}
        self.external_requests = []
        self.forbidden_writes = []
        self.page_errors = []
        self.reads = []
        self.keyword_reads = []
        self.prompt_reads = []
        self.task_reads = []
        self.hold_answer = False
        self.pending_answer = None
        self.writes = []
        self.hold_read_day = None
        self.pending_read = None
        self.hold_save = False
        self.pending_save = None
        self.report_overrides = {}
        self.context = self.browser.new_context(viewport={'width': 1440, 'height': 1100},
                                                locale='zh-CN', timezone_id='Asia/Shanghai',
                                                reduced_motion='reduce')
        self.addCleanup(self.context.close)
        self.context.route('**/*', self.route)
        self.page = self.context.new_page()
        self.page.set_default_timeout(8000)
        self.page.on('pageerror', lambda error: self.page_errors.append(str(error)))
        self.page.clock.set_fixed_time(datetime(2026, 11, 24, 4, tzinfo=timezone.utc))
        self.page.goto(ORIGIN + '/#insights')
        self.page.wait_for_function('window.WorkspaceProjects?.state.id==="default"&&Boolean(data)')
        self.page.locator('#daily-report-open').click()
        self.wait_day(TODAY)

    def tearDown(self):
        self.context.close()
        self.assertEqual(self.external_requests, [], 'No request may reach an external site')
        self.assertEqual(self.forbidden_writes, [], 'Daily reports must never send platform tasks')
        self.assertEqual(self.page_errors, [], 'Unexpected page JavaScript errors')

    def route(self, route):
        request = route.request
        parsed = urlsplit(request.url)
        if parsed.scheme != 'http' or parsed.netloc != '127.0.0.1:8020':
            self.external_requests.append(request.url)
            route.abort('blockedbyclient')
            return
        params = {key: values[-1] for key, values in parse_qs(parsed.query).items()}
        headers = {'X-Workspace-Project': 'default'}
        if parsed.path == '/api/reports/daily':
            day = params.get('date', TODAY)
            if request.method == 'GET':
                self.reads.append(day)
                result = daily_fixture(day, self.notes)
                result.update(deepcopy(self.report_overrides.get(day, {})))
                if self.hold_read_day == day:
                    self.hold_read_day = None
                    self.pending_read = (route, result)
                else:
                    route.fulfill(json=result, headers=headers)
            elif request.method == 'PUT':
                body = request.post_data_json
                self.writes.append((day, deepcopy(body)))
                if self.hold_save:
                    self.hold_save = False
                    self.pending_save = (route, day, body)
                else:
                    self.notes[day] = deepcopy(body)
                    route.fulfill(json={'notes': body}, headers=headers)
            else:
                self.forbidden_writes.append(request.method + ' ' + parsed.path)
                route.fulfill(status=405, json={'detail': 'Unsupported offline fixture method'})
            return
        if request.method not in ('GET', 'HEAD'):
            self.forbidden_writes.append(request.method + ' ' + parsed.path)
            route.fulfill(status=403, json={'detail': 'Only the mocked daily-note PUT is allowed'})
            return
        if parsed.path == '/api/projects':
            route.fulfill(json={'active_project_id': 'default',
                                'projects': [{'id': 'default', 'name': '日报离线演示项目',
                                              'brand_name': PROFILE['brand_name']}]})
        elif parsed.path == '/api/bootstrap':
            fixture = bootstrap_fixture()
            fixture['version'] = '2.1.0'
            route.fulfill(json=fixture, headers=headers)
        elif parsed.path == '/api/insights':
            route.fulfill(json=report_fixture(params), headers=headers)
        elif parsed.path == '/api/keyword-mentions':
            self.keyword_reads.append(params)
            route.fulfill(json={'date': params.get('date'), 'samples': 7 if params.get('date') == TODAY else 0,
                                'items': [], 'terms': {'custom': [], 'defaults': []}}, headers=headers)
        elif parsed.path == '/api/keyword-mentions/prompts':
            self.prompt_reads.append(params)
            route.fulfill(json={'items': [], 'page': 1, 'pages': 1, 'total': 0}, headers=headers)
        elif parsed.path == '/api/platform-keywords':
            route.fulfill(json={'items': [], 'legacy_items': [], 'count': 0}, headers=headers)
        elif parsed.path == '/api/platform-strategies':
            route.fulfill(json={'items': []}, headers=headers)
        elif parsed.path.startswith('/api/tasks/fixture-'):
            task_id = parsed.path.split('/')[-1]
            self.task_reads.append(task_id)
            result = {'id': task_id, 'answer': '离线<em>原回答</em>', 'status': 'completed', 'reviewed': 1}
            if self.hold_answer:
                self.pending_answer = (route, result)
            else:
                route.fulfill(json=result, headers=headers)
        elif parsed.path == '/api/tasks':
            route.fulfill(json={'items': [], 'total': 0, 'page': 1, 'pages': 1, 'page_size': 20}, headers=headers)
        elif parsed.path == '/' or parsed.path.startswith('/static/'):
            target = ROOT / ('static/index.html' if parsed.path == '/' else parsed.path.lstrip('/'))
            target = target.resolve()
            if (ROOT / 'static').resolve() not in target.parents or not target.is_file():
                route.fulfill(status=404, body='Fixture asset not found')
                return
            route.fulfill(content_type=mimetypes.guess_type(target.name)[0] or 'application/octet-stream',
                          body=target.read_bytes())
        else:
            route.fulfill(status=404, json={'detail': 'Unexpected offline fixture endpoint'})

    def wait_day(self, day):
        self.page.wait_for_function('day=>{const dialog=document.querySelector("#daily-report-dialog");return dialog.open&&dialog.getAttribute("aria-busy")==="false"&&document.querySelector("#daily-report-date").value===day&&!document.querySelector("#daily-report-content").hidden&&document.querySelector("#daily-report-preview").value.length>0}', arg=day)

    def select_day(self, day):
        self.page.locator('#daily-report-date').fill(day)
        self.page.locator('#daily-report-date').dispatch_event('change')
        self.wait_day(day)

    def close_reopen(self):
        self.page.locator('#daily-report-close').click()
        self.page.wait_for_function('!document.querySelector("#daily-report-dialog").open')
        self.page.locator('#daily-report-open').click()
        self.wait_day(self.page.locator('#daily-report-date').input_value())

    def save(self):
        with self.page.expect_response(lambda response: urlsplit(response.url).path == '/api/reports/daily' and response.request.method == 'PUT'):
            self.page.locator('#daily-report-save').click()
        self.page.wait_for_function('document.querySelector("#daily-report-status").textContent.includes("已保存")')

    def compact_lines(self):
        value = self.page.locator('#daily-report-preview').input_value()
        lines = value.splitlines()
        self.assertEqual(len(lines), 4, 'Copied reports must contain one header and exactly three numbered lines')
        self.assertEqual(lines[0], '各大 AI 平台品牌数据投喂：')
        for index, line in enumerate(lines[1:], 1):
            self.assertTrue(line.startswith(f'（{index}）'), f'Expected compact numbered line {index}: {line}')
        for forbidden in ('本日工作', '下一步', '统计口径', '任务活动', '平台明细', '任务摘要',
                          '品牌项目：', '企业：', PROFILE['company_name'], '合成验收问题',
                          '已保存的今日工作', '已保存的下一步'):
            self.assertNotIn(forbidden, value, 'Notes and detailed report sections must remain outside copied summaries')
        return lines[1:]

    def test_open_uses_actual_fixture_counts_and_three_line_copy_preview(self):
        self.assertEqual(self.page.locator('#daily-report-date').input_value(), TODAY)
        self.assertEqual(self.page.locator('#daily-report-activity strong').all_inner_texts(), ['12', '9', '7', '2', '3'])
        self.assertEqual(self.page.locator('#daily-report-visibility strong').all_inner_texts(), ['7', '4', '5', '2'])
        self.assertEqual(self.page.locator('#daily-report-project').inner_text(), PROFILE['brand_name'])
        self.assertIn('豆包', self.page.locator('#daily-report-platforms').inner_text())
        lines = self.compact_lines()
        self.assertEqual(lines[0], '（1）今日铺设数据 9 条，覆盖 6 个不同问题；')
        self.assertEqual(lines[1], '（2）已核对回答 7 条，合作品牌提及 4 条，占 57.1%；企业主体提及 5 条，占 71.4%；')
        self.assertIn('豆包 60%', lines[2])
        self.assertIn('DeepSeek 50%', lines[2])
        self.assertLess(lines[2].index('豆包'), lines[2].index('DeepSeek'))
        self.assertEqual(self.writes, [])
        if SCREENSHOT_PATH is not None:
            self.page.set_viewport_size({'width': 1140, 'height': 901})
            self.page.locator('#daily-report-joint summary').click()
            self.page.locator('.daily-report-body').evaluate('el=>el.scrollTop=0')
            SCREENSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
            self.page.locator('#daily-report-dialog').screenshot(path=str(SCREENSHOT_PATH), animations='disabled')

    def test_reopening_returns_to_today_without_losing_a_historical_draft(self):
        self.select_day(YESTERDAY)
        self.page.locator('#daily-report-work').fill('昨日未完成的草稿')
        self.close_reopen()
        self.assertEqual(self.page.locator('#daily-report-date').input_value(), TODAY)
        self.assertEqual(self.reads[-1], TODAY)
        self.select_day(YESTERDAY)
        self.assertEqual(self.page.locator('#daily-report-work').input_value(), '昨日未完成的草稿')
        self.page.locator('#daily-report-today').click()
        self.wait_day(TODAY)
        self.assertEqual(self.writes, [])

    def next_day(self):
        # Still Nov 24 in UTC, already Nov 25 in Beijing.
        self.page.clock.set_fixed_time(datetime(2026, 11, 24, 16, 1, tzinfo=timezone.utc))
        self.page.evaluate("window.dispatchEvent(new Event('focus'))")

    def test_resume_after_several_days_without_focus_uses_latest_day_once(self):
        self.page.clock.set_fixed_time(datetime(2026, 11, 27, 16, 5, tzinfo=timezone.utc))
        self.page.evaluate("render(); render();")
        self.wait_day('2026-11-28')
        self.assertEqual(self.reads, [TODAY, '2026-11-28'])

    def test_report_follows_beijing_midnight_and_keeps_old_notes_separate(self):
        self.page.locator('#daily-report-work').fill('跨日草稿')
        self.next_day()
        self.wait_day('2026-11-25')
        self.assertEqual(self.page.locator('#daily-report-work').input_value(), '')
        self.assertIn('今日铺设数据 0 条', self.compact_lines()[0])
        self.select_day(TODAY)
        self.assertEqual(self.page.locator('#daily-report-work').input_value(), '跨日草稿')
        self.assertEqual(self.writes, [])

    def open_keywords(self):
        self.page.locator('#daily-report-close').click()
        self.page.locator('[data-view=keywords]').click()
        self.wait_keyword_day(TODAY)

    def wait_keyword_day(self, day):
        self.page.wait_for_function("""day=>document.querySelector('#keyword-mentions-date').value===day &&
            !document.querySelector('#keyword-day-copy').disabled &&
            document.querySelector('#keyword-day-preview').textContent.includes(day)""", arg=day)
        self.assertEqual(self.keyword_reads[-1]['date'], day)
        href = self.page.locator('#keyword-mentions-export').get_attribute('href')
        self.assertEqual(parse_qs(urlsplit(href).query)['date'], [day])

    def test_visible_keywords_cross_midnight_without_a_click_or_focus_event(self):
        with self.browser.new_context(locale='zh-CN', timezone_id='America/Los_Angeles') as context:
            context.route('**/*', self.route)
            page = context.new_page()
            page.on('pageerror', lambda error: self.page_errors.append(str(error)))
            page.set_default_timeout(5000)
            page.clock.install(time=datetime(2026, 11, 24, 15, 59, 45, tzinfo=timezone.utc))
            page.goto(ORIGIN + '/#keywords')
            page.wait_for_function("document.querySelector('#keyword-day-preview').textContent.includes('2026-11-24')")
            page.clock.fast_forward(16000)
            page.wait_for_function("document.querySelector('#keyword-day-preview').textContent.includes('2026-11-25')")
            self.assertEqual(page.locator('#keyword-mentions-date').input_value(), '2026-11-25')
            self.assertEqual([request['date'] for request in self.keyword_reads], [TODAY, '2026-11-25'])

    def test_keyword_rollover_refreshes_summary_prompts_csv_and_platform(self):
        self.open_keywords()
        self.page.locator('#keyword-mentions-platform').select_option('doubao')
        self.wait_keyword_day(TODAY)
        self.next_day()
        self.wait_keyword_day('2026-11-25')
        self.assertEqual(self.keyword_reads[-1]['platform'], 'doubao')
        self.assertIn('暂无已核对回答', self.page.locator('#keyword-day-preview').inner_text())
        self.page.locator('#keyword-day-view-prompts').click()
        self.page.wait_for_function("document.querySelector('[data-prompt-status]').textContent.includes('没有任务记录')")
        self.assertEqual(self.prompt_reads[-1]['date'], '2026-11-25')
        self.assertEqual(self.prompt_reads[-1]['platform'], 'doubao')

    def test_manual_date_persists_on_focus_but_resets_on_reentry(self):
        self.select_day(YESTERDAY)
        self.next_day()
        self.wait_day(YESTERDAY)
        self.page.locator('#daily-report-close').click()
        self.page.locator('[data-view=keywords]').click()
        self.wait_keyword_day('2026-11-25')
        self.page.locator('#keyword-mentions-date').fill(YESTERDAY)
        self.wait_keyword_day(YESTERDAY)
        self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        self.wait_keyword_day(YESTERDAY)
        self.page.locator('#keyword-mentions-today').click()
        self.wait_keyword_day('2026-11-25')
        self.page.locator('#keyword-mentions-date').fill(YESTERDAY)
        self.wait_keyword_day(YESTERDAY)
        self.page.locator('[data-view=insights]').click()
        self.page.locator('[data-view=keywords]').click()
        self.wait_keyword_day('2026-11-25')

    def test_keyword_rolling_range_survives_midnight_and_day_mode_returns_to_today(self):
        self.open_keywords()
        days = self.page.locator('#keyword-mentions-days')
        days.select_option('7')
        self.page.wait_for_function("document.querySelector('#keyword-mentions-export').href.includes('days=7')")
        self.next_day()
        self.assertEqual(days.input_value(), '7')
        self.assertNotIn('date', self.keyword_reads[-1])
        days.select_option('day')
        self.wait_keyword_day('2026-11-25')

    def test_date_change_updates_counts_and_empty_day_retains_note_editor(self):
        self.select_day(YESTERDAY)
        self.assertEqual(self.page.locator('#daily-report-activity strong').all_inner_texts(), ['3', '2', '1', '0', '1'])
        self.assertEqual(self.page.locator('#daily-report-work').input_value(), '昨天的独立工作')
        lines = self.compact_lines()
        self.assertEqual(lines[0], '（1）2026-11-23 铺设数据 2 条，覆盖 1 个不同问题；')
        self.assertIn('合作品牌提及 0 条，占 0%', lines[1])
        self.assertIn('企业主体提及 1 条，占 100%', lines[1])
        self.assertIn('Kimi 0%', lines[2])
        self.select_day(EMPTY_DAY)
        self.assertTrue(self.page.locator('#daily-report-empty').is_visible())
        self.assertEqual(self.page.locator('#daily-report-visibility strong').all_inner_texts(), ['0'] * 4)
        self.assertTrue(self.page.locator('#daily-report-work').is_enabled())
        self.assertEqual(self.page.locator('#daily-report-work').input_value(), '')
        lines = self.compact_lines()
        self.assertEqual(lines[0], '（1）2026-11-22 铺设数据 0 条，覆盖 0 个不同问题；')
        self.assertEqual(lines[1], '（2）暂无已核对回答，品牌和企业提及率暂不计算；')
        self.assertIn('暂无', lines[2])
        self.assertNotIn('%', lines[2], 'No samples must not become a fabricated zero-percent rate')
        self.assertEqual(self.writes, [])

    def test_percent_rounding_and_ranking_use_each_platforms_reviewed_samples(self):
        self.report_overrides[TODAY] = {
            'activity': {'created': 27, 'sent': 49, 'sent_questions': 6, 'reviewed': 19,
                         'waiting_setup': 2, 'answer_unconfirmed': 3},
            'visibility': {'samples': 19, 'brand_mentions': 4, 'company_mentions': 10,
                           'official_links': 2},
            # Input order, raw hit counts and sent-task rates intentionally
            # disagree with the required ranking by hits / reviewed samples.
            'platforms': [
                {'id': 'doubao', 'name': '豆包', 'created': 10, 'sent': 8,
                 'reviewed': 7, 'samples': 7, 'brand_mentions': 2},
                {'id': 'kimi', 'name': 'Kimi', 'created': 11, 'sent': 9,
                 'reviewed': 9, 'samples': 9, 'brand_mentions': 1},
                {'id': 'deepseek', 'name': 'DeepSeek', 'created': 4, 'sent': 30,
                 'reviewed': 3, 'samples': 3, 'brand_mentions': 1},
                {'id': 'qwen', 'name': '通义千问', 'created': 2, 'sent': 2,
                 'reviewed': 0, 'samples': 0, 'brand_mentions': 0},
            ],
        }
        self.page.locator('#daily-report-refresh').click()
        self.wait_day(TODAY)
        lines = self.compact_lines()
        self.assertIn('已核对回答 19 条', lines[1])
        self.assertIn('合作品牌提及 4 条，占 21.1%', lines[1])
        self.assertIn('企业主体提及 10 条，占 52.6%', lines[1])
        self.assertIn('DeepSeek 33.3%', lines[2])
        self.assertIn('豆包 28.6%', lines[2])
        self.assertIn('Kimi 11.1%', lines[2])
        self.assertLess(lines[2].index('DeepSeek'), lines[2].index('豆包'))
        self.assertLess(lines[2].index('豆包'), lines[2].index('Kimi'))
        self.assertIn('通义千问 暂无已核对样本', lines[2])
        self.assertNotIn('通义千问 0%', lines[2])
        self.assertEqual(self.writes, [])

    def test_unsaved_drafts_survive_close_reload_and_stay_isolated_by_date(self):
        self.page.locator('#daily-report-work').fill('今日尚未保存的工作')
        self.page.locator('#daily-report-next').fill('今日尚未保存的计划')
        self.close_reopen()
        self.assertEqual(self.page.locator('#daily-report-work').input_value(), '今日尚未保存的工作')
        self.select_day(YESTERDAY)
        self.assertEqual(self.page.locator('#daily-report-work').input_value(), '昨天的独立工作')
        self.page.locator('#daily-report-work').fill('昨日尚未保存的修改')
        self.select_day(TODAY)
        self.assertEqual(self.page.locator('#daily-report-work').input_value(), '今日尚未保存的工作')
        self.page.reload()
        self.page.wait_for_function('window.WorkspaceProjects?.state.id==="default"&&Boolean(data)')
        self.page.locator('#daily-report-open').click()
        self.wait_day(TODAY)
        self.assertEqual(self.page.locator('#daily-report-next').input_value(), '今日尚未保存的计划')
        self.select_day(YESTERDAY)
        self.assertEqual(self.page.locator('#daily-report-work').input_value(), '昨日尚未保存的修改')
        self.assertEqual(self.writes, [])

    def test_save_notes_reopens_from_mock_server_without_affecting_other_dates(self):
        self.page.locator('#daily-report-work').fill('今日已完成资料核验')
        self.page.locator('#daily-report-next').fill('明日核对公开来源')
        self.save()
        self.assertEqual(self.writes, [(TODAY, {'work': '今日已完成资料核验', 'next_steps': '明日核对公开来源'})])
        self.close_reopen()
        self.assertEqual(self.page.locator('#daily-report-work').input_value(), '今日已完成资料核验')
        self.select_day(YESTERDAY)
        self.assertEqual(self.page.locator('#daily-report-work').input_value(), '昨天的独立工作')
        self.assertEqual(self.notes[YESTERDAY]['work'], '昨天的独立工作')

    def test_late_date_response_cannot_replace_the_current_day(self):
        self.hold_read_day = YESTERDAY
        self.page.locator('#daily-report-date').fill(YESTERDAY)
        self.page.locator('#daily-report-date').dispatch_event('change')
        self.page.wait_for_function('document.querySelector("#daily-report-dialog").getAttribute("aria-busy")==="true"')
        self.assertIsNotNone(self.pending_read)
        self.select_day(EMPTY_DAY)
        before = self.page.locator('#daily-report-preview').input_value()
        route, result = self.pending_read
        route.fulfill(json=result, headers={'X-Workspace-Project': 'default'})
        self.page.wait_for_timeout(80)
        self.assertEqual(self.page.locator('#daily-report-date').input_value(), EMPTY_DAY)
        self.assertEqual(self.page.locator('#daily-report-preview').input_value(), before)
        self.assertEqual(self.page.locator('#daily-report-work').input_value(), '')

    def test_edits_during_save_remain_unsaved_and_are_not_overwritten(self):
        self.page.locator('#daily-report-work').fill('保存提交时的版本')
        self.hold_save = True
        self.page.locator('#daily-report-save').click()
        self.page.wait_for_function('document.querySelector("#daily-report-save").disabled')
        self.assertIsNotNone(self.pending_save)
        self.page.locator('#daily-report-work').fill('保存等待期间的新修改')
        route, day, body = self.pending_save
        self.notes[day] = deepcopy(body)
        route.fulfill(json={'notes': body}, headers={'X-Workspace-Project': 'default'})
        self.page.wait_for_function('document.querySelector("#daily-report-status").textContent.includes("新修改仍未保存")')
        self.assertEqual(self.notes[TODAY]['work'], '保存提交时的版本')
        self.assertEqual(self.page.locator('#daily-report-work').input_value(), '保存等待期间的新修改')
        self.close_reopen()
        self.assertEqual(self.page.locator('#daily-report-work').input_value(), '保存等待期间的新修改')

    def test_copy_equals_compact_preview_and_excludes_unsaved_notes_without_a_save(self):
        self.page.evaluate('''()=>Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async value=>{window.dailyCopiedText=value;}}})''')
        before = self.page.locator('#daily-report-preview').input_value()
        self.page.locator('#daily-report-work').fill('复制时的未保存工作')
        self.page.locator('#daily-report-next').fill('复制时的未保存计划')
        expected = self.page.locator('#daily-report-preview').input_value()
        self.compact_lines()
        self.assertEqual(expected, before, 'Copy summaries must not change when private notes are edited')
        self.page.locator('#daily-report-copy').click()
        self.page.wait_for_function('typeof window.dailyCopiedText==="string"')
        self.assertEqual(self.page.evaluate('window.dailyCopiedText'), expected)
        self.assertNotIn('复制时的未保存工作', expected)
        self.assertNotIn('复制时的未保存计划', expected)
        self.assertIn('已复制', self.page.locator('#daily-report-status').inner_text())
        self.assertEqual(self.writes, [])

    def test_joint_panel_copies_questions_separately_and_reads_only_selected_answer(self):
        p = self.page
        p.evaluate("""()=>Object.defineProperty(navigator, 'clipboard', {configurable:true,
            value:{writeText:async text=>window.copiedJoint=text}})""")
        p.locator('#daily-report-work').fill('私人备注')
        initial = p.locator('#daily-report-preview').input_value()
        panel = p.locator('#daily-report-joint')
        self.assertFalse(panel.evaluate('el=>el.open'))
        self.assertEqual(p.locator('#daily-report-joint-rate').inner_text(), '3 条 · 42.9%')
        panel.locator('summary').click()
        self.assertIn('2 条含企业全称', panel.inner_text())
        self.assertEqual(panel.locator('li').count(), 2)
        self.assertIn('提示词未写企业名', panel.inner_text())
        self.assertIn('提示词已写企业名', panel.inner_text())
        self.assertEqual(self.task_reads, [])
        button = panel.locator('[data-answer-index="0"]')
        button.click()
        p.locator('#joint-answer-0').wait_for(state='visible')
        self.assertEqual(self.task_reads, ['fixture-a'])
        self.assertIn('<em>原回答</em>', p.locator('#joint-answer-0').inner_text())
        self.assertEqual(panel.locator('em').count(), 0)
        button.click()
        self.assertTrue(p.locator('#joint-answer-0').is_hidden())
        p.locator('#daily-report-joint-copy').click()
        p.wait_for_function('Boolean(window.copiedJoint)')
        self.assertEqual(p.evaluate('window.copiedJoint').splitlines(), [
            TODAY + ' 品牌与企业同时提及的问题',
            '（1）豆包 · 谁在运营这个品牌？', '（2）DeepSeek · 售后服务由谁负责？'])
        self.assertEqual(p.locator('#daily-report-preview').input_value(), initial)
        p.locator('#daily-report-copy').click()
        p.wait_for_function("window.copiedJoint.startsWith('各大 AI')")
        self.assertEqual(p.evaluate('window.copiedJoint'), initial)
        self.assertEqual(self.writes, [])

    def test_joint_fallback_and_examples_clear_on_date_change(self):
        p = self.page
        p.evaluate("""()=>Object.defineProperty(navigator,'clipboard',{configurable:true,
            value:{writeText:async()=>{throw Error('denied')}}})""")
        p.locator('#daily-report-joint summary').click()
        p.locator('#daily-report-joint-copy').click()
        box = p.locator('#daily-report-joint-text')
        box.wait_for(state='visible')
        self.assertIn('谁在运营这个品牌', box.input_value())
        self.assertTrue(box.evaluate('el=>el.selectionStart===0&&el.selectionEnd===el.value.length'))
        self.select_day(YESTERDAY)
        self.assertEqual(box.input_value(), '')
        self.assertTrue(p.locator('#daily-report-joint-copy').is_hidden())
        self.assertEqual(p.locator('#daily-report-joint-list li').count(), 0)
        self.assertEqual(p.locator('#daily-report-joint-rate').inner_text(), '0 条 · 0%')
        self.select_day(EMPTY_DAY)
        self.assertEqual(p.locator('#daily-report-joint-rate').inner_text(), '暂无已核对回答')

    def test_joint_late_answer_cannot_replace_another_day_or_project(self):
        p = self.page
        self.hold_answer = True
        p.locator('#daily-report-joint summary').click()
        p.locator('#daily-report-joint-list button').first.click()
        p.wait_for_function("document.querySelector('#daily-report-joint-list button').disabled")
        self.assertIsNotNone(self.pending_answer)
        self.select_day(EMPTY_DAY)
        route, result = self.pending_answer
        route.fulfill(json=result, headers={'X-Workspace-Project': 'default'})
        p.wait_for_timeout(80)
        self.assertNotIn('原回答', p.locator('#daily-report-joint').text_content())
        self.assertEqual(p.locator('#daily-report-joint-list li').count(), 0)

    def test_joint_long_question_fits_small_screens(self):
        p = self.page
        p.locator('#daily-report-joint summary').click()
        p.locator('.daily-joint-row span').first.evaluate("el=>el.textContent='长问题'+'ABC'.repeat(70)")
        for width in (1140, 768, 390):
            p.set_viewport_size({'width': width, 'height': 901})
            self.assertTrue(p.locator('#daily-report-joint').evaluate(
                'el=>el.clientWidth>=el.scrollWidth-1 && el.getBoundingClientRect().right<=innerWidth'), width)
            self.assertTrue(p.locator('#daily-report-joint-copy').is_visible())

    def test_copy_denial_displays_expanded_selected_text_for_manual_copy(self):
        self.page.evaluate('''()=>{Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async()=>{throw Error('offline clipboard denial')}}});document.execCommand=()=>false;}''')
        self.page.locator('#daily-report-copy').click()
        self.page.locator('#daily-report-fallback').wait_for(state='visible')
        self.assertTrue(self.page.locator('#daily-report-text-details').evaluate('el=>el.open'))
        self.compact_lines()
        selected = self.page.locator('#daily-report-preview').evaluate('el=>({start:el.selectionStart,end:el.selectionEnd,length:el.value.length})')
        self.assertEqual(selected['start'], 0)
        self.assertEqual(selected['end'], selected['length'])
        self.page.locator('#daily-report-select-text').click()
        self.assertEqual(self.page.locator('#daily-report-preview').evaluate('el=>el.selectionEnd-el.selectionStart'), selected['length'])
        self.assertEqual(self.writes, [])

    def test_dialog_and_editors_stay_within_desktop_tablet_mobile_viewports(self):
        for width in (1440, 768, 390):
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 900})
                dimensions = self.page.locator('#daily-report-dialog').evaluate('''el=>({left:el.getBoundingClientRect().left,right:el.getBoundingClientRect().right,top:el.getBoundingClientRect().top,bottom:el.getBoundingClientRect().bottom,client:el.clientWidth,scroll:el.scrollWidth,viewport:innerWidth,height:innerHeight,page:document.documentElement.scrollWidth})''')
                self.assertGreaterEqual(dimensions['left'], -1)
                self.assertLessEqual(dimensions['right'], width + 1)
                self.assertGreaterEqual(dimensions['top'], -1)
                self.assertLessEqual(dimensions['bottom'], dimensions['height'] + 1)
                self.assertLessEqual(dimensions['scroll'], dimensions['client'] + 2)
                self.assertLessEqual(dimensions['page'], width + 2)
                for selector in ('#daily-report-work', '#daily-report-next', '#daily-report-save', '#daily-report-copy'):
                    box = self.page.locator(selector).bounding_box()
                    self.assertGreater(box['width'], 0)
                    self.assertGreaterEqual(box['x'], dimensions['left'] - 1)
                    self.assertLessEqual(box['x'] + box['width'], dimensions['right'] + 1)

    def test_platform_row_headers_have_readable_text_contrast(self):
        colors = self.page.locator('#daily-report-platforms tbody th').evaluate_all('''cells=>cells.map(cell=>{
            const rgba=value=>(value.match(/[\\d.]+/g)||[]).map(Number);
            let background=null;
            for(let element=cell;element;element=element.parentElement){
                const color=rgba(getComputedStyle(element).backgroundColor);
                if(color.length===3||color[3]===1){background=color.slice(0,3);break;}
            }
            return {text:cell.textContent,foreground:rgba(getComputedStyle(cell).color).slice(0,3),background};
        })''')

        def luminance(rgb):
            linear = [channel / 255 / 12.92 if channel / 255 <= .04045 else
                      ((channel / 255 + .055) / 1.055) ** 2.4 for channel in rgb]
            return sum(channel * weight for channel, weight in zip(linear, (.2126, .7152, .0722)))

        self.assertEqual(len(colors), 2)
        for cell in colors:
            self.assertIsNotNone(cell['background'], 'The report must have an opaque effective background')
            levels = sorted((luminance(cell['foreground']), luminance(cell['background'])))
            contrast = (levels[1] + .05) / (levels[0] + .05)
            self.assertGreaterEqual(contrast, 4.5, f"Platform name {cell['text']} must be readable (contrast {contrast:.2f})")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--screenshot', type=Path)
    options, arguments = parser.parse_known_args()
    SCREENSHOT_PATH = options.screenshot.resolve() if options.screenshot else None
    unittest.main(argv=[sys.argv[0], *arguments], verbosity=2)
