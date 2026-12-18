/* Explicit platform routing. Preview is local; only confirmed rows become tasks. */
(() => {
 const ids=['doubao','deepseek','kimi','qwen','yuanbao','zhihu'];
 const names={doubao:'豆包',deepseek:'DeepSeek',kimi:'Kimi',qwen:'千问',yuanbao:'腾讯元宝',zhihu:'知乎直答'};
 const focuses={consumer_scenarios:'消费场景',evidence_comparison:'证据对比',documents_research:'资料研究',product_specs:'产品与选品',wechat_ecosystem:'微信生态线索',zhihu_qa:'知乎问答线索'};
 const defaults={doubao:'consumer_scenarios',deepseek:'evidence_comparison',kimi:'documents_research',qwen:'product_specs',yuanbao:'wechat_ecosystem',zhihu:'zhihu_qa'};
 const goals={source_audit:'渠道证据检查',discovery:'自然发现',brand_check:'品牌信息核对'};
 const limitsFor=prefix=>prefix==='schedule'?{perPlatform:30,total:180}:{perPlatform:5,total:30};
 let items=[],scheduleItems=[],catalog=[],catalogPromise=null,scheduleTicket=0;
 let schedulePreviewKey='',rotationSupported=null,savedPlans=[];
 const savedPlanSnapshots = new WeakMap(),savedQuestionMarkup=new WeakMap();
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
 const scheduleDaily=()=>$('#schedule-cadence').value==='rotation';
 const scheduleReady=()=>scheduleDaily()?'填写主题、平台和条数，再预览题目示例。':'填写主题并选择平台，再生成分平台方案。';
 function planInput(prefix){
  const isSchedule=prefix==='schedule';
  return {
   topic:$(isSchedule?'#schedule-topic':'#batch-keywords').value.trim(),
   platforms:selected(isSchedule?'#schedule-platforms':'#batch-platforms'),
   goal:$(isSchedule?'#schedule-goal':'#plan-goal').value,
   count_per_platform:Number($(isSchedule?'#schedule-count':'#plan-count').value)
  };
 }
 const currentSchedulePreview=()=>schedulePreviewKey===JSON.stringify(planInput('schedule'));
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
 function persist(){try{const schedule={items:scheduleItems,selected:restoredScheduleSelection||selected('#schedule-platforms'),preview_key:schedulePreviewKey};for(const name of ['topic','goal','count','time','mode','conversation','cadence'])schedule[name]=$('#schedule-'+name).value;schedule.enabled=$('#schedule-enabled').checked;sessionStorage.setItem(draftKey(),JSON.stringify({project_id:window.WorkspaceProjects?.state.id||'default',topic:$('#batch-keywords').value,goal:$('#plan-goal').value,count:$('#plan-count').value,selected:restoredSelection||selected('#batch-platforms'),items,mode:mode(),conversation_mode:$('#conversation-mode').value,batch_key:batchKey,pending_batch:pendingBatch,schedule}));return true;}catch{return false;}}
 function restore(){try{const project=window.WorkspaceProjects?.state.id||'default',raw=sessionStorage.getItem(draftKey())||(project==='default'?sessionStorage.getItem(legacyDraftKey):null),saved=JSON.parse(raw||'null');if(!saved||saved.project_id&&saved.project_id!==project)return;$('#batch-keywords').value=saved.topic||'';$('#plan-goal').value=saved.goal||'source_audit';$('#plan-count').value=saved.count||'1';items=(saved.items||[]).filter(x=>ids.includes(x.platform)).map(x=>({...x,key:x.key||rowKey()}));$('#conversation-mode').value=saved.conversation_mode||'fresh';const radio=document.querySelector(`input[name=mode][value="${saved.mode||'visibility'}"]`);if(radio)radio.checked=true;restoredSelection=saved.selected||ids;if(typeof saved.batch_key==='string')batchKey=saved.batch_key;if(saved.pending_batch?.request?.request_key&&Array.isArray(saved.pending_batch.request.items))pendingBatch=saved.pending_batch;const schedule=saved.schedule;if(schedule){scheduleItems=(schedule.items||[]).filter(x=>ids.includes(x.platform)).map(x=>({...x,key:x.key||rowKey()}));for(const name of ['topic','goal','count','time','mode','conversation'])if(schedule[name]!==undefined)$('#schedule-'+name).value=schedule[name];$('#schedule-cadence').value=schedule.cadence==='fixed'||(!schedule.cadence&&scheduleItems.length)?'fixed':'rotation';schedulePreviewKey=typeof schedule.preview_key==='string'?schedule.preview_key:'';$('#schedule-enabled').checked=Boolean(schedule.enabled);restoredScheduleSelection=schedule.selected||ids;}}catch{}}
 const focusOptions=selectedFocus=>Object.entries(focuses).map(([value,label])=>`<option value="${value}" ${value===selectedFocus?'selected':''}>${label}</option>`).join('');
 function goalNote(){const value=$('#plan-goal').value;$('#plan-goal-note').textContent=value==='discovery'?'从真实选择和使用问题出发，观察平台会自然提到哪些品牌。':value==='brand_check'?'直接问品牌的产品、介绍或运营方，核对公开说法。':'围绕具体问题追问原文。比如商品说明在哪里，介绍是谁发的。';}
 function planRowMarkup(row, index, prefix){
  const pid = row.platform,number = index+1;
  if(prefix==='schedule'&&scheduleDaily())return `<p class="platform-query-row schedule-example"><b>${number}.</b> ${esc(row.text)}</p>`;
  const inputId = prefix+'-query-'+row.key;
  const issue = prefix==='schedule'&&invalidScheduleItem?.key===row.key ? invalidScheduleItem.message : '';
  const meta = `<span class="query-focus">策略方向：${esc(focuses[row.source_focus]||row.source_focus)}</span><small>${esc(row.reason||'自定义问题，仅发送到此平台。')}</small>`;
  return `<div class="platform-query-row" data-row="${row.key}">
   <div class="query-label"><label for="${inputId}">${number}. ${esc(goals[row.goal])}</label>
    <button type="button" class="query-remove" data-plan-remove="${row.key}" data-plan-prefix="${prefix}" aria-label="删除${esc(names[pid])}第${number}个问题">移除</button></div>
   <textarea id="${inputId}" rows="2" maxlength="160" data-plan-text="${row.key}" data-plan-prefix="${prefix}" aria-label="${esc(names[pid])}第${number}个问题" ${issue ? `aria-invalid="true" aria-describedby="${inputId}-error"` : ''}>${esc(row.text)}</textarea>
   ${issue ? `<p class="schedule-question-error" id="${inputId}-error">${esc(issue)}</p>` : ''}
   <details class="schedule-query-meta"><summary>选题依据</summary><div class="query-meta">${meta}</div></details>
  </div>`;
 }
 const emptyPlanMarkup = '<div class="plan-empty"><b>各平台的问题将在这里单独展示</b><p>选择主题与平台，生成后可逐条修改、移除。</p></div>';
 function planCardMarkup(pid, list, allRows, prefix, start=0, end=list.length){
  const strategy = catalog.find(row=>row.id===pid);
  const focus = strategy?.focus_label||focuses[strategy?.focus]||focuses[defaults[pid]];
  const limit = limitsFor(prefix);
  const atLimit = list.length>=limit.perPlatform||allRows.length>=limit.total;
  const example=prefix==='schedule'&&scheduleDaily();
  return `<article class="platform-plan-card" data-plan-platform="${pid}">
   <div class="plan-card-heading">
    <div class="plan-platform-name"><span class="platform-monogram">${esc(names[pid].slice(0,2))}</span>
     <div><h3>${esc(names[pid])}</h3><small>${esc(focus)} · ${example?'示例':'独立'} ${list.length} 条</small></div></div>
    ${example?'':`<button type="button" class="btn small" data-plan-add="${pid}" data-plan-prefix="${prefix}" ${atLimit?'disabled':''}>＋ 添加问题</button>`}
   </div>
   ${list.slice(start,end).map((row,index)=>planRowMarkup(row,start+index,prefix)).join('')}
   <details class="schedule-query-meta plan-source-note"><summary>平台选题说明</summary><p>${esc(strategy?.caveat||'不代表平台排他来源、收录范围或推荐权重。')}</p></details>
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
  if(scheduleDaily()&&!currentSchedulePreview()){
   target.innerHTML=scheduleItems.length?'<div class="plan-empty">计划设置已调整，预览后查看新示例。</div>':'';
   return;
  }
  const counts = new Map(ids.map(pid=>[pid,0]));
  for(const row of scheduleItems)counts.set(row.platform,counts.get(row.platform)+1);
  const platforms = ids.filter(pid=>counts.get(pid)>0);
  if(!platforms.length){
   schedulePlatform='';
   schedulePage=0;
   target.innerHTML=scheduleDaily()?'':emptyPlanMarkup;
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
  const showDraft=scheduleItems.length&&(!scheduleDaily()||currentSchedulePreview());
  scheduleFeedback(showDraft
   ? `草稿包含 ${scheduleItems.length} 条${scheduleDaily()?'题目示例':'问题'}，分配给 ${platformCount} 个平台。`
   : scheduleReady());
 }
 function updateScheduleCadence(){
  const daily=scheduleDaily();
  $('#schedule-cadence-note').textContent=daily
   ?'每天围绕主题从不同角度出题。每平台条数为上限，新角度不足时按实际数量入队。'
   :'每天使用保存的题目。启用后才会定时执行。';
  if(!scheduleBuilding)$('#schedule-build').textContent=daily?'预览题目示例':'生成分平台方案';
  $('#schedule-brand-check').textContent=daily?'改为品牌信息核对并预览':'改为品牌信息核对并生成';
 }
 function renderSchedule(){
  updateScheduleCadence();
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
 function updateBudget(){
  const summary=$('#batch-budget');
  if(!summary)return;
  const issue=validation(items),budget=data?.daily_budget,count=items.length;
  const over=budget&&count>budget.remaining;
  const submit=$('#create-batch');
  submit.disabled=Boolean(submitted||building||(!pendingBatch&&(issue||over)));
  $('#preview-prompt').disabled=Boolean(submitted||(!pendingBatch&&issue));
  $('#plan-to-schedule').disabled=Boolean(issue||submitted);
  submit.textContent=pendingBatch?`重试上次确认的 ${pendingBatch.request.items.length} 条任务`:`确认并创建 ${count} 条任务`;
  const rows=pendingBatch?.request.items||items;
  const resumesWeb=!submit.disabled&&data?.queue?.web_dispatch_paused===true&&
   rows.some(row=>data.platforms?.some(platform=>platform.id===row.platform&&platform.channel==='web'));
  const resumeHint=resumesWeb && data?.server_mode==='api'
   ? ' 网页任务仅入队。请在服务器桌面用 --web 模式运行后恢复。'
   : resumesWeb
   ? (pendingBatch?' 若重试创建了新任务，会解除网页暂停。':' 确认创建将解除网页暂停，已有待执行的网页任务也会一起恢复。')+
     (data.settings?.paused?' 总队列仍需手动恢复。':'')
   :'';
  summary.classList.toggle('over-budget',Boolean(over));
  summary.textContent=`${count} 条独立问题 → ${new Set(items.map(x=>x.platform)).size} 个所属平台；按实际问题条数计额度。${budget?` 今日剩余 ${budget.remaining} / ${budget.limit} 条。`:''}${pendingBatch?' 上次创建结果尚未确认；预览与重试使用上次确认的方案，当前修改会保留。':over?' 当前方案超出剩余额度。':issue?' '+issue:''}${resumeHint}`;
 }
 async function getCatalog(){if(catalog.length)return catalog;if(!catalogPromise)catalogPromise=api('/api/platform-strategies').then(r=>{catalog=r.items||[];return catalog;}).finally(()=>catalogPromise=null);return catalogPromise;}
 async function build(prefix='batch', switchToBrandCheck=false){
  const isSchedule = prefix==='schedule';
  if(isSchedule ? scheduleBuilding : building)return;
  const daily=isSchedule&&scheduleDaily();
  const goalField = $(isSchedule?'#schedule-goal':'#plan-goal');
  const getInput = ()=>planInput(prefix);
  const request = getInput();
  if(!request.topic||!request.platforms.length)throw Error('请填写主题，并选择至少一个需要规划的平台。');
  const limit = limitsFor(prefix).perPlatform;
  if(!Number.isInteger(request.count_per_platform)||request.count_per_platform<1||request.count_per_platform>limit){
   throw Error(`每平台问题数请选择1至${limit}条。`);
  }

  const currentRows = ()=>isSchedule?scheduleItems:items;
  const fingerprint = JSON.stringify(currentRows());
  if(currentRows().length&&(!daily||!schedulePreviewKey)&&!confirm('重新生成会替换当前方案中的问题，是否继续？'))return;
  if(switchToBrandCheck){
   goalField.value = request.goal = 'brand_check';
   persist();
  }
  const inputSnapshot = JSON.stringify(request);
  const draftChanged = ()=>JSON.stringify(getInput())!==inputSnapshot||JSON.stringify(currentRows())!==fingerprint||(isSchedule&&scheduleDaily()!==daily);
  const draftChangedMessage = '规划期间草稿已更改，已保留最新输入。';
  const button = $(isSchedule?'#schedule-build':'#build-platform-plan');
  if(isSchedule){
   scheduleBuilding = true;
   $('#schedule-plan-items').setAttribute('aria-busy','true');
   scheduleFeedback(daily?'正在生成题目示例…':'正在生成分平台方案…','loading');
  }else{
   building = true;
  }
  button.disabled = true;
  button.textContent = '正在规划…';
  updateBudget();

  try{
   await getCatalog();
   const endpoint = isSchedule?'/api/platform-schedules/preview':'/api/platform-plans/preview';
   const result = await post(endpoint,daily?{...request,cadence:'rotation'}:request);
   if(draftChanged()){
    if(isSchedule)scheduleFeedback(draftChangedMessage);
    else feedback(draftChangedMessage+'可重新生成。');
    return;
   }
   const rows = result.items.map(row=>({...clean(row),key:rowKey()}));
   if(isSchedule){
    scheduleItems = rows;
    schedulePreviewKey=daily?inputSnapshot:'';
    renderSchedule();
    scheduleFeedback(daily?`已预览 ${rows.length} 条题目示例。定时执行时会按历史记录筛选新的提问角度。`:`已生成 ${rows.length} 条分平台问题。检查后可保存每日计划。`,'success');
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
  if(isSchedule)updateScheduleCadence();
  else button.textContent='生成分平台问题';
   updateBudget();
  }
 }
 async function showPromptPreview(){const body=pendingBatch?.request||requestBody(),issue=validation(body.items);if(issue)throw Error(issue);const r=await post('/api/platform-prompts/preview',{items:body.items,mode:body.mode,conversation_mode:body.conversation_mode});const rows=r.items||[];showModal(pendingBatch?'上次确认方案的发送内容预览':'逐平台发送内容预览',`<p class="planner-notice">每个卡片对应一条任务。渠道线索是可调整的查询设计，不是平台排他来源。不同措辞的结果不作为同题推荐排名。</p>${rows.map(row=>`<article class="prompt-preview-card"><h3>${esc(names[row.platform]||row.platform)} <small>${esc(goals[row.goal]||'')}</small></h3><pre class="prompt-box">${esc(row.prompt)}</pre></article>`).join('')}`);}
 function scheduleTiming(plan, day, clock){
  const last = plan.last_day===day?'今天':plan.last_day||'尚无记录';
  if(cloudHandoff())return {last,next:'由云端管理',attention:false};
  if(!plan.enabled)return {last,next:'未安排'};
  if(data.server_mode==='api' && plan.items.length && plan.items.every(item=>
   data.platforms?.some(p=>p.id===item.platform&&p.channel==='web')
  ))return {last,next:'仅 API 模式 · 网页计划暂不入队',attention:true};
  if(data.settings.paused||data.queue?.state==='paused'){
   const dueToday=plan.last_day!==day&&plan.time<=clock;
   const next=dueToday?'队列已暂停 · 今天已到点，点右上角「继续队列」可补跑':'队列已暂停';
   return {last,next,attention:true};
  }
  if(data.queue?.scheduler_alive===false)return {last,next:'调度器未运行',attention:true};
  if(plan.last_day===day)return {last,next:'明天 '+plan.time};
  if(plan.time>clock)return {last,next:'今天 '+plan.time};
  if(!plan.rotation&&data.daily_budget?.remaining<plan.items.length)return {last,next:'今日额度不足',attention:true};
  return {last,next:'已到时，等待调度',attention:true};
 }
 function renderScheduleTiming(card,plan,day,clock){
  const {last,next,attention}=scheduleTiming(plan,day,clock);
  const counts=plan.rotation&&plan.last_run_counts;
  const lastLabel=card.querySelector('[data-schedule-last-label]');
  const lastValue=card.querySelector('[data-schedule-last]');
  const nextValue=card.querySelector('[data-schedule-next]');
  const shortfall=card.querySelector('[data-rotation-shortfall]');
  if(shortfall){
   const short=counts&&counts.queued<counts.planned;
   shortfall.hidden=!short;
   const reason=short?(counts.queued===0?'上次调度时没有可用的新题，未发送问题。':'上次调度时新题不足，仅将去重后的问题入队。'):'';
   if(shortfall.textContent!==reason)shortfall.textContent=reason;
  }
  const label=cloudHandoff()?'本机上次调度':counts?'最近调度':'最近入队';
  const progress=card.querySelector('[data-plan-progress]');
  const stats=plan.last_progress;
  progress.hidden=!stats||cloudHandoff();
  if(!progress.hidden){
   const review=stats.review_id?'<button type="button" class="btn small" data-task="'+esc(stats.review_id)+'">核对原回答</button>':'';
   const platforms=stats.platforms_waiting.map(pid=>names[pid]||pid).join('、');
   const setup=stats.waiting?'<a class="text-link" href="#platforms">检查平台连接 ↗</a>':'';
   const retry=plan.enabled&&plan.last_day===day&&data.server_mode==='web'?
    Object.entries(stats.connectable||{}).filter(([pid])=>data.platforms.some(p=>p.id===pid&&p.ready&&p.browser_open&&p.channel==='web'))
    .map(([pid,count])=>'<button type="button" class="btn small" data-continue-plan="'+esc(plan.id)+'" data-platform="'+esc(pid)+'" data-day="'+esc(plan.last_day)+'" data-count="'+count+'">继续'+esc(names[pid]||pid)+'待连接任务 '+count+' 条</button>').join(''):'';
   const title=plan.last_day===day?'今日执行':plan.last_day+' 执行';
   const html='<b>'+esc(title)+'</b><span>已发送 '+stats.sent+' / '+stats.total+' · 已完成 '+stats.completed+'</span>'+
    '<span>排队 '+stats.queued+' · 待配置 '+stats.waiting+' · 待核对 '+stats.review+'</span>'+
    (platforms?'<span>待配置平台 · '+esc(platforms)+'</span>':'')+review+setup+retry;
   if(progress.innerHTML!==html)progress.innerHTML=html;
  }
  const summary=counts?last+' · 入队 '+counts.queued+' / '+counts.planned+' 条':last;
  if(lastLabel.textContent!==label)lastLabel.textContent=label;
  if(lastValue.textContent!==summary)lastValue.textContent=summary;
  lastValue.classList.toggle('snapshot-plan-attention',Boolean(counts&&counts.queued<counts.planned));
  const expand=card.querySelector('.snapshot-plan-expand');
  const expandLabel=plan.rotation?(counts?.queued===0?'查看本次调度结果':'查看最近入队的问题'):'查看问题';
  if(expand.textContent!==expandLabel)expand.textContent=expandLabel;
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
  const rotation=plan.rotation;
  card.innerHTML = `
   <div class="snapshot-plan-header">
    <div>
     <div class="snapshot-plan-title">
      <h3>每天 ${timeLabel}</h3>
      <span class="pill" data-schedule-state></span>
      <span class="pill">${rotation?'每日新题':'固定问题'}</span>
     </div>
     ${rotation?`<p class="snapshot-plan-topic" title="${esc(rotation.topic)}">${esc(rotation.topic)}</p>`:''}
     <small>${rotation?'目标 ':''}${plan.items.length} 条问题 · ${platformCount} 个平台 · ${modeLabel}</small>
    </div>
    <div class="row-actions">
     <button type="button" class="btn small" data-toggle-platform-schedule="${esc(plan.id)}"></button>
     <button type="button" class="btn small" data-remove-platform-schedule="${esc(plan.id)}">删除计划</button>
    </div>
   </div>
   <dl class="snapshot-plan-timing">
    <div><dt data-schedule-last-label>最近入队</dt><dd data-schedule-last></dd></div>
    <div><dt>下次调度</dt><dd data-schedule-next></dd></div>
   </dl>
   <div data-plan-progress class="plan-progress" hidden></div>
   <p class="snapshot-plan-timing-stale">调度信息待刷新</p>
   ${rotation&&rotationSupported?`<p class="rotation-shortfall" data-rotation-shortfall hidden></p>
   <div class="rotation-actions">
    <button type="button" class="btn small" data-preview-rotation="${esc(plan.id)}">预览下次新题</button>
    <button type="button" class="btn small" data-rotate-platform-schedule="${esc(plan.id)}">调整主题</button>
   </div>`:''}
   ${!rotation&&rotationSupported?`<button type="button" class="btn small snapshot-plan-rotate" data-rotate-platform-schedule="${esc(plan.id)}">改为每日新题</button>`:''}
   <details class="snapshot-plan-details">
    <summary><span class="snapshot-plan-expand">${rotation?'查看最近入队的问题':'查看问题'}</span><span class="snapshot-plan-collapse">收起问题</span></summary>
    <div class="snapshot-plan-questions" role="region" aria-label="${rotation?'最近入队的问题':'每天 '+timeLabel+' 的计划问题'}" tabindex="0"></div>
   </details>`;
  const details = card.querySelector('details');
  details.addEventListener('toggle',()=>{if(details.open)renderSavedQuestions(card);});
  return card;
 }
 function renderSavedQuestions(card){
  const plan=savedPlans.find(plan=>plan.id===card.dataset.planId);
  if(!plan)return;
  const region=card.querySelector('.snapshot-plan-questions');
  const rows=plan.rotation?(plan.latest_items||[]):plan.items;
  const counts=plan.rotation&&plan.last_run_counts;
  let notice='';
  if(counts?.queued===0)notice='本次没有可用的新角度，入队 0 条。';
  else if(counts&&counts.queued<counts.planned)notice='可用的新角度不足，本次按实际新题数入队。';
  else if(!rows.length)notice=plan.last_day?'该批次暂无可查看的题目。':'计划将在首次入队后显示生成的问题。';
  const markup=(notice?`<p class="snapshot-plan-empty">${notice}</p>`:'')+(rows.length
   ?`<ul>${rows.map(row=>`<li><b>${esc(names[row.platform]||row.platform)}</b><span>${esc(row.text)}</span></li>`).join('')}</ul>`
   :'');
  if(savedQuestionMarkup.get(region)!==markup){
   region.innerHTML=markup;
   savedQuestionMarkup.set(region,markup);
  }
 }
 function showNextQuestions(result){
  const byPlatform=new Map();
  for(const row of result.items){
   if(!byPlatform.has(row.platform))byPlatform.set(row.platform,[]);
   byPlatform.get(row.platform).push(row.text);
  }
  const n=result.items.length;
  const options=[...byPlatform].map(([pid,rows])=>`<option value="${esc(pid)}">${esc(names[pid]||pid)} · ${rows.length} 条</option>`).join('');
  showModal('预览下次新题',`<div class="rotation-preview">
   <p class="rotation-preview-summary"><strong>${esc(result.topic)}</strong><span>${esc(result.day)} ${esc(result.time)} · 北京时间${result.enabled?'':' · 计划未启用'}</span></p>
   <p>可用新题 <b>${n} / ${result.planned}</b> 条。${n<result.planned?'历史去重后题目不足，可调整主题。':''}</p>
   <p class="small-note">仅预览，不会发送或占用题目。调度时会按最新记录重新去重。</p>
   ${n?`<label>查看平台<select id="rotation-preview-platform">${options}</select></label><ol id="rotation-preview-items" tabindex="0" aria-label="该平台的新问题"></ol>`:''}
  </div>`);
  if(!n)return;
  const select=$('#rotation-preview-platform'),list=$('#rotation-preview-items');
  const update=()=>{
   list.replaceChildren(...byPlatform.get(select.value).map(text=>{
    const li=document.createElement('li');li.textContent=text;return li;
   }));
   list.scrollTop=0;
  };
  select.onchange=update;
  update();
 }
 function openRotationForm(plan){
  const counts=new Map();
  for(const row of plan.items)counts.set(row.platform,(counts.get(row.platform)||0)+1);
  const scheduleScope=[...counts].map(([platform,count])=>`${names[platform]||platform} ${count} 条`).join('、');
  const goalChoices=Object.entries(goals).map(([key,label])=>`<option value="${key}">${label}</option>`).join('');
  showModal(plan.rotation?'调整每日计划主题':'改为每日新题',`<form id="schedule-rotation-form" class="schedule-rotation-form">
   <p class="small-note">保留每天 ${esc(plan.time)} 的调度设置与历史记录。${esc(scheduleScope)}。</p>
   <label>${plan.rotation?'计划主题':'原计划主题'}<input id="schedule-rotation-topic" required maxlength="160" placeholder="填写最初规划这组问题时的主题" autofocus></label>
   <label>检查目标<select id="schedule-rotation-goal"><option value="">沿用原计划的检查目标</option>${goalChoices}</select></label>
   <p class="small-note">按此主题轮换提问角度。新角度不足时，实际入队条数会少于计划目标。</p>
   <p id="schedule-rotation-error" class="schedule-question-error" role="alert" hidden></p>
   <div class="form-footer"><button type="submit" class="btn primary">保存每日出题设置</button></div>
  </form>`);
  const form=$('#schedule-rotation-form');
  if(plan.rotation){
   $('#schedule-rotation-topic').value=plan.rotation.topic;
   $('#schedule-rotation-goal').value=plan.rotation.goal||'';
   form.querySelector('p').textContent+=' 从下次调度起生效，历史任务保留。';
  }
  guard(form,async()=>{
   const topic=$('#schedule-rotation-topic').value.trim();
   const goal=$('#schedule-rotation-goal').value;
   const note=$('#schedule-rotation-error');
   try{
    const result=await put('/api/platform-schedules/'+encodeURIComponent(plan.id)+'/rotation',{topic,...(goal?{goal}:{})});
    if(form.isConnected)$('#modal').close();
    toast(result.message||'已改为每日新题。');
    await refreshSchedules(true);
   }catch(error){
    note.textContent=error.message;
    note.hidden=false;
    throw error;
   }
  });
 }
 function renderSavedPlans(plans){
  savedPlans=plans;
  const list = $('#schedule-list');
  if(!plans.length){
   if(!list.querySelector('.empty'))list.innerHTML='<div class="empty">暂无分平台计划。保存后默认不启用。</div>';
   return;
  }
  const [day,clock] = scheduleClock.format(new Date()).split(' ');
  const previous = new Map([...list.querySelectorAll('.snapshot-plan')].map(card=>[card.dataset.planId,card]));
  const cards = plans.map(plan=>{
   const snapshot = JSON.stringify([plan.time,plan.mode,plan.items,plan.rotation,rotationSupported]);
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
   if(card.querySelector('details').open)renderSavedQuestions(card);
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
   rotationSupported=result.rotation_supported===true;
   $('#platform-schedule-migration').textContent=!rotationSupported
    ?'当前本地服务只支持固定问题。更新并重连本地服务后可使用每日新题。'
    :result.legacy_paused?'旧版共享分发计划已暂停并保留。需要时可按平台新建每日计划。'
    :'每日新题沿用计划主题和平台，按不同角度出题。实际入队条数可在计划清单查看。';
   const webPlatforms = new Set((data.platforms || []).filter(p=>p.channel==='web').map(p=>p.id));
   if(cloudHandoff()){
    const note=$('#platform-schedule-migration');
    note.innerHTML='<span>本机只显示迁移前的计划记录。当天入队、发送和待处理任务请查看云端。未连接时，请双击桌面「打开GEO工作台」。</span> '+cloudLink('schedule');
   }else if(data.queue?.web_dispatch_paused && result.items.some(plan=>plan.enabled && plan.items.some(item=>webPlatforms.has(item.platform)))){
    const notice=$('#platform-schedule-migration');
    if(!data.settings.paused && rotationSupported && !result.legacy_paused)notice.textContent='计划到点会入队，网页发送已暂停。';
    else notice.append(' 网页发送也已暂停。');
    const link=document.createElement('a');
    link.href='#platforms';
    link.className='text-link';
    link.textContent=data.server_mode==='api'?'网页任务需在服务器桌面启用 --web':'前往平台页恢复网页任务';
    notice.append(' ',link);
   }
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
   const resumeMessage=r.resumed_web_dispatch
    ? (r.queue?.state==='paused'?'网页暂停已解除，总队列仍处于暂停。':'网页队列已恢复。')
    :'';
   feedback((unchanged?'方案已创建。':'上次确认的方案已创建；修改后的草稿已保留，再次确认后才会创建新任务。')+resumeMessage);
   toast(r.reused?'该方案已创建，未重复发送。':`已创建 ${r.created} 条分平台任务。${resumeMessage}`);
   if(unchanged)window.WorkspaceVersion?.saved($('#batch-form'));await load();if(unchanged)window.onBatchCreated?.(r);
  }catch(error){
   // Validation and access errors did not create a batch; uncertain failures keep the snapshot.
   if([400,401,403,404,405,413,415,422].includes(error.status)){pendingBatch=null;batchKey=crypto.randomUUID();persist();}
   feedback(error.message+(pendingBatch?' 请重试上次确认的方案以核实创建结果；当前草稿会保留。':''),true);
  }finally{submitted=false;updateBudget();}
 });
 guard($('#schedule-form'),async()=>{
  const daily=scheduleDaily();
  const inputs=planInput('schedule');
  const reject=message=>{scheduleFeedback(message,'error');throw Error(message);};
  if(daily){
   if(rotationSupported!==true)reject('每日新题尚不可用，请更新并重连本地服务后刷新计划清单。');
   if(!inputs.topic||!inputs.platforms.length)reject('请填写主题，并选择至少一个需要规划的平台。');
   if(!currentSchedulePreview()||!scheduleItems.length)reject('请先预览当前设置的题目示例。');
  }
  const issue = validation(scheduleItems,'schedule',daily?undefined:(row,message)=>{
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
    conversation_mode:$('#schedule-conversation').value,enabled:$('#schedule-enabled').checked,
    ...(daily?{rotation:{topic:inputs.topic,goal:inputs.goal}}:{})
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
 function setFixedScheduleItems(rows){
  $('#schedule-cadence').value='fixed';
  schedulePreviewKey='';
  scheduleItems=rows.map(x=>({...clean(x),key:rowKey()}));
  renderSchedule();
 }
 $('#plan-to-schedule').onclick=()=>{setFixedScheduleItems(items);$('#schedule-topic').value=$('#batch-keywords').value;$('#schedule-mode').value=mode();$('#schedule-conversation').value=$('#conversation-mode').value;persist();$('#task-composer').close();location.hash='schedule';};
 $('#schedule-copy-composer').onclick=()=>{if(!items.length){scheduleFeedback('任务草稿还没有问题，先生成一个方案。');return;}if(scheduleItems.length&&!confirm('替换当前计划草稿？'))return;setFixedScheduleItems(items);};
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
  if(isSchedule){schedulePreviewKey='';clearScheduleIssue();}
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
    schedulePreviewKey='';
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
    schedulePreviewKey='';
    selectScheduleRow(row,count);
    renderSchedule();
   }else{render();persist();}
   document.getElementById(prefix+'-query-'+row.key)?.focus();
  }
  if(b.dataset.continuePlan){
   const {platform,continuePlan,day,count}=b.dataset;
   if(!confirm('请确认已在云端登录'+(names[platform]||platform)+'。继续今天 '+count+' 条尚未发送的原任务，队列运行时会自动发送。'))return;
   b.disabled=true;
   try{
    const path=[platform,'resume-schedule',continuePlan,day].map(encodeURIComponent).join('/');
    const result=await post('/api/platforms/'+path+'?count='+encodeURIComponent(count));
    toast(result.message);
    await refreshSchedules(true);
   }catch(e){toast(e.message);}finally{b.disabled=false;}
   return;
  }
  if(b.dataset.previewRotation){
   b.disabled=true;
   try{
    const result=await api('/api/platform-schedules/'+encodeURIComponent(b.dataset.previewRotation)+'/next');
    if(b.isConnected&&location.hash==='#schedule'&&!$('#modal').open)showNextQuestions(result);
   }catch(error){toast(error.message);}finally{b.disabled=false;}
   return;
  }
  if(b.dataset.rotatePlatformSchedule){
   const plan=savedPlans.find(plan=>plan.id===b.dataset.rotatePlatformSchedule);
   if(plan)openRotationForm(plan);
  }
  if(b.dataset.togglePlatformSchedule||b.dataset.removePlatformSchedule){b.disabled=true;try{if(b.dataset.togglePlatformSchedule)await put('/api/platform-schedules/'+b.dataset.togglePlatformSchedule,{enabled:b.dataset.enabled==='1'});else if(confirm('删除此执行计划？已有回答记录会保留。'))await api('/api/platform-schedules/'+b.dataset.removePlatformSchedule,{method:'DELETE'});await refreshSchedules(true);}catch(error){toast(error.message);}finally{b.disabled=false;}}
 });
 for(const type of ['input','change'])$('#schedule-form').addEventListener(type,event=>{
  if(type==='change'&&event.target.id==='schedule-cadence'){
   clearScheduleIssue();
   renderSchedule();
   return;
  }
  if(scheduleDaily()&&event.target.closest('#schedule-topic,#schedule-goal,#schedule-count,#schedule-platforms')){
   renderScheduleDraft();
   if(!scheduleBuilding)scheduleDraftFeedback();
  }
  if(event.target.matches('#schedule-topic,#schedule-goal')&&$('#schedule-generation-feedback').dataset.state==='brand-conflict'){
   scheduleFeedback(scheduleReady());
  }
  persist();
 });
 window.PlatformPlans={getCatalog,names,focuses,defaults,goals,focusOptions,updateBudget,checkpoint:persist,hasPending:()=>Boolean(pendingBatch||submitted),busy:()=>submitted||building||scheduleBuilding,hasDraft:()=>Boolean(items.length||scheduleItems.length||$('#batch-keywords').value||$('#schedule-topic').value),items:()=>items.map(clean),open:()=>{render();getCatalog().then(()=>render()).catch(e=>feedback('平台策略读取失败：'+e.message,true));},add(row){if(items.filter(x=>x.platform===row.platform).length>=5){toast('该平台草稿已达到5条问题。');return;}items.push({...clean(row),key:rowKey()});persist();render();window.openTaskComposer?.();},setTopic(value){$('#batch-keywords').value=value;persist();},setScheduleItems:setFixedScheduleItems};
 const previous=window.renderImprovements;window.renderImprovements=()=>{previous?.();if(restoredSelection&&document.querySelector('#batch-platforms input')){for(const node of document.querySelectorAll('#batch-platforms input'))node.checked=restoredSelection.includes(node.value);restoredSelection=null;}if(restoredScheduleSelection&&document.querySelector('#schedule-platforms input')){for(const node of document.querySelectorAll('#schedule-platforms input'))node.checked=restoredScheduleSelection.includes(node.value);restoredScheduleSelection=null;renderSchedule();}updateBudget();if(location.hash==='#schedule')refreshSchedules();};
 const onView=window.onWorkspaceView;window.onWorkspaceView=name=>{onView?.(name);if(name==='schedule')refreshSchedules(true);};
 function initialize(){if(restored)return;restored=true;restore();render();renderSchedule();if(pendingBatch)feedback('上次创建结果尚未确认。预览并重试上次确认的方案，当前修改会保留。');}
 if(window.WorkspaceProjects){window.WorkspaceProjects.ready.then(initialize).catch(()=>{});addEventListener('workspace-project-ready',initialize);}else initialize();
})();
