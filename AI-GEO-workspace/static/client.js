/* Client workspace shell. Navigation and reads never create provider tasks. */
(() => {
 let group='all',page=1,pages=1,ticket=0,searchTimer,appliedScope;
 const composer=$('#task-composer'),input=$('#batch-keywords');
 const platformFilter=$('#client-task-platform');
 const search=$('#client-task-search');
 const taskList=$('#recent-tasks'),listCount=$('#client-list-count'),listFeedback=$('#client-task-feedback');
 const previousPage=$('#client-page-prev'),nextPage=$('#client-page-next');
 const tabs=[...document.querySelectorAll('[data-client-group]')];
 const groups=tabs.map(tab=>tab.dataset.clientGroup);
 const timeButton=$('#client-task-time'),timeContext=$('#client-task-time-context');
 const timeDialog=$('#client-task-time-dialog'),timeForm=$('#client-task-time-form');
 const timeFields=$('#client-task-time-fields'),startTime=$('#client-task-start-at'),endTime=$('#client-task-end-at');
 const timeError=$('#client-task-time-feedback');
 const dateInBeijing=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'});
 const periodLabels={all:'全部时间',today:'今天',yesterday:'昨天',custom:'自选时间'};
 let timeFilter={mode:'all'};

 function timeBounds(){
  if(timeFilter.mode==='all')return {};
  if(timeFilter.mode==='custom')return {start_at:timeFilter.start_at,end_at:timeFilter.end_at};
  const day=dateInBeijing.format(new Date(Date.now()-(timeFilter.mode==='yesterday'?86400000:0)));
  return {start_at:`${day}T00:00`,end_at:`${day}T23:59`};
 }

 function syncTimeControls(){
  const custom=timeForm.elements['task-period'].value==='custom';
  timeFields.hidden=startTime.disabled=endTime.disabled=!custom;
  timeError.hidden=true;
  endTime.removeAttribute('aria-invalid');
 }

 timeButton.onclick=()=>{
  const today=dateInBeijing.format(new Date());
  const range=timeBounds();
  timeForm.elements['task-period'].value=timeFilter.mode;
  startTime.value=range.start_at||`${today}T00:00`;
  endTime.value=range.end_at||`${today}T23:59`;
  syncTimeControls();
  timeDialog.showModal();
 };
 timeForm.onchange=syncTimeControls;
 $('#client-task-time-close').onclick=()=>timeDialog.close();
 $('#client-task-time-cancel').onclick=()=>timeDialog.close();
 timeDialog.addEventListener('close',()=>window.WorkspaceVersion?.saved(timeForm));
 timeForm.onsubmit=event=>{
  event.preventDefault();
  const mode=timeForm.elements['task-period'].value;
  if(mode==='custom'&&startTime.value>endTime.value){
   timeError.textContent='结束时间须在开始时间之后或与之相同。';
   timeError.hidden=false;
   endTime.setAttribute('aria-invalid','true');
   endTime.focus();
   return;
  }
  timeFilter=mode==='custom'?{mode,start_at:startTime.value,end_at:endTime.value}:{mode};
  $('#client-task-time-label').textContent=periodLabels[mode];
  timeButton.dataset.filterActive=String(mode!=='all');
  timeDialog.close();
  changeFilter();
 };
 function openComposer(){
  if(!composer.open)composer.showModal();
  window.PlatformPlans?.open();input.focus();
 }
 window.openTaskComposer=openComposer;
 $('#client-new-task').onclick=openComposer;
 $('#client-compose-close').onclick=()=>composer.close();
 $('#client-refresh').onclick=()=>load();
 $('#client-menu-toggle').onclick=()=>{
  const compact=document.body.classList.toggle('nav-compact');
  $('#client-menu-toggle').setAttribute('aria-expanded',String(!compact));
  try{localStorage.setItem('geo-compact-nav',compact?'1':'0');}catch{}
 };
 try{if(localStorage.getItem('geo-compact-nav')==='1'){document.body.classList.add('nav-compact');$('#client-menu-toggle').setAttribute('aria-expanded','false');}}catch{}
 $('#client-help').onclick=()=>showModal('使用帮助',`<div class="client-help"><h3>开始一次检查</h3><p>先连接平台，再输入主题。生成各平台独立问题，逐条编辑、预览后，再确认创建。</p><h3>三种检查目标</h3><p>渠道证据检查使用可调整的来源线索；自然发现不注入公司与品牌；品牌核对直接询问已确认的企业或品牌。不同问题不作为同题推荐排名。</p><h3>自动运行</h3><p>每日新题沿用计划的主题、平台与条数，优先避开已问过的问题。固定问题计划沿用保存的题目。计划启用后才会定时执行。</p><p><a href="#home" id="client-product-help">产品介绍 →</a></p></div>`);
 document.addEventListener('click',event=>{if(event.target.closest('#client-product-help'))$('#modal').close();if(event.target.closest('[data-use-keyword]'))openComposer();});
 function selectGroup(value){
  group=value;
  for(const tab of tabs){
   const active=tab.dataset.clientGroup===value;
   tab.classList.toggle('selected',active);
   tab.setAttribute('aria-selected',String(active));
  }
  resetList();
  changeFilter();
 }
 window.onBatchCreated=()=>{composer.close();selectGroup('all');};

 function filterParams(){
  return new URLSearchParams({platform:platformFilter.value,q:search.value.trim(),...timeBounds()});
 }

 function renderCounts(counts,filters){
  const hasTime=filters.has('start_at')||filters.has('end_at');
  const filtered=hasTime||Boolean(filters.get('platform')||filters.get('q'));
  $('#client-created-label').textContent=hasTime?'范围内创建':filtered?'符合筛选':'今日创建';
  $('#client-today').textContent=filtered?(counts?.all??'—'):data.daily_budget.used;
  for(const tab of tabs){
   const name=tab.dataset.clientGroup;
   const count=counts?.[name]??'—';
   const summary=$('#client-count-'+name);
   if(summary)summary.textContent=count;
   tab.querySelector('em').textContent=count;
  }
 }

 function renderTimeContext(filters){
  const start=filters.get('start_at'),end=filters.get('end_at');
  timeContext.hidden=!start;
  if(!start)return;
  const firstDay=start.slice(0,10),lastDay=end.slice(0,10);
  const endLabel=firstDay===lastDay?end.slice(11):end.replace('T',' ');
  timeContext.textContent=`创建时间 · 北京时间 ${start.replace('T',' ')} 至 ${endLabel}`;
 }

 function resetList(){
  taskList.replaceChildren();
  taskList.setAttribute('aria-busy','true');
  listCount.textContent='正在读取任务…';
  listFeedback.textContent='';
  previousPage.disabled=nextPage.disabled=true;
 }

 function verifyDateRange(result,filters){
  const start=filters.get('start_at'),end=filters.get('end_at');
  if((start||end)&&(result.date_range?.start_at!==start||result.date_range?.end_at!==end)){
   throw new Error('当前服务未确认筛选时间，请刷新后重试。');
  }
 }

 async function groupCounts(result,filters,selectedGroup){
  if(result.group_counts)return result.group_counts;
  if(!filters.has('start_at')&&!filters.get('q')&&!filters.get('platform')&&data.client_counts){
   return {...data.client_counts,[selectedGroup]:result.total};
  }
  const counts=await Promise.all(groups.map(async name=>{
   if(name===selectedGroup)return [name,result.total];
   const params=new URLSearchParams(filters);
   params.set('group',name);
   params.set('page_size','1');
   const groupResult=await api('/api/tasks?'+params);
   verifyDateRange(groupResult,filters);
   return [name,groupResult.total];
  }));
  return Object.fromEntries(counts);
 }

 async function refresh(){
  if(!data||(location.hash&&location.hash!=='#overview'))return;
  const id=++ticket,selectedGroup=group;
  const filters=filterParams(),scope=filters.toString();
  const params=new URLSearchParams(filters);
  params.set('group',selectedGroup);
  params.set('page',String(page));
  params.set('page_size','15');
  params.set('include_group_counts','true');
  if(scope!==appliedScope){
   renderCounts(null,filters);
   renderTimeContext(filters);
   resetList();
  }
  taskList.setAttribute('aria-busy','true');
  try{
   const result=await api('/api/tasks?'+params);
   if(id!==ticket)return;
   verifyDateRange(result,filters);
   const counts=await groupCounts(result,filters,selectedGroup);
   if(id!==ticket)return;
   appliedScope=scope;
   page=result.page;pages=result.pages;
   renderCounts(counts,filters);
   taskList.innerHTML=result.items.length?taskTable(result.items):'<div class="client-empty"><b>当前筛选暂无任务</b><p>可以调整时间、平台、状态分组或搜索关键词。</p></div>';
   const pagination=`${result.total} 条 · 第 ${page} / ${pages} 页`;
   if(listCount.textContent!==pagination)listCount.textContent=pagination;
   previousPage.disabled=page<=1;
   nextPage.disabled=page>=pages;
   listFeedback.textContent='更新于 '+new Date().toLocaleTimeString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false});
  }catch(e){
   if(id!==ticket)return;
   listCount.textContent='任务读取失败';
   listFeedback.textContent=e.message;
   if(!taskList.childElementCount){
    const message=document.createElement('p');
    message.className='client-empty';
    message.textContent=e.message;
    taskList.append(message);
   }
  }finally{
   if(id===ticket)taskList.setAttribute('aria-busy','false');
  }
 }
 window.refreshClientTasks=refresh;
 function changeFilter(){
  clearTimeout(searchTimer);
  page=1;
  refresh();
 }
 platformFilter.onchange=changeFilter;
 search.oninput=()=>{
  clearTimeout(searchTimer);
  ticket++;
  renderCounts(null,filterParams());
  resetList();
  searchTimer=setTimeout(changeFilter,250);
 };
 previousPage.onclick=()=>{if(page>1){page--;refresh();}};
 nextPage.onclick=()=>{if(page<pages){page++;refresh();}};
 for(const tab of tabs)tab.onclick=()=>selectGroup(tab.dataset.clientGroup);
 const previous=window.renderImprovements;
 window.renderImprovements=()=>{
  previous?.();if(!data)return;
  if(platformFilter.disabled){
   for(const platform of data.platforms)platformFilter.add(new Option(platform.name,platform.id));
   platformFilter.disabled=false;
  }
  $('#client-status-text').textContent=data.current_task?'任务执行中':data.settings.paused?'队列已暂停':'就绪';
  $('#client-status-meta').textContent=`今日 ${data.daily_budget.used} / ${data.daily_budget.limit} · ${data.server_mode==='preview'?'预览副本，只读':data.server_mode?'数据保存在服务器':'数据保存在此电脑'}`;
 };
 const onView=window.onWorkspaceView;
 window.onWorkspaceView=name=>{onView?.(name);if(name==='overview')refresh();};
})();
