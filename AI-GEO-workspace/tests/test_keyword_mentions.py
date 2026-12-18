"""Keyword mentions and exports against isolated project databases."""

import codecs
import csv
import io
import unittest
from datetime import datetime, time, timedelta, timezone
from unittest.mock import patch

import test_workspace  # Set a temporary JUNHE_HOME before app imports.
from fastapi.testclient import TestClient

import app
from insights import CST
from projects import new_project, project_scope
from storage import db, ident, now

REPORT_URL = '/api/keyword-mentions'
TERMS_URL = REPORT_URL + '/terms'
PROMPTS_URL = REPORT_URL + '/prompts'
EXPORT_URL = '/api/export/keyword-mentions.csv'
PROFILE = {
    'company_name': '星河样例公司',
    'aliases': ['星河公司'],
    'brand_name': '明·川',
    'brand_aliases': ['明川', '川系列'],
    'business': '饮品研发',
}


class KeywordMentionTests(unittest.TestCase):
    def setUp(self):
        self.pid = new_project('关键词汇总测试', PROFILE)['id']
        self.client = TestClient(app.app, base_url='http://127.0.0.1:8020')
        self.addCleanup(self.client.close)
        active = patch.object(app, 'active_project_id', self.pid)
        active.start()
        self.addCleanup(active.stop)
        self.headers = {'X-Workspace-Project': self.pid, 'X-Workspace-Request': 'junhe-local'}

    def task(self, answer, **changes):
        stamp = now()
        row = {
            'id': ident(), 'batch_id': 'keyword-mention-fixture', 'platform': 'doubao',
            'channel': 'web', 'mode': 'visibility', 'keyword': '只在问题出现',
            'prompt': '只在提示出现', 'status': 'completed', 'answer': answer,
            'reviewed': 1, 'sent_at': stamp, 'created_at': stamp, 'updated_at': stamp,
        }
        row.update(changes)
        with project_scope(self.pid), db() as conn:
            conn.execute(
                f"INSERT INTO tasks({','.join(row)}) VALUES({','.join('?' for _ in row)})",
                tuple(row.values()),
            )

        return row['id']

    def report(self, **params):
        result = self.client.get(REPORT_URL, headers=self.headers, params=params)
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    def save(self, terms):
        return self.client.put(TERMS_URL, headers=self.headers, json={'terms': terms})

    def test_checked_answer_count_and_format_equivalent_mentions(self):
        self.assertEqual(self.save(['只在问题出现', '只在提示出现', '核对词']).status_code, 200)
        self.task('**明 川** 重复提及明川，饮品研发')
        self.task('明川与星河公司，也提及核对词', platform='deepseek', channel='api')
        self.task('其余资料')
        self.task('   ')
        self.task('明川', reviewed=0)
        self.task('明川', status='running')
        self.task('明川', deleted_at=now())
        self.task('明川', platform='retired')
        result = self.report(days=0)
        self.assertEqual(result['samples'], 3)
        self.assertEqual(result['terms']['defaults'], ['明·川', '川系列', '星河样例公司', '星河公司', '饮品研发'])
        items = {item['term']: item for item in result['items']}
        self.assertEqual(set(items), {'明·川', '星河公司', '饮品研发', '核对词'})
        self.assertEqual(result['items'][0]['term'], '明·川')
        self.assertEqual(items['明·川']['mentions'], 2)
        self.assertEqual(
            [(p['id'], p['mentions']) for p in items['明·川']['platforms']],
            [('doubao', 1), ('deepseek', 1)],
        )
        selected = self.report(days=0, platform='deepseek')
        self.assertEqual(selected['samples'], 1)
        self.assertEqual({item['term'] for item in selected['items']}, {'明·川', '星河公司', '核对词'})

    def test_ascii_keywords_match_tokens_while_chinese_keywords_match_text(self):
        self.assertEqual(self.save(['AI', '茶']).status_code, 200)
        self.task('The team said they will claim the result.')
        self.task('中文里的 **ai** 和 `AI` 都指同一个监测词。')
        self.task('词组如AI工具和茶饮。', platform='deepseek')
        report = self.report()
        counts = {item['term']: item['mentions'] for item in report['items']}
        self.assertEqual(report['samples'], 3)
        self.assertEqual(counts, {'AI': 2, '茶': 1})

    def test_beijing_date_boundary_and_all_time(self):
        first_day = datetime.now(CST).date() - timedelta(days=6)
        first = datetime.combine(first_day, time.min, tzinfo=CST).astimezone(timezone.utc)
        earlier = (first - timedelta(seconds=1)).isoformat()
        boundary = first.isoformat()
        self.task('明川', sent_at=earlier, created_at=earlier)
        self.task('明川', sent_at=boundary, created_at=earlier)
        self.task('明川', sent_at=None, created_at=boundary)
        self.assertEqual(self.report(days=7)['samples'], 2)
        self.assertEqual(self.report(days=0)['samples'], 3)
        for params in ({'days': 8}, {'platform': 'retired'}):
            self.assertEqual(self.client.get(REPORT_URL, headers=self.headers, params=params).status_code, 422)
            self.assertEqual(self.client.get(EXPORT_URL, headers=self.headers, params=params).status_code, 422)

    def test_daily_report_and_csv_use_the_same_beijing_day_and_reviewed_samples(self):
        day = '2026-11-04'
        previous = '2026-11-03T15:59:59+00:00'
        first = '2026-11-03T16:00:00Z'
        last = '2026-11-04T23:59:59+08:00'
        following = '2026-11-04T16:00:00+00:00'
        self.task('明川', sent_at=previous, created_at=previous)
        self.task('明川被提及明川', sent_at=first, created_at=previous)
        self.task('未提及的样本', sent_at=last)
        self.task('明川', sent_at=None, created_at=first, platform='deepseek')
        self.task('明川', sent_at=following, created_at=first)
        self.task('明川', sent_at=first, status='needs_review', reviewed=0)
        params = {'date': day, 'days': 0, 'platform': 'doubao'}

        result = self.report(**params)
        self.assertEqual(result['date'], day)
        self.assertEqual(result['samples'], 2)
        self.assertEqual([(item['term'], item['mentions']) for item in result['items']], [('明·川', 1)])
        self.assertEqual(self.report(date=day)['samples'], 3)
        export = self.client.get(EXPORT_URL, params={**params, 'project': self.pid})
        self.assertEqual(export.status_code, 200, export.text)
        rows = list(csv.reader(io.StringIO(export.content.decode('utf-8-sig'))))
        self.assertEqual(rows[1], ['明·川', '1', '2', '50.0%', day, '1'])

    def test_daily_prompt_list_includes_unsent_tasks_and_pages_without_exposing_full_text(self):
        day = '2026-11-04'
        previous = '2026-11-03T15:59:59+00:00'
        boundary = '2026-11-03T16:00:00+00:00'
        following = '2026-11-04T16:00:00+00:00'
        sent = self.task('明川', keyword='已发送问题', sent_at=boundary, created_at=previous)
        queued = self.task('', keyword='待发送问题', platform='deepseek', status='queued',
                           reviewed=0, sent_at=None, created_at='2026-11-04T10:00:00+08:00')
        self.task('明川', sent_at=previous, created_at=previous)
        self.task('明川', sent_at=following, created_at=boundary)
        self.task('明川', sent_at=boundary, deleted_at=boundary)

        response = self.client.get(PROMPTS_URL, headers=self.headers, params={'date': day, 'page_size': 1})
        self.assertEqual(response.status_code, 200, response.text)
        first = response.json()
        self.assertEqual((first['total'], first['page'], first['pages']), (2, 1, 2))
        self.assertEqual(first['items'], [{
            'id': queued, 'keyword': '待发送问题', 'platform': 'deepseek', 'platform_name': 'DeepSeek',
            'at': '2026-11-04T10:00:00+08:00', 'status': 'queued', 'sent': False,
        }])
        second = self.client.get(PROMPTS_URL, headers=self.headers,
                                 params={'date': day, 'page_size': 1, 'page': 99}).json()
        self.assertEqual(second['page'], 2)
        self.assertEqual(second['items'][0]['id'], sent)
        self.assertTrue(second['items'][0]['sent'])
        self.assertEqual(second['items'][0]['at'], '2026-11-04T00:00:00+08:00')
        filtered = self.client.get(PROMPTS_URL, headers=self.headers,
                                   params={'date': day, 'platform': 'doubao'}).json()
        self.assertEqual(filtered['total'], 1)
        self.assertEqual(filtered['items'][0]['id'], sent)

        other = new_project('没有提示词的项目', PROFILE)['id']
        with patch.object(app, 'active_project_id', other):
            result = self.client.get(PROMPTS_URL, headers={'X-Workspace-Project': other}, params={'date': day})
            self.assertEqual(result.json()['items'], [])
            stale = self.client.get(PROMPTS_URL, headers=self.headers, params={'date': day})
            self.assertEqual(stale.status_code, 409)

    def test_daily_endpoints_validate_exact_dates_and_platforms(self):
        for endpoint in (REPORT_URL, EXPORT_URL, PROMPTS_URL):
            for params in ({'date': '20261104'}, {'date': '2026-02-30'},
                           {'date': '2026-11-04', 'platform': 'retired'}):
                with self.subTest(endpoint=endpoint, params=params):
                    result = self.client.get(endpoint, headers=self.headers, params=params)
                    self.assertEqual(result.status_code, 422, result.text)
        response = self.client.get(PROMPTS_URL, headers=self.headers)
        self.assertEqual(response.status_code, 422, response.text)

    def test_csv_has_the_same_scope_and_counts_with_formula_like_terms_safe(self):
        self.assertEqual(self.save(['=1+1']).status_code, 200)
        self.task('例子 =1+1 与明川')
        self.task('未提及的样本')
        self.task('其余平台提及明川', platform='deepseek')
        params = {'days': 30, 'platform': 'doubao'}
        result = self.report(**params)
        self.assertEqual(result['samples'], 2)
        self.assertEqual({item['term'] for item in result['items']}, {'=1+1', '明·川'})
        export = self.client.get(EXPORT_URL, params={**params, 'project': self.pid})
        self.assertEqual(export.status_code, 200, export.text)
        self.assertTrue(export.content.startswith(codecs.BOM_UTF8))
        self.assertIn('attachment;', export.headers['Content-Disposition'])
        lines = list(csv.reader(io.StringIO(export.content.decode('utf-8-sig'))))
        self.assertEqual(lines[0], ['关键词', '提及回答数', '已核对回答数', '提及占比', '时间范围', '豆包'])
        safe_terms = {'=1+1': "'=1+1", '明·川': '明·川'}
        expected_counts = [(safe_terms[item['term']], item['mentions'], result['samples'], item['platforms'][0]['mentions'])
                           for item in result['items']]
        self.assertEqual([(line[0], int(line[1]), int(line[2]), int(line[5])) for line in lines[1:]], expected_counts)
        self.assertTrue(all(line[3] == '50.0%' for line in lines[1:]))

    def test_custom_terms_validate_atomically_and_are_project_scoped(self):
        result = self.save([' 酸奶 ', '酸 奶', '茶'])
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()['terms'], ['酸奶', '茶'])
        self.assertEqual(self.report()['terms']['custom'], ['酸奶', '茶'])
        for invalid in (['字' * 41], [''], ['两\n行'], ['=+'], [f'词{i}' for i in range(51)]):
            self.assertEqual(self.save(invalid).status_code, 422)
        self.assertEqual(self.report()['terms']['custom'], ['酸奶', '茶'])
        other = new_project('另一个关键词项目', PROFILE)['id']
        with patch.object(app, 'active_project_id', other):
            report = self.client.get(REPORT_URL, headers={'X-Workspace-Project': other})
            self.assertEqual(report.status_code, 200, report.text)
            self.assertEqual(report.json()['terms']['custom'], [])
            self.assertEqual(self.client.get(EXPORT_URL, params={'project': self.pid}).status_code, 409)
        self.assertEqual(self.save([]).json()['terms'], [])
        self.assertEqual(self.report()['terms']['custom'], [])


if __name__ == '__main__':
    unittest.main()

