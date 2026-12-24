"""Preparation/send boundary checks use mocks and never open provider sites."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
import test_workspace
import projects
from browser_bridge import BrowserBridge,NeedsSetup
from config import default_platform,PLATFORMS
from page_guard import PAGE_GUARD_RESULTS
from storage import get_web_verification_holds,init


class BrowserPreparationTests(unittest.IsolatedAsyncioTestCase):
 def setUp(self):
  runtime=self.enterContext(TemporaryDirectory(prefix='geo-browser-guard-test-'))
  self.enterContext(patch.object(projects,'HOME',Path(runtime)))
  init(seed=False)

 def make_bridge(self,send_key='',pid='deepseek'):
  bridge=BrowserBridge()
  page=SimpleNamespace(url=PLATFORMS[pid]['url'],is_closed=lambda:False,screenshot=AsyncMock(),evaluate=AsyncMock(return_value=PAGE_GUARD_RESULTS['ready']))
  bridge.pages[pid]=page
  new=SimpleNamespace(click=AsyncMock())
  editor=SimpleNamespace(is_editable=AsyncMock(return_value=True),fill=AsyncMock(),press=AsyncMock())
  button=SimpleNamespace(is_enabled=AsyncMock(return_value=True),click=AsyncMock())
  controls={'composer_empty':True,'send_found':True,'controls':{'new_chat_selector':{'found':True,'selector':'#new'},'send_button':{'selector':'#send'}}}
  bridge.inspect=AsyncMock(return_value=controls)
  bridge.first_visible=AsyncMock(side_effect=lambda p,css:{'#new':new,'#input':editor,'#send':button}.get(css))
  bridge.response_snapshot=AsyncMock(return_value={'user_count':0,'answer':'fixture answer','matched':True,'done':True,'busy':False,'association':'structured','links':[]})
  cfg={**default_platform(pid),'ready':True,'composer':'#input','new_chat_selector':'#new','send_button':'' if send_key else '#send','send_key':send_key}
  return bridge,cfg,new,editor,button

 async def test_minimized_native_window_is_restored_without_changing_bounds(self):
  bridge=BrowserBridge();page=object()
  session=SimpleNamespace(send=AsyncMock(return_value={'windowId':31,'bounds':{'windowState':'minimized','width':800,'height':600}}),detach=AsyncMock())
  bridge.contexts['kimi']=SimpleNamespace(new_cdp_session=AsyncMock(return_value=session))
  result=await bridge._ensure_interactable_window('kimi',page)
  self.assertTrue(result['restored']);self.assertEqual(result['previous_state'],'minimized')
  self.assertEqual(session.send.await_args_list[0].args,('Browser.getWindowForTarget',))
  self.assertEqual(session.send.await_args_list[1].args,('Browser.setWindowBounds',{'windowId':31,'bounds':{'windowState':'normal'}}))
  session.detach.assert_awaited_once()

 async def test_normal_or_maximized_native_window_is_not_resized(self):
  for state in ('normal','maximized','fullscreen'):
   with self.subTest(state=state):
    bridge=BrowserBridge();page=object()
    session=SimpleNamespace(send=AsyncMock(return_value={'windowId':31,'bounds':{'windowState':state}}),detach=AsyncMock())
    bridge.contexts['kimi']=SimpleNamespace(new_cdp_session=AsyncMock(return_value=session))
    result=await bridge._ensure_interactable_window('kimi',page)
    self.assertFalse(result['restored']);self.assertEqual(result['state'],state)
    session.send.assert_awaited_once_with('Browser.getWindowForTarget');session.detach.assert_awaited_once()

 async def test_unsupported_native_window_protocol_does_not_break_diagnostics(self):
  bridge=BrowserBridge();page=object()
  session=SimpleNamespace(send=AsyncMock(side_effect=RuntimeError('not supported')),detach=AsyncMock())
  bridge.contexts['kimi']=SimpleNamespace(new_cdp_session=AsyncMock(return_value=session))
  result=await bridge._ensure_interactable_window('kimi',page)
  self.assertFalse(result['checked']);session.detach.assert_awaited_once()

 async def test_minimized_window_restore_failure_explains_no_send(self):
  bridge=BrowserBridge();page=object()
  session=SimpleNamespace(send=AsyncMock(side_effect=[{'windowId':31,'bounds':{'windowState':'minimized'}},RuntimeError('fixture')]),detach=AsyncMock())
  bridge.contexts['kimi']=SimpleNamespace(new_cdp_session=AsyncMock(return_value=session))
  with self.assertRaisesRegex(NeedsSetup,'最小化.*尚未触发发送'):await bridge._ensure_interactable_window('kimi',page)
  session.detach.assert_awaited_once()

 async def test_empty_editor_hidden_send_button_does_not_block_session_restore(self):
  bridge=BrowserBridge();cfg={**default_platform('kimi'),'ready':True,'send_button':'#send','new_chat_selector':'#new'}
  state={'composer_editable':True,'composer_empty':True,'send_found':False,'new_chat_found':True,'controls':{'send_button':{'state':'missing_when_empty'}}}
  with patch.object(bridge,'profile_saved',return_value=True),patch.object(bridge,'connect',new=AsyncMock()),patch.object(bridge,'inspect',new=AsyncMock(return_value=state)):
   self.assertEqual(await bridge.restore_session('kimi',cfg),state)

 async def test_missing_send_button_with_existing_text_still_blocks_restore(self):
  bridge=BrowserBridge();cfg={**default_platform('kimi'),'ready':True,'send_button':'#send','new_chat_selector':'#new'}
  state={'composer_editable':True,'composer_empty':False,'send_found':False,'new_chat_found':True,'controls':{'send_button':{'state':'missing'}}}
  with patch.object(bridge,'profile_saved',return_value=True),patch.object(bridge,'connect',new=AsyncMock()),patch.object(bridge,'inspect',new=AsyncMock(return_value=state)):
   with self.assertRaises(NeedsSetup) as caught:await bridge.restore_session('kimi',cfg)
   self.assertEqual(caught.exception.page_guard_code,'composer_draft')

 async def test_restored_chat_waits_for_sidebar_and_holds_only_when_still_missing(self):
  bridge,cfg,new,editor,button=self.make_bridge()
  state={'composer_editable':True,'composer_empty':True,'send_found':True,'new_chat_found':False}
  ready={**state,'new_chat_found':True}
  with patch.object(bridge,'profile_saved',return_value=True),patch.object(bridge,'connect',new=AsyncMock()),patch('browser_bridge.asyncio.sleep',new=AsyncMock()):
   bridge.inspect.side_effect=[state,ready]
   self.assertEqual(await bridge.restore_session('deepseek',cfg),ready)
   bridge.inspect.side_effect=None
   bridge.inspect.return_value=state
   with self.assertRaises(NeedsSetup) as caught:await bridge.restore_session('deepseek',cfg)
   self.assertEqual(caught.exception.page_guard_code,'new_chat_blocked')
   self.assertEqual(await bridge.restore_session('deepseek',{**cfg,'conversation_mode':'continue'}),state)
  new.click.assert_not_awaited();editor.fill.assert_not_awaited();button.click.assert_not_awaited()

 async def test_restore_timeout_has_specific_unsent_error(self):
  bridge=BrowserBridge();cfg={**default_platform('kimi'),'ready':True}
  with patch.object(bridge,'profile_saved',return_value=True),patch.object(bridge,'connect',new=AsyncMock(side_effect=TimeoutError('fixture'))):
   with self.assertRaisesRegex(NeedsSetup,'恢复浏览器与检查输入框操作超时') as caught:await bridge.restore_session('kimi',cfg)
  self.assertFalse(caught.exception.send_attempted)

 async def test_browser_error_checking_button_preserves_post_fill_review(self):
  bridge,cfg,new,editor,button=self.make_bridge()
  button.is_enabled.side_effect=TimeoutError('fixture')
  attempts=[]
  with self.assertRaises(NeedsSetup) as caught:
   await bridge.send('deepseek',cfg,'fixture','visibility',lambda:None,lambda:attempts.append(1))
  self.assertTrue(caught.exception.draft_filled)
  self.assertEqual(caught.exception.page_guard_code,'composer_draft')
  editor.fill.assert_awaited_once();button.click.assert_not_awaited()
  self.assertEqual(attempts,[])

 async def test_existing_draft_is_not_overwritten_or_sent(self):
  bridge,cfg,new,editor,button=self.make_bridge();bridge.inspect.return_value={'composer_empty':False}
  sent=[];attempt=[]
  with self.assertRaisesRegex(NeedsSetup,'未发送草稿'):await bridge.send('deepseek',cfg,'fixture','visibility',lambda:sent.append(1),lambda:attempt.append(1))
  self.assertEqual(sent,[]);self.assertEqual(attempt,[])
  new.click.assert_not_awaited();editor.fill.assert_not_awaited();button.click.assert_not_awaited()

 async def test_draft_appearing_during_baseline_read_is_preserved(self):
  bridge,cfg,new,editor,button=self.make_bridge()
  cfg['conversation_mode']='continue'
  def read(*args):
   bridge.inspect.return_value['composer_empty']=False
   return {}
  bridge.response_snapshot.side_effect=read
  with self.assertRaises(NeedsSetup) as blocked:
   await bridge.send('deepseek',cfg,'fixture','visibility',lambda:self.fail('sent'))
  self.assertEqual(blocked.exception.page_guard_code,'composer_draft')
  editor.fill.assert_not_awaited();button.click.assert_not_awaited()

 async def test_final_check_requires_empty_idle_editor(self):
  for final in ({}, {'composer_empty':True,'generation_active':True}):
   with self.subTest(final=final):
    bridge,cfg,new,editor,button=self.make_bridge()
    bridge.inspect.side_effect=[bridge.inspect.return_value,final]
    with self.assertRaises(NeedsSetup):
     await bridge.send('deepseek',cfg,'fixture','visibility',lambda:self.fail('sent'))
    editor.fill.assert_not_awaited();button.click.assert_not_awaited()

 async def test_missing_button_after_fill_holds_current_draft(self):
  bridge,cfg,new,editor,button=self.make_bridge(pid='yuanbao')
  state=bridge.inspect.return_value
  bridge.inspect.side_effect=[state,state,{**state,'send_found':False,'composer_empty':False}]
  with self.assertRaises(NeedsSetup) as blocked:
   await bridge.send('yuanbao',cfg,'fixture','visibility',lambda:self.fail('sent'))
  self.assertEqual(blocked.exception.page_guard_code,'composer_draft')
  self.assertTrue(blocked.exception.draft_filled)
  editor.fill.assert_awaited_once();button.click.assert_not_awaited()

 async def test_continue_mode_also_preserves_existing_draft(self):
  bridge,cfg,new,editor,button=self.make_bridge();cfg['conversation_mode']='continue';bridge.inspect.return_value={'composer_empty':False}
  with self.assertRaisesRegex(NeedsSetup,'未发送草稿'):await bridge.send('deepseek',cfg,'fixture','visibility',lambda:None)
  new.click.assert_not_awaited();editor.fill.assert_not_awaited();button.click.assert_not_awaited()

 async def test_draft_appearing_during_preparation_is_not_overwritten(self):
  bridge,cfg,new,editor,button=self.make_bridge();bridge.inspect.side_effect=[bridge.inspect.return_value,{'composer_empty':False}]
  attempts=[]
  with self.assertRaisesRegex(NeedsSetup,'准备期间输入框出现了未发送草稿'):await bridge.send('deepseek',cfg,'fixture','visibility',lambda:None,lambda:attempts.append(1))
  editor.fill.assert_not_awaited();button.click.assert_not_awaited();self.assertEqual(attempts,[])

 async def test_fresh_mode_waits_for_old_conversation_to_clear_before_fill(self):
  bridge,cfg,new,editor,button=self.make_bridge();bridge.response_snapshot.return_value={'user_count':2,'assistant_count':2,'answer':''}
  attempts=[]
  with patch('browser_bridge.asyncio.sleep',new=AsyncMock()):
   with self.assertRaisesRegex(NeedsSetup,'新对话.*尚未就绪'):await bridge.send('deepseek',cfg,'fixture','visibility',lambda:None,lambda:attempts.append(1))
  editor.fill.assert_not_awaited();button.click.assert_not_awaited();self.assertEqual(attempts,[])

 async def test_new_chat_timeout_never_crosses_send_boundary(self):
  bridge,cfg,new,editor,button=self.make_bridge();new.click.side_effect=TimeoutError('fixture')
  sent=[];attempt=[]
  with self.assertRaisesRegex(NeedsSetup,'打开新对话操作超时'):await bridge.send('deepseek',cfg,'fixture','visibility',lambda:sent.append(1),lambda:attempt.append(1))
  new.click.assert_awaited_once_with(timeout=8000,no_wait_after=True)
  editor.fill.assert_not_awaited();button.click.assert_not_awaited()
  self.assertEqual(sent,[]);self.assertEqual(attempt,[])

 async def test_filling_timeout_is_unsent_with_step_name(self):
  bridge,cfg,new,editor,button=self.make_bridge();editor.fill.side_effect=TimeoutError('fixture')
  sent=[];attempt=[]
  with self.assertRaisesRegex(NeedsSetup,'读取原会话与填写问题操作超时'):await bridge.send('deepseek',cfg,'fixture','visibility',lambda:sent.append(1),lambda:attempt.append(1))
  self.assertEqual(sent,[]);self.assertEqual(attempt,[]);button.click.assert_not_awaited()

 async def test_covered_control_is_not_clicked_and_no_send_is_attempted(self):
  bridge,cfg,new,editor,button=self.make_bridge()
  bridge.inspect.return_value['controls']['new_chat_selector'].update(enabled=False,state='covered',message='入口被遮挡')
  with self.assertRaises(NeedsSetup) as failure:
   await bridge.send('deepseek',cfg,'fixture','visibility',lambda:self.fail('sent'))
  self.assertEqual(failure.exception.page_guard_code,'new_chat_blocked')
  new.click.assert_not_awaited();editor.fill.assert_not_awaited()

 async def test_challenge_appearing_during_new_chat_click_is_classified(self):
  bridge,cfg,new,editor,button=self.make_bridge(pid='qwen')
  new.click.side_effect=TimeoutError('fixture')
  bridge.pages['qwen'].evaluate.return_value=PAGE_GUARD_RESULTS['security_verification']
  with self.assertRaises(NeedsSetup) as failure:
   await bridge.send('qwen',cfg,'fixture','visibility',lambda:self.fail('sent'))
  self.assertEqual(failure.exception.page_guard_code,'security_verification')
  editor.fill.assert_not_awaited()

 async def test_original_conversation_can_be_read_without_calibrated_send_button(self):
  bridge,cfg,_,_,_=self.make_bridge()
  page=bridge.pages.pop('deepseek')
  with patch.object(bridge,'profile_saved',return_value=True),patch.object(bridge,'connect',new=AsyncMock(return_value=page)),patch.object(bridge,'restore_session',new=AsyncMock()) as restore:
   self.assertIs(await bridge.open_conversation('deepseek',{**cfg,'ready':False},page.url),page)
   restore.assert_not_awaited()

 async def test_doubao_known_empty_welcome_does_not_click_redundant_new_chat(self):
  bridge,cfg,new,editor,button=self.make_bridge();page=bridge.pages.pop('deepseek');bridge.pages['doubao']=page
  page.url=PLATFORMS['doubao']['url']
  bridge.inspect.return_value.update(composer_editable=True,fresh_chat_ready=True)
  editor.fill.side_effect=TimeoutError('stop before any send')
  with self.assertRaisesRegex(NeedsSetup,'读取原会话与填写问题操作超时'):
   await bridge.send('doubao',cfg,'fixture','visibility',lambda:None)
  new.click.assert_not_awaited();button.click.assert_not_awaited();self.assertGreaterEqual(bridge.inspect.await_count,2)

 async def test_doubao_unrecognized_welcome_never_fills(self):
  bridge,cfg,new,editor,button=self.make_bridge(pid='doubao')
  page=bridge.pages['doubao'];page.evaluate=AsyncMock(return_value=False)
  bridge.inspect.return_value['composer_editable']=True
  with patch('browser_bridge.asyncio.sleep',new=AsyncMock()):
   with self.assertRaisesRegex(NeedsSetup,'未显示可确认的空白新对话'):
    await bridge.send('doubao',cfg,'fixture','visibility',lambda:None)
  new.click.assert_not_awaited();editor.fill.assert_not_awaited();button.click.assert_not_awaited()

 async def test_doubao_conversation_opens_canonical_start_before_filling(self):
  bridge,cfg,new,editor,button=self.make_bridge(pid='doubao')
  page=bridge.pages['doubao'];page.url+='12345'
  async def go_home(url,**opts):page.url=url
  page.goto=AsyncMock(side_effect=go_home)
  bridge.inspect.return_value.update(composer_editable=True,fresh_chat_ready=True)
  response=await bridge.check_doubao_chat(cfg)
  self.assertIn('没有输入或发送',response['message'])
  page.goto.assert_awaited_once_with(PLATFORMS['doubao']['url'],wait_until='domcontentloaded',timeout=15000)
  new.click.assert_not_awaited();editor.fill.assert_not_awaited();button.click.assert_not_awaited()

 async def test_doubao_waits_when_prior_conversation_is_busy_or_has_draft(self):
  for blocked in ('draft','busy','guard'):
   with self.subTest(blocked=blocked):
    bridge,cfg,new,editor,button=self.make_bridge(pid='doubao')
    page=bridge.pages['doubao'];page.url+='12345';page.goto=AsyncMock()
    bridge.inspect.return_value.update({'composer_empty':blocked!='draft','composer_editable':True})
    if blocked=='guard':bridge.inspect.return_value.update(PAGE_GUARD_RESULTS['login_required'])
    bridge.inspect.return_value['generation_active']=blocked=='busy'
    with self.assertRaises(NeedsSetup):await bridge.check_doubao_chat(cfg)
    page.goto.assert_not_awaited();editor.fill.assert_not_awaited();button.click.assert_not_awaited()

 async def test_doubao_waits_for_button_then_requires_new_prompt_in_real_chat(self):
  bridge,cfg,new,editor,button=self.make_bridge(pid='doubao')
  page=bridge.pages['doubao'];events=[]
  initial={**bridge.inspect.return_value,'composer_editable':True,'fresh_chat_ready':True}
  filled={**initial,'composer_empty':False,'send_enabled':True}
  bridge.inspect.side_effect=[initial,initial,{**filled,'send_enabled':False},filled,initial,initial]
  editor.evaluate=AsyncMock(return_value=True)
  def clicked(**kwargs):
   events.append('click');page.url+='12345'
  button.click.side_effect=clicked
  replies=iter([{'user_count':1},{'user_count':1,'user_index':0},{'user_count':2,'user_index':1}])
  def sample(*args):
   row=next(replies,{'user_count':2,'user_index':1,'done':True,'matched':True,'answer':'ok'})
   if 'answer' not in row:events.append(row.get('user_index','baseline'))
   return row
  bridge.response_snapshot.side_effect=sample
  counter=iter(range(100))
  with patch('browser_bridge.asyncio.sleep',new=AsyncMock()),patch('browser_bridge.time.monotonic',side_effect=lambda:next(counter)):
   result=await bridge.send('doubao',cfg,'fixture','visibility',lambda:events.append('confirmed'),lambda:events.append('attempt'))
  self.assertEqual(events,['baseline','attempt','click',0,1,'confirmed'])
  self.assertEqual(result['answer'],'ok')
  button.click.assert_awaited_once();editor.press.assert_not_awaited()

 async def test_doubao_enter_with_remaining_draft_never_confirms_or_retries(self):
  bridge,cfg,new,editor,button=self.make_bridge('Enter','doubao')
  state=bridge.inspect.return_value
  state.update(composer_editable=True,fresh_chat_ready=True)
  editor.evaluate=AsyncMock(return_value=True)
  editor.fill.side_effect=lambda *a,**kw:state.update(composer_empty=False)
  events=[]
  with patch('browser_bridge.asyncio.sleep',new=AsyncMock()),self.assertRaises(NeedsSetup) as failure:
   await bridge.send('doubao',cfg,'fixture','visibility',lambda:events.append('confirmed'),lambda:events.append('attempt'))
  self.assertEqual(events,['attempt']);self.assertEqual(failure.exception.page_guard_code,'composer_draft')
  editor.press.assert_awaited_once();button.click.assert_not_awaited()

 async def test_doubao_changed_text_and_disabled_control_never_trigger_send(self):
  for enabled in (False,True):
   bridge,cfg,new,editor,button=self.make_bridge(pid='doubao')
   state=bridge.inspect.return_value
   state.update(composer_editable=True,fresh_chat_ready=True,send_enabled=enabled)
   editor.fill.side_effect=lambda *a,**kw:state.update(composer_empty=False)
   editor.evaluate=AsyncMock(return_value=False)
   with patch('browser_bridge.asyncio.sleep',new=AsyncMock()),self.assertRaises(NeedsSetup) as failure:
    await bridge.send('doubao',cfg,'fixture','visibility',lambda:self.fail('confirmed'),lambda:self.fail('attempt'))
   self.assertEqual(failure.exception.page_guard_code,'composer_draft')
   button.click.assert_not_awaited();editor.press.assert_not_awaited()

 async def test_doubao_query_route_uses_original_control(self):
  bridge,cfg,new,editor,button=self.make_bridge(pid='doubao');page=bridge.pages['doubao'];page.url+='?session=old'
  new.click.side_effect=TimeoutError('stop before send')
  with self.assertRaisesRegex(NeedsSetup,'打开新对话操作超时'):await bridge.send('doubao',cfg,'fixture','visibility',lambda:None)
  new.click.assert_awaited_once();editor.fill.assert_not_awaited();button.click.assert_not_awaited()

 async def test_send_click_timeout_is_not_retried_or_labelled_preparation(self):
  bridge,cfg,new,editor,button=self.make_bridge();button.click.side_effect=TimeoutError('fixture')
  sent=[];attempt=[]
  with self.assertRaises(TimeoutError):await bridge.send('deepseek',cfg,'fixture','visibility',lambda:sent.append(1),lambda:attempt.append(1))
  button.click.assert_awaited_once_with(timeout=10000,no_wait_after=True)
  self.assertEqual(attempt,[1]);self.assertEqual(sent,[])

 async def test_send_shortcut_timeout_also_crosses_boundary_once(self):
  bridge,cfg,new,editor,button=self.make_bridge(send_key='Enter');editor.press.side_effect=TimeoutError('fixture')
  sent=[];attempt=[]
  with self.assertRaises(TimeoutError):await bridge.send('deepseek',cfg,'fixture','visibility',lambda:sent.append(1),lambda:attempt.append(1))
  editor.press.assert_awaited_once_with('Enter',timeout=10000,no_wait_after=True)
  button.click.assert_not_awaited();self.assertEqual(attempt,[1]);self.assertEqual(sent,[])

 async def test_qwen_verification_after_send_keeps_original_conversation(self):
  bridge,cfg,new,editor,button=self.make_bridge(pid='qwen')
  page=bridge.pages['qwen'];page.url+='chat/fixture'
  page.evaluate=AsyncMock(side_effect=[PAGE_GUARD_RESULTS['ready'],PAGE_GUARD_RESULTS['security_verification']])
  sent=[]
  with patch('browser_bridge.asyncio.sleep',new=AsyncMock()):
   result=await bridge.send('qwen',cfg,'fixture','visibility',lambda:sent.append(True))
  self.assertEqual(sent,[True]);button.click.assert_awaited_once()
  self.assertEqual(result['conversation_url'],page.url);self.assertFalse(result['done'])
  self.assertEqual(result['page_guard_code'],'security_verification')
  self.assertIn('qwen',get_web_verification_holds())
  self.assertEqual(result['answer'],'');self.assertIn('安全验证',result['capture_issue'])
  self.assertTrue(bridge.page_guards['qwen']['needs_user_action'])
  page.screenshot.assert_not_awaited();self.assertEqual(bridge.response_snapshot.await_count,2)

 async def test_qwen_verification_before_shortcut_prevents_send(self):
  bridge,cfg,new,editor,button=self.make_bridge(send_key='Enter',pid='qwen')
  bridge.pages['qwen'].evaluate=AsyncMock(side_effect=[PAGE_GUARD_RESULTS['ready'],PAGE_GUARD_RESULTS['security_verification']])
  with self.assertRaisesRegex(NeedsSetup,'安全验证') as blocked:
   await bridge.send('qwen',cfg,'fixture','visibility',lambda:self.fail('Sent during verification'))
  self.assertEqual(blocked.exception.page_guard_code,'security_verification')
  self.assertTrue(blocked.exception.draft_filled)
  self.assertIn('qwen',get_web_verification_holds())
  editor.fill.assert_awaited_once();editor.press.assert_not_awaited();button.click.assert_not_awaited()

 async def test_qwen_verification_during_new_chat_stops_before_filling(self):
  bridge,cfg,new,editor,button=self.make_bridge(pid='qwen')
  bridge.pages['qwen'].evaluate=AsyncMock(return_value=PAGE_GUARD_RESULTS['security_verification'])
  with self.assertRaisesRegex(NeedsSetup,'安全验证'):
   await bridge.send('qwen',cfg,'fixture','visibility',lambda:self.fail('Sent during verification'))
  new.click.assert_awaited_once()
  editor.fill.assert_not_awaited();button.click.assert_not_awaited()
  self.assertIn('qwen',get_web_verification_holds())

 async def test_qwen_verification_after_uncertain_click_keeps_conversation(self):
  bridge,cfg,new,editor,button=self.make_bridge(pid='qwen')
  page=bridge.pages['qwen'];page.url+='chat/click-fixture'
  page.evaluate=AsyncMock(side_effect=[PAGE_GUARD_RESULTS['ready'],PAGE_GUARD_RESULTS['security_verification']])
  button.click.side_effect=TimeoutError('fixture')
  attempts=[]
  with self.assertRaisesRegex(NeedsSetup,'安全验证') as blocked:
   await bridge.send('qwen',cfg,'fixture','visibility',lambda:self.fail('Confirmed despite timeout'),lambda:attempts.append(True))
  self.assertEqual(blocked.exception.page_guard_code,'security_verification')
  self.assertEqual(blocked.exception.conversation_url,page.url)
  self.assertEqual(attempts,[True])
  button.click.assert_awaited_once()
  self.assertIn('qwen',get_web_verification_holds())

 async def test_qwen_recapture_waits_for_verification(self):
  bridge,cfg,new,editor,button=self.make_bridge(pid='qwen')
  page=bridge.pages['qwen'];page.evaluate=AsyncMock(return_value=PAGE_GUARD_RESULTS['security_verification'])
  with self.assertRaisesRegex(NeedsSetup,'安全验证'):
   await bridge.capture_verified('qwen',cfg,'fixture',page.url)
  bridge.response_snapshot.assert_not_awaited();page.screenshot.assert_not_awaited()

 async def test_successful_send_reports_attempt_before_action_and_confirmation_after(self):
  bridge,cfg,new,editor,button=self.make_bridge();events=[]
  button.click.side_effect=lambda **kwargs:events.append('action')
  counter=iter(range(100))
  with patch('browser_bridge.asyncio.sleep',new=AsyncMock()),patch('browser_bridge.time.monotonic',side_effect=lambda:next(counter)):
   result=await bridge.send('deepseek',cfg,'fixture','visibility',lambda:events.append('confirmed'),lambda:events.append('attempt'))
  self.assertEqual(events,['attempt','action','confirmed']);self.assertEqual(result['answer'],'fixture answer')
  button.click.assert_awaited_once();editor.fill.assert_awaited_once_with('fixture',timeout=10000)
