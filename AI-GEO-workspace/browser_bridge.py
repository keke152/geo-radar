"""Dedicated, visible Edge profiles. Human login and selector calibration are required."""
import asyncio,os,re,time
import geo_limits
from urllib.parse import urlsplit
from config import PLATFORMS
from projects import project_home
from controls import CONTROL_SCAN,DOUBAO_EMPTY_HOME_SCAN
from responses import RESPONSE_SCAN,patterns
from capture_viewport import REPLY_VIEWPORT
from page_guard import PAGE_GUARD_SCAN,PAGE_GUARD_RESULTS
from storage import get_meta,hold_web_verification

class NeedsSetup(Exception):pass


def page_block(result):
 failure=NeedsSetup(result['message'])
 failure.page_guard_code=result.get('code')
 return failure

def preparation_block(code,message):
 failure=NeedsSetup(message)
 failure.page_guard_code=code
 return failure

def preparation_failure(step,error):
 """Preparation is before the send boundary, so its failure is safe to resume."""
 timed_out=type(error).__name__=='TimeoutError'
 reason='操作超时' if timed_out else '操作未完成'
 failure=NeedsSetup(f'{step}{reason}。本次尚未触发发送，请检查该平台页面或重新识别控件后继续原任务。')
 failure.phase=step
 failure.send_attempted=False
 return failure

def browser_launch_failure(error):
 text=str(error).lower()
 if any(marker in text for marker in ('processsingleton','user data directory is already in use','exitcode=21','exitcode= 21')):
  return 'profile_busy','豆包等平台的这份专用浏览器资料正由另一个进程使用，工作台尚未接管。请关闭该平台的旧专用Edge窗口，再点打开登录；无需重装Edge。'
 if any(marker in text for marker in ('executable doesn\'t exist','executable does not exist','distribution \'msedge\' is not found')):
  return 'edge_missing','未找到Microsoft Edge程序，请安装Edge后重新打开。'
 return 'launch_failed','未能连接到工作台管理的专用Edge会话。若平台窗口已经开着，请关闭旧的该平台专用窗口后重试；这不代表没有安装Edge。'

PICKER=r'''(kind)=>{
 if(window.__junhePickerCleanup)window.__junhePickerCleanup();
 window.__junhePick=null;
 const note=document.createElement('div');note.id='junhe-picker-notice';
 const titles={composer:'输入框',send_button:'发送按钮',new_chat_selector:'新对话按钮',reply_selector:'回答区域'};
 note.textContent='正在标定'+titles[kind]+'：请点击对应控件，只记录位置，不发送。按ESC取消后可正常操作网页。';
 Object.assign(note.style,{position:'fixed',top:'12px',left:'50%',transform:'translateX(-50%)',maxWidth:'calc(100vw - 32px)',boxSizing:'border-box',zIndex:2147483647,padding:'12px 18px',borderRadius:'10px',background:'#123d32',color:'white',font:'14px/1.6 sans-serif',boxShadow:'0 8px 30px #0003',pointerEvents:'none'});
 document.documentElement.appendChild(note);
 let hovered;
 const over=e=>{if(hovered)hovered.style.outline=hovered.__junheOutline||'';hovered=e.target;hovered.__junheOutline=hovered.style.outline;hovered.style.outline='2px solid #e39832';};
 const cleanup=()=>{document.removeEventListener('click',click,true);document.removeEventListener('mouseover',over,true);document.removeEventListener('keydown',key,true);if(hovered)hovered.style.outline=hovered.__junheOutline||'';note.remove();window.__junhePickerCleanup=null;};
 const key=e=>{if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();window.__junhePick={cancelled:true};cleanup();}};
 const freshLabel=e=>/^(?:新对话|开启新对话|newchat)(?:ctrl\+?j)?$/i.test((e.innerText||'').replace(/[\s\u200B\uFEFF]/g,''));
 const freshTarget=e=>{
  let target=null;
  for(let node=e,depth=0;node&&node!==document.body&&depth<7;node=node.parentElement,depth++){
   if(node.matches('textarea,input,[contenteditable=true]')||node.isContentEditable||node.closest('[contenteditable=true]'))break;
   if(node.matches('button,[role=button],a[href],input[type=submit],input[type=button]'))return null;
   const rect=node.getBoundingClientRect(),style=getComputedStyle(node);
   if(node.tagName==='DIV'&&rect.width&&rect.height&&style.visibility!=='hidden'&&freshLabel(node)&&style.cursor==='pointer'&&rect.width>=72&&rect.width<=480&&rect.height>=28&&rect.height<=96&&!node.querySelector('textarea,input,[contenteditable=true]'))target=node;
  }
  return target;
 };
 const click=e=>{
  e.preventDefault();e.stopImmediatePropagation();
  let el=e.target;
  if(kind==='send_button'||kind==='new_chat_selector'){
   let target=kind==='new_chat_selector'?freshTarget(el):null;
   for(let node=el,depth=0;!target&&node&&node!==document.body&&depth<7;node=node.parentElement,depth++){
    if(node.matches('textarea,input,[contenteditable=true]'))break;
    if(node.matches('button,[role=button],a[href]')){target=node;break;}
    if(!node.matches('svg,path,use')&&/send|submit|button|btn|enter[-_](button|icon)/i.test(typeof node.className==='string'?node.className:'')&&getComputedStyle(node).cursor==='pointer'){target=node;break;}
   }
   if(!target){const error=kind==='new_chat_selector'?'这个位置不是可识别的新对话入口。请点击“开启新对话”等完整按钮区域，或按ESC取消后重新选择。':'这个位置不是可点击按钮。请点发送图标外层的按钮，或取消后在工作台明确选择发送快捷键。';window.__junhePick={kind,invalid:true,error};note.textContent=error;return;}
   el=target;
  }
  if(kind==='composer'){
   el=el.closest('textarea,input:not([type]),input[type=text],input[type=search],[contenteditable=true],[role=textbox]');
   if(!el||el.disabled||el.readOnly||(!(el instanceof HTMLTextAreaElement)&&!(el instanceof HTMLInputElement)&&!el.isContentEditable)){
    const error='这里不是可编辑输入框，请点击能输入文字的区域。看不到时按ESC取消，再使用工作台的“定位输入框”。';
    window.__junhePick={kind,invalid:true,error};note.textContent=error;return;
   }
  }
  const tag=el.tagName.toLowerCase();let selector='';
  for(const attr of ['data-testid','aria-label','placeholder','title']){const value=el.getAttribute(attr);if(value&&value.length<100){const trial=tag+'['+attr+'="'+CSS.escape(value)+'"]';if(document.querySelectorAll(trial).length===1){selector=trial;break;}}}
  if(!selector&&el.id&&document.querySelectorAll('#'+CSS.escape(el.id)).length===1)selector='#'+CSS.escape(el.id);
  if(!selector){let node=el,parts=[];while(node&&node!==document.body){let n=1;for(let s=node.previousElementSibling;s;s=s.previousElementSibling)if(s.tagName===node.tagName)n++;parts.unshift(node.tagName.toLowerCase()+':nth-of-type('+n+')');node=node.parentElement;}selector='body > '+parts.join(' > ');}
  window.__junhePick={kind,selector};cleanup();
 };
 window.__junhePickerCleanup=cleanup;document.addEventListener('click',click,true);document.addEventListener('mouseover',over,true);document.addEventListener('keydown',key,true);
}'''

