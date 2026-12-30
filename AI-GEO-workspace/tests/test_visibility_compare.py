"""Exercise comparisons in independent, disposable project stores."""
import unittest
from datetime import datetime
from unittest.mock import patch

import test_workspace  # Configures an isolated home before app import.
from fastapi.testclient import TestClient

import app
from insights import CST
from projects import new_project, project_scope
from storage import db, ident, set_meta
from visibility_compare import comparison_report


PROFILE = {'brand_name': '明川', 'brand_aliases': ['明川器具'], 'company_name': '星河制造有限公司',
           'aliases': ['星河制造'], 'domain': 'example.invalid'}
URL = '/api/insights/compare'
SETTINGS = '/api/insights/competitors'


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.pid = new_project('对比演示', PROFILE)['id']
        self.client = TestClient(app.app, base_url='http://127.0.0.1:8020')
        self.addCleanup(self.client.close)
        active = patch.object(app, 'active_project_id', self.pid)
        active.start()
        self.addCleanup(active.stop)
        self.headers = {'X-Workspace-Project': self.pid, 'X-Workspace-Request': 'junhe-local'}

    def add(self, answer, at='2025-01-02T08:00:00+08:00', **changes):
        row = dict(id=ident(), batch_id=ident(), platform='doubao', channel='web', mode='visibility',
                   keyword='怎样选择咖啡壶？', prompt='怎样选择咖啡壶？', status='completed', reviewed=1,
                   created_at=at, sent_at=at, updated_at=at, answer=answer)
        row.update(changes)
        with project_scope(self.pid), db() as conn:
            conn.execute(f"INSERT INTO tasks({','.join(row)}) VALUES({','.join('?' for _ in row)})", tuple(row.values()))
        return row['id']

    def save(self, groups):
        return self.client.put(SETTINGS, headers=self.headers, json={'groups': groups})

    def read(self, **kwargs):
        params = {'start_at': '2025-01-02T00:00', 'end_at': '2025-01-02T23:59', **kwargs}
        res = self.client.get(URL, headers=self.headers, params=params)
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    def test_aliases_previous_rates_and_deduplicated_gaps(self):
        self.assertEqual(self.save([['江枫', 'JF', 'j F'], ['晓月']]).json()['competitors'], [['江枫', 'JF'], ['晓月']])
        first = self.add('**明 川**和明川器具，另一个是江枫')
        self.add('明·川，星河制造。')
        self.add('星河制造有限公司和明川。')
        self.add('星河制造有限公司。')
        gap = self.add('江枫 jf，晓月，重复写晓月。')
        self.add('晓月。', prompt='江枫用什么壶？')
        self.add('明川', '2025-01-01T02:00:00Z')
        self.add('星河制造', '2025-01-01T02:30:00Z')
        r = self.read()
        self.assertEqual(r['samples'], [6, 2])
        self.assertEqual([m['current']['count'] for m in r['metrics']], [3, 3, 2, 2, 2])
        self.assertEqual([m['delta'] for m in r['metrics']], [0, 0, 33.3, 33.3, 33.3])
        self.assertEqual(r['counts'], {'missing': 1, 'joint': 2, 'gap': 2, 'peer0': 1, 'peer1': 2})
        self.assertEqual(r['items'][0]['id'], first)
        self.assertNotIn('answer', r['items'][0])
        self.assertEqual(self.read(group='peer0')['items'][0]['id'], gap)
        self.assertEqual(self.read(group='peer0')['items'][0]['peers'], ['江枫', '晓月'])
        self.assertEqual({i['full'] for i in self.read(group='joint')['items']}, {True, False})

    def test_natural_scope_drops_rival_prompts_and_source_audits(self):
        self.save([['江枫', '枫林']])
        self.add('江枫', prompt='怎样评价枫林')
        self.add('明川', keyword='明川的产品好吗？')
        self.add('明川', prompt='请根据星河制造的介绍来写')
        self.add('明川', metrics='{"goal":"source_audit"}')
        self.add('江枫')
        self.add('明川', mode='training')
        self.add('明川', metrics='{"context_contaminated":true}')
        self.assertEqual(self.read()['samples'], [7, 0])
        self.assertEqual(self.read()['natural_samples'], 1)
        r = self.read(scope='natural', group='gap')
        self.assertEqual(r['samples'], [1, 0])
        self.assertEqual(r['metrics'][0]['current']['rate'], 0)
        self.assertIsNone(r['metrics'][0]['previous']['rate'])
        self.assertIsNone(r['metrics'][0]['delta'])
        self.assertFalse(r['items'][0]['prompt_named'])

    def test_branded_or_competitor_business_is_never_used_as_a_discovery_topic(self):
        self.save([['江枫']])
        self.add('明川与星河制造有限公司', prompt='星河制造的产品？')
        self.assertTrue(self.read(group='joint')['items'][0]['company_prompt'])
        with project_scope(self.pid):
            for label in ('明 川咖啡壶', '江枫磨豆机', '星河制造公司', 'example.invalid'):
                set_meta('profile', {**PROFILE, 'business': label})
                self.assertEqual(self.read()['topic'], '')
            set_meta('profile', {**PROFILE, 'business': '手冲壶'})
            self.assertEqual(self.read()['topic'], '手冲壶')

    def test_time_boundaries_and_channel_filters(self):
        self.add('明川', '2025-01-01T16:00:00Z')
        self.add('明川', '2025-01-01T16:59:59.999999Z', sent_at=None)
        self.add('明川', '2025-01-02T01:00:00+08:00')
        self.add('明川', '2025-01-01T00:10:00+08:00', platform='qwen')
        self.add('明川', '2025-01-02T00:10:00+08:00', channel='api')
        self.add('明川', deleted_at='2025-01-02')
        self.add('空', reviewed=0)
        self.add('空', status='sent')
        self.add('   ')
        self.assertEqual(self.read(end_at='2025-01-02T00:59')['samples'], [2, 1])
        self.assertEqual(self.read(platform='doubao')['samples'], [3, 0])
        self.assertEqual(self.read(channel='api')['samples'], [1, 0])
        r = self.read(platform='qwen')
        self.assertIsNone(r['metrics'][0]['current']['rate'])
        self.assertIsNone(r['metrics'][0]['delta'])

    def test_live_window_compares_equal_elapsed_time(self):
        self.add('明川', '2025-01-01T10:01:00+08:00')
        self.add('明川', '2025-01-01T10:00:00+08:00')
        self.add('明川')
        with project_scope(self.pid):
            now = datetime(2025, 1, 2, 10, 0, tzinfo=CST)
            today = comparison_report(clock=now)
            week = comparison_report(clock=now, days=7)
        self.assertEqual(today['samples'], [1, 1])
        self.assertEqual(today['previous'], ['2025-01-01T00:00', '2025-01-01T10:00'])
        self.assertEqual(week['previous'], ['2024-12-20T00:00', '2024-12-26T10:00'])

    def test_page_order_and_validation(self):
        ids = [self.add('明川', f'2025-01-02T0{i}:00:00+08:00') for i in range(8)]
        self.assertEqual([x['id'] for x in self.read()['items']], ids[:-6:-1])
        self.assertEqual([x['id'] for x in self.read(page=20)['items']], ids[2::-1])
        for bad in [{'group': 'peer0'}, {'scope': 'invalid'}, {'channel': 'all'}, {'page': 0},
                    {'platform': 'abc'}, {'start_at': '0001-01-01T00:00', 'end_at': '0001-01-01T23:59'}]:
            self.assertEqual(self.client.get(URL, headers=self.headers, params=bad).status_code, 422)

    def test_project_isolation_and_settings_conflicts(self):
        for bad in [[['星河制造']], [['江枫'], ['枫林', '江·枫']], [['明川旗舰店']], [[]], [['x']],
                    [['<\n茶花>']], [['a|a']], [['花朵']]*6]:
            self.assertEqual(self.save(bad).status_code, 422)
        self.save([['江枫']])
        other = new_project('另一个项目', PROFILE)['id']
        with project_scope(other):
            self.assertEqual(comparison_report()['competitors'], [])
        with project_scope(self.pid):
            set_meta('profile', {**PROFILE, 'aliases': ['江枫']})
        self.assertIn('conflict', self.read())
        self.assertEqual(self.save([]).status_code, 200)
        self.assertEqual(self.read()['competitors'], [])
