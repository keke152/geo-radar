import json
from datetime import datetime
import unittest
from unittest.mock import AsyncMock,patch
import test_workspace
from fastapi.testclient import TestClient
import app,keyword_planner
from domain import analyze
from config import DEFAULT_PROFILE,DEFAULT_SETTINGS
from storage import db,init,set_meta,get_meta,records,ident,now
from insights import build_insights,measurement

HEADERS={'X-Workspace-Request':'junhe-local'}

class MeasurementPlannerTests(unittest.TestCase):
 def setUp(self):
  self.context=TestClient(app.app,base_url='http://127.0.0.1:8020');self.client=self.context.__enter__();self.addCleanup(lambda:self.context.__exit__(None,None,None))
  with db() as c:
   for table in ('tasks','batches','schedules','documents','keywords','meta','keyword_candidates','keyword_generation_runs'):c.execute('DELETE FROM '+table)
  init()
 def task(self,**changes):
  row={'id':ident(),'batch_id':'fixture','platform':'kimi','channel':'web','mode':'visibility','keyword':DEFAULT_PROFILE['company_name'],
       'prompt':'fixture','answer':DEFAULT_PROFILE['company_name']+'主营益生菌食品。','status':'completed','reviewed':1,'metrics':'{}','created_at':now(),'updated_at':now(),'sent_at':now()}
  row.update(changes)
  with db() as c:c.execute('INSERT INTO tasks('+','.join(row)+') VALUES('+','.join('?' for _ in row)+')',tuple(row.values()))
  return row
 def test_company_query_is_visible_in_all_scope_but_not_natural(self):
  self.task()
  natural=self.client.get('/api/insights?scope=natural').json();all_answers=self.client.get('/api/insights?scope=all').json()
  self.assertEqual(natural['totals']['samples'],0);self.assertEqual(all_answers['totals']['company_mentions'],1)
  self.assertEqual(all_answers['totals']['brand_mentions'],0)
  self.assertEqual(natural['platforms'][2]['recorded_answers'],1)
  self.assertEqual(natural['comparison'][0]['platforms']['kimi']['reason'],'branded')
 def test_company_does_not_inflate_brand_metric(self):
  result=analyze('广州**菌和生物科技**有限公司',DEFAULT_PROFILE)
  self.assertTrue(result['company_mentioned']);self.assertFalse(result['brand_mentioned'])
  self.assertIn(DEFAULT_PROFILE['company_name'],result['company_matches'])
 def test_source_audit_is_separate_from_natural_discovery(self):
  self.task(keyword='合作材料是否有原文依据',metrics=json.dumps({'goal':'source_audit','source_directed':True}))
  natural=self.client.get('/api/insights?scope=natural');self.assertEqual(natural.status_code,200)
  self.assertEqual(natural.json()['totals']['samples'],0)
  self.assertEqual(natural.json()['excluded']['source_directed'],1)
  self.assertEqual(self.client.get('/api/insights?scope=all').json()['totals']['samples'],1)
 def test_brand_check_without_name_still_is_not_natural(self):
  self.task(keyword='运营主体是什么',metrics=json.dumps({'goal':'brand_check'}))
  report=self.client.get('/api/insights?scope=natural').json()
  self.assertEqual(report['totals']['samples'],0);self.assertEqual(report['excluded']['branded'],1)
 def test_brand_and_company_have_separate_match_evidence(self):
  result=analyze('广微·益森日纪，由菌和生物运营。',DEFAULT_PROFILE)
  self.assertTrue(result['brand_mentioned']);self.assertTrue(result['company_mentioned'])
  self.assertIn('益森日纪',result['brand_matches']);self.assertIn('菌和生物',result['company_matches'])
 def test_question_alone_does_not_count_as_answer_mention(self):
  self.task(answer='没有找到对应信息')
  report=self.client.get('/api/insights?scope=all').json()
  self.assertEqual(report['totals']['company_mentions'],0)
 def test_all_scope_still_excludes_unverified_or_empty(self):
  self.task(status='needs_review',reviewed=0);self.task(answer='')
  report=self.client.get('/api/insights?scope=all').json()
  self.assertEqual(report['totals']['samples'],0)
  self.assertEqual(report['excluded']['unreviewed'],1);self.assertEqual(report['excluded']['empty_answer'],1)
 def test_comparison_shows_latest_unreviewed_progress_without_losing_verified_sample(self):
  first=self.task(keyword='行业问题',sent_at='2026-11-04T01:00:00+00:00')
  latest=self.task(keyword='行业问题',status='needs_review',reviewed=0,sent_at='2026-11-04T02:00:00+00:00')
  report=self.client.get('/api/insights?scope=all&start_date=2026-11-04&end_date=2026-11-04').json()
  self.assertEqual(report['questions'][0]['platforms']['kimi']['id'],first['id'])
  self.assertEqual(report['comparison'][0]['platforms']['kimi']['id'],latest['id'])
  self.assertEqual(report['comparison'][0]['platforms']['kimi']['status'],'needs_review')
 def test_comparison_pages_cover_all_filtered_questions_without_changing_aggregates(self):
  for index in range(57):
   self.task(keyword=f'行业问题 {index:02d}',sent_at=f'2026-11-04T01:{index:02d}:00+00:00')
  latest=self.task(platform='deepseek',keyword='行业问题 00',sent_at='2026-11-04T02:00:00+00:00',status='needs_review',reviewed=0)
  filters='scope=all&start_date=2026-11-04&end_date=2026-11-04'
  first=self.client.get('/api/insights?'+filters).json()
  second=self.client.get('/api/insights?'+filters+'&comparison_page=2').json()
  self.assertEqual(first['comparison_pagination'],{'page':1,'pages':2,'page_size':50,'total':57})
  self.assertEqual(second['comparison_pagination'],{'page':2,'pages':2,'page_size':50,'total':57})
  self.assertEqual(first['comparison'][0]['platforms']['deepseek']['id'],latest['id'])
  self.assertEqual(first['comparison'][0]['task_count'],2)
  groups=first['comparison']+second['comparison']
  self.assertEqual([row['keyword'] for row in groups],['行业问题 00']+[f'行业问题 {i:02d}' for i in range(56,0,-1)])
  for key in ('totals','trend','platforms','questions','task_count','excluded'):
   self.assertEqual(first[key],second[key])
  self.assertEqual(first['totals']['samples'],57)
  self.assertEqual(first['task_count'],58)
  self.assertIn('问题：行业问题 01',self.client.get('/api/export/visibility.md?'+filters).text)

  capped=self.client.get('/api/insights?'+filters+'&platform=kimi&comparison_page=99&comparison_page_size=25').json()
  self.assertEqual(capped['comparison_pagination'],{'page':3,'pages':3,'page_size':25,'total':57})
  self.assertEqual(len(capped['comparison']),7)
  self.assertEqual(capped['comparison'][-1]['keyword'],'行业问题 00')
  self.assertEqual(list(capped['comparison'][-1]['platforms']),['kimi'])

 def test_comparison_page_validation_and_empty_results(self):
  response=self.client.get('/api/insights?comparison_page=99&comparison_page_size=100')
  self.assertEqual(response.status_code,200)
  self.assertEqual(response.json()['comparison'],[])
  self.assertEqual(response.json()['comparison_pagination'],{'page':1,'pages':1,'page_size':100,'total':0})
  for query in ('comparison_page=0','comparison_page_size=0','comparison_page_size=101'):
   with self.subTest(query=query):
    self.assertEqual(self.client.get('/api/insights?'+query).status_code,422)

 def test_custom_window_uses_event_time_and_includes_entire_end_minute(self):
  self.task(keyword='提前发送',sent_at='2026-11-19T15:59:59Z',created_at='2026-11-19T16:00:00Z')
  self.task(keyword='开始分钟',sent_at='2026-11-19T16:00:00Z')
  self.task(keyword='未发按创建时间',sent_at='',created_at='2026-11-20T00:05:59+08:00')
  self.task(keyword='过了结束分钟',sent_at='2026-11-19T16:06:00Z')
  bounds={'start_at':'2026-11-20T00:00','end_at':'2026-11-20T00:05'}
  params={'scope':'all',**bounds}
  response=self.client.get('/api/insights',params=params)
  self.assertEqual(response.status_code,200)
  report=response.json()
  self.assertEqual({name:report['filters'][name] for name in bounds},bounds)
  self.assertEqual(report['comparison_filters'],{'start_date':'2026-11-20','end_date':'2026-11-20',
                                                 'start_at':None,'end_at':None})
  self.assertEqual([row['keyword'] for row in report['comparison']],['未发按创建时间','开始分钟'])
  self.assertEqual(report['totals']['samples'],2)
  self.assertEqual([sample['date'] for sample in report['trend']],['2026-11-20'])
  exported=self.client.get('/api/export/visibility.md',params=params).text
  self.assertIn('2026-11-20 00:00 至 2026-11-20 00:05（北京时间）',exported)
  self.assertIn('未发按创建时间',exported)
  self.assertNotIn('过了结束分钟',exported)

 def test_single_day_has_all_beijing_hour_buckets_and_matches_daily_totals(self):
  self.task(keyword='当日零点',sent_at='2026-11-19T16:00:00Z',
            answer='益森日纪 https://www.junheprobio.com/')
  self.task(keyword='按创建时间',sent_at='',created_at='2026-11-20T23:10:00+08:00')
  self.task(keyword='尚未核对',sent_at='2026-11-20T04:00:00+08:00',status='needs_review',reviewed=0)
  self.task(keyword='次日零点',sent_at='2026-11-20T16:00:00Z')
  params={'start_date':'2026-11-20','end_date':'2026-11-20','scope':'all'}
  report=self.client.get('/api/insights',params=params).json()
  hours=report['hourly_trend']
  self.assertEqual([hour['hour'] for hour in hours],list(range(24)))
  self.assertEqual(hours[0],{'hour':0,'samples':1,'brand_mentions':1,'company_mentions':0,'official_links':1})
  self.assertEqual(hours[4],{'hour':4,'samples':0,'brand_mentions':0,'company_mentions':0,'official_links':0})
  self.assertEqual(hours[23],{'hour':23,'samples':1,'brand_mentions':0,'company_mentions':1,'official_links':0})
  for metric in ('samples','brand_mentions','company_mentions','official_links'):
   self.assertEqual(sum(hour[metric] for hour in hours),report['trend'][0][metric])
  multi=self.client.get('/api/insights',params={**params,'end_date':'2026-11-21'}).json()
  self.assertEqual(multi['hourly_trend'],[])
  self.assertEqual(len(multi['trend']),2)

 def test_partial_single_day_clips_hour_buckets_and_respects_minute_bounds(self):
  self.task(keyword='开始前一分钟',sent_at='2026-11-20T08:19:59+08:00')
  self.task(keyword='恰在开始',sent_at='2026-11-20T08:20:00+08:00')
  self.task(keyword='结束分钟最后一秒',sent_at='2026-11-20T10:10:59+08:00')
  self.task(keyword='超出结束分钟',sent_at='2026-11-20T10:11:00+08:00')
  params={'start_at':'2026-11-20T08:20','end_at':'2026-11-20T10:10','scope':'all'}
  report=self.client.get('/api/insights',params=params).json()
  self.assertEqual([(hour['hour'],hour['samples']) for hour in report['hourly_trend']],[(8,1),(9,0),(10,1)])
  self.assertEqual(report['trend'][0]['samples'],2)
  empty=self.client.get('/api/insights',params={**params,'start_at':'2026-11-20T09:15','end_at':'2026-11-20T09:16'}).json()
  self.assertEqual(empty['hourly_trend'],[{'hour':9,'samples':0,'brand_mentions':0,'company_mentions':0,'official_links':0}])

 def test_comparison_custom_window_overrides_only_comparison_dates(self):
  self.task(keyword='统计主区间',sent_at='2026-11-20T00:00:59+08:00')
  comparison=self.task(keyword='同题区间',status='needs_review',reviewed=0,sent_at='2026-11-21T08:05:59+08:00')
  self.task(keyword='其他平台',platform='deepseek',sent_at='2026-11-21T08:05:44+08:00')
  self.task(keyword='其他通道',channel='api',sent_at='2026-11-21T08:05:45+08:00')
  params={'start_at':'2026-11-20T00:00','end_at':'2026-11-20T00:00','scope':'all','channel':'web','platform':'kimi'}
  baseline=self.client.get('/api/insights',params=params).json()
  report=self.client.get('/api/insights',params={**params,'comparison_start_at':'2026-11-21T08:05',
                                                  'comparison_end_at':'2026-11-21T08:05'}).json()
  self.assertEqual(report['comparison_filters'],{'start_date':'2026-11-21','end_date':'2026-11-21',
                                                 'start_at':'2026-11-21T08:05','end_at':'2026-11-21T08:05'})
  self.assertEqual(report['comparison_pagination']['total'],1)
  self.assertEqual(report['comparison'][0]['platforms']['kimi']['id'],comparison['id'])
  for key in ('filters','trend','hourly_trend','totals','platforms','excluded','actions','statuses','task_count'):
   self.assertEqual(report[key],baseline[key])

 def test_custom_windows_reject_incomplete_inverted_and_overlong_ranges(self):
  invalid=(
   {'start_at':'2026-11-20T09:00'},
   {'start_at':'2026-11-20 09:00','end_at':'2026-11-20T10:00'},
   {'start_at':'2026-11-20T10:00','end_at':'2026-11-20T09:59'},
   {'start_at':'2025-11-20T00:00','end_at':'2026-11-21T00:00'},
   {'start_at':'2026-11-20T09:00','end_at':'2026-11-20T10:00','start_date':'2026-11-20'},
  )
  for params in invalid:
   with self.subTest(params=params):
    self.assertEqual(self.client.get('/api/insights',params=params).status_code,422)
    self.assertEqual(self.client.get('/api/export/visibility.md',params=params).status_code,422)
    if 'start_date' not in params:
     override={'comparison_'+key:value for key,value in params.items()}
     self.assertEqual(self.client.get('/api/insights',params=override).status_code,422)

 def test_prompt_drilldown_matches_platform_metric_and_scope_with_pagination(self):
  url='/api/insights/prompts'
  natural=self.task(keyword='行业资料',answer='益森日纪 https://www.junheprobio.com/',sent_at='2026-11-20T09:00:10+08:00')
  named=self.task(keyword='益森日纪如何查询',answer='益森日纪 https://www.junheprobio.com/',sent_at='2026-11-20T09:00:59+08:00')
  self.task(keyword='行业其他问题',answer=DEFAULT_PROFILE['company_name'],sent_at='2026-11-20T09:00:15+08:00')
  self.task(keyword='较早问题',answer='益森日纪',sent_at='2026-11-20T08:59:59+08:00')
  self.task(keyword='未核对',answer='益森日纪',status='needs_review',reviewed=0,sent_at='2026-11-20T09:00:30+08:00')
  self.task(keyword='其他平台',platform='deepseek',answer='益森日纪',sent_at='2026-11-20T09:00:40+08:00')
  self.task(keyword='其他通道',channel='api',answer='益森日纪',sent_at='2026-11-20T09:00:45+08:00')
  base={'start_at':'2026-11-20T09:00','end_at':'2026-11-20T09:00','platform':'kimi','channel':'web'}
  for scope in ('all','natural'):
   params={**base,'scope':scope}
   platform=self.client.get('/api/insights',params=params).json()['platforms'][0]
   for metric,count in (('brand','brand_mentions'),('company','company_mentions'),('link','official_links'),('samples','samples')):
    with self.subTest(scope=scope,metric=metric):
     response=self.client.get(url,params={**params,'metric':metric})
     self.assertEqual(response.status_code,200)
     self.assertEqual(response.json()['total'],platform[count])
  link={**base,'scope':'all','metric':'link','page_size':1}
  page=self.client.get(url,params=link).json()
  self.assertEqual(page,{'items':[{'id':named['id'],'keyword':named['keyword'],'at':'2026-11-20T09:00:59+08:00'}],
                         'page':1,'pages':2,'page_size':1,'total':2})
  last=self.client.get(url,params={**link,'page':100}).json()
  self.assertEqual(last['page'],2)
  self.assertEqual(last['items'][0]['id'],natural['id'])
  self.assertEqual(self.client.get('/api/tasks/'+natural['id']).json()['prompt'],natural['prompt'])
  preset=self.client.get(url,params={'start_date':'2026-11-20','end_date':'2026-11-20','platform':'kimi',
                                     'metric':'link','scope':'natural'}).json()
  self.assertEqual([entry['id'] for entry in preset['items']],[natural['id']])
  self.assertEqual(self.client.get(url,params={**base,'platform':'all'}).status_code,422)
  self.assertEqual(self.client.get(url,params={**base,'metric':'bogus'}).status_code,422)

 def test_scope_validation_export_and_detail_agree(self):
  row=self.task()
  self.assertEqual(self.client.get('/api/insights?scope=bogus').status_code,422)
  self.assertIn('全部已核对回答',self.client.get('/api/export/visibility.md?scope=all').text)
  detail=self.client.get('/api/tasks/'+row['id']).json()
  self.assertEqual(detail['measurement']['reason'],'branded');self.assertTrue(detail['measurement']['analysis']['company_mentioned'])
 def test_daily_candidates_are_grounded_balanced_and_local_only(self):
  before=records('tasks')
  result=keyword_planner.generate('2026-11-04');items=keyword_planner.candidates()['items']
  self.assertEqual(result['created'],10);self.assertEqual(len(items),10)
  self.assertEqual({item['kind'] for item in items},{'行业词','招商词','场景词'})
  self.assertTrue(all(DEFAULT_PROFILE['business'] in item['text'] for item in items))
  self.assertTrue(all('热搜' not in item['source'] for item in items));self.assertEqual(records('tasks'),before)
 def test_generation_is_idempotent_per_china_day_and_no_duplicate_tomorrow(self):
  keyword_planner.generate('2026-11-04');first={x['text'] for x in keyword_planner.candidates()['items']}
  self.assertEqual(keyword_planner.generate('2026-11-04')['created'],0)
  keyword_planner.generate('2026-11-05');new={x['text'] for x in keyword_planner.candidates()['items']}
  self.assertEqual(len(new-first),10)
 def test_existing_keywords_are_not_generated_and_candidate_acceptance_does_not_send(self):
  target=keyword_planner.pool(DEFAULT_PROFILE)[0]
  with db() as c:c.execute('INSERT INTO keywords VALUES(?,?,?,?)',(ident(),target['text'],target['kind'],now()))
  keyword_planner.generate('2026-11-04');items=keyword_planner.candidates()['items']
  self.assertNotIn(target['text'],[x['text'] for x in items])
  keyword_planner.accept(items[0]['id']);self.assertIn(items[0]['text'],[x['text'] for x in records('keywords')])
  self.assertEqual(len(records('tasks')),0)
  with self.assertRaises(ValueError):keyword_planner.accept(items[0]['id'])
 def test_disabled_plan_and_before_time_do_not_generate(self):
  self.assertIsNone(keyword_planner.daily_tick())
  set_meta('keyword_plan',{'enabled':True,'time':'09:00','count':5})
  self.assertIsNone(keyword_planner.daily_tick(datetime(2026,11,4,8,59,tzinfo=keyword_planner.CST)))
  self.assertEqual(keyword_planner.daily_tick(datetime(2026,11,4,9,0,tzinfo=keyword_planner.CST))['created'],5)
 def test_exhausted_candidate_pool_does_not_fabricate_more(self):
  set_meta('keyword_plan',{'enabled':True,'time':'09:00','count':30})
  for day in range(1,5):keyword_planner.generate(f'2026-11-{day:02}')
  self.assertEqual(keyword_planner.generate('2026-11-05')['created'],0)
 def test_keyword_plan_validation_and_mutation_header(self):
  self.assertEqual(self.client.put('/api/keyword-plan',json={'enabled':True}).status_code,403)
  for bad in ({'time':'25:00'},{'count':31},{'count':0}):self.assertEqual(self.client.put('/api/keyword-plan',headers=HEADERS,json=bad).status_code,422)
 def test_daily_limit_accepts_300_and_1000_but_not_1001(self):
  for limit in (300,1000):self.assertEqual(self.client.put('/api/settings',headers=HEADERS,json={**DEFAULT_SETTINGS,'daily_limit':limit}).status_code,200)
  self.assertEqual(self.client.put('/api/settings',headers=HEADERS,json={**DEFAULT_SETTINGS,'daily_limit':1001}).status_code,422)
 def test_diagnostic_reads_existing_chat_without_sending(self):
  row=self.task()
  with patch.object(app.runner.browser,'open_conversation',new=AsyncMock()),patch.object(app.runner.browser,'response_snapshot',new=AsyncMock(return_value={'prompt_matched':True})),patch.object(app.runner.browser,'send',new=AsyncMock()) as send:
   response=self.client.post('/api/tasks/'+row['id']+'/capture-diagnostics',headers=HEADERS)
  self.assertEqual(response.status_code,200);send.assert_not_called()

if __name__=='__main__':unittest.main()