def doubao_chat_route(url):
 parts=urlsplit(url)
 if parts.scheme!='https' or parts.netloc not in ('doubao.com','www.doubao.com') or parts.query or parts.fragment:
  return ''
 if parts.path.rstrip('/')=='/chat':return 'home'
 return 'conversation' if re.fullmatch(r'/chat/\d+/?',parts.path) else ''


class BrowserBridge:
 def __init__(self):
  self.playwright=None;self.contexts={};self.pages={};self.lock=asyncio.Lock();self.platform_locks={}
  self.connection_locks={};self.window_lock=asyncio.Lock();self.startup_lock=asyncio.Lock();self.navigation_errors={};self.connection_errors={}
  self.window_recovery={};self.page_guards={};self.navigation_retries={}
 def login_page(self,pid,url):
  target=urlsplit(url)
  return pid=='zhihu' and target.scheme=='https' and target.hostname in ('www.zhihu.com','zhihu.com') and target.path.rstrip('/') in ('/signin','/login')
 async def page_guard(self,pid,page,config=None,*,strict=False):
  result=await page.evaluate(PAGE_GUARD_SCAN,{'pid':pid,'config':config or {}})
  if not isinstance(result,dict) or result.get('code') not in PAGE_GUARD_RESULTS:
   if strict:raise NeedsSetup('未能确认平台页面状态，请保持专用窗口打开后重新检查。')
   result=PAGE_GUARD_RESULTS['ready']
  result=dict(PAGE_GUARD_RESULTS[result['code']])
  if result['code']=='security_verification' and self.page_guards.get(pid,{}).get('code')!='security_verification':
   hold_web_verification(pid)
  self.page_guards[pid]=result
  return result
 def profile_saved(self,pid):
  return (project_home()/'browser-profiles'/pid/'Default').is_dir()
 def current_page(self,pid):
  page=self.pages.get(pid)
  if page is not None and not page.is_closed():return page
  context=self.contexts.get(pid)
  for candidate in reversed(getattr(context,'pages',[]) if context else []):
   if candidate.is_closed():continue
   try:self.valid_page(pid,candidate)
   except NeedsSetup:
    if not self.login_page(pid,candidate.url):continue
   self.pages[pid]=candidate;return candidate
  return None
 def connection_state(self,pid):
  page=self.current_page(pid);opened=page is not None
  return {'open':opened,'url':page.url if opened else '',
          'navigation_error':self.navigation_errors.get(pid,'') if opened else '',
          'connection_error':self.connection_errors.get(pid,{}).get('message','') if not opened else '',
          'reason':self.connection_errors.get(pid,{}).get('code','not_connected') if not opened else 'connected',
          'profile_saved':self.profile_saved(pid),
          'window_recovery':self.window_recovery.get(pid,{}),'page_guard':self.page_guards.get(pid,{}),
          'navigation_retry_seconds':max(0,int(self.navigation_retries.get(pid,{}).get('next',0)-time.monotonic()+.999)),
          'login_verified':False,'note':'已保存登录资料可尝试恢复；窗口连接和账号登录分别检查'}
 async def _ensure_interactable_window(self,pid,page=None):
  """Restore only a minimized owned Chromium window; preserve other bounds.

  bring_to_front alone can leave an Edge native window minimized. Its page is
  connected but animation-frame/actionability checks can then stall. The CDP
  call changes no account settings, contents, ordinary size or maximized state.
  """
  page=page or self.current_page(pid)
  context=self.contexts.get(pid) or getattr(page,'context',None)
  if page is None or not context or not callable(getattr(context,'new_cdp_session',None)):
   return {'checked':False,'restored':False,'state':'unsupported'}
  session=None;state='unknown'
  try:
   session=await asyncio.wait_for(context.new_cdp_session(page),timeout=3)
   info=await asyncio.wait_for(session.send('Browser.getWindowForTarget'),timeout=3)
   state=info.get('bounds',{}).get('windowState','unknown')
   if state=='minimized':
    await asyncio.wait_for(session.send('Browser.setWindowBounds',{'windowId':info['windowId'],'bounds':{'windowState':'normal'}}),timeout=3)
    result={'checked':True,'restored':True,'state':'normal','previous_state':'minimized'}
   else:result={'checked':True,'restored':False,'state':state}
   self.window_recovery[pid]=result
   return result
  except Exception as exc:
   result={'checked':False,'restored':False,'state':state}
   self.window_recovery[pid]=result
   if state=='minimized':raise NeedsSetup('该平台专用Edge已最小化，自动恢复窗口未完成。请在任务栏还原该窗口，再继续原任务；本次尚未触发发送。') from exc
   # CDP window controls may be unsupported by a non-Chromium fixture or host.
   # Preserve existing behavior; normal page diagnostics remain available.
   return result
  finally:
   if session:
    try:await asyncio.wait_for(session.detach(),timeout=2)
    except Exception:pass
 async def connect(self,pid):
  async with self.connection_locks.setdefault(pid,asyncio.Lock()):
   if geo_limits.enabled():
    # Count, launch and register under one lock, including two fast clicks.
    async with self.window_lock:
     issue=geo_limits.window_issue(self,pid)
     if issue:raise NeedsSetup(issue)
     return await self._connect(pid)
   return await self._connect(pid)
 async def _connect(self,pid):
  if os.getenv('GEO_SERVER_MODE') in ('api','preview'):
   raise NeedsSetup('服务器未启用图形桌面网页执行，请在服务器桌面启动 --web 模式。')
  async with self.startup_lock:
   if self.playwright is None:
    from playwright.async_api import async_playwright
    self.playwright=await async_playwright().start()
  context=self.contexts.get(pid)
  if context and not context.pages:
   try:await context.close()
   except Exception:pass
   self.contexts.pop(pid,None);context=None
  if context is None:
   try:
    # Use the actual native client size: a fixed emulated height can place a
    # bottom-fixed composer below the physical Edge window on smaller screens.
    context=await self.playwright.chromium.launch_persistent_context(str(project_home()/'browser-profiles'/pid),channel='msedge',headless=os.getenv('JUNHE_BROWSER_HEADLESS')=='1',no_viewport=True,args=['--start-maximized'],accept_downloads=False)
   except Exception as exc:
    code,message=browser_launch_failure(exc);self.connection_errors[pid]={'code':code,'message':message}
    raise NeedsSetup(message) from exc
   self.contexts[pid]=context
  self.connection_errors.pop(pid,None)
  page=self.current_page(pid);navigate=False
  if page is None or page.is_closed():
   page=context.pages[0] if context.pages else await context.new_page();self.pages[pid]=page
   navigate=True
  if page.url in ('about:blank','') or self.navigation_errors.get(pid):navigate=True
  if self.login_page(pid,page.url):navigate=False
  if navigate and time.monotonic()<self.navigation_retries.get(pid,{}).get('next',0):navigate=False
  if navigate:
   try:
    await page.goto(PLATFORMS[pid]['url'],wait_until='domcontentloaded',timeout=25000)
    self.navigation_errors.pop(pid,None)
    self.navigation_retries.pop(pid,None)
   except Exception:
    if page.is_closed():raise NeedsSetup('专用Edge窗口已关闭，请重新点击打开登录')
    self.navigation_errors[pid]='网页加载未确认，请在专用Edge中检查网络/刷新；没有登录或发送任何内容'
    failures=self.navigation_retries.get(pid,{}).get('failures',0)+1
    self.navigation_retries[pid]={'failures':failures,'next':time.monotonic()+min(30*2**min(failures-1,4),300)}
  await self._ensure_interactable_window(pid,page)
  await page.bring_to_front()
  return page
 async def restore_session(self,pid,config):
  if not config['ready'] or not self.profile_saved(pid):raise NeedsSetup('请先在平台连接中本人登录并保存标定配置')
  try:
   await self.connect(pid)
   attempts=24 if pid=='doubao' else 5
   needs_new=config.get('conversation_mode','fresh')=='fresh' and config['new_chat_selector']
   for attempt in range(attempts):
    result=await self.inspect(pid,config)
    if result.get('needs_user_action'):raise page_block(result)
    if result.get('composer_editable'):
     if result.get('composer_empty') is False:
      raise preparation_block('composer_draft','已恢复窗口，输入框中有未发送草稿，请先在专用窗口处理。')
     # The sidebar can mount later than the composer when restoring a session.
     if not needs_new or result.get('new_chat_found') or (pid=='doubao' and doubao_chat_route(result.get('url',''))):break
    if attempt+1<attempts:await asyncio.sleep(.5)
  except NeedsSetup:raise
  except Exception as exc:raise preparation_failure('恢复浏览器与检查输入框',exc) from exc
  if not result.get('composer_editable'):raise NeedsSetup('已恢复专用窗口和本机资料，但输入框尚不可用。请本人确认登录是否过期，或重新识别输入框；问题未发送。')
  # Several consumer pages only mount the send button after the editor has text.
  # Its absence in that explicit empty-editor state is checked again after fill,
  # never treated as proof of logout or permission to send without a control.
  send_state=result.get('controls',{}).get('send_button',{}).get('state')
  awaiting_text=result.get('composer_empty') and send_state=='missing_when_empty'
  if config['send_button'] and not result.get('send_found') and not awaiting_text:raise NeedsSetup('已恢复窗口，发送控件需要重新检查；请到连接向导自动识别控件。问题未发送。')
  route=doubao_chat_route(result.get('url','')) if pid=='doubao' else ''
  if needs_new and not result.get('new_chat_found') and not route:raise preparation_block('new_chat_blocked','已恢复窗口，请检查新对话入口是否有遮挡或需要重新识别。')
  return result
 def valid_page(self,pid,page):
  host=(urlsplit(page.url).hostname or '').lower()
  allowed=(urlsplit(PLATFORMS[pid]['url']).hostname or '').lower()
  root=allowed.removeprefix('www.')
  if host.removeprefix('www.')!=root and not host.endswith('.'+root):raise NeedsSetup('当前页面仍在登录或跳转，请完成登录并回到平台问答页')
 async def first_visible(self,page,selector):
  try:
   candidates=page.locator(selector)
   for i in range(min(await candidates.count(),20)):
    item=candidates.nth(i)
    if await item.is_visible():return item
  except Exception:pass
  return None
 async def inspect(self,pid,config,include_candidates=False,*,strict_guard=False):
  page=self.current_page(pid)
  if page is None or page.is_closed():return {**self.connection_state(pid),'composer_found':False,'composer_editable':False,'composer_in_view':False,'send_found':False,'new_chat_found':False,'reply_found':False}
  guard=await self.page_guard(pid,page,config,strict=strict_guard) if strict_guard else await self.page_guard(pid,page,config)
  if guard['needs_user_action']:
   return {**self.connection_state(pid),**guard,'composer_found':False,'composer_editable':False,'composer_in_view':False,'send_found':False,'new_chat_found':False,'reply_found':False,'suggestions':{},'controls':{key:{'state':'blocked','found':False,'enabled':False,'message':guard['message']} for key in ('composer','send_button','new_chat_selector','reply_selector')}}
  self.valid_page(pid,page)
  result=await page.evaluate(CONTROL_SCAN,{'config':config,'include_candidates':include_candidates})
  if pid=='doubao' and doubao_chat_route(page.url)=='home' and result.get('composer_editable') and result.get('composer_empty'):
   result['fresh_chat_ready']=bool(await page.evaluate(DOUBAO_EMPTY_HOME_SCAN))
  if result['composer_found']:self.navigation_errors.pop(pid,None);self.navigation_retries.pop(pid,None)
  return {**self.connection_state(pid),**guard,**result}
 async def cancel_pick(self,pid):
  page=self.current_page(pid)
  if page and not page.is_closed():
   await page.evaluate('()=>{if(window.__junhePickerCleanup)window.__junhePickerCleanup();window.__junhePick=null;}')
 async def reveal(self,pid,config):
  page=self.current_page(pid)
  if page is None or page.is_closed():raise NeedsSetup('请先打开专用Edge窗口')
  self.valid_page(pid,page);await self._ensure_interactable_window(pid,page);await self.cancel_pick(pid)
  composer=await self.first_visible(page,config['composer'])
  if not composer:raise NeedsSetup('当前问答页未找到输入框。请本人确认已登录、已进入新对话；若布局变更，请重新点选输入框。')
  await composer.scroll_into_view_if_needed(timeout=5000);await page.bring_to_front()
  return await self.inspect(pid,config)
 async def pick(self,pid,kind):
  page=await self.connect(pid);self.valid_page(pid,page)
  if kind=='composer':
   composer=await self.first_visible(page,'textarea, [contenteditable="true"]')
   if composer:await composer.scroll_into_view_if_needed(timeout=5000)
  await page.evaluate(PICKER,kind)
 async def picked(self,pid):
  page=self.current_page(pid)
  if page is None or page.is_closed():return None
  result=await page.evaluate('window.__junhePick || null')
  if result:await page.evaluate('window.__junhePick=null')
  return result
 async def capture_existing(self,pid,config,prompt,conversation_url=''):
  if pid!='doubao':raise NeedsSetup('当前按问题恢复回答仅支持已校准的豆包网页')
  async with self.platform_locks.setdefault(pid,asyncio.Lock()):
   page=self.current_page(pid)
   if page is None or page.is_closed():raise NeedsSetup('请先连接工作台管理的豆包专用窗口')
   self.valid_page(pid,page)
   if conversation_url:
    target=urlsplit(conversation_url);allowed=urlsplit(PLATFORMS[pid]['url'])
    if target.scheme!='https' or target.hostname!=allowed.hostname or not re.fullmatch(r'/chat/\d+',target.path) or target.query or target.fragment:raise NeedsSetup('会话链接必须是当前豆包站点的具体对话地址')
    if page.url!=conversation_url:await page.goto(conversation_url,wait_until='domcontentloaded',timeout=25000)
   await page.wait_for_selector('[data-testid="message-list"]',state='attached',timeout=20000)
   answer='';last='';stable=0;sample={}
   for _ in range(30):
    sample=await self.response_snapshot(pid,config,prompt)
    current=sample.get('answer','')
    if current:
     stable=stable+1 if current==last else 0;last=current;answer=current
     if stable>=3:break
    await asyncio.sleep(1)
   if not answer.strip():raise NeedsSetup('没有找到这条测试问题对应的回答，未改用后续提问的回答，也没有重发。请在该会话回到原问题后重试获取。')
   return {'answer':answer[:100000],'conversation_url':page.url,'links':list(dict.fromkeys(sample.get('links',[]))),
           'later_turns':sample.get('later_turns',False),'note':'按原始测试问题匹配到其后一条AI回答；没有重新发送问题。'}
 async def response_snapshot(self,pid,config,prompt,baseline=None,diagnostic=False):
  page=self.current_page(pid)
  if page is None:raise NeedsSetup('专用窗口未连接')
  arguments={'prompt':prompt,'pattern':patterns(pid),'reply_selector':config.get('reply_selector',''),'baseline':baseline,'diagnostic':diagnostic}
  result=await page.evaluate(RESPONSE_SCAN,arguments)
  if diagnostic or pid!='doubao' or result.get('matched') or result.get('user_count') or not result.get('assistant_count'):return result
  # A long answer can virtualize the preceding question. Recover only the
  # conversation viewport and still require the full original prompt plus its
  # adjacent answer; a lone visible assistant is never accepted as evidence.
  original_url=page.url
  viewport=await page.evaluate(REPLY_VIEWPORT,{'action':'top'})
  if not viewport.get('moved'):return result
  try:
   for _ in range(4):
    await asyncio.sleep(.2)
    if page.url!=original_url:return result
    recovered=await page.evaluate(RESPONSE_SCAN,arguments)
    if recovered.get('matched'):
     return {**recovered,'viewport_recovered':True}
    result=recovered
   return result
  finally:
   if not page.is_closed() and page.url==original_url:
    try:await page.evaluate(REPLY_VIEWPORT,{'action':'restore','top':viewport['previous_top']})
    except Exception:pass
 async def open_conversation(self,pid,config,url):
  page=self.current_page(pid)
  if page is None:
   if not self.profile_saved(pid):raise NeedsSetup('请先连接该平台的专用窗口，再采集原会话。')
   page=await self.connect(pid)
  await self._ensure_interactable_window(pid,page)
  guard=await self.page_guard(pid,page,config)
  if guard['needs_user_action']:raise page_block(guard)
  if not url or page.url==url:return page
  target=urlsplit(url);root=(urlsplit(PLATFORMS[pid]['url']).hostname or '').removeprefix('www.')
  host=(target.hostname or '').removeprefix('www.')
  if target.scheme!='https' or target.username or target.password or (host!=root and not host.endswith('.'+root)):raise NeedsSetup('原会话地址不属于当前平台，未切换页面')
  state=await self.inspect(pid,config)
  if state.get('needs_user_action'):raise page_block(state)
  if not state.get('composer_empty',True):raise NeedsSetup('当前平台有未发送内容，未切换会话，请先保存或清空草稿')
  try:await page.goto(url,wait_until='domcontentloaded',timeout=25000)
  except Exception as exc:
   # A single provider navigation can replace its own document during load.
   # Observe that navigation, never repeat it or operate any send control.
   if page.is_closed() or 'net::ERR_ABORTED' not in str(exc):
    raise NeedsSetup('原会话页面加载失败，请检查专用窗口中的网络或登录状态。') from exc
  return page
 async def capture_verified(self,pid,config,prompt,url):
  async with self.platform_locks.setdefault(pid,asyncio.Lock()):
   page=await self.open_conversation(pid,config,url)
   last='';changed=time.monotonic();result={};began=time.monotonic()
   expected_path=urlsplit(url).path.rstrip('/') if pid=='qwen' and url else ''
   while time.monotonic()-began<30:
    try:
     self.valid_page(pid,page)
     guard=await self.page_guard(pid,page,config)
     if guard['needs_user_action']:raise page_block(guard)
     result=await self.response_snapshot(pid,config,prompt)
    except NeedsSetup:raise
    except Exception as exc:
     if page.is_closed() or 'execution context was destroyed' not in str(exc).lower():raise
     last='';result={}
     await asyncio.sleep(.5)
     continue
    if result.get('conversation_missing'):raise NeedsSetup(result['capture_issue']+'。原问题未重发。')
    if expected_path.startswith('/chat/') and urlsplit(page.url).path.rstrip('/')!=expected_path:
     if time.monotonic()-began>4:raise NeedsSetup('千问已跳转到其他页面，未能打开保存的原对话。请在平台历史记录中核对原问题。')
     result={};last=''
     await asyncio.sleep(.5)
     continue
    answer=result.get('answer','')
    if answer:
     if answer!=last:changed=time.monotonic();last=answer
     result['stable']=time.monotonic()-changed>=2.4
     if result.get('done') and not result.get('busy') and result['stable']:break
    else:last=''
    await asyncio.sleep(.8)
   if not result.get('answer','').strip():raise NeedsSetup((result.get('capture_issue') or '没有可靠匹配到原问题与回答')+'；未覆盖原记录，也没有重新提问')
   from storage import ident
   folder=project_home()/'screenshots';folder.mkdir(exist_ok=True);name=ident()+'.png'
   try:await page.screenshot(path=str(folder/name),timeout=5000)
   except Exception:name=''
   return {**result,'conversation_url':page.url,'screenshot':name}
 async def prepare_doubao_chat(self,page,config,initial):
  """Open the normal Doubao chat start page and verify an empty conversation before typing."""
  route=doubao_chat_route(page.url)
  if not route:return None
  if initial.get('needs_user_action'):raise page_block(initial)
  if not initial.get('composer_editable') or initial.get('composer_empty') is not True:
   raise NeedsSetup('当前豆包输入框尚未就绪或有未发送的草稿，请先检查专用窗口。')
  if route=='conversation':
   if initial.get('generation_active'):raise NeedsSetup('豆包还在生成原会话的回答，请等回答结束后再打开新对话。')
   await page.goto(PLATFORMS['doubao']['url'],wait_until='domcontentloaded',timeout=15000)
  state=initial
  for attempt in range(24):
   if route=='conversation' or attempt:state=await self.inspect('doubao',config)
   if state.get('needs_user_action'):raise page_block(state)
   if state.get('composer_empty') is False:raise preparation_block('composer_draft','豆包输入框有未发送草稿，请先在专用窗口处理。')
   if (doubao_chat_route(page.url)=='home' and state.get('composer_editable')
       and state.get('fresh_chat_ready')):
    return True
   if attempt<23:await asyncio.sleep(.25)
  raise NeedsSetup('豆包未显示可确认的空白新对话。请检查专用窗口中的对话状态；本次尚未发送问题。')

 async def check_doubao_chat(self,config):
  async with self.platform_locks.setdefault('doubao',asyncio.Lock()):
   page=self.current_page('doubao')
   if page is None or page.is_closed():raise NeedsSetup('请先在第一步打开豆包专用窗口。')
   await self._ensure_interactable_window('doubao',page)
   initial=await self.inspect('doubao',config)
   if initial.get('needs_user_action'):raise page_block(initial)
   if not await self.prepare_doubao_chat(page,config,initial):
    raise NeedsSetup('请在豆包专用窗口打开首页或普通对话，再检查新对话。')
   return {'message':'已确认豆包空白新对话和可编辑输入框，本次没有输入或发送问题。'}

 async def _doubao_ready_to_send(self,page,config,composer,prompt):
  """Tiptap updates the editor and enables the send control asynchronously."""
  original_url=page.url
  for _ in range(25):
   await asyncio.sleep(.2)
   state=await self.inspect('doubao',config)
   if state.get('needs_user_action'):raise page_block(state)
   if page.url!=original_url:raise NeedsSetup('豆包填写后页面已切换，请核对原会话。')
   if state.get('composer_empty') is not False or state.get('generation_active'):continue
   button=None
   if config['send_button']:
    if not state.get('send_enabled'):continue
    selector=state['controls']['send_button'].get('selector') or config['send_button']
    button=await self.first_visible(page,selector)
    if button is None or not await button.is_enabled():continue
   # Compare in the page. Do not log editor content or send a changed draft.
   if await composer.evaluate(r"""(el,{expected,shortcut})=>{
    const norm=s=>s.replace(/[\u200B\uFEFF]/g,'').replace(/\s+/g,' ').trim();
    // The same async button state also gates Enter on the new editor.
    const send=shortcut && document.querySelector('button[data-testid="chat_input_send_button"]');
    if(send && (send.disabled || send.getAttribute('aria-disabled')==='true'))return false;
    return !el.querySelector('img,video,audio,[data-attachment],[data-mention]') &&
           !!norm(expected) && norm(el.value ?? el.innerText)===norm(expected);
   }""",{'expected':prompt,'shortcut':button is None},timeout=1500):
    return button
  if state.get('composer_empty') is False:
   error=preparation_block('composer_draft','豆包输入内容与原问题不符或发送按钮尚未就绪，已保留草稿。')
   error.draft_filled=True
   raise error
  raise NeedsSetup('豆包输入框未能保留完整问题，请检查当前页面。')

 async def _confirm_doubao_send(self,page,config,prompt,baseline):
  """A resolved keypress/click is not an acknowledgement. Never resend here."""
  for _ in range(30):
   await asyncio.sleep(.4)
   state=await self.inspect('doubao',config)
   if state.get('needs_user_action'):
    error=page_block(state)
    error.conversation_url=page.url
    raise error
   # The home view may first create a provisional /chat/local_... message.
   if doubao_chat_route(page.url)!='conversation':continue
   sample=await self.response_snapshot('doubao',config,prompt,baseline)
   if sample.get('user_index',-1)>=baseline.get('user_count',0):return
  if state.get('composer_empty') is False:
   error=preparation_block('composer_draft','豆包输入框仍有草稿，发送未确认。请核对原窗口。')
  else:
   error=NeedsSetup('豆包对话中未确认本次完整提问，请核对原会话。')
  error.conversation_url=page.url
  raise error

 async def send(self,pid,config,prompt,mode,on_sent,on_attempt=None):
  async with self.platform_locks.setdefault(pid,asyncio.Lock()):
   page=self.current_page(pid)
   if page is None or page.is_closed():raise NeedsSetup('请先打开该平台的专用浏览器，并由本人完成登录')
   if not config['ready']:raise NeedsSetup('请先标定输入框、发送按钮，并确认平台已校准')
   filled=False
   step='检查输入框与未发送草稿'
   try:
    await self._ensure_interactable_window(pid,page)
    initial=await self.inspect(pid,config)
    if initial.get('needs_user_action'):raise page_block(initial)
    self.valid_page(pid,page)
    if initial.get('composer_empty') is False:raise preparation_block('composer_draft','当前平台输入框有未发送草稿，请先在专用窗口处理。')
    fresh=config.get('conversation_mode','fresh')=='fresh'
    previous_url=page.url;previous_messages=None
    empty_home=False
    if fresh and pid=='doubao' and doubao_chat_route(page.url):
     step='打开豆包空白新对话'
     empty_home=await self.prepare_doubao_chat(page,config,initial)
    if fresh and config['new_chat_selector'] and not empty_home:
     step='读取前一轮对话'
     previous_messages=await self.response_snapshot(pid,config,prompt)
     # Prefer the actionable outer control found by the scanner. Its selector
     # is used for this execution only; saved calibration is not rewritten.
     control=initial.get('controls',{}).get('new_chat_selector',{})
     step='打开新对话'
     if not control.get('found') or control.get('enabled') is False:
      raise preparation_block('new_chat_blocked',control.get('message') or '新对话入口不可用，请检查平台窗口并重新识别控件。')
     new=await self.first_visible(page,control['selector'])
     if not new:raise preparation_block('new_chat_blocked','新对话按钮已消失，请检查平台窗口并重新识别入口。')
     await new.click(timeout=8000,no_wait_after=True)
    elif fresh and mode=='visibility' and not empty_home:raise NeedsSetup('独立检查需要新对话入口；连续会话可在创建时另行选择')
    step='等待新对话输入框'
    composer=None
    for attempt in range(16):
     if pid=='qwen':
      guard=await self.page_guard(pid,page,config)
      if guard['needs_user_action']:raise page_block(guard)
     composer=await self.first_visible(page,config['composer'])
     if composer and await composer.is_editable():
      # A newly clicked SPA route can briefly retain the old editable composer.
      # If messages were observable, wait until that conversation is gone (or
      # the page has changed) before placing a fresh question into the editor.
      prior_content=previous_messages and (previous_messages.get('user_count',0) or previous_messages.get('assistant_count',0))
      if not prior_content or page.url!=previous_url:break
      current_messages=await self.response_snapshot(pid,config,prompt)
      if not current_messages.get('user_count',0) and not current_messages.get('assistant_count',0):break
     composer=None
     if attempt<15:await asyncio.sleep(.25)
    if not composer:raise NeedsSetup('新对话或可编辑输入框尚未就绪，可能需要登录、完成验证码或重新识别；本次尚未发送问题')
    step='读取原会话与填写问题'
    baseline=await self.response_snapshot(pid,config,prompt)
    # The conversation read may take time. Recheck the editor immediately before fill.
    ready=await self.inspect(pid,config)
    if ready.get('needs_user_action'):raise page_block(ready)
    if empty_home and (doubao_chat_route(page.url)!='home' or not ready.get('fresh_chat_ready')):
     raise NeedsSetup('豆包页面已离开空白新对话，请重新检查；本次尚未发送问题。')
    if ready.get('composer_empty') is False:raise preparation_block('composer_draft','准备期间输入框出现了未发送草稿，请先在专用窗口处理。')
    if ready.get('composer_empty') is not True or ready.get('generation_active'):
     raise NeedsSetup('未能确认输入框为空且回答已结束，已停止填写。')
    await composer.fill(prompt,timeout=10000)
    filled=True
    old_text='';old_count=0
    if config['reply_selector']:
     try:
      reply=page.locator(config['reply_selector'])
      old_count=await reply.count()
      if old_count:old_text=await reply.last.inner_text(timeout=2000)
     except Exception:pass
    step='检查发送控件'
    button=None
    if pid=='doubao' and (config['send_button'] or config['send_key'] in ('Enter','Control+Enter')):
     button=await self._doubao_ready_to_send(page,config,composer,prompt)
    elif config['send_button']:
     checked=await self.inspect(pid,config)
     if checked.get('needs_user_action'):raise page_block(checked)
     if not checked['send_found']:raise preparation_block('composer_draft','问题已填入，未找到发送按钮。请先核对专用窗口。')
     button=await self.first_visible(page,checked['controls']['send_button'].get('selector') or config['send_button'])
     if button is None or not await button.is_enabled():raise preparation_block('composer_draft','问题已填入，发送按钮不可用。请先核对专用窗口。')
    elif config['send_key'] not in ('Enter','Control+Enter'):raise NeedsSetup('尚未标定发送按钮或指定发送快捷键')
    elif pid=='qwen':
     checked=await self.page_guard(pid,page,config)
     if checked['needs_user_action']:raise page_block(checked)
   except NeedsSetup as exc:
    # Once filled, a person may submit the draft while the platform is held.
    if filled:exc.draft_filled=True
    raise
   except Exception as exc:
    if step=='打开新对话' and type(exc).__name__=='TimeoutError':
     try:guard=await self.page_guard(pid,page,config)
     except Exception:guard={}
     if guard.get('needs_user_action'):raise page_block(guard) from exc
     raise preparation_block('new_chat_blocked','打开新对话操作超时，请检查专用窗口中的弹窗、遮挡或已失效的入口。') from exc
    if filled:
     error=preparation_block('composer_draft','问题已填入，发送控件检查未完成。请先核对专用窗口。')
     error.draft_filled=True
     raise error from exc
    raise preparation_failure(step,exc) from exc
   # The engine can distinguish a preparation failure from an action whose
   # effect may already have reached the platform. No action below is retried.
   if on_attempt:on_attempt()
   try:
    if button is not None:await button.click(timeout=10000,no_wait_after=True)
    else:await composer.press(config['send_key'],timeout=10000,no_wait_after=True)
   except Exception:
    if not page.is_closed():
     try:guard=await self.page_guard(pid,page,config)
     except Exception:pass
     else:
      if guard['needs_user_action']:
       error=page_block(guard)
       error.conversation_url=page.url
       raise error
    raise
   if pid=='doubao':await self._confirm_doubao_send(page,config,prompt,baseline)
   on_sent()
   answer='';last='';changed=time.monotonic();sample={};began=time.monotonic()
   while time.monotonic()-began<90:
    await asyncio.sleep(.8)
    try:
     guard=await self.page_guard(pid,page,config)
     if guard['needs_user_action']:
      return {**sample,'answer':answer if sample.get('matched') else '', 'done':False,
              'screenshot':'','conversation_url':page.url,'capture_issue':guard['message'],
              'page_guard_code':guard['code'],'note':'请在原会话处理后重新采集回答。'}
     sample=await self.response_snapshot(pid,config,prompt,baseline)
     if sample.get('conversation_missing'):break
     current=sample.get('answer','')
     if not current and config['reply_selector'] and not patterns(pid).get('require_content'):
      reply=page.locator(config['reply_selector']);count=await reply.count()
      if count:
       fallback=await reply.nth(old_count if count>old_count else count-1).inner_text()
       if fallback!=old_text and prompt not in fallback and fallback!=prompt:current=fallback[:100000]
     if current:
      if current!=last:changed=time.monotonic();last=current
      answer=current[:100000]
      sample['stable']=time.monotonic()-changed>=2.4
      if sample.get('matched') and sample.get('done') and not sample.get('busy') and sample['stable']:break
      if not sample.get('matched') and time.monotonic()-changed>=8 and time.monotonic()-began>=12:break
     else:last=''
    except Exception:
     last=''
     sample={'matched':False,'done':False,'stable':False,'capture_issue':'采集期间无法读取原会话，请检查专用窗口后重新采集。'}
     if page.is_closed():break
   folder=project_home()/'screenshots';folder.mkdir(exist_ok=True)
   from storage import ident
   screenshot=ident()+'.png'
   try:await page.screenshot(path=str(folder/screenshot),full_page=False,timeout=5000)
   except Exception:screenshot=''
   return {**sample,'answer':answer,'screenshot':screenshot,'conversation_url':page.url,'note':'可在任务详情重新采集原对话的回答。'}
 async def check_project_switch(self):
  """Read the draft flags before closing the departing project's windows."""
  for pid,context in self.contexts.items():
   config=get_meta('platform:'+pid);name=PLATFORMS[pid]['name']
   for page in context.pages:
    if page.is_closed():continue
    try:
     self.valid_page(pid,page)
     guard=await self.page_guard(pid,page,config)
     if guard['needs_user_action']:raise NeedsSetup(guard['message'])
     state=await page.evaluate(CONTROL_SCAN,{'config':config})
    except Exception as exc:
     raise NeedsSetup(f'{name}有未确认的窗口，请先处理或关闭该平台专用窗口，再切换项目。') from exc
    if state.get('composer_empty') is False:
     raise NeedsSetup(f'{name}输入框有未发送草稿，请先处理草稿，再切换项目。')

 async def release_completed(self,pid,context):
  """Reclaim one queue-owned context only if its sole tab is idle and has no draft."""
  def check_page():
   pages=[p for p in context.pages if not p.is_closed()]
   if self.contexts.get(pid) is not context or len(pages)!=1 or self.pages.get(pid) is not pages[0]:
    raise NeedsSetup('窗口已更换或存在其他标签页')
   page=pages[0]
   self.valid_page(pid,page)
   if self.login_page(pid,page.url):raise NeedsSetup('等待登录')
   return page
  page=check_page()
  cfg=get_meta('platform:'+pid)
  location=page.url
  guard=await self.page_guard(pid,page,cfg,strict=True)
  if guard.get('code')!='ready':raise NeedsSetup('页面需要核对')
  state=await page.evaluate(CONTROL_SCAN,{'config':cfg})
  if state.get('generation_active') is not False or state.get('composer_empty') is not True or not state.get('composer_editable'):
   raise NeedsSetup('页面仍在生成或输入框状态不明')
  draft=await page.evaluate(CONTROL_SCAN,{'config':cfg,'draft_only':True})
  if draft.get('composer_has_draft') is not False or check_page() is not page or location!=page.url:
   raise NeedsSetup('仍有草稿或页面已经变化')
  await self.close(pid,strict=True)

 async def check_platform_drafts(self):
  """Check every tab in the managed contexts before closing any of them."""
  for pid,context in self.contexts.items():
   config=get_meta('platform:'+pid);name=PLATFORMS[pid]['name']
   for page in context.pages:
    if page.is_closed() or page.url in ('','about:blank','edge://newtab/'):continue
    try:
     if not self.login_page(pid,page.url):self.valid_page(pid,page)
     state=await page.evaluate(CONTROL_SCAN,{'config':config,'draft_only':True})
    except Exception as exc:
     if page.is_closed():continue
     raise NeedsSetup(f'请先检查{name}专用窗口中的页面，再关闭全部平台网页。') from exc
    if state.get('composer_has_draft') is not False:
     raise NeedsSetup(f'{name}有未发送内容，请处理后再关闭全部平台网页。')

 async def close(self,pid=None,*,strict=False):
  targets=[pid] if pid else list(self.contexts)
  for key in targets:
   context=self.contexts.get(key)
   if context and strict:await context.close()
   self.contexts.pop(key,None);self.pages.pop(key,None)
   self.navigation_errors.pop(key,None)
   self.window_recovery.pop(key,None);self.page_guards.pop(key,None);self.navigation_retries.pop(key,None)
   if context and not strict:
    try:await context.close()
    except Exception:pass
  if not pid and self.playwright:await self.playwright.stop();self.playwright=None
