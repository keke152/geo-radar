"""Editorial research uses reviewed answers only, with explicit evidence boundaries."""
import json
import unittest
from unittest.mock import patch

import content_studio
from domain import analyze, company_names
from geo_research import ResearchIndex
from geo_signals import build_signals
from test_geo_signals import PROFILE, TODAY, task


PROFILE_WITH_ALIAS = dict(PROFILE, aliases=['星 月', '星光·系列', '明川'])


def index(tasks, *, conflict=''):
    research = ResearchIndex(PROFILE_WITH_ALIAS, [['兰台', '蓝台']], conflict)
    build_signals(tasks, PROFILE_WITH_ALIAS, days=1, today=TODAY, limit=1,
                  observe=research.observe, named_terms=research.named_terms)
    return research.result({'门店交接要注意什么？': 'a1'})


class ResearchTests(unittest.TestCase):
    def test_brand_alias_is_not_company_evidence(self):
        self.assertEqual(company_names(PROFILE_WITH_ALIAS), ['明川科技', '明川'])
        self.assertFalse(analyze('星光系列属于星月', PROFILE_WITH_ALIAS)['company_mentioned'])
        self.assertTrue(analyze('明川', PROFILE_WITH_ALIAS)['company_mentioned'])
        self.assertTrue(analyze('星月', dict(PROFILE_WITH_ALIAS, company_name='星月'))['company_mentioned'])
        rows = index([task('1', answer='星月'), task('2', answer='明川'),
                      task('3', answer='星 月 明川科技')])['rows']
        self.assertEqual([(r['id'],r['brand'],r['company'],r['full']) for r in rows],
                         [('3',True,True,True), ('2',False,True,False), ('1',True,False,False)])

    def test_source_domains_deduplicate_without_copying_urls_or_text(self):
        sample = task('1', prompt='参考 https://shared.test/foo?utm_source=a',
                      keyword='看看 https://input.test',
                      answer='正文不应复制 https://shared.test/foo https://input.test/ '
                             '[标签](https://www.example.org/a?q=42) https://example.org/b '
                             'https://docs.example.org/faq https://user:pass@site.test '
                             'https://192.168.1.1/ https://admin.internal/ http://invalid/ '
                             'https://private.test/path?token=hidden https://[malformed')
        result = index([sample])
        self.assertEqual(result['official'], 'example.org')
        self.assertEqual(result['rows'][0]['domains'], ['docs.example.org', 'example.org'])
        text = json.dumps(result, ensure_ascii=False)
        for value in ['正文不应复制', 'hidden', 'user:pass', 'utm_source', '/faq', 'q=42']:
            self.assertNotIn(value, text)

    def test_all_eligible_rows_and_no_ineligible_samples_even_with_limit(self):
        result = index([task('ok', keyword='门店交接要注意什么？'),
                        task('named', keyword='星月品牌的材料在哪里？'),
                        task('source', metrics={'goal':'source_audit'}),
                        task('unreviewed', reviewed=0), task('api', channel='api'),
                        task('earlier', created_at='2026-12-14T15:59:59Z'),
                        task('followup', metrics={'conversation_mode':'continue'}),
                        task('materials', mode='materials'), task('old', deleted_at='2026-12-15')])
        rows = {r['id']: r for r in result['rows']}
        self.assertEqual(set(rows), {'ok','named','source'})
        self.assertEqual(rows['ok']['article'], 'a1')
        self.assertTrue(rows['ok']['natural'])
        self.assertFalse(rows['source']['natural'])
        self.assertFalse(rows['named']['natural'])
        self.assertIn('2026-12-15T00:00', rows['ok']['at'])

    def test_named_competitor_in_prompt_is_not_natural(self):
        row = task('one', answer='兰台和蓝台', prompt='蓝台的门店？')
        sample = index([row])['rows'][0]
        self.assertFalse(sample['natural'])
        self.assertEqual(sample['rivals'], ['兰台'])
        self.assertTrue(index([task('two', answer='兰台')])['rows'][0]['natural'])
        self.assertFalse(index([row], conflict='品牌名重合')['rows'][0]['rivals'])

    @patch.object(content_studio, '_start_of_today', return_value=TODAY)
    def test_only_supported_sourced_current_facts(self, _):
        facts = """| 可公开事实 | 来源 | 有效期至 |
| --- | --- | --- |
| 产品材质 | 包装图 | 2026-12-15 |
| 产品材质 | 包装图 | 2026-12-15 |
| 旧包装 | 包装图 | 2026-12-14 |
| 新包装 | 待核实 | 长期 |
| 容量 |  | 长期 |
| 颜色 | 样品 | 未知 |
| 使用条件 | 说明书 | 长期有效 |

| 无关表格 | 销售渠道 | 长期 |"""
        self.assertEqual(list(content_studio._reference_cards(facts)), [
            {'statement':'产品材质', 'source':'包装图', 'expires':'2026-12-15'},
            {'statement':'使用条件', 'source':'说明书', 'expires':'长期有效'},
        ])
