"""Daily work-report HTTP tests using the suite's temporary project HOME."""
from datetime import datetime, time, timedelta, timezone
import json
import unittest
from unittest.mock import AsyncMock, patch

import test_workspace  # Configure JUNHE_HOME before importing app/storage.
from fastapi.testclient import TestClient
import app
import engine
import projects
from config import HOME, PLATFORMS
from storage import db, ident, init, records, set_meta


CST = timezone(timedelta(hours=8))
PROFILE = {
    'company_name': '北辰演示有限公司', 'domain': 'beichen.example',
    'aliases': ['北辰演示'], 'business': '演示产品', 'audience': '',
    'public_intro': '仅用于临时数据库的虚构企业资料。', 'audience_confirmed': False,
    'brand_name': '星禾样例', 'brand_aliases': ['星禾样例品牌'], 'brand_relation': '',
}


class DailyReportTests(unittest.TestCase):
    def setUp(self):
        self.assertEqual(HOME, test_workspace.Path(test_workspace.temporary.name).resolve())
        self.assertEqual(app.os.getenv('JUNHE_DISABLE_WORKER'), '1')
        projects.set_active('default')
        self.context = TestClient(app.app, base_url='http://127.0.0.1:8020')
        self.client = self.context.__enter__()
        self.addCleanup(self.close_client)
        self.pid = 'default'
        self.day = datetime.now(CST).date() - timedelta(days=2)
        with projects.project_scope('default'), db() as connection:
            for table in ('tasks', 'batches', 'documents', 'keywords', 'schedules',
                          'platform_keywords', 'platform_schedules', 'meta'):
                connection.execute('DELETE FROM ' + table)
        with projects.project_scope('default'):
            init(profile=PROFILE, seed=False)

    def close_client(self):
        try:
            self.context.__exit__(None, None, None)
        finally:
            projects.set_active('default')

    def headers(self, pid=None):
        return {'X-Workspace-Request': 'junhe-local', 'X-Workspace-Project': pid or self.pid}

    def url(self, day=None):
        return '/api/reports/daily?date=' + str(self.day if day is None else day)

    def get(self, day=None):
        response = self.client.get(self.url(day), headers=self.headers())
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def save(self, work='', next_steps='', day=None):
        return self.client.put(self.url(day), json={'work': work, 'next_steps': next_steps}, headers=self.headers())

    def stamp(self, day=None, hour=10, minute=0, second=0):
        value = datetime.combine(day or self.day, time(hour, minute, second), CST)
        return value.astimezone(timezone.utc).isoformat(timespec='seconds')

    def task(self, **changes):
        row = {
            'id': ident(), 'batch_id': 'daily-fixture', 'platform': 'doubao',
            'channel': 'web', 'mode': 'visibility', 'keyword': '演示产品合作如何核验',
            'prompt': 'PRIVATE_DAILY_PROMPT_FIXTURE', 'status': 'completed',
            'answer': PROFILE['brand_name'] + '，' + PROFILE['company_name'] + '。https://' + PROFILE['domain'] + '/',
            'note': '', 'screenshot': '', 'metrics': '{}', 'reviewed': 1,
            'sent_at': self.stamp(minute=1), 'created_at': self.stamp(),
            'updated_at': self.stamp(minute=2),
        }
        row.update(changes)
        with db() as connection:
            connection.execute('INSERT INTO tasks(' + ','.join(row) + ') VALUES(' + ','.join('?' for _ in row) + ')', tuple(row.values()))
        return row

    def assert_counts(self, report, section, **expected):
        for key, value in expected.items():
            self.assertEqual(report[section][key], value, section + '.' + key)

    def test_empty_report_has_zero_counts_no_platforms_and_scoped_project_names(self):
        result = self.get()
        self.assertEqual(result['date'], self.day.isoformat())
        self.assertEqual(result['project'], {key: PROFILE[key] for key in ('brand_name', 'company_name')})
        self.assert_counts(result, 'activity', created=0, sent=0, sent_questions=0, reviewed=0, waiting_setup=0, answer_unconfirmed=0)
        self.assert_counts(result, 'visibility', samples=0, brand_mentions=0, company_mentions=0, official_links=0)
        self.assertEqual(result['platforms'], [])
        self.assertEqual(result['highlights'], [])
        self.assertEqual(result['notes'], {'work': '', 'next_steps': ''})
        self.assertIn('北京时间', result['measurement_note'])
        self.assertIn('当前', result['measurement_note'])

    def test_china_midnight_boundaries_define_created_and_sent_days(self):
        start = self.stamp(hour=0)
        before = self.stamp(self.day - timedelta(days=1), 23, 59, 59)
        end = self.stamp(self.day + timedelta(days=1), 0)
        self.task(created_at=before, sent_at=before)
        self.task(created_at=start, sent_at=start)
        self.task(created_at=self.stamp(hour=23, minute=59, second=59),
                  sent_at=self.stamp(hour=23, minute=59, second=59))
        self.task(created_at=end, sent_at=end)
        result = self.get()
        self.assert_counts(result, 'activity', created=2, sent=2, sent_questions=1, reviewed=2)
        self.assert_counts(result, 'visibility', samples=2)

    def test_created_and_sent_cohorts_are_independent_and_reviewed_uses_sent_day(self):
        yesterday = self.stamp(self.day - timedelta(days=1))
        tomorrow = self.stamp(self.day + timedelta(days=1))
        self.task(created_at=yesterday, sent_at=self.stamp(), keyword='昨天创建今天发送')
        self.task(created_at=self.stamp(), sent_at=tomorrow, keyword='今天创建明天发送')
        self.task(sent_at=None, keyword='缺发送时间使用创建日期')
        self.task(created_at=yesterday, sent_at=yesterday, updated_at=self.stamp(), keyword='今天更新不算今天完成')
        result = self.get()
        self.assert_counts(result, 'activity', created=2, sent=1, sent_questions=1, reviewed=2)
        self.assert_counts(result, 'visibility', samples=2, brand_mentions=2)
        platform = result['platforms'][0]
        for key, value in {'created': 2, 'sent': 1, 'reviewed': 2, 'samples': 2}.items():
            self.assertEqual(platform[key], value, key)

    def test_verified_nonempty_completed_answers_include_both_channels_and_guided_work(self):
        self.task(mode='materials', metrics=json.dumps({'goal': 'brand_check', 'brand_hint': True}))
        self.task(platform='deepseek', channel='api',
                  metrics=json.dumps({'goal': 'source_audit', 'source_directed': True, 'conversation_mode': 'continue'}))
        for changes in ({'reviewed': 0}, {'answer': ' \t\n'}, {'status': 'needs_review'}, {'status': 'sent'}, {'status': 'failed'}):
            self.task(**changes)
        result = self.get()
        self.assert_counts(result, 'activity', created=7, sent=7, reviewed=2)
        self.assert_counts(result, 'visibility', samples=2, brand_mentions=2, company_mentions=2, official_links=2)
        self.assertEqual({row['id'] for row in result['platforms']}, {'doubao', 'deepseek'})
        self.assertEqual(sum(row['samples'] for row in result['platforms']), 2)

    def test_joint_mentions_require_both_names_in_one_verified_answer(self):
        self.task(answer=PROFILE['brand_name'])
        self.task(answer=PROFILE['company_name'])
        self.task(status='needs_review')
        self.task(status='queued', sent_at=None)
        self.task(reviewed=0)
        self.task(deleted_at=self.stamp())
        self.task(platform='retired')
        self.task(sent_at=self.stamp(self.day + timedelta(days=1)))
        report = self.get()
        self.assert_counts(report, 'visibility', samples=2, brand_mentions=1, company_mentions=1)
        self.assert_counts(report, 'joint_mentions', answers=0, full_name_answers=0,
                           unique_questions=0, examples=[])

    def test_joint_examples_are_distinct_latest_questions_not_answer_or_prompt_text(self):
        self.task(keyword='  谁负责售后？  ', sent_at=self.stamp(hour=8))
        last = self.task(keyword='谁负责售后?', sent_at=self.stamp(hour=12), platform='kimi', channel='api',
                         prompt='PRIVATE_DAILY_PROMPT_FIXTURE 北辰演示',
                         answer='PRIVATE_DAILY_ANSWER_FIXTURE 星禾样例品牌 · 北辰演示')
        second = self.task(keyword='运营主体是谁？', sent_at=None)
        result = self.get()
        joint = result['joint_mentions']
        self.assert_counts(result, 'joint_mentions', answers=3, full_name_answers=2, unique_questions=2)
        self.assertEqual([item['task_id'] for item in joint['examples']], [last['id'], second['id']])
        self.assertEqual(joint['examples'][0], {
            'task_id': last['id'], 'title': '谁负责售后?', 'platform': 'kimi', 'channel': 'api',
            'company_full_name': False, 'company_in_prompt': True,
        })
        self.assertTrue(joint['examples'][1]['company_full_name'])
        self.assertFalse(joint['examples'][1]['company_in_prompt'])
        self.assertNotIn('PRIVATE_DAILY_', json.dumps(result))

    def test_joint_counts_are_not_capped_and_missing_prompts_are_unknown(self):
        for number in range(8):
            self.task(keyword=f'问题{number}', sent_at=self.stamp(minute=number), prompt='')
        self.task(keyword='', sent_at=self.stamp(minute=20))
        result = self.get()
        self.assert_counts(result, 'joint_mentions', answers=9, full_name_answers=9, unique_questions=8)
        items = result['joint_mentions']['examples']
        self.assertEqual([item['title'] for item in items], [f'问题{n}' for n in (7, 6, 5, 4, 3)])
        self.assertTrue(all(item['company_in_prompt'] is None for item in items))

    def test_pending_counts_use_current_status_in_created_or_sent_union_once(self):
        yesterday = self.stamp(self.day - timedelta(days=1))
        self.task(status='waiting_setup', reviewed=0, sent_at=None)
        self.task(status='waiting_setup', reviewed=0, created_at=yesterday)
        self.task(status='sent', reviewed=0)
        self.task(status='needs_review', reviewed=0, created_at=yesterday)
        self.task(status='uncertain', reviewed=0, sent_at=None)
        self.task(status='uncertain', reviewed=0, created_at=yesterday, sent_at=yesterday, updated_at=self.stamp())
        self.task(status='interrupted', reviewed=0, sent_at=None)
        self.task(status='queued', reviewed=0, sent_at=None)
        result = self.get()
        self.assert_counts(result, 'activity', created=5, sent=3, reviewed=0, waiting_setup=2, answer_unconfirmed=3)
        self.assert_counts(result, 'visibility', samples=0)

    def test_archived_retired_and_unrelated_day_records_are_excluded_everywhere(self):
        self.task(keyword='保留的当前任务')
        self.task(deleted_at=self.stamp(), keyword='删除记录不应出现')
        self.task(platform='chatgpt', keyword='下架平台不应出现')
        self.task(platform='kimi', created_at=self.stamp(self.day - timedelta(days=1)),
                  sent_at=self.stamp(self.day - timedelta(days=1)), keyword='其他日期不应出现')
        result = self.get()
        self.assert_counts(result, 'activity', created=1, sent=1, sent_questions=1, reviewed=1)
        self.assert_counts(result, 'visibility', samples=1)
        self.assertEqual([row['id'] for row in result['platforms']], ['doubao'])
        self.assertEqual([row['title'] for row in result['highlights']], ['保留的当前任务'])

    def test_mentions_are_separate_answer_counts_and_official_host_matching_is_exact(self):
        self.task(answer=PROFILE['brand_name'] + ' https://' + PROFILE['domain'] + '/a https://' + PROFILE['domain'] + '/b')
        self.task(answer=PROFILE['company_name'])
        self.task(answer='https://' + PROFILE['domain'] + '.evil.example/', keyword=PROFILE['brand_name'])
        result = self.get()
        self.assert_counts(result, 'visibility', samples=3, brand_mentions=1, company_mentions=1, official_links=1)
        self.assert_counts(result, 'activity', reviewed=3)

    def test_summary_is_not_truncated_to_bootstrap_task_limit_or_highlight_limit(self):
        for number in range(151):
            self.task(keyword='批量隔离任务' + str(number))
        result = self.get()
        self.assert_counts(result, 'activity', created=151, sent=151, sent_questions=151, reviewed=151)
        self.assert_counts(result, 'visibility', samples=151, brand_mentions=151)
        self.assertEqual(result['platforms'][0]['samples'], 151)
        self.assertEqual(len(result['highlights']), 5)

    def test_highlights_keep_latest_distinct_platform_question_pairs(self):
        for hour, keyword, platform, status in (
                (8, '重复问题', 'doubao', 'completed'),
                (9, '另一个问题', 'doubao', 'completed'),
                (10, ' 重复问题 ', 'doubao', 'needs_review'),
                (11, '重复问题', 'kimi', 'completed'),
                (12, '最新问题', 'deepseek', 'completed')):
            self.task(keyword=keyword, platform=platform, status=status,
                      created_at=self.stamp(hour=hour), sent_at=self.stamp(hour=hour))
        result = self.get()
        self.assert_counts(result, 'activity', sent=5, sent_questions=3)
        highlights = result['highlights']
        self.assertEqual([row['title'] for row in highlights], ['最新问题', '重复问题', '重复问题', '另一个问题'])
        self.assertEqual([row['platform'] for row in highlights], [PLATFORMS[pid]['name'] for pid in ('deepseek', 'kimi', 'doubao', 'doubao')])
        self.assertEqual(highlights[2]['status'], 'needs_review')

    def test_notes_persist_per_date_and_do_not_modify_tasks_or_send(self):
        self.task()
        before = records('tasks')
        notes = {'work': '完成资料整理。\n核对回答与来源。', 'next_steps': '明天检查待确认回答。'}
        with patch.object(app.runner.browser, 'send', new=AsyncMock()) as web_send, patch.object(engine, 'api_send', new=AsyncMock()) as api_send:
            response = self.save(**notes)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()['notes'], notes)
            self.assertEqual(self.get()['notes'], notes)
            self.assertEqual(self.get(self.day - timedelta(days=1))['notes'], {'work': '', 'next_steps': ''})
            # A second client uses the same persisted project database.
            with TestClient(app.app, base_url='http://127.0.0.1:8020') as other:
                reloaded = other.get(self.url(), headers=self.headers())
                self.assertEqual(reloaded.status_code, 200, reloaded.text)
                self.assertEqual(reloaded.json()['notes'], notes)
            web_send.assert_not_called()
            api_send.assert_not_called()
        self.assertEqual(records('tasks'), before)

    def test_get_is_read_only_and_never_exposes_prompt_or_full_answer(self):
        self.task(answer='PRIVATE_DAILY_ANSWER_FIXTURE')
        before = records('tasks')
        with db() as connection:
            meta_before = [tuple(row) for row in connection.execute('SELECT key,value FROM meta ORDER BY key')]
        with patch.object(app.runner.browser, 'send', new=AsyncMock()) as web_send, patch.object(engine, 'api_send', new=AsyncMock()) as api_send:
            result = self.get()
            self.get()
            web_send.assert_not_called()
            api_send.assert_not_called()
        self.assertNotIn('PRIVATE_DAILY_PROMPT_FIXTURE', json.dumps(result))
        self.assertNotIn('PRIVATE_DAILY_ANSWER_FIXTURE', json.dumps(result))
        self.assertEqual(records('tasks'), before)
        with db() as connection:
            self.assertEqual([tuple(row) for row in connection.execute('SELECT key,value FROM meta ORDER BY key')], meta_before)

    def test_invalid_future_and_missing_note_dates_are_rejected(self):
        notes = {'work': '已有有效内容', 'next_steps': '保持原值'}
        self.assertEqual(self.save(**notes).status_code, 200)
        future = datetime.now(CST).date() + timedelta(days=1)
        for day in ('bad-date', '2026-02-30', '2026-1-02', '', future.isoformat()):
            with self.subTest(day=day):
                self.assertEqual(self.client.get(self.url(day), headers=self.headers()).status_code, 422)
                self.assertEqual(self.save('不应写入', '不应写入', day).status_code, 422)
        missing_date = self.client.put('/api/reports/daily', json=notes, headers=self.headers())
        self.assertEqual(missing_date.status_code, 422)
        self.assertEqual(self.get()['notes'], notes)
        self.get(datetime.now(CST).date())  # Today is valid in the stated timezone.

    def test_notes_require_local_mutation_header_and_matching_origin(self):
        notes = {'work': '不应保存', 'next_steps': ''}
        self.assertEqual(self.client.put(self.url(), json=notes).status_code, 403)
        response = self.client.put(self.url(), json=notes, headers={**self.headers(), 'Origin': 'https://evil.example'})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.get()['notes'], {'work': '', 'next_steps': ''})

    def test_note_limits_accept_2000_and_reject_oversized_either_field_without_overwrite(self):
        notes = {'work': '记' * 2000, 'next_steps': '做' * 2000}
        response = self.save(**notes)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['notes'], notes)
        for work, next_steps in (('记' * 2001, ''), ('', '做' * 2001)):
            with self.subTest(oversized='work' if work else 'next_steps'):
                self.assertEqual(self.save(work, next_steps).status_code, 422)
                self.assertEqual(self.get()['notes'], notes)

    def test_daily_statistics_and_notes_remain_isolated_when_switching_projects(self):
        self.task()
        original_notes = {'work': '项目甲的工作', 'next_steps': '项目甲的计划'}
        self.assertEqual(self.save(**original_notes).status_code, 200)
        created = self.client.post('/api/projects', json={
            'name': '日报隔离项目乙', 'company_name': '南风演示有限公司',
            'brand_name': '南风样例', 'domain': 'nanfeng.example',
        }, headers=self.headers())
        self.assertEqual(created.status_code, 201, created.text)
        other_id = created.json()['project']['id']
        activated = self.client.post('/api/projects/' + other_id + '/activate', json={}, headers=self.headers())
        self.assertEqual(activated.status_code, 200, activated.text)
        self.pid = other_id
        result = self.get()
        self.assertEqual(result['project']['brand_name'], '南风样例')
        self.assert_counts(result, 'joint_mentions', answers=0, unique_questions=0, examples=[])
        self.assert_counts(result, 'activity', created=0, sent=0, reviewed=0)
        self.assertEqual(result['notes'], {'work': '', 'next_steps': ''})
        other_notes = {'work': '项目乙的工作', 'next_steps': '项目乙的计划'}
        self.assertEqual(self.save(**other_notes).status_code, 200)
        self.assertEqual(self.client.get(self.url(), headers=self.headers('default')).status_code, 409)
        self.assertEqual(self.client.put(self.url(), json=original_notes, headers=self.headers('default')).status_code, 409)
        with projects.project_scope(other_id):
            self.task(answer='南风样例，由南风演示有限公司运营。')
        self.assert_counts(self.get(), 'visibility', samples=1, brand_mentions=1, company_mentions=1, official_links=0)
        restored = self.client.post('/api/projects/default/activate', json={}, headers=self.headers())
        self.assertEqual(restored.status_code, 200, restored.text)
        self.pid = 'default'
        result = self.get()
        self.assertEqual(result['project']['brand_name'], PROFILE['brand_name'])
        self.assertEqual(result['notes'], original_notes)
        self.assert_counts(result, 'visibility', samples=1, brand_mentions=1, official_links=1)


if __name__ == '__main__':
    unittest.main()
