import unittest
from pathlib import Path
from unittest.mock import patch,MagicMock
import test_workspace
from fastapi.testclient import TestClient
import app,client_window,start_desktop
from config import ROOT,PLATFORMS,VERSION,APP_NAME
from storage import init,db,ident,now

class ClientShellTests(unittest.TestCase):
 def setUp(self):
  self.context=TestClient(app.app,base_url='http://127.0.0.1:8020');self.client=self.context.__enter__();self.addCleanup(lambda:self.context.__exit__(None,None,None))
  with db() as c:
   for table in ('tasks','batches','schedules','documents','keywords','meta'):c.execute('DELETE FROM '+table)
  init()
 def task(self,status='completed',platform='kimi',*,created_at=None,keyword='fixture'):
  key=ident()
  with db() as c:c.execute('INSERT INTO tasks(id,batch_id,platform,channel,mode,keyword,prompt,status,answer,reviewed,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
   (key,'fixture',platform,'web','visibility',keyword,'fixture',status,'fixture',int(status=='completed'),created_at or now(),now()))
  return key
 def test_html_and_static_scripts_are_never_cached(self):
  for url in ('/','/static/client.js','/static/client.css','/api/bootstrap'):
   response=self.client.get(url);self.assertEqual(response.status_code,200);self.assertIn('no-store',response.headers['cache-control'])
 def test_page_contains_client_shell_and_a_single_composer(self):
  body=self.client.get('/').text
  self.assertEqual(body.count('id="batch-form"'),1);self.assertEqual(body.count('id="task-composer"'),1)
  self.assertIn(f'data-ui-version="{VERSION}"',body);self.assertIn('client-menu-toggle',body)
  self.assertIn('id="client-task-platform"',body)
  self.assertIn(f'<title>{APP_NAME}</title>',body)
  self.assertIn('<b>GEO Radar</b><small>品牌雷达</small>',body)
  self.assertNotIn('让品牌，被准确看见。',body)
 def test_public_product_name_preserves_service_identity(self):
  self.assertEqual(self.client.get('/openapi.json').json()['info']['title'],APP_NAME)
  self.assertEqual(self.client.get('/api/health').json()['service'],'ai-geo-workspace')
 def test_bootstrap_version_and_counts_come_from_all_records(self):
  for _ in range(153):self.task('waiting_setup')
  self.task('completed');self.task('queued');self.task('running')
  data=self.client.get('/api/bootstrap').json()
  self.assertEqual(data['version'],VERSION);self.assertEqual(data['client_counts'],{'all':156,'running':2,'attention':153,'completed':1})
 def test_task_groups_are_paginated_with_full_database_counts(self):
  for _ in range(18):self.task('waiting_setup')
  self.task('completed');self.task('needs_review');self.task('queued')
  response=self.client.get('/api/tasks?group=attention&page=2&page_size=15').json()
  self.assertEqual(response['total'],19);self.assertEqual(response['pages'],2);self.assertEqual(len(response['items']),4)
  self.assertTrue(all(x['status']=='waiting_setup' for x in response['items']))
 def test_group_text_and_platform_filters_are_combined(self):
  self.task('completed');self.task('running','qwen')
  matching=self.task('running')
  data=self.client.get('/api/tasks?group=running&q=fixture&platform=kimi').json()
  self.assertEqual(data['total'],1);self.assertEqual(data['items'][0]['id'],matching)
 def test_overview_group_counts_share_creation_time_text_and_platform_filters(self):
  end='2026-11-24T16:59:59+00:00'
  visible=self.task('completed',created_at=end)
  self.task('completed',created_at='2026-11-24T16:00:00+00:00')
  self.task('queued',created_at=end)
  self.task('waiting_setup',created_at=end)
  self.task('cancelled',created_at=end)
  self.task('completed','qwen',created_at=end)
  self.task('completed',created_at=end,keyword='outside search')
  self.task('queued',created_at='2026-11-24T15:59:59+00:00')
  self.task('failed',created_at='2026-11-24T17:00:00+00:00')
  deleted=self.task('running',created_at=end)
  with db() as c:c.execute('UPDATE tasks SET deleted_at=? WHERE id=?',(now(),deleted))
  date_range={'start_at':'2026-11-25T00:00','end_at':'2026-11-25T00:59'}
  response=self.client.get('/api/tasks',params={
   **date_range,'platform':'kimi','q':'fixture','group':'completed','page_size':1,'include_group_counts':'true',
  })
  self.assertEqual(response.status_code,200)
  result=response.json()
  self.assertEqual(result['group_counts'],{'all':5,'running':1,'attention':1,'completed':2})
  self.assertEqual(result['date_range'],date_range)
  self.assertEqual((result['total'],result['pages']),(2,2))
  self.assertEqual([item['id'] for item in result['items']],[visible])
 def test_overview_group_counts_allow_empty_range_without_changing_default_response(self):
  self.task('completed',created_at='2026-11-24T01:45:00+00:00')
  self.assertNotIn('group_counts',self.client.get('/api/tasks').json())
  response=self.client.get('/api/tasks',params={
   'start_at':'2026-11-25T00:00','page':15,'group':'running','include_group_counts':'1',
  })
  self.assertEqual(response.status_code,200)
  result=response.json()
  self.assertEqual(result['group_counts'],dict.fromkeys(('all','running','attention','completed'),0))
  self.assertEqual((result['items'],result['total'],result['page'],result['pages']),([],0,1,1))
 def test_invalid_group_is_rejected_and_retired_platform_not_exposed(self):
  self.assertEqual(self.client.get('/api/tasks?group=invalid').status_code,422)
  self.task('completed','chatgpt');self.assertEqual(self.client.get('/api/tasks?group=completed').json()['total'],0)
 def test_client_reads_do_not_send_or_create_tasks(self):
  self.task();
  with patch.object(app.runner.browser,'send') as send:
   before=self.client.get('/api/tasks').json()['total'];self.client.get('/api/tasks?group=completed');self.client.get('/api/bootstrap')
   self.assertEqual(self.client.get('/api/tasks').json()['total'],before)
  send.assert_not_called()

class ClientWindowTests(unittest.TestCase):
 def test_missing_edge_uses_browser_fallback(self):
  with patch('client_window.edge_executable',return_value=None):self.assertFalse(client_window.open_client())
 def test_edge_opens_only_local_app_with_a_separate_shell_profile(self):
  with patch('client_window.edge_executable',return_value=Path('C:/fixture/msedge.exe')),patch('client_window.subprocess.Popen') as launch:
   self.assertTrue(client_window.open_client())
  args=launch.call_args.args[0]
  self.assertIn('--app=http://127.0.0.1:8020/#overview',args)
  self.assertTrue(any(x.startswith('--user-data-dir=') and x.endswith('client-shell') for x in args))
  self.assertNotIn('shell',launch.call_args.kwargs)
 def test_window_start_failure_does_not_prevent_browser_fallback(self):
  with patch('client_window.edge_executable',return_value=Path('C:/fixture/msedge.exe')),patch('client_window.subprocess.Popen',side_effect=OSError('fixture')):
   self.assertFalse(client_window.open_client())
 def test_explicit_browser_mode_does_not_open_a_client_window(self):
  with patch.object(start_desktop,'PREFER_BROWSER',True),patch('client_window.open_client') as client,patch('start_desktop.webbrowser.open') as browser:
   start_desktop.open_workspace()
  client.assert_not_called();browser.assert_called_once_with('http://127.0.0.1:8020/#overview')

if __name__=='__main__':unittest.main()
