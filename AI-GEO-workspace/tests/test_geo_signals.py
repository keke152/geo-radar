"""The editorial page must agree with the measurement dashboard."""

from datetime import date
import json
import unittest

from geo_signals import MAX_QUESTIONS, build_signals
from insights import build_insights

TODAY = date(2026, 12, 15)
PROFILE = {'brand_name': '星月', 'brand_aliases': ['星光系列'],
           'company_name': '明川科技', 'domain': 'www.example.org'}


def task(tid, **overrides):
    return {
        'id': tid, 'platform': 'doubao', 'mode': 'visibility', 'channel': 'web',
        'keyword': '如何安排门店交接？', 'status': 'completed', 'reviewed': 1,
        'answer': '内部测试回答正文', 'metrics': '{}',
        'created_at': '2026-12-14T16:00:00Z', **overrides,
    }


def signals(tasks, days=1, profile=PROFILE):
    return build_signals(tasks, profile, days=days, today=TODAY)


class GeoSignalsTests(unittest.TestCase):
    def test_natural_and_directed_counts_match_insights(self):
        rows = [
            task('plain'),
            task('name', answer='**星 光系列** https://example.org/article'),
            task('brand', keyword='星月怎么用？', answer='星月'),
            task('company', keyword='明川科技怎么联系？'),
            task('source', metrics='{"goal":"source_audit"}', answer='https://www.example.org/'),
            task('branded', metrics={'goal': 'brand_check'}),
            task('materials', mode='materials', answer='星月'),
            task('continued', metrics={'conversation_mode': 'continue'}),
            task('context', metrics={'context_contaminated': True, 'source_directed': True}),
        ]
        result = signals(rows)
        natural = build_insights(rows, PROFILE, days=1, today=TODAY)['totals']
        reviewed = build_insights(rows, PROFILE, days=1, today=TODAY, scope='all')['totals']
        self.assertEqual(result['reviewed'], reviewed['samples'])
        self.assertEqual(result['natural'], natural['samples'])
        self.assertEqual(result['mentions'], natural['brand_mentions'])
        self.assertEqual(result['official_links'], natural['official_links'])
        self.assertEqual((result['reviewed'], result['natural'], result['directed_samples']), (9, 2, 4))
        self.assertEqual((result['directed_mentions'], result['directed_official_links']), (1, 1))
        self.assertEqual({r['kind'] for r in result['directed']}, {'branded', 'mixed'})
        self.assertEqual(result['opportunities'][0]['kind'], 'natural')
        self.assertNotIn('内部测试回答正文', json.dumps(result, ensure_ascii=False))

    def test_ignores_unreliable_samples_in_both_groups(self):
        invalid = [
            {'status': 'sent'}, {'status': 'needs_review'}, {'reviewed': 0},
            {'answer': '   '}, {'platform': 'retired'}, {'channel': 'api'},
            {'deleted_at': '2026-12-15'}, {'sent_at': 'invalid'}, {'created_at': None},
        ]
        for kind in ({}, {'goal': 'source_audit'}, {'brand_hint': True}):
            with self.subTest(kind=kind):
                rows = [task(str(i), metrics=kind, **changes) for i, changes in enumerate(invalid)]
                self.assertEqual(signals(rows), signals([]))

    def test_beijing_window_uses_sent_time_first(self):
        rows = [
            task('before', sent_at='2026-12-13T15:59:59Z'),
            task('first', sent_at='2026-12-13T16:00:00Z'),
            task('last', sent_at=None, created_at='2026-12-15T15:59:59Z'),
            task('after', sent_at='2026-12-15T16:00:00Z'),
        ]
        result = signals(iter(rows), days=2)
        self.assertEqual((result['start_date'], result['end_date']), ('2026-12-14', '2026-12-15'))
        self.assertEqual(result['natural'], 2)
        self.assertEqual(result['opportunities'][0]['task_id'], 'last')
        for days in [0, -1, 367, 1.5, True]:
            with self.assertRaises(ValueError):
                signals([], days)

    def test_detail_uses_latest_missing_example_and_platform_names_are_distinct(self):
        rows = [
            task('old', platform='qwen'),
            task('gap', keyword='  如何安排门店交接？ ', platform='deepseek', sent_at='2026-12-15T08:00:00+08:00'),
            task('newest', platform='qwen', answer='星月 https://example.org/', sent_at='2026-12-15T09:00:00+08:00'),
            task('no-link', keyword='入库怎么办？', answer='星月 https://example.org.fake/'),
            task('both', keyword='如何申请？', answer='星月 https://example.org/'),
        ]
        result = signals(rows)
        self.assertEqual(result['opportunity_count'], 2)
        first, second = result['opportunities']
        self.assertEqual((first['samples'], first['mentions'], first['official_links']), (3, 1, 1))
        self.assertEqual((first['task_id'], first['platform']), ('gap', 'deepseek'))
        self.assertEqual(first['platforms'], ['DeepSeek', '千问'])
        self.assertEqual(first['reason'], '仅部分回答提及品牌')
        self.assertEqual(second['reason'], '未见官网链接')
        self.assertEqual(signals(list(reversed(rows))), result)

    def test_unspecified_profile_fields_do_not_create_gaps(self):
        self.assertEqual(signals([task('1')], profile=dict(PROFILE, brand_name='', brand_aliases=[],
                                                            domain=''))['opportunities'], [])
        self.assertEqual(signals([task('2', answer='星月')], profile=dict(PROFILE, domain=''))['opportunities'], [])

    def test_display_limit_does_not_cap_counts_or_mix_identical_questions(self):
        count = MAX_QUESTIONS + 2
        rows = []
        for i in range(count):
            rows.append(task(f'n{i}', keyword=f'问题 {i}'))
            rows.append(task(f'd{i}', keyword=f'问题 {i}', metrics={'source_directed': True}))
        result = signals(rows)
        self.assertEqual((result['opportunity_count'], result['directed_count']), (count, count))
        self.assertEqual((result['natural'], result['directed_samples']), (count, count))
        for key, expected in [('opportunities', 'natural'), ('directed', 'source_directed')]:
            self.assertEqual(len(result[key]), MAX_QUESTIONS)
            self.assertTrue(all(row['samples'] == 1 and row['kind'] == expected for row in result[key]))
