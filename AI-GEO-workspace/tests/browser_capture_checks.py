"""Offline DOM regression. Run with Python after installing requirements and Edge.

All requests are intercepted; no account session or real platform is used.
"""
from pathlib import Path
import json,sys
from urllib.parse import quote
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright
from responses import RESPONSE_SCAN,patterns,automatic_verification

def check_platforms(page,markup):
 prompt='完整问题和来源要求'
 fixtures={
  'doubao':('<div data-message-role="user">','<div data-message-role="assistant" data-status="done">','<div data-testid="message_text_content">'),
  'deepseek':('<div class="ds-message">','<div class="ds-message" data-status="done">','<div class="ds-assistant-message-main-content ds-markdown">'),
  'kimi':('<div class="segment-user">','<div class="segment-assistant segment-content-box" data-status="done">','<div class="markdown">'),
  'yuanbao':('<div class="agent-chat__list__item--human">','<div class="agent-chat__list__item--ai" data-status="done">','<div class="hyc-common-markdown">'),
  'qwen':('<div class="message-select-wrapper-question-test">','<div class="message-select-wrapper-answer-test answer-common-card">','<div class="markdown-pc-special-class">'),
  'zhihu':('<div class="css-146c3p1">','<div class="Render-markdown" data-status="done">','<div>'),
 }
 for pid,(user,assistant,body) in fixtures.items():
  markup[0]=f'''{user}{prompt}</div>{assistant}{body}<div class="qk-markdown-complete">
   <p>原回答<a href="https://fixture.invalid/evidence">来源</a></p>
   <script type="application/json">{{"data":"PRIVATE"}}</script><style>.hidden {{display:none}}</style>
   <div class="hidden">PRIVATE<a href="https://hidden.invalid/">链接</a></div>
   <div hidden>PRIVATE</div><button>复制</button></div></div></div>'''
  page.goto('http://fixture.invalid/search/123')
  args={'prompt':prompt,'pattern':patterns(pid)}
  result=page.evaluate(RESPONSE_SCAN,args)
  assert result['answer']=='原回答来源' and result['done'],(pid,result)
  assert result['links']==['https://fixture.invalid/evidence'],(pid,result)
  assert not page.evaluate(RESPONSE_SCAN,{**args,'prompt':'其他提问'})['matched'],pid
 args={'prompt':prompt,'pattern':patterns('qwen')}
 markup[0]=f'''<div class="message-select-wrapper-question-test">{prompt}</div>
  <div class="message-select-wrapper-answer-test"><div class="markdown-pc-special-class">我需要先搜索</div>
  <div class="answer-common-card"><div class="markdown-pc-special-class"><div class="qk-markdown-complete"><p>正文</p>
  <div class="qk-md-has-multi-modal"><div><script type="application/json">{{"data":1}}</script>
  <script>window._hydrate_core = true</script></div><div>推荐视频</div></div></div></div></div></div>'''
 page.goto('http://fixture.invalid/chat/fixture')
 result=page.evaluate(RESPONSE_SCAN,args)
 assert result['answer']=='正文' and result['done'],result
 page.evaluate("""()=>{document.querySelector('.qk-markdown-complete').className='loading';document.querySelector('.answer-common-card').insertAdjacentHTML('beforeend','<button>复制</button>')}""")
 assert not page.evaluate(RESPONSE_SCAN,args)['done']
 page.set_content('<main><p>对话不存在</p></main>')
 assert page.evaluate(RESPONSE_SCAN,args)['conversation_missing']
 page.set_content('<main><div class="message-select-wrapper-answer-test"><p>对话不存在</p></div></main>')
 assert not page.evaluate(RESPONSE_SCAN,args).get('conversation_missing')

def main():
 prompt='请搜索公开网页并回答以下问题。问题：示例公司'
 history=f'<div data-testid="Button:find_page_history_record_word_btn"><div class="css-146c3p1 r-dnmrzs">{prompt}</div></div>'
 question=f'<div class="css-146c3p1">{prompt}</div>'
 answer='<div class="Render-markdown"><p>唯一最终回答</p></div>'
 done='<div data-testid="Button:zhida_message_copy_btn">复制</div>'
 with sync_playwright() as playwright:
  browser=playwright.chromium.launch(channel='msedge',headless=True)
  page=browser.new_page();markup=['']
  page.route('**/*',lambda route:route.fulfill(content_type='text/html; charset=utf-8',body='<meta charset="utf-8"><style>div{min-height:3px}</style>'+markup[0]))
  def scan(body,path='/search/123'):
   markup[0]=body;page.goto('http://fixture.invalid'+path)
   return page.evaluate(RESPONSE_SCAN,{'prompt':prompt,'pattern':patterns('zhihu')})
  r=scan(history+question+answer+done);assert r['matched'] and r['done'] and r['answer']=='唯一最终回答'
  assert not scan(history+'<div class="css-146c3p1">其他问题</div>'+answer+done)['matched']
  assert not scan(question+answer+done,'/other/123')['matched']
  assert not scan(question+answer+answer+done)['matched']
  r=scan(question+answer);assert r['matched'] and not r['done']
  assert scan(question+answer+done+'<div data-testid="Button:stop_btn">停止生成</div>')['busy']
  assert scan(history+question+'<div data-testid="Block:thinking_blcok">中间过程</div>'+answer+done)['answer']=='唯一最终回答'
  query='/search?q='+quote(prompt,safe='')
  r=scan(history+question+'<div data-testid="Block:thinking_blcok">完成回答，用时6秒</div>'+answer+done,query)
  assert r['matched'] and r['done'] and r['answer']=='唯一最终回答'
  assert automatic_verification({**r,'stable':True})[0]
  # URL evidence supplements, but never replaces, a unique visible original
  # question and a unique final answer. History, partial questions and duplicate
  # query values do not establish the association.
  assert not scan(question+answer+done,'/search?q='+quote('其他问题',safe=''))['matched']
  assert not scan(question+answer+done,'/search')['matched']
  assert not scan(question+answer+done,'/search?q=')['matched']
  assert not scan(question+answer+done,query+'&q='+quote(prompt,safe=''))['matched']
  assert not scan(question+answer+done,'/other?q='+quote(prompt,safe=''))['matched']
  assert not scan(history+answer+done,query)['matched']
  assert not scan('<div class="css-146c3p1">示例公司</div>'+answer+done,query)['matched']
  assert not scan(question+question+answer+done,query)['matched']
  assert not scan(question+answer+answer+done,query)['matched']
  r=scan(question+answer,query);assert r['matched'] and not r['done']
  assert not automatic_verification({**r,'stable':True})[0]
  r=scan(question+answer+done+'<div data-testid="Button:stop_btn">停止生成</div>',query)
  assert r['matched'] and r['busy'] and not automatic_verification({**r,'stable':True})[0]
  r=scan(question+answer+done,query)
  assert not automatic_verification({**r,'stable':False})[0]
  diagnostic=page.evaluate(RESPONSE_SCAN,{'prompt':prompt,'pattern':patterns('zhihu'),'diagnostic':True})
  assert diagnostic['single_page_bound'] and diagnostic['single_page_context']=='exact_prompt_query'
  check_platforms(page,markup)
  browser.close()
 print(json.dumps({'zhihu_checks':21,'platform_fixtures':6,'qwen_checks':4,'network':'intercepted offline fixtures','platform_messages_sent':0,'query_url_requires_exact_full_prompt':True,'busy_unstable_incomplete_rejected':True}))

if __name__=='__main__':main()
