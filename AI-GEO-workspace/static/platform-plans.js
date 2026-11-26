/* Explicit platform routing. Preview is local; only confirmed rows become tasks. */
(() => {
 const ids=['doubao','deepseek','kimi','qwen','yuanbao','zhihu'];
 const names={doubao:'豆包',deepseek:'DeepSeek',kimi:'Kimi',qwen:'千问',yuanbao:'腾讯元宝',zhihu:'知乎直答'};
 const focuses={consumer_scenarios:'消费场景',evidence_comparison:'证据对比',documents_research:'资料研究',product_specs:'产品与选品',wechat_ecosystem:'微信生态线索',zhihu_qa:'知乎问答线索'};
 const defaults={doubao:'consumer_scenarios',deepseek:'evidence_comparison',kimi:'documents_research',qwen:'product_specs',yuanbao:'wechat_ecosystem',zhihu:'zhihu_qa'};
 const goals={source_audit:'渠道证据检查',discovery:'自然发现',brand_check:'品牌信息核对'};
 const limitsFor=prefix=>prefix==='schedule'?{perPlatform:30,total:180}:{perPlatform:5,total:30};
 let items=[],scheduleItems=[],catalog=[],catalogPromise=null,scheduleTicket=0;
 const savedPlanSnapshots = new WeakMap();
 const scheduleClock = new Intl.DateTimeFormat('sv-SE',{
  timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',
  hour:'2-digit',minute:'2-digit',hourCycle:'h23'
 });
 const schedulePageSize = 5;
 let schedulePlatform='',schedulePage=0,invalidScheduleItem=null;
 let submitted=false,building=false,scheduleBuilding=false,restoredSelection=null,restoredScheduleSelection=null,pendingBatch=null,restored=false;
 const legacyDraftKey='geo-platform-plan-draft-v2',draftKey=()=>window.WorkspaceProjects?.storageKey(legacyDraftKey)||legacyDraftKey;
 const mode=()=>document.querySelector('input[name=mode]:checked').value;
 const feedback=(text,error=false)=>{const node=$('#platform-plan-feedback');node.textContent=text;node.classList.toggle('is-error',error);};
 const scheduleReady = '填写主题并选择平台，再生成分平台方案。';
 function scheduleFeedback(message, state='ready'){
  const box = $('#schedule-generation-feedback');
  box.dataset.state = state;
  $('#schedule-plan-feedback').textContent = message;
  $('#schedule-brand-check').hidden = state!=='brand-conflict';
 }
 const rowKey=()=>crypto.randomUUID();
 const clean=row=>({platform:row.platform,text:row.text.trim(),kind:row.kind||'问题模板',goal:row.goal||'source_audit',source_focus:row.source_focus||defaults[row.platform],reason:row.reason||''});
 const requestBody=()=>({items:items.map(clean),mode:mode(),conversation_mode:$('#conversation-mode').value});
 const draftFingerprint=()=>JSON.stringify({...requestBody(),topic:$('#batch-keywords').value,goal:$('#plan-goal').value,count:$('#plan-count').value,selected:restoredSelection||selected('#batch-platforms')});
 function persist(){try{const schedule={items:scheduleItems,selected:restoredScheduleSelection||selected('#schedule-platforms')};for(const name of ['topic','goal','count','time','mode','conversation'])schedule[name]=$('#schedule-'+name).value;schedule.enabled=$('#schedule-enabled').checked;sessionStorage.setItem(draftKey(),JSON.stringify({project_id:window.WorkspaceProjects?.state.id||'default',topic:$('#batch-keywords').value,goal:$('#plan-goal').value,count:$('#plan-count').value,selected:restoredSelection||selected('#batch-platforms'),items,mode:mode(),conversation_mode:$('#conversation-mode').value,batch_key:batchKey,pending_batch:pendingBatch,schedule}));return true;}catch{return false;}}
 function restore(){try{const project=window.WorkspaceProjects?.state.id||'default',raw=sessionStorage.getItem(draftKey())||(project==='default'?sessionStorage.getItem(legacyDraftKey):null),saved=JSON.parse(raw||'null');if(!saved||saved.project_id&&saved.project_id!==project)return;$('#batch-keywords').value=saved.topic||'';$('#plan-goal').value=saved.goal||'source_audit';$('#plan-count').value=saved.count||'1';items=(saved.items||[]).filter(x=>ids.includes(x.platform)).map(x=>({...x,key:x.key||rowKey()}));$('#conversation-mode').value=saved.conversation_mode||'fresh';const radio=document.querySelector(`input[name=mode][value="${saved.mode||'visibility'}"]`);if(radio)radio.checked=true;restoredSelection=saved.selected||ids;if(typeof saved.batch_key==='string')batchKey=saved.batch_key;if(saved.pending_batch?.request?.request_key&&Array.isArray(saved.pending_batch.request.items))pendingBatch=saved.pending_batch;const schedule=saved.schedule;if(schedule){scheduleItems=(schedule.items||[]).filter(x=>ids.includes(x.platform)).map(x=>({...x,key:x.key||rowKey()}));for(const name of ['topic','goal','count','time','mode','conversation'])if(schedule[name]!==undefined)$('#schedule-'+name).value=schedule[name];$('#schedule-enabled').checked=Boolean(schedule.enabled);restoredScheduleSelection=schedule.selected||ids;}}catch{}}
 const focusOptions=selectedFocus=>Object.entries(focuses).map(([value,label])=>`<option value="${value}" ${value===selectedFocus?'selected':''}>${label}</option>`).join('');
 function goalNote(){const value=$('#plan-goal').value;$('#plan-goal-note').textContent=value==='discovery'?'自然发现：不主动加入公司、品牌或官网信息，观察平台会提到什么。':value==='brand_check'?'品牌信息核对：直接核对企业或品牌事实，与自然发现分开统计。':'渠道证据检查：按不同平台设计来源线索。可以编辑具体问题；默认资料方向不代表平台只有这些来源或会优先推荐某个品牌。';}
 function planRowMarkup(row, index, prefix){
  const pid = row.platform,number = index+1;
  const inputId = prefix+'-query-'+row.key;
  const issue = prefix==='schedule'&&invalidScheduleItem?.key===row.key ? invalidScheduleItem.message : '';
  const meta = `<span class="query-focus">策略方向：${esc(focuses[row.source_focus]||row.source_focus)}</span><small>${esc(row.reason||'自定义问题，仅发送到此平台。')}</small>`;
  return `<div class="platform-query-row" data-row="${row.key}">
   <div class="query-label"><label for="${inputId}">${number}. ${esc(goals[row.goal])}</label>
    <button type="button" class="query-remove" data-plan-remove="${row.key}" data-plan-prefix="${prefix}" aria-label="删除${esc(names[pid])}第${number}个问题">移除</button></div>
   <textarea id="${inputId}" rows="2" maxlength="160" data-plan-text="${row.key}" data-plan-prefix="${prefix}" aria-label="${esc(names[pid])}第${number}个问题" ${issue ? `aria-invalid="true" aria-describedby="${inputId}-error"` : ''}>${esc(row.text)}</textarea>
   ${issue ? `<p class="schedule-question-error" id="${inputId}-error">${esc(issue)}</p>` : ''}
   ${prefix==='schedule'
    ? `<details class="schedule-query-meta"><summary>选题依据</summary><div class="query-meta">${meta}</div></details>`
    : `<div class="query-meta">${meta}</div>`}
  </div>`;
 }
 const emptyPlanMarkup = '<div class="plan-empty"><b>各平台的问题将在这里单独展示</b><p>选择主题与平台，生成后可逐条修改、移除。</p></div>';
 function planCardMarkup(pid, list, allRows, prefix, start=0, end=list.length){
  const strategy = catalog.find(row=>row.id===pid);
  const focus = strategy?.focus_label||focuses[strategy?.focus]||focuses[defaults[pid]];
  const limit = limitsFor(prefix);
  const atLimit = list.length>=limit.perPlatform||allRows.length>=limit.total;
  return `<article class="platform-plan-card" data-plan-platform="${pid}">
   <div class="plan-card-heading">
    <div class="plan-platform-name"><span class="platform-monogram">${esc(names[pid].slice(0,2))}</span>
     <div><h3>${esc(names[pid])}</h3><small>${esc(focus)} · 独立 ${list.length} 条</small></div></div>
    <button type="button" class="btn small" data-plan-add="${pid}" data-plan-prefix="${prefix}" ${atLimit?'disabled':''}>＋ 添加问题</button>
   </div>
   ${list.slice(start,end).map((row,index)=>planRowMarkup(row,start+index,prefix)).join('')}
   <p class="plan-source-note">查询设计可调整 · ${esc(strategy?.caveat||'不代表平台排他来源、收录范围或推荐权重。')}</p>
  </article>`;
 }
 function render(){
  const groups = ids.filter(pid=>items.some(row=>row.platform===pid));
  $('#platform-plan-items').innerHTML = groups.length
   ? groups.map(pid=>planCardMarkup(pid,items.filter(row=>row.platform===pid),items,'batch')).join('')
   : emptyPlanMarkup;
  updateBudget();
  goalNote();
 }
 function renderScheduleDraft(){
  const target = $('#schedule-plan-items');
  const counts = new Map(ids.map(pid=>[pid,0]));
  for(const row of scheduleItems)counts.set(row.platform,counts.get(row.platform)+1);
  const platforms = ids.filter(pid=>counts.get(pid)>0);
  if(!platforms.length){
   schedulePlatform='';
   schedulePage=0;
   target.innerHTML=emptyPlanMarkup;
   return;
  }
  if(!platforms.includes(schedulePlatform)){
   schedulePlatform=platforms[0];
   schedulePage=0;
  }
  const rows = scheduleItems.filter(row=>row.platform===schedulePlatform);
  const lastPage = Math.ceil(rows.length/schedulePageSize)-1;
  schedulePage = Math.min(Math.max(0,schedulePage),lastPage);
  const start = schedulePage*schedulePageSize,end = Math.min(start+schedulePageSize,rows.length);
  if(!$('#schedule-draft-platform')){
   target.innerHTML=`<div class="schedule-draft-controls">
    <label for="schedule-draft-platform">查看平台 <select id="schedule-draft-platform" aria-controls="schedule-draft-questions"></select></label>
    <div class="schedule-draft-pages">
     <button type="button" class="btn small" id="schedule-draft-prev" aria-controls="schedule-draft-questions">上一页</button>
     <span role="status" id="schedule-draft-position"></span>
     <button type="button" class="btn small" id="schedule-draft-next" aria-controls="schedule-draft-questions">下一页</button>
    </div>
   </div><div id="schedule-draft-questions"></div>`;
  }
  const picker = $('#schedule-draft-platform');
  const options = platforms.map(pid=>`<option value="${pid}">${esc(names[pid])}（${counts.get(pid)} 条）</option>`).join('');
  if(picker.innerHTML!==options)picker.innerHTML=options;
  picker.value=schedulePlatform;
  const previous = $('#schedule-draft-prev'),next = $('#schedule-draft-next');
  const active = document.activeElement;
  previous.disabled = schedulePage===0;
  next.disabled = schedulePage===lastPage;
  if((active===previous||active===next)&&active.disabled){
   const alternate = active===previous?next:previous;
   (alternate.disabled?picker:alternate).focus({preventScroll:true});
  }
  const position = `第 ${start+1}–${end} 条 / 共 ${rows.length} 条`;
  if($('#schedule-draft-position').textContent!==position)$('#schedule-draft-position').textContent=position;
  $('#schedule-draft-questions').innerHTML=planCardMarkup(schedulePlatform,rows,scheduleItems,'schedule',start,end);
 }
 function selectScheduleRow(row, index){
  schedulePlatform=row.platform;
  schedulePage=Math.floor(index/schedulePageSize);
 }
 function clearScheduleIssue(){
  if(!invalidScheduleItem)return;
  const id = 'schedule-query-'+invalidScheduleItem.key;
  const input = document.getElementById(id);
  input?.removeAttribute('aria-invalid');
  input?.removeAttribute('aria-describedby');
  document.getElementById(id+'-error')?.remove();
  if($('#schedule-plan-feedback').textContent===invalidScheduleItem.message)scheduleDraftFeedback();
  invalidScheduleItem=null;
 }
 function scheduleDraftFeedback(){
  const platformCount = new Set(scheduleItems.map(row=>row.platform)).size;
  scheduleFeedback(scheduleItems.length
   ? `草稿包含 ${scheduleItems.length} 条问题，分配给 ${platformCount} 个平台。`
   : scheduleReady);
 }
 function renderSchedule(){
  if(invalidScheduleItem&&!scheduleItems.some(row=>row.key===invalidScheduleItem.key))invalidScheduleItem=null;
  renderScheduleDraft();
  if(!scheduleBuilding)scheduleDraftFeedback();
  if(restored)persist();
 }
 function validation(rows,prefix='batch',onInvalid){
  const limit = limitsFor(prefix),isSchedule=prefix==='schedule';
  if(!rows.length)return '请先生成或添加分平台问题。';
  if(rows.length>limit.total)return isSchedule?'每个计划最多180条问题。':'每次最多30条问题。';
  const seen = new Map(),counts = new Map();
  const invalid = (row,message)=>{onInvalid?.(row,message);return message;};
  for(const row of rows){
   const value = row.text.trim();
   if(!value||value.length>160)return invalid(row,'每条问题需要1至160字。');
   const count = (counts.get(row.platform)||0)+1;
   counts.set(row.platform,count);
   if(count>limit.perPlatform)return invalid(row,`${names[row.platform]}最多保留${limit.perPlatform}条问题。`);
   const separators = isSchedule ? /[^\p{L}\p{N}]+/gu : /[\p{P}\p{S}\s_]+/gu;
   const key = value.replace(separators,'').toLowerCase();
   if(isSchedule&&!key)return invalid(row,'问题不能只包含标点或空白。');
   if(seen.has(key)){
    if(seen.get(key)!==row.platform)return invalid(row,'不同平台请使用不同问题。');
    if(isSchedule)return invalid(row,'同一平台存在重复问题，请修改后保存。');
   }
   seen.set(key,row.platform);
  }
  return '';
 }
 function updateBudget(){if(!$('#batch-budget'))return;const issue=validation(items),budget=data?.daily_budget,count=items.length;const over=budget&&count>budget.remaining;$('#create-batch').disabled=Boolean(submitted||building||(!pendingBatch&&(issue||over)));$('#preview-prompt').disabled=Boolean(submitted||(!pendingBatch&&issue));$('#plan-to-schedule').disabled=Boolean(issue||submitted);$('#create-batch').textContent=pendingBatch?`重试上次确认的 ${pendingBatch.request.items.length} 条任务`:`确认并创建 ${count} 条任务`;
  $('#batch-budget').classList.toggle('over-budget',Boolean(over));$('#batch-budget').textContent=`${count} 条独立问题 → ${new Set(items.map(x=>x.platform)).size} 个所属平台；按实际问题条数计额度。${budget?` 今日剩余 ${budget.remaining} / ${budget.limit} 条。`:''}${pendingBatch?' 上次创建结果尚未确认；预览与重试使用上次确认的方案，当前修改会保留。':over?' 当前方案超出剩余额度。':issue?' '+issue:''}`;
 }
 async function getCatalog(){if(catalog.length)return catalog;if(!catalogPromise)catalogPromise=api('/api/platform-strategies').then(r=>{catalog=r.items||[];return catalog;}).finally(()=>catalogPromise=null);return catalogPromise;}
 async function build(prefix='batch', switchToBrandCheck=false){
  const isSchedule = prefix==='schedule';
  if(isSchedule ? scheduleBuilding : building)return;
  const topicField = $(isSchedule?'#schedule-topic':'#batch-keywords');
  const goalField = $(isSchedule?'#schedule-goal':'#plan-goal');
  const countField = $(isSchedule?'#schedule-count':'#plan-count');
  const platformsSelector = isSchedule?'#schedule-platforms':'#batch-platforms';
  const getInput = ()=>({
   topic:topicField.value.trim(),
   platforms:selected(platformsSelector),
   goal:goalField.value,
   count_per_platform:Number(countField.value)
  });
  const request = getInput();
  if(!request.topic||!request.platforms.length)throw Error('请填写主题，并选择至少一个需要规划的平台。');
  const limit = limitsFor(prefix).perPlatform;
  if(!Number.isInteger(request.count_per_platform)||request.count_per_platform<1||request.count_per_platform>limit){
   throw Error(`每平台问题数请选择1至${limit}条。`);
  }

  const currentRows = ()=>isSchedule?scheduleItems:items;
  const fingerprint = JSON.stringify(currentRows());
  if(currentRows().length&&!confirm('重新生成会替换当前方案中的问题，是否继续？'))return;
  if(switchToBrandCheck){
   goalField.value = request.goal = 'brand_check';
   persist();
  }
  const inputSnapshot = JSON.stringify(request);
  const draftChanged = ()=>JSON.stringify(getInput())!==inputSnapshot||JSON.stringify(currentRows())!==fingerprint;
  const draftChangedMessage = '规划期间草稿已更改，已保留最新输入。';
  const button = $(isSchedule?'#schedule-build':'#build-platform-plan');
  if(isSchedule){
   scheduleBuilding = true;
   $('#schedule-plan-items').setAttribute('aria-busy','true');
   scheduleFeedback('正在生成分平台方案…','loading');
  }else{
   building = true;
  }
  button.disabled = true;
  button.textContent = '正在规划…';
  updateBudget();

  try{
   await getCatalog();
   const endpoint = isSchedule?'/api/platform-schedules/preview':'/api/platform-plans/preview';
   const result = await post(endpoint,request);
   if(draftChanged()){
    if(isSchedule)scheduleFeedback(draftChangedMessage);
    else feedback(draftChangedMessage+'可重新生成。');
    return;
   }
   const rows = result.items.map(row=>({...clean(row),key:rowKey()}));
   if(isSchedule){
    scheduleItems = rows;
    renderSchedule();
    scheduleFeedback(`已生成 ${rows.length} 条分平台问题。检查后可保存每日计划。`,'success');
   }else{
    items = rows;
    render();
    feedback(`已规划 ${rows.length} 条问题。检查每个平台的措辞与证据方向，再确认发送。`);
    persist();
   }
  }catch(error){
   if(!isSchedule)throw error;
   if(draftChanged()){
    scheduleFeedback(draftChangedMessage);
   }else if(request.goal==='discovery'&&error.status===422&&error.message.startsWith('自然发现选题不能带')){
    scheduleFeedback('当前主题含本项目的企业、品牌或官网名称。继续使用自然发现时，请填写品类或使用场景。','brand-conflict');
   }else{
    throw error;
   }
  }finally{
   if(isSchedule){
    scheduleBuilding = false;
    $('#schedule-plan-items').setAttribute('aria-busy','false');
   }else{
    building = false;
   }
   button.disabled = false;
   button.textContent = isSchedule?'生成分平台方案':'生成分平台问题';
   updateBudget();
  }
 }
 async function showPromptPreview(){const body=pendingBatch?.request||requestBody(),issue=validation(body.items);if(issue)throw Error(issue);const r=await post('/api/platform-prompts/preview',{items:body.items,mode:body.mode,conversation_mode:body.conversation_mode});const rows=r.items||[];showModal(pendingBatch?'上次确认方案的发送内容预览':'逐平台发送内容预览',`<p class="planner-notice">每个卡片对应一条任务。渠道线索是可调整的查询设计，不是平台排他来源。不同措辞的结果不作为同题推荐排名。</p>${rows.map(row=>`<article class="prompt-preview-card"><h3>${esc(names[row.platform]||row.platform)} <small>${esc(goals[row.goal]||'')}</small></h3><pre class="prompt-box">${esc(row.prompt)}</pre></article>`).join('')}`);}
 function scheduleTiming(plan, day, clock){
  const last = plan.last_day===day?'今天':plan.last_day||'尚无记录';
  if(!plan.enabled)return {last,next:'未安排'};
  if(data.settings.paused||data.queue?.state==='paused')return {last,next:'队列已暂停',attention:true};
  if(data.queue?.scheduler_alive===false)return {last,next:'调度器未运行',attention:true};
  if(plan.last_day===day)return {last,next:'明天 '+plan.time};
  if(plan.time>clock)return {last,next:'今天 '+plan.time};
  if(data.daily_budget?.remaining<plan.items.length)return {last,next:'今日额度不足',attention:true};
  return {last,next:'已到时，等待调度',attention:true};
 }
 function renderScheduleTiming(card,plan,day,clock){
  const {last,next,attention}=scheduleTiming(plan,day,clock);
  const lastValue=card.querySelector('[data-schedule-last]');
  const nextValue=card.querySelector('[data-schedule-next]');
  if(lastValue.textContent!==last)lastValue.textContent=last;
  if(nextValue.textContent!==next)nextValue.textContent=next;
  nextValue.classList.toggle('snapshot-plan-attention',Boolean(attention));
 }
 function createSavedPlanCard(plan, snapshot){
  const card = document.createElement('article');
  card.className = 'snapshot-plan';
  card.dataset.planId = plan.id;
  savedPlanSnapshots.set(card,snapshot);
  const platformCount = new Set(plan.items.map(row=>row.platform)).size;
  const timeLabel = esc(plan.time);
  const modeLabel = plan.mode==='materials'?'资料研读':'搜索检查';
  card.innerHTML = `
   <div class="snapshot-plan-header">
    <div>
     <div class="snapshot-plan-title">
      <h3>每天 ${timeLabel}</h3>
      <span class="pill" data-schedule-state></span>
     </div>
     <small>${plan.items.length} 条问题 · ${platformCount} 个平台 · ${modeLabel}</small>
    </div>
    <div class="row-actions">
     <button type="button" class="btn small" data-toggle-platform-schedule="${esc(plan.id)}"></button>
     <button type="button" class="btn small" data-remove-platform-schedule="${esc(plan.id)}">删除计划</button>
    </div>
   </div>
   <dl class="snapshot-plan-timing">
    <div><dt>最近入队</dt><dd data-schedule-last></dd></div>
    <div><dt>下次调度</dt><dd data-schedule-next></dd></div>
   </dl>
   <p class="snapshot-plan-timing-stale">调度信息待刷新</p>
   <details class="snapshot-plan-details">
    <summary><span class="snapshot-plan-expand">查看问题</span><span class="snapshot-plan-collapse">收起问题</span></summary>
    <div class="snapshot-plan-questions" role="region" aria-label="每天 ${timeLabel} 的计划问题" tabindex="0"></div>
   </details>`;
  const details = card.querySelector('details');
  const questionRegion = card.querySelector('.snapshot-plan-questions');
  details.addEventListener('toggle',()=>{
   if(!details.open||questionRegion.firstElementChild)return;
   const questions = plan.items.map(row=>`<li><b>${esc(names[row.platform]||row.platform)}</b><span>${esc(row.text)}</span></li>`);
   questionRegion.innerHTML = `<ul>${questions.join('')}</ul>`;
  });
  return card;
 }
 function renderSavedPlans(plans){
  const list = $('#schedule-list');
  if(!plans.length){
   if(!list.querySelector('.empty'))list.innerHTML='<div class="empty">暂无分平台计划。保存后默认不启用。</div>';
   return;
  }
  const [day,clock] = scheduleClock.format(new Date()).split(' ');
  const previous = new Map([...list.querySelectorAll('.snapshot-plan')].map(card=>[card.dataset.planId,card]));
  const cards = plans.map(plan=>{
   const snapshot = JSON.stringify([plan.time,plan.mode,plan.items]);
   let card = previous.get(plan.id);
   if(!card||savedPlanSnapshots.get(card)!==snapshot)card=createSavedPlanCard(plan,snapshot);
   const toggle = card.querySelector('[data-toggle-platform-schedule]');
   const nextEnabled = plan.enabled?'0':'1';
   if(toggle.dataset.enabled!==nextEnabled){
    toggle.dataset.enabled = nextEnabled;
    toggle.textContent = plan.enabled?'暂停':'启用';
    const state = card.querySelector('[data-schedule-state]');
    state.classList.toggle('green',plan.enabled);
    state.textContent = plan.enabled?'已启用':'未启用';
   }
   renderScheduleTiming(card,plan,day,clock);
   return card;
  });
  const retained = new Set(cards);
  for(const card of [...list.children])if(!retained.has(card))card.remove();
  let next = list.firstElementChild;
  for(const card of cards){
   if(card!==next)list.insertBefore(card,next);
   next=card.nextElementSibling;
  }
 }
 async function refreshSchedules(force=false){
  if(!data||(!force&&location.hash!=='#schedule'))return;
  const ticket=++scheduleTicket;
  const list=$('#schedule-list');
  try{
   const result=await api('/api/platform-schedules');
   if(ticket!==scheduleTicket)return;
   $('#platform-schedule-migration').textContent=result.legacy_paused
    ?'旧版共享分发计划已暂停并保留。请改成各平台独立问题后，保存新计划再启用。'
    :'计划仅执行保存的问题快照，不把同一问题自动发送到所有平台。';
   renderSavedPlans(result.items);
   delete list.dataset.stale;
   const legacy=result.legacy_items||[];
   $('#legacy-schedule-reference').hidden=!legacy.length;
   $('#legacy-schedule-list').innerHTML=legacy.map(plan=>`<div class="list-row"><div><b>${esc(plan.time)} · 旧版共享计划</b><small>保留历史设置，当前已暂停。</small></div></div>`).join('');
  }catch(error){
   if(ticket!==scheduleTicket)return;
   list.dataset.stale='true';
   $('#platform-schedule-migration').textContent='读取计划失败：'+error.message;
  }
 }
 $('#batch-form').addEventListener('submit',async event=>{
  event.preventDefault();if(submitted||building)return;if(!data||WorkspaceConnection.state.problem){feedback('本地服务尚未就绪，问题草稿会保留。',true);return;}
  const firstAttempt=!pendingBatch;if(firstAttempt){const issue=validation(items);if(issue){feedback(issue,true);return;}pendingBatch={request:{...requestBody(),request_key:batchKey},draft_fingerprint:draftFingerprint()};}
  // Save the exact request before sending, so a lost response and reload reuse its key.
  if(!persist()){if(firstAttempt)pendingBatch=null;updateBudget();feedback('浏览器无法保存本次请求编号，请允许本地存储后再创建；问题草稿仍保留。',true);return;}
  const attempt=pendingBatch;submitted=true;updateBudget();
  try{
   const r=await post('/api/platform-batches',attempt.request),unchanged=draftFingerprint()===attempt.draft_fingerprint;
   pendingBatch=null;batchKey=crypto.randomUUID();if(unchanged)items=[];persist();render();
   feedback(unchanged?'方案已创建。':'上次确认的方案已创建；修改后的草稿已保留，再次确认后才会创建新任务。');
   toast(r.reused?'该方案已创建，未重复发送。':`已创建 ${r.created} 条分平台任务。`);if(unchanged)window.WorkspaceVersion?.saved($('#batch-form'));await load();if(unchanged)window.onBatchCreated?.(r);
  }catch(error){
   // Validation and access errors did not create a batch; uncertain failures keep the snapshot.
   if([400,401,403,404,405,413,415,422].includes(error.status)){pendingBatch=null;batchKey=crypto.randomUUID();persist();}
   feedback(error.message+(pendingBatch?' 请重试上次确认的方案以核实创建结果；当前草稿会保留。':''),true);
  }finally{submitted=false;updateBudget();}
 });
 guard($('#schedule-form'),async()=>{
  const issue = validation(scheduleItems,'schedule',(row,message)=>{
   invalidScheduleItem={key:row.key,message};
   const index = scheduleItems.filter(item=>item.platform===row.platform).indexOf(row);
   selectScheduleRow(row,index);
   renderScheduleDraft();
   document.getElementById('schedule-query-'+row.key)?.focus();
  });
  if(issue){
   scheduleFeedback(issue,'error');
   throw Error(issue);
  }
  clearScheduleIssue();
  try{
   const r = await post('/api/platform-schedules',{
    time:$('#schedule-time').value,items:scheduleItems.map(clean),mode:$('#schedule-mode').value,
    conversation_mode:$('#schedule-conversation').value,enabled:$('#schedule-enabled').checked
   });
   scheduleFeedback(r.message||'分平台计划已保存。','success');
   toast(r.message||'分平台计划已保存');
   await refreshSchedules(true);
  }catch(error){
   scheduleFeedback('保存失败。'+error.message,'error');
   throw error;
  }
 });
 $('#schedule-plan-items').addEventListener('change',event=>{
  if(event.target.id!=='schedule-draft-platform')return;
  schedulePlatform=event.target.value;
  schedulePage=0;
  renderScheduleDraft();
 });
 $('#schedule-plan-items').addEventListener('click',event=>{
  const button=event.target.closest('button');
  if(button?.id!=='schedule-draft-prev'&&button?.id!=='schedule-draft-next')return;
  schedulePage+=button.id==='schedule-draft-prev'?-1:1;
  renderScheduleDraft();
 });
 $('#build-platform-plan').onclick=()=>build().catch(e=>feedback(e.message,true));
 function generateSchedule(switchToBrandCheck=false){
  return build('schedule',switchToBrandCheck).catch(error=>scheduleFeedback('生成失败。'+error.message,'error'));
 }
 $('#schedule-build').onclick=()=>generateSchedule();
 $('#schedule-brand-check').onclick=()=>generateSchedule(true);
 $('#preview-prompt').onclick=()=>showPromptPreview().catch(e=>feedback(e.message,true));
 $('#plan-to-schedule').onclick=()=>{scheduleItems=items.map(x=>({...x,key:rowKey()}));$('#schedule-topic').value=$('#batch-keywords').value;$('#schedule-mode').value=mode();$('#schedule-conversation').value=$('#conversation-mode').value;renderSchedule();persist();$('#task-composer').close();location.hash='schedule';};
 $('#schedule-copy-composer').onclick=()=>{if(!items.length){scheduleFeedback('任务草稿还没有问题，先生成一个方案。');return;}if(scheduleItems.length&&!confirm('替换当前计划草稿？'))return;scheduleItems=items.map(x=>({...x,key:rowKey()}));renderSchedule();};
 $('#schedule-jump-list').onclick=()=>{
  const title=$('#schedule-list-heading');
  title.focus({preventScroll:true});
  title.scrollIntoView({block:'start'});
 };
 $('#schedule-refresh').onclick=()=>refreshSchedules(true);
 $('#composer-open-keywords').onclick=()=>$('#task-composer').close();
 for(const id of ['batch-keywords','plan-goal','plan-count','conversation-mode'])$('#'+id).addEventListener('input',()=>{persist();goalNote();});
 document.addEventListener('change',e=>{if(e.target.closest('#batch-platforms')||e.target.name==='mode')persist();if(e.target.dataset.planFocus){const rows=e.target.dataset.planPrefix==='schedule'?scheduleItems:items;const row=rows.find(x=>x.key===e.target.dataset.planFocus);if(row){row.source_focus=e.target.value;persist();}}});
 document.addEventListener('input',e=>{
  if(!e.target.dataset.planText)return;
  const isSchedule=e.target.dataset.planPrefix==='schedule';
  const rows=isSchedule?scheduleItems:items,row=rows.find(x=>x.key===e.target.dataset.planText);
  if(row)row.text=e.target.value;
  if(isSchedule)clearScheduleIssue();
  updateBudget();
  persist();
 });
 document.addEventListener('click',async e=>{
  const b=e.target.closest('button');if(!b)return;
  const prefix=b.dataset.planPrefix,rows=prefix==='schedule'?scheduleItems:items;
  if(b.dataset.planRemove){
   const index=rows.findIndex(x=>x.key===b.dataset.planRemove);
   if(index<0)return;
   const removed=rows[index];
   if(prefix==='schedule'){
    const platformIndex=rows.filter(row=>row.platform===removed.platform).indexOf(removed);
    rows.splice(index,1);
    const remaining=rows.filter(row=>row.platform===removed.platform);
    const nextRow=remaining[Math.min(platformIndex,remaining.length-1)];
    clearScheduleIssue();
    renderSchedule();
    const input=nextRow?document.getElementById('schedule-query-'+nextRow.key):null;
    (input||$('#schedule-draft-platform')||$('#schedule-build')).focus();
   }else{
    rows.splice(index,1);
    render();
    persist();
   }
  }
  if(b.dataset.planAdd){
   const pid=b.dataset.planAdd,limit=limitsFor(prefix);
   const count=rows.filter(row=>row.platform===pid).length;
   if(count>=limit.perPlatform||rows.length>=limit.total)return;
   const row={key:rowKey(),platform:pid,text:'',goal:prefix==='schedule'?$('#schedule-goal').value:$('#plan-goal').value,source_focus:defaults[pid],kind:'问题模板',reason:'自定义问题'};
   rows.push(row);
   if(prefix==='schedule'){
    selectScheduleRow(row,count);
    renderSchedule();
   }else{render();persist();}
   document.getElementById(prefix+'-query-'+row.key)?.focus();
  }
  if(b.dataset.togglePlatformSchedule||b.dataset.removePlatformSchedule){b.disabled=true;try{if(b.dataset.togglePlatformSchedule)await put('/api/platform-schedules/'+b.dataset.togglePlatformSchedule,{enabled:b.dataset.enabled==='1'});else if(confirm('删除此执行计划？已有回答记录会保留。'))await api('/api/platform-schedules/'+b.dataset.removePlatformSchedule,{method:'DELETE'});await refreshSchedules(true);}catch(error){toast(error.message);}finally{b.disabled=false;}}
 });
 for(const type of ['input','change'])$('#schedule-form').addEventListener(type,event=>{
  if(event.target.matches('#schedule-topic,#schedule-goal')&&$('#schedule-generation-feedback').dataset.state==='brand-conflict'){
   scheduleFeedback(scheduleReady);
  }
  persist();
 });
 window.PlatformPlans={getCatalog,names,focuses,defaults,goals,focusOptions,updateBudget,checkpoint:persist,hasPending:()=>Boolean(pendingBatch||submitted),busy:()=>submitted||building||scheduleBuilding,hasDraft:()=>Boolean(items.length||scheduleItems.length||$('#batch-keywords').value||$('#schedule-topic').value),items:()=>items.map(clean),open:()=>{render();getCatalog().then(()=>render()).catch(e=>feedback('平台策略读取失败：'+e.message,true));},add(row){if(items.filter(x=>x.platform===row.platform).length>=5){toast('该平台草稿已达到5条问题。');return;}items.push({...clean(row),key:rowKey()});persist();render();window.openTaskComposer?.();},setTopic(value){$('#batch-keywords').value=value;persist();},setScheduleItems(rows){scheduleItems=rows.map(x=>({...clean(x),key:rowKey()}));renderSchedule();persist();}};
 const previous=window.renderImprovements;window.renderImprovements=()=>{previous?.();if(restoredSelection&&document.querySelector('#batch-platforms input')){for(const node of document.querySelectorAll('#batch-platforms input'))node.checked=restoredSelection.includes(node.value);restoredSelection=null;}if(restoredScheduleSelection&&document.querySelector('#schedule-platforms input')){for(const node of document.querySelectorAll('#schedule-platforms input'))node.checked=restoredScheduleSelection.includes(node.value);restoredScheduleSelection=null;}updateBudget();if(location.hash==='#schedule')refreshSchedules();};
 const onView=window.onWorkspaceView;window.onWorkspaceView=name=>{onView?.(name);if(name==='schedule')refreshSchedules(true);};
 function initialize(){if(restored)return;restored=true;restore();render();renderSchedule();if(pendingBatch)feedback('上次创建结果尚未确认。预览并重试上次确认的方案，当前修改会保留。');}
 if(window.WorkspaceProjects){window.WorkspaceProjects.ready.then(initialize).catch(()=>{});addEventListener('workspace-project-ready',initialize);}else initialize();
})();
