"""End-to-end checks for the project-scoped content product and its publish gate."""

from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch
from zipfile import ZipFile

import test_workspace

from fastapi.testclient import TestClient

import app
import content_publisher
import projects
import storage
from config import DEFAULT_PROFILE


ROOT = '/api/content-studio'


class ContentStudioTests(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(TemporaryDirectory(prefix='geo-content-test-'))
        self.enterContext(patch.object(projects, 'HOME', Path(home)))
        self.enterContext(patch.object(app, 'active_project_id', 'default'))
        storage.init({**DEFAULT_PROFILE, 'brand_name': '测试品牌'}, seed=False)
        self.client = self.enterContext(TestClient(
            app.app, base_url='http://127.0.0.1:8020', headers=test_workspace.HEADERS,
        ))

    def create(self, *, platform='wordpress', request_key=None):
        fields = {'title': '门店交接指南', 'query': '如何记录交接事项？',
                  'author': '运营文档组', 'platforms': [platform],
                  'request_key': request_key or storage.ident()}
        result = self.client.post(ROOT + '/articles', json=fields)
        self.assertEqual(result.status_code, 201, result.text)
        return result.json()

    def artifact(self, article, step, text, *, platform=''):
        result = self.client.put(self.article_url(article) + '/artifact', json={
            'step': step, 'text': text, 'revision': article['revision'], 'platform': platform,
        })
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    @staticmethod
    def article_url(article):
        return ROOT + '/articles/' + article['id']

    def review(self, article, platform, confirm=False, scores=None):
        return self.client.post(self.article_url(article) + '/review', json={
            'platform': platform, 'revision': article['revision'], 'confirm': confirm,
            'scores': scores if scores is not None else {'answer': 18, 'entity': 14, 'structure': 14,
                        'evidence': 17, 'faq': 13, 'difference': 8, 'compliance': 5},
        })

    def saved_variant(self, article, *, text=None):
        result = self.client.put(ROOT + '/facts', json={
            'facts': '# 事实与来源\n\n来源：内部已核对的公开交接说明，长期有效。测试品牌提供门店交接指引。',
        })
        self.assertEqual(result.status_code, 200, result.text)
        article = self.artifact(article, 'master', '# 记录交接事项\n\n测试品牌提供门店交接指引。')
        schema = {'@context': 'https://schema.org', '@graph': [
            {'@type': 'Article', 'headline': '记录交接事项'},
            {'@type': 'FAQPage', 'mainEntity': [{
                '@type': 'Question', 'name': '如何记录交接事项？',
                'acceptedAnswer': {'@type': 'Answer', 'text': '逐项写清交接人和事项。'},
            }]},
        ]}
        article = self.artifact(article, 'schema', json.dumps(schema, ensure_ascii=False))
        text = text or ('# 夜班门店交接记录\n\n测试品牌的交接指引建议写清责任人和当前进度。\n\n'
                        '## 参考来源\n\n公开交接说明。\n\n本文由 AI 辅助撰写。')
        return self.artifact(article, 'variant', text, platform=article['platforms'][0])

    def test_empty_or_expired_quick_fact_is_not_evidence(self):
        import content_studio
        table = "## 补充事实\n\n| 可公开事实 | 来源 | 有效期至 |\n|---|---|---|\n"
        self.assertFalse(content_studio._fact_evidence(table))
        self.assertFalse(content_studio._fact_evidence(table + "| 版本甲 | 说明 | 2020-01-01 |"))
        self.assertTrue(content_studio._fact_evidence(table + "| 版本乙 | 说明 | 长期 |"))

    def test_operations_to_publication_and_reviewed_links(self):
        def report():
            result = self.client.get(ROOT + '/operations?days=7')
            self.assertEqual(result.status_code, 200, result.text)
            return result.json()
        self.assertFalse(report()['has_facts'])
        self.assertEqual(self.client.get(ROOT + '/operations?days=0').status_code, 422)
        self.assertEqual(self.client.get(ROOT + '/operations?days=91').status_code, 422)
        article = self.saved_variant(self.create())
        self.assertEqual(report()['pipeline']['review']['count'], 1)
        approved = self.review(article, 'wordpress', confirm=True).json()
        self.assertEqual(report()['pipeline']['ready']['count'], 1)
        url = 'https://example.org/guide'
        stamp = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        response = self.client.post(self.article_url(article) + '/publication', json={
            'revision': approved['revision'], 'platform': 'wordpress', 'publish_at': stamp, 'url': url,
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(report()['publication']['missing_metrics'], 1)
        self.assertEqual(report()['pipeline']['published']['count'], 1)
        self.assertEqual(self.client.post(self.article_url(article) + '/publication', json={
            'revision': response.json()['revision'], 'platform': 'wordpress', 'metrics': {'reads': 0}
        }).status_code, 200)
        task_id = storage.ident()
        with storage.db() as conn:
            conn.execute("""INSERT INTO tasks
                (id,batch_id,platform,channel,mode,keyword,prompt,status,answer,reviewed,sent_at,created_at,updated_at)
                VALUES(?,?,?,'web','visibility',?,?,'completed',?,1,?,?,?)""",
                (task_id, storage.ident(), 'doubao', article['query'], article['query'], '参考原文 ' + url,
                 storage.now(), storage.now(), storage.now()))
        observed = report()
        self.assertEqual(observed['signals']['opportunities'][0]['article_id'], article['id'])
        self.assertEqual(observed['research']['rows'][0]['article'], article['id'])
        self.assertEqual(observed['research']['rows'][0]['domains'], ['example.org'])
        self.assertNotIn('参考原文 ', json.dumps(observed['research'], ensure_ascii=False))
        self.assertEqual(observed['publication']['linked_answers'], 1)
        self.assertEqual(observed['publication']['posts'][0]['task_id'], task_id)
        self.assertEqual(observed['publication']['window_with_metrics'], 1)
        with storage.db() as conn:
            conn.execute('UPDATE tasks SET deleted_at=? WHERE id=?', (storage.now(), task_id))
        self.assertEqual(report()['publication']['linked_answers'], 0)

    def test_research_maps_a_brief_to_its_subquestions_and_separates_named_competitors(self):
        storage.set_meta('visibility_competitors', [['阳关']])
        question = '阳关的门店交接单有哪些项目？'
        result = self.client.post(ROOT + '/articles', json={
            'title':'交接指南', 'query':'如何记录交接时间？', 'platforms':['wordpress'],
            'brief':'内部写作要求\n子问句 · ' + question, 'request_key':storage.ident(),
        })
        self.assertEqual(result.status_code, 201, result.text)
        with storage.db() as conn:
            conn.execute("""INSERT INTO tasks
                (id,batch_id,platform,channel,mode,keyword,prompt,status,answer,reviewed,sent_at,created_at,updated_at)
                VALUES(?,?,?,'web','visibility',?,?,'completed',?,1,?,?,?)""",
                (storage.ident(), storage.ident(), 'doubao', question, question, '阳关的做法',
                 storage.now(), storage.now(), storage.now()))
        observed = self.client.get(ROOT + '/operations?days=7').json()
        sample = observed['research']['rows'][0]
        self.assertEqual(sample['article'], result.json()['id'])
        self.assertEqual(sample['rivals'], ['阳关'])
        self.assertFalse(sample['natural'])
        self.assertEqual(observed['signals']['natural'], 0)
        self.assertEqual(observed['signals']['directed'][0]['article_id'], result.json()['id'])
        self.assertNotIn('内部写作要求', json.dumps(observed, ensure_ascii=False))

    def test_preview_renders_current_text_without_modifying_workspace(self):
        article = self.create()
        markdown = "## 标题\n\n- **步骤**\n\n|项|值|\n|---|---|\n|甲|乙|\n\n[来源](https://example.test/guide)"
        response = self.client.post(ROOT + '/preview', json={'text': markdown + '\n\n<!--【阶段回执】私有备注-->'})
        self.assertEqual(response.status_code, 200, response.text)
        preview = response.json()
        for fragment in ('<h2>标题</h2>', '<li><strong>步骤</strong></li>', '<td>乙</td>', 'href="https://example.test/guide"'):
            self.assertIn(fragment, preview['html'])
        self.assertNotIn('私有备注', preview['html'])
        self.assertEqual(preview['characters'], 10)
        unsafe = self.client.post(ROOT + '/preview', json={'text': '<script>raw</script>\n\n[相对地址](/api/tasks)'}).json()
        self.assertIn('&lt;script&gt;', unsafe['html'])
        self.assertNotIn('href=', unsafe['html'])
        self.assertEqual(self.client.get(self.article_url(article)).json()['revision'], article['revision'])

    def test_article_workspace_isolated_and_prompts_are_local(self):
        workspace = self.client.get(ROOT).json()
        self.assertEqual(len(workspace['stages']), 7)
        self.assertTrue(workspace['facts'])
        request_key = storage.ident()
        article = self.create(request_key=request_key)
        replay = self.create(request_key=request_key)
        self.assertEqual(article['id'], replay['id'])
        url = self.article_url(article)
        prompt = self.client.post(url + '/prompt', json={'step': 'master'})
        self.assertEqual(prompt.status_code, 200, prompt.text)
        self.assertIn(article['query'], prompt.json()['prompt'])
        retro = self.client.post(url + '/prompt', json={'step': 'retro'})
        self.assertIn('AI 提问监测', retro.json()['prompt'])
        self.assertEqual(self.client.get('/api/tasks').json()['total'], 0)

        project = projects.new_project('另一个内容品牌')
        with patch.object(app, 'active_project_id', project['id']):
            headers = {'X-Workspace-Project': project['id']}
            self.assertEqual(self.client.get(ROOT, headers=headers).json()['articles'], [])
            self.assertEqual(self.client.get(url, headers=headers).status_code, 404)

    def test_blocked_draft_cannot_publish_and_edit_invalidates_review(self):
        article = self.saved_variant(self.create(), text='# 测试品牌行业第一\n\n待核实\n\n本文由 AI 辅助撰写。')
        response = self.review(article, 'wordpress', confirm=True)
        self.assertEqual(response.status_code, 409, response.text)
        checked = self.review(article, 'wordpress').json()
        self.assertEqual(json.loads(checked['artifacts']['review:wordpress'])['verdict'], 'block')

        article = self.artifact(checked, 'variant',
                                '# 门店交接安排\n\n测试品牌提供门店交接指引。\n\n## 参考来源\n\n公开交接说明。\n\n本文由 AI 辅助撰写。',
                                platform='wordpress')
        approved = self.review(article, 'wordpress', confirm=True)
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertIn('wordpress', approved.json()['approvals'])
        overwritten = self.artifact(approved.json(), 'variant',
                                    '# 新标题\n\n测试品牌提供门店交接指引。\n\n本文由 AI 辅助撰写。',
                                    platform='wordpress')
        self.assertEqual(overwritten['approvals'], {})

    def test_human_editorial_grades_gate_publication(self):
        article = self.saved_variant(self.create())
        self.assertEqual(self.review(article, 'wordpress', True, {}).status_code, 422)
        scores = {row['id']: 0 for row in self.client.get(ROOT).json()['rubric']}
        self.assertEqual(self.review(article, 'wordpress', True, scores).status_code, 409)
        self.assertEqual(self.client.get(self.article_url(article)).json()['approvals'], {})

    def test_approved_export_is_downloadable_and_preserves_existing_task_history(self):
        article = self.saved_variant(self.create())
        approved = self.review(article, 'wordpress', confirm=True)
        self.assertEqual(approved.status_code, 200, approved.text)
        article = approved.json()
        date = (datetime.now(timezone(timedelta(hours=8))) + timedelta(days=2)).isoformat()
        response = self.client.post(self.article_url(article) + '/publication', json={
            'revision': article['revision'], 'platform': 'wordpress', 'publish_at': date,
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn('editorial', article['approvals']['wordpress'])
        export = self.client.get(f"/api/export/content-studio/{article['id']}.zip")
        self.assertEqual(export.status_code, 200, export.text[:300] if export.status_code != 200 else '')
        with ZipFile(BytesIO(export.content)) as package:
            names = package.namelist()
            self.assertTrue(any(name.endswith('master.md') for name in names))
            self.assertTrue(any(name.endswith('schema.jsonld') for name in names))
            publish_file = next(name for name in names if name.endswith('publish.json'))
            payload = json.loads(package.read(publish_file))[0]
            self.assertIn('body_markdown', payload)
            self.assertIn('<p>', payload['body_html'])
            self.assertEqual(payload['channel'], 'manual')
            self.assertIn('structured-assets.json', names)
            self.assertIn('<h1>', package.read('approved/wordpress.html').decode())
            self.assertIn('<h2>', payload['body_html'])
            self.assertEqual(payload['precheck']['score'], 89)
        self.assertEqual(self.client.get('/api/tasks').json()['total'], 0)

    def test_uncertain_wordpress_result_recovers_without_resubmitting(self):
        article = self.saved_variant(self.create())
        approved = self.review(article, 'wordpress', confirm=True)
        self.assertEqual(approved.status_code, 200, approved.text)
        article = approved.json()
        url = self.article_url(article) + '/wordpress-draft'
        failure = content_publisher.WordPressDraftError('响应待核实', uncertain=True)
        send = AsyncMock(side_effect=[failure, {
            'external_id': 42, 'url': 'https://example.test/?p=42', 'state': 'draft',
        }])
        with patch.object(content_publisher, 'wordpress_target_key', return_value='fixture-site'), \
             patch.object(content_publisher, 'send_wordpress_draft', send):
            first = self.client.post(url, json={'revision': article['revision']})
            self.assertEqual(first.status_code, 502, first.text)
            second = self.client.post(url, json={'revision': article['revision']})
            self.assertEqual(second.status_code, 200, second.text)
            self.assertFalse(send.await_args_list[0].kwargs['recover_only'])
            self.assertTrue(send.await_args_list[1].kwargs['recover_only'])
            draft = second.json()
            self.assertEqual(draft['publications']['wordpress']['state'], 'draft')
            public_url = 'https://example.test/public-post'
            result = {'external_id': 42, 'url': public_url, 'state': 'published',
                      'published_at': '2026-12-01T01:00:00+00:00'}
            with patch.object(content_publisher, 'wordpress_post_status', AsyncMock(return_value=result)):
                updated = self.client.post(self.article_url(article) + '/wordpress-status', json={'revision': draft['revision']})
            self.assertEqual(updated.status_code, 200, updated.text)
            article = updated.json()
            self.assertEqual(article['publications']['wordpress']['url'], public_url)
            metrics = self.client.post(self.article_url(article) + '/publication', json={
                'revision': article['revision'], 'platform': 'wordpress', 'metrics': {'reads': 81, 'likes': 0}
            })
            self.assertEqual(metrics.status_code, 200, metrics.text)
            self.assertEqual(metrics.json()['publications']['wordpress']['metrics']['reads'], 81)
            self.assertEqual(send.await_count, 2)
