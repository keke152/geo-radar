"""Daily question rotation through the scheduler and API in disposable projects."""
import asyncio
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
from threading import Barrier
import unittest
from unittest.mock import AsyncMock, patch

import test_workspace  # Set isolated defaults before importing the application.
from fastapi.testclient import TestClient
import app
from browser_bridge import BrowserBridge
from config import DEFAULT_SETTINGS
import engine
import platform_planner as planner
import projects
from storage import db, ident, init, records, set_meta


HEADERS = {'X-Workspace-Request': 'junhe-local'}
SCHEDULES = '/api/platform-schedules'
TOPIC = '便携咖啡器具选购'
START = datetime(2026, 11, 27, 1, 30, tzinfo=timezone.utc)


def sample_questions(counts):
    return [
        {'platform': platform, 'text': f'{platform} 手写示例问题 {index}', 'goal': 'source_audit'}
        for platform, count in counts.items()
        for index in range(count)
    ]


def question_keys(tasks):
    return {(task['platform'], planner.normalize(task['keyword'])) for task in tasks}


class RotatingScheduleTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix='geo-radar-rotating-schedule-tests-')
        self.addCleanup(directory.cleanup)
        home = Path(directory.name).resolve()
        home_patch = patch.object(projects, 'HOME', home)
        home_patch.start()
        self.addCleanup(home_patch.stop)
        self.assertEqual(projects.project_home(), home)

        # Fail immediately if either provider path is ever called.
        for owner, attr in ((BrowserBridge, 'send'), (engine, 'api_send')):
            guard = patch.object(owner, attr, new_callable=AsyncMock,
                                 side_effect=AssertionError('Rotation must not call providers'))
            send = guard.start()
            self.addCleanup(guard.stop)
            self.addCleanup(send.assert_not_called)

        context = TestClient(app.app, base_url='http://127.0.0.1:8020')
        self.client = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        set_meta('profile', {**projects.blank_profile(), 'company_name': '离线示例企业',
                             'brand_name': '离线示例品牌', 'domain': 'fixture.example',
                             'business': TOPIC})
        self.runner = engine.Runner()

    def save(self, questions, *, rotate=False, **changes):
        payload = {'time': '09:00', 'items': questions, 'enabled': True, **changes}
        if rotate:
            payload['rotation'] = {'topic': TOPIC, 'goal': 'source_audit'}
        response = self.client.post(SCHEDULES, headers=HEADERS, json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()['id']

    def plan(self, sid):
        response = self.client.get(SCHEDULES)
        self.assertEqual(response.status_code, 200, response.text)
        return next(plan for plan in response.json()['items'] if plan['id'] == sid)

    def tick(self, instant=START, *, concurrent=False):
        stamp = instant.isoformat(timespec='seconds')
        with patch.object(engine, 'datetime') as clock, patch.object(engine, 'now', return_value=stamp):
            clock.now.return_value = instant.astimezone(planner.CST)
            if concurrent:
                gate = Barrier(2)

                def enqueue():
                    gate.wait(timeout=5)
                    asyncio.run(self.runner.schedule_tick())

                with ThreadPoolExecutor(max_workers=2) as pool:
                    runs = [pool.submit(enqueue) for _ in range(2)]
                    for run in runs:
                        run.result(timeout=15)
            else:
                asyncio.run(self.runner.schedule_tick())

    def batch_tasks(self, sid, day):
        key = f'platform-schedule:{sid}:{day}'
        with db() as connection:
            return [dict(task) for task in connection.execute(
                'SELECT tasks.* FROM tasks JOIN batches ON tasks.batch_id = batches.id '
                'WHERE request_key=? ORDER BY tasks.rowid', (key,))]

    def test_continue_waiting_only_untouched_same_day_same_platform(self):
        import os
        from storage import get_meta
        now = datetime.now(planner.CST).replace(hour=11,minute=0)
        day = now.date().isoformat()
        sid = self.save(sample_questions({'deepseek':4,'qwen':1}), rotate=True)
        self.tick(now)
        rows = self.batch_tasks(sid,day)
        ids = [r['id'] for r in rows if r['platform']=='deepseek']
        with db() as c:
            c.execute("UPDATE tasks SET status='waiting_setup',note='专用窗口未连接。请连接并本人登录后继续此任务。'")
            c.execute("UPDATE tasks SET sent_at=? WHERE id=?",(now.isoformat(),ids[1]))
            c.execute("UPDATE tasks SET metrics=? WHERE id=?",(json.dumps({'execution_error':{}}),ids[2]))
            c.execute("UPDATE tasks SET status='uncertain' WHERE id=?",(ids[3],))
        self.assertEqual(self.plan(sid)['last_progress']['connectable'], {'deepseek':1,'qwen':1})
        url = '/api/platforms/deepseek/resume-schedule/'+sid+'/'+day+'?count='
        set_meta('platform:deepseek', {**get_meta('platform:deepseek'),'channel':'web','ready':True})
        inspection = {'generation_active':False,'composer_editable':True,'composer_empty':False}
        with patch.dict(os.environ, {'GEO_SERVER_MODE':'web'}), patch.object(app.runner.browser, 'current_page', return_value=object()), patch.object(app.runner.browser, 'inspect', return_value=inspection):
            self.assertEqual(self.client.post(url+'1',headers=HEADERS).status_code,409)
            inspection['composer_empty']=True
            self.assertEqual(self.client.post(url+'2',headers=HEADERS).status_code,409)
            response=self.client.post(url+'1',headers=HEADERS)
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(self.client.post(url+'1',headers=HEADERS).status_code,409)
        self.assertEqual([r['id'] for r in self.batch_tasks(sid,day) if r['status']=='queued'],ids[:1])

    def test_new_questions_across_days_preserve_topic_routes_and_counts(self):
        counts = {'deepseek': 30, 'qwen': 3}
        sid = self.save(sample_questions(counts), rotate=True)
        self.assertEqual(self.plan(sid)['rotation']['topic'], TOPIC)
        self.assertEqual(self.plan(sid)['latest_items'], [])
        self.assertEqual(records('tasks'), [])

        self.tick()
        self.tick(START + timedelta(hours=4))
        self.tick(START + timedelta(days=1))
        first = self.batch_tasks(sid, '2026-11-27')
        second = self.batch_tasks(sid, '2026-11-28')
        for rows in (first, second):
            self.assertEqual(Counter(row['platform'] for row in rows), counts)
            self.assertEqual({row['status'] for row in rows}, {'queued'})
            self.assertEqual(len(question_keys(rows)), sum(counts.values()))
            self.assertTrue(all(TOPIC in row['keyword'] for row in rows))
        self.assertTrue(question_keys(first).isdisjoint(question_keys(second)))
        self.assertEqual(len(records('tasks')), 2 * sum(counts.values()))
        self.assertEqual(self.plan(sid)['last_day'], '2026-11-28')
        self.assertCountEqual(
            [(item['platform'], item['text']) for item in self.plan(sid)['latest_items']],
            [(row['platform'], row['keyword']) for row in second],
        )

    def test_company_bank_can_cover_a_month_with_unambiguous_keys(self):
        from schedule_question_bank import brand_source_candidates, brand_source_pattern
        from config import DEFAULT_PROFILE
        from domain import name_present
        keys, texts, sizes = set(), set(), Counter()
        for category, intent, text in brand_source_candidates('益森日纪'):
            self.assertNotIn(intent, keys)
            self.assertNotIn(planner.normalize(text), texts)
            self.assertLessEqual(len(text), 160)
            self.assertFalse(name_present(text, [DEFAULT_PROFILE['company_name'], *DEFAULT_PROFILE['aliases']]))
            if category != 'operator':
                self.assertEqual(brand_source_pattern('brand:' + intent)[0], category)
            keys.add(intent)
            texts.add(planner.normalize(text))
            sizes[category] += 1
        self.assertGreaterEqual(sizes['company'] + sizes['operator'], 30 * 90)
        self.assertGreaterEqual(sizes['brand'], 30 * 60)

    def test_brand_aliases_in_company_field_do_not_exhaust_source_questions(self):
        from config import DEFAULT_PROFILE
        from domain import name_present
        profile = {**DEFAULT_PROFILE, 'aliases': [*DEFAULT_PROFILE['aliases'], '益森日纪', '广微·益森日纪']}
        counts = dict.fromkeys(('doubao', 'deepseek', 'qwen', 'yuanbao', 'zhihu'), 30)
        entries = sample_questions(counts)
        # An old profile can carry brand aliases in both fields. The general bank is spent.
        with patch.object(planner, 'schedule_candidates', return_value=[]):
            rows = planner.generate_schedule_questions('益森日纪', entries, '2027-01-01', profile=profile)
        self.assertEqual(Counter(r['platform'] for r in rows), counts)
        self.assertEqual(len({r['intent_key'] for r in rows}), 150)
        self.assertEqual(len({planner.normalize(r['text']) for r in rows}), 150)
        self.assertEqual(sum(r['category'] in ('operator','company') for r in rows), 90)
        for row in rows:
            self.assertIn('益森日纪', row['text'])
            self.assertFalse(name_present(row['text'], [DEFAULT_PROFILE['company_name'], *DEFAULT_PROFILE['aliases']]))

    def test_company_checks_follow_the_saved_plan_without_leaking_the_answer(self):
        from config import DEFAULT_PROFILE
        from domain import name_present
        set_meta('profile', DEFAULT_PROFILE)
        counts = dict.fromkeys(('doubao', 'deepseek', 'qwen', 'yuanbao', 'zhihu'), 30)
        sid = self.save(sample_questions(counts), rotation={'topic': '益森日纪'})
        seen, used = set(), set()
        for offset in range(2):
            instant = START + timedelta(days=offset)
            preview = planner.preview_next_rotation(sid, current=instant)
            self.assertEqual(preview, planner.preview_next_rotation(sid, current=instant))
            self.tick(instant)
            rows = self.batch_tasks(sid, preview['day'])
            self.assertEqual(preview['items'], [{'platform': r['platform'], 'text': r['keyword']} for r in rows])
            self.assertEqual(Counter(r['platform'] for r in rows), counts)
            focused = Counter()
            for row in rows:
                metrics = json.loads(row['metrics'])
                self.assertEqual(metrics['goal'], 'source_audit')
                self.assertTrue(metrics['brand_hint'])
                self.assertIn('益森日纪', row['keyword'])
                self.assertFalse(name_present(row['prompt'], [DEFAULT_PROFILE['company_name'], *DEFAULT_PROFILE['aliases']]))
                if metrics['schedule_category'] in ('operator', 'company'):
                    focused[row['platform']] += 1
                self.assertNotIn(metrics['schedule_intent'], used)
                self.assertNotIn(planner.normalize(row['keyword']), seen)
                used.add(metrics['schedule_intent'])
                seen.add(planner.normalize(row['keyword']))
            self.assertEqual(focused, dict.fromkeys(counts, 18))

    def test_company_checks_are_scoped_and_respect_history_across_brand_aliases(self):
        from config import DEFAULT_PROFILE
        entries = sample_questions({'doubao': 5})
        def plan(topic, profile=DEFAULT_PROFILE, **kwargs):
            return planner.generate_schedule_questions(topic, entries, '2026-12-20', profile=profile, **kwargs)
        with patch('schedule_question_bank.brand_source_candidates', side_effect=AssertionError):
            plan('益森日纪', {**DEFAULT_PROFILE, 'company_name': '其他公司'})
            plan('益森日纪经销合作')
            plan('其他选题')
            planner.generate_schedule_questions('益生菌食品', [{'platform': 'doubao', 'goal': 'discovery'}],
                                                '2026-12-20', profile=DEFAULT_PROFILE)
        first = plan('益森日纪')
        keys = {r['intent_key'] for r in first}
        again = plan(DEFAULT_PROFILE['brand_name'], used_intents=keys)
        self.assertTrue(keys.isdisjoint(r['intent_key'] for r in again))
        history = [('qwen', r['text'] + '！') for r in first]
        self.assertTrue(keys.isdisjoint(r['intent_key'] for r in plan('益森日纪', history=history)))

    def test_full_daily_plan_rotates_distinct_intents_across_categories_and_platforms(self):
        platforms = ('doubao', 'deepseek', 'qwen', 'yuanbao', 'zhihu')
        counts = dict.fromkeys(platforms, 30)
        sid = self.save(sample_questions(counts), rotate=True)
        self.assertIsNone(self.plan(sid)['last_run_counts'])
        used_intents = set()
        used_text = set()

        for offset in range(2):
            instant = START + timedelta(days=offset)
            self.tick(instant)
            rows = self.batch_tasks(sid, instant.astimezone(planner.CST).date().isoformat())
            self.assertEqual(Counter(row['platform'] for row in rows), counts)
            self.assertEqual(self.plan(sid)['last_run_counts'], {'planned': 150, 'queued': 150})
            progress = self.plan(sid)['last_progress']
            self.assertEqual((progress['total'],progress['sent'],progress['queued']), (150,0,150))
            categories = {platform: Counter() for platform in platforms}
            for row in rows:
                metrics = json.loads(row['metrics'])
                intent = metrics['schedule_intent']
                text = planner.normalize(row['keyword'])
                self.assertNotIn(intent, used_intents)
                self.assertNotIn(text, used_text)
                used_intents.add(intent)
                used_text.add(text)
                categories[row['platform']][metrics['schedule_category']] += 1
            for platform, distribution in categories.items():
                with self.subTest(day=offset, platform=platform):
                    self.assertGreaterEqual(len(distribution), 4)
                    self.assertLess(max(distribution.values()), counts[platform] // 2)

    def test_next_rotation_is_read_only_and_matches_real_dispatch_after_empty_run(self):
        sid = self.save(sample_questions({'doubao': 3, 'qwen': 2}), rotate=True)
        with patch.object(planner, 'schedule_candidates', return_value=()):
            self.tick()
        before = self.plan(sid)
        with patch.object(planner, 'datetime') as clock:
            clock.now.return_value = START.astimezone(planner.CST)
            response = self.client.get(f'{SCHEDULES}/{sid}/next')
            self.assertEqual(response.status_code, 200, response.text)
            preview = response.json()
            self.assertEqual(preview, self.client.get(f'{SCHEDULES}/{sid}/next').json())
        self.assertEqual((preview['day'], preview['planned'], len(preview['items'])), ('2026-11-28', 5, 5))
        self.assertEqual(self.plan(sid), before)
        self.assertEqual(records('tasks'), [])
        self.tick(START + timedelta(days=1))
        self.assertEqual(self.plan(sid)['latest_items'], preview['items'])
        fixed = self.save(sample_questions({'doubao': 1}))
        self.assertEqual(self.client.get(f'{SCHEDULES}/{fixed}/next').status_code, 422)
        self.assertEqual(self.client.get(f'{SCHEDULES}/missing/next').status_code, 404)

    def test_seven_full_source_check_days_after_old_questions_are_exhausted(self):
        from schedule_question_bank import SOURCE_CHECKS, schedule_candidates
        profile = projects.blank_profile()
        counts = dict.fromkeys(('doubao', 'deepseek', 'qwen', 'yuanbao', 'zhihu'), 30)
        entries = sample_questions(counts)
        families = {family for _, family, _, _ in SOURCE_CHECKS}
        seen, used = set(), set()
        for _, intent, text in schedule_candidates(TOPIC, 'source_audit'):
            if intent.split('.')[0] not in families:
                seen.add(planner.normalize(text))
                used.add(planner._schedule_intent_key(TOPIC, intent, profile))
        for offset in range(7):
            day = (START + timedelta(days=offset)).date().isoformat()
            rows = planner.generate_schedule_questions(TOPIC, entries, day, profile=profile, used_intents=used)
            self.assertEqual(Counter(item['platform'] for item in rows), counts)
            for item in rows:
                self.assertNotIn(item['intent_key'], used)
                self.assertNotIn(planner.normalize(item['text']), seen)
                used.add(item['intent_key'])
                seen.add(planner.normalize(item['text']))
        for goal, cooperation in [('discovery', False), ('brand_check', False), ('source_audit', True)]:
            self.assertFalse(any(key.split('.')[0] in families
                                 for _, key, _ in schedule_candidates(TOPIC, goal, cooperation=cooperation)))

    def test_daily_preview_and_validation_respect_goals_without_creating_tasks(self):
        for topic, goal in ((TOPIC, 'discovery'), ('离线示例品牌', 'brand_check'),
                            ('益生菌食品经销合作', 'source_audit')):
            with self.subTest(topic=topic, goal=goal):
                response = self.client.post(SCHEDULES + '/preview', headers=HEADERS, json={
                    'topic': topic, 'platforms': ['doubao', 'qwen'], 'goal': goal,
                    'count_per_platform': 8, 'cadence': 'rotation',
                })
                self.assertEqual(response.status_code, 200, response.text)
                items = response.json()['items']
                self.assertEqual(Counter(item['platform'] for item in items), {'doubao': 8, 'qwen': 8})
                self.assertEqual({item['goal'] for item in items}, {goal})
                self.assertTrue(all(topic in item['text'] for item in items))
                self.assertEqual(len({planner.normalize(item['text']) for item in items}), 16)
                if goal == 'discovery':
                    self.assertTrue(all('离线示例品牌' not in item['prompt'] for item in items))
        self.assertEqual(records('tasks'), [])

    def test_intent_variants_are_skipped_and_partial_or_empty_runs_mark_the_day(self):
        sid = self.save(sample_questions({'doubao': 2, 'deepseek': 1}), rotate=True)
        set_meta('settings', {**DEFAULT_SETTINGS, 'daily_limit': 2})
        variants = (
            ('storage', 'store-away', f'出门带着{TOPIC}时怎么保存？'),
            ('storage', 'store-away', f'把{TOPIC}带到外面的话，路上怎么存放？'),
            ('service', 'repair-contact', f'{TOPIC}坏了要找谁维修？'),
        )
        with patch.object(planner, 'schedule_candidates', return_value=variants):
            self.tick(concurrent=True)
            first = self.batch_tasks(sid, '2026-11-27')
            self.assertEqual(len(first), 2)
            self.assertEqual(len({json.loads(row['metrics'])['schedule_intent'] for row in first}), 2)
            self.assertEqual(self.plan(sid)['last_run_counts'], {'planned': 3, 'queued': 2})

            set_meta('settings', {**DEFAULT_SETTINGS, 'daily_limit': 1})
            next_day = START + timedelta(days=1)
            self.tick(next_day, concurrent=True)
            summary = self.plan(sid)
            self.assertEqual(summary['last_day'], '2026-11-28')
            self.assertEqual(summary['last_run_counts'], {'planned': 3, 'queued': 0})
            self.assertEqual(summary['latest_items'], [])
            self.assertEqual(self.batch_tasks(sid, '2026-11-28'), [])
            self.assertEqual(len(records('tasks')), 2)
            self.tick(next_day + timedelta(hours=1))
            self.assertEqual(self.plan(sid)['last_run_counts'], summary['last_run_counts'])
            self.assertEqual(len(records('tasks')), 2)

    def test_legacy_question_with_followup_reserves_the_angle_across_platforms(self):
        cooperation = '便携咖啡器具经销合作'
        cases = (
            (TOPIC, '使用搭配', 'use.compatibility', planner.SCHEDULE_TEMPLATES['doubao']['source_audit'],
             f'{TOPIC}搭配使用时，原说明列了哪些注意事项？'),
            (cooperation, '首次进货量', 'cost.first-order', planner._cooperation_template('doubao', 'source_audit'),
             f'{cooperation}首单至少要进多少货？'),
        )
        for index, (topic, angle, intent, template, paraphrase) in enumerate(cases):
            with self.subTest(topic=topic):
                sid = self.save(sample_questions({'deepseek': 2}),
                                rotation={'topic': topic, 'goal': 'source_audit'})
                old_question = template.format(topic=topic, angle=angle)
                old_question += planner.ROTATION_FOLLOWUPS['source_audit'][0]
                with patch.object(engine, 'now', return_value=(START - timedelta(days=1)).isoformat()):
                    engine.create_targeted_batch([{'platform': 'doubao', 'text': old_question,
                                                   'goal': 'source_audit'}], 'visibility', f'legacy-question-{index}')

                fresh_question = f'哪里能查到{topic}今年有过公开活动？'
                with patch.object(planner, 'schedule_candidates', return_value=(
                    ('usage', intent, paraphrase), ('evidence', 'public-event', fresh_question),
                )):
                    self.tick()
                rows = self.batch_tasks(sid, '2026-11-27')
                self.assertEqual([row['keyword'] for row in rows], [fresh_question])
                self.assertEqual(self.plan(sid)['last_run_counts'], {'planned': 2, 'queued': 1})

    def test_dedup_includes_historical_answers_in_the_recycle_bin(self):
        questions = sample_questions({'doubao': 4})
        sid = self.save(questions, rotate=True)
        earliest = '2026-11-16T02:00:00+00:00'
        first_choices = planner.generate_schedule_questions(TOPIC, questions, '2026-11-27')
        with db() as connection:
            connection.executemany(
                'INSERT INTO tasks(id,batch_id,platform,channel,mode,keyword,prompt,status,'
                'answer,reviewed,sent_at,created_at,updated_at,deleted_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                [
                    (ident(), 'history-fixture', item['platform'], 'web', 'visibility', item['text']+'！',
                     '演示提示词', 'completed', '演示回答', 1, earliest, earliest, earliest,
                     earliest if index % 2 else None)
                    for index, item in enumerate(first_choices)
                ],
            )
        self.tick()
        new_tasks = self.batch_tasks(sid, '2026-11-27')
        self.assertEqual(len(new_tasks), 4)
        asked = {(item['platform'], planner.normalize(item['text'])) for item in first_choices}
        self.assertTrue(asked.isdisjoint(question_keys(new_tasks)))

    def test_same_day_plans_avoid_each_others_queued_questions(self):
        questions = sample_questions({'deepseek': 5})
        first = self.save(questions, rotate=True)
        second = self.save(questions, rotate=True)
        self.tick(concurrent=True)
        first_tasks = self.batch_tasks(first, '2026-11-27')
        second_tasks = self.batch_tasks(second, '2026-11-27')
        self.assertEqual(len(first_tasks), 5)
        self.assertEqual(len(second_tasks), 5)
        self.assertTrue(question_keys(first_tasks).isdisjoint(question_keys(second_tasks)))

    def test_concurrent_quota_retry_creates_one_batch_only_after_limit_allows(self):
        sid = self.save(sample_questions({'kimi': 2}), rotate=True)
        set_meta('settings', {**DEFAULT_SETTINGS, 'daily_limit': 1})
        self.tick()
        self.assertEqual(self.plan(sid)['last_day'], '')
        self.assertEqual(self.plan(sid)['latest_items'], [])
        self.assertEqual(records('tasks'), [])

        set_meta('settings', {**DEFAULT_SETTINGS, 'daily_limit': 2})
        self.tick(concurrent=True)
        self.assertEqual(len(self.batch_tasks(sid, '2026-11-27')), 2)
        self.assertEqual(len(records('tasks')), 2)
        self.assertEqual(self.plan(sid)['last_day'], '2026-11-27')
        self.tick()
        with db() as connection:
            self.assertEqual(connection.execute('SELECT count(*) FROM batches').fetchone()[0], 1)

    def test_conversion_preserves_saved_counts_and_cannot_repeat_an_already_queued_day(self):
        counts = {'yuanbao': 1, 'zhihu': 3}
        original = sample_questions(counts)
        sid = self.save(original, conversation_mode='continue')
        self.assertIsNone(self.plan(sid)['rotation'])
        self.tick()
        fixed = self.batch_tasks(sid, '2026-11-27')
        self.assertCountEqual([(task['platform'], task['keyword']) for task in fixed],
                              [(item['platform'], item['text']) for item in original])
        before = self.plan(sid)

        response = self.client.put(SCHEDULES + f'/{sid}/rotation', headers=HEADERS,
                                   json={'topic': TOPIC, 'goal': 'source_audit'})
        self.assertEqual(response.status_code, 200, response.text)
        after = self.plan(sid)
        for field in ('id', 'time', 'mode', 'conversation_mode', 'enabled', 'last_day', 'items'):
            self.assertEqual(after[field], before[field], field)
        self.assertEqual(after['rotation']['topic'], TOPIC)

        self.tick(START + timedelta(hours=3))
        self.assertEqual(self.batch_tasks(sid, '2026-11-27'), fixed)
        self.tick(START + timedelta(days=1))
        generated = self.batch_tasks(sid, '2026-11-28')
        self.assertEqual(Counter(task['platform'] for task in generated), counts)
        self.assertTrue(all(TOPIC in task['keyword'] for task in generated))

    def test_upgrade_only_infers_topic_from_old_unchanged_template_samples(self):
        preview = self.client.post(SCHEDULES + '/preview', headers=HEADERS, json={
            'topic': TOPIC, 'platforms': ['kimi', 'deepseek'], 'goal': 'source_audit',
            'count_per_platform': 3,
        })
        self.assertEqual(preview.status_code, 200, preview.text)
        generated = self.save([{key: item[key] for key in planner.ITEM_FIELDS}
                               for item in preview.json()['items']])
        manual = self.save(sample_questions({'kimi': 2}))
        self.assertIsNone(self.plan(generated)['rotation'])
        self.assertIsNone(self.plan(manual)['rotation'])

        with db() as connection:
            connection.execute('DELETE FROM platform_schedule_rules WHERE schedule_id IN (?,?)',
                               (generated, manual))
            connection.execute("UPDATE platform_schedules SET last_day='2026-11-26' WHERE id=?",
                               (generated,))
        init()
        upgraded = self.plan(generated)
        self.assertEqual(upgraded['rotation']['topic'], TOPIC)
        self.assertEqual(upgraded['last_day'], '2026-11-26')
        self.assertTrue(upgraded['enabled'])
        self.assertIsNone(self.plan(manual)['rotation'])


if __name__ == '__main__':
    unittest.main()
