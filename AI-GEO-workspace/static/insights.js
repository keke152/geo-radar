/* Read-only reports, paginated records and local batch feedback. */
(() => {
 let executionSettingsInitialized=false,brandFieldsInitialized=false, recordsPage=1, recordsPages=1, recordRequest=0, insightRequest=0;
 let searchTimer=null, platformOptionsInitialized=false;
 let comparisonPage=1, comparisonPages=1, comparisonFilterKey='', lastComparisonMarkup='', lastExportKey='';
 const comparisonPageSize=5;
 const shortQuestionStatus={sent:'已发送',failed:'执行失败',interrupted:'执行中断',uncertain:'待确认'};
 const dateText=value=>value?new Date(value).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}):'尚无样本';
 const recordDateControls={start_at:$('#records-start-at'),end_at:$('#records-end-at')};
 const recordFieldIds={q:'task-search',status:'task-filter',platform:'task-platform',channel:'task-channel',mode:'task-mode'};
 const recordExportLinks={'#results-export':'/api/export/tasks.xlsx','#results-export-csv':'/api/export/tasks.csv'};
 const recordDateUnavailable='本地服务尚未启用时间筛选，请在更新服务后重试，或清空时间。';
 let loadedRecordScope=null;
 const recordDatePresetButtons=[...document.querySelectorAll('[data-record-days]')];
 const recordAdvanced=$('#records-advanced');
 const recordReset=$('#records-reset-filters');
 const recordDateFormat=new Intl.DateTimeFormat('sv-SE',{
  timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'
 });
 recordAdvanced.open=!matchMedia('(max-width: 650px)').matches;

 function recordDayRange(preset){
  const stamp=Date.now();
  const days={today:0,yesterday:1,week:6};
  const start=recordDateFormat.format(new Date(stamp-days[preset]*86400000));
  const end=recordDateFormat.format(new Date(stamp-(preset==='yesterday'?86400000:0)));
  return {start:start+'T00:00',end:end+'T23:59'};
 }

 function syncRecordFilters(){
  const {start_at,end_at}=recordDateControls;
  const hasDates=Boolean(start_at.value||end_at.value||!start_at.validity.valid||!end_at.validity.valid);
  const advancedCount=Number(hasDates)+Number(Boolean($('#task-channel').value))+Number(Boolean($('#task-mode').value));
  const indicator=$('#records-advanced-active');
  indicator.hidden=advancedCount===0;
  indicator.textContent=advancedCount?advancedCount+' 项已选':'';
  recordReset.disabled=!hasDates&&!Object.values(recordFieldIds).some(id=>$('#'+id).value);
  for(const button of recordDatePresetButtons){
   const {start,end}=recordDayRange(button.dataset.recordDays);
   button.setAttribute('aria-pressed',String(start_at.value===start&&end_at.value===end));
  }
 }

 function recordParams(){
  const params=new URLSearchParams(Object.entries(recordFieldIds).map(([name,id])=>[name,$('#'+id).value.trim()]));
  for(const [name,input] of Object.entries(recordDateControls))if(input.value)params.set(name,input.value);
  return params;
 }
 function recordDateRangeMatches(result,params){
  const start=params.get('start_at'),end=params.get('end_at');
  return (!start&&!end)||(result?.date_range?.start_at===start&&result?.date_range?.end_at===end);
 }
 function setRecordAvailability(params){
  for(const [selector,path] of Object.entries(recordExportLinks)){
   const link=$(selector);
   if(params)link.href=window.WorkspaceProjects.url(path+'?'+params);
   else link.removeAttribute('href');
   link.setAttribute('aria-disabled',String(!params));
  }
  const datesEntered=Object.values(recordDateControls).some(input=>input.value||!input.validity.valid);
  $('#records-clear-dates').disabled=!datesEntered;
  $('#records-cleanup').disabled=datesEntered&&!params;
 }
 window.RecordFilters={params:recordParams,dateRangeMatches:recordDateRangeMatches};
 const insightTools=window.InsightTools;
 const insightParams=()=>new URLSearchParams({...insightTools.mainParams(),channel:$('#insights-channel').value,
  platform:$('#insights-platform').value,scope:$('#insights-scope').value});

 window.refreshTaskRecords=async(force=false)=>{
  if(!data||(!force&&location.hash!=='#results'))return;
  syncRecordFilters();
  const ticket=++recordRequest,filters=recordParams(),scope=filters.toString();
  const start=recordDateControls.start_at,end=recordDateControls.end_at;
  const inverted=start.value&&end.value&&start.value>end.value;
  const invalidDate=!start.validity.valid||!end.validity.valid;
  start.setAttribute('aria-invalid',String(!start.validity.valid));
  end.setAttribute('aria-invalid',String(!end.validity.valid||Boolean(inverted)));
  const feedback=$('#records-feedback'),list=$('#task-list'),count=$('#records-count');
  if(scope!==loadedRecordScope||inverted||invalidDate){
   loadedRecordScope=null;
   setRecordAvailability(null);
   list.replaceChildren();
   count.textContent='正在读取记录';
   $('#records-page').textContent='';
   $('#records-prev').disabled=$('#records-next').disabled=true;
  }
  if(invalidDate||inverted){
   recordAdvanced.open=true;
   feedback.textContent=invalidDate?'请填写完整、有效的日期和时间。':'结束时间须在开始时间之后或与之相同。';
   count.textContent='';
   list.setAttribute('aria-busy','false');
   return;
  }
  const params=new URLSearchParams(filters);params.set('page',recordsPage);params.set('page_size','20');
  list.setAttribute('aria-busy','true');
  if(loadedRecordScope===null)feedback.textContent='正在应用筛选…';
  try{
   const result=await api('/api/tasks?'+params);if(ticket!==recordRequest)return;
   if(!recordDateRangeMatches(result,filters)){
    loadedRecordScope=null;
    setRecordAvailability(null);
    list.replaceChildren();
    $('#records-page').textContent='';
    $('#records-prev').disabled=$('#records-next').disabled=true;
    feedback.textContent=recordDateUnavailable;
    count.textContent='';
    return;
   }
   loadedRecordScope=scope;
   recordsPage=result.page;recordsPages=result.pages;
   list.innerHTML=result.items.length?taskTable(result.items,{timeZone:'Asia/Shanghai'}):'<div class="empty"><b>当前条件下没有记录</b><p>试试调整时间范围或其他筛选条件。</p><button type="button" class="btn light" id="clear-record-filters">清空筛选</button></div>';
   count.textContent=`共 ${result.total} 条记录 · 每页 ${result.page_size} 条`;
   $('#records-page').textContent=`${recordsPage} / ${recordsPages}`;
   $('#records-prev').disabled=recordsPage<=1;$('#records-next').disabled=recordsPage>=recordsPages;
   setRecordAvailability(filters);
   feedback.textContent='';
  }catch(error){
   if(ticket!==recordRequest)return;
   feedback.textContent='读取失败：'+error.message;
   if(loadedRecordScope===null)count.textContent='';
  }finally{if(ticket===recordRequest)list.setAttribute('aria-busy','false');}
 };
 window.onTaskFilterChange=()=>{clearTimeout(searchTimer);recordsPage=1;window.refreshTaskRecords(true);};
 function queueRecordFilterChange(){
  recordRequest++;
  syncRecordFilters();
  setRecordAvailability(null);
  $('#records-prev').disabled=$('#records-next').disabled=true;
  clearTimeout(searchTimer);
  searchTimer=setTimeout(window.onTaskFilterChange,300);
 }
 $('#task-search').addEventListener('input',queueRecordFilterChange);
 for(const id of ['task-platform','task-channel','task-mode'])$('#'+id).addEventListener('change',window.onTaskFilterChange);
 for(const input of Object.values(recordDateControls)){
  input.addEventListener('input',queueRecordFilterChange);
  input.addEventListener('change',window.onTaskFilterChange);
 }
 function clearRecordDates(){for(const input of Object.values(recordDateControls))input.value='';}
 for(const button of recordDatePresetButtons){
  button.onclick=()=>{
   const {start,end}=recordDayRange(button.dataset.recordDays);
   recordDateControls.start_at.value=start;
   recordDateControls.end_at.value=end;
   window.onTaskFilterChange();
  };
 }
 function clearRecordFilters(){
  for(const id of Object.values(recordFieldIds))$('#'+id).value='';
  clearRecordDates();
  $('#task-search').focus({preventScroll:true});
  window.onTaskFilterChange();
 }
 recordReset.onclick=clearRecordFilters;
 $('#records-clear-dates').onclick=()=>{
  clearRecordDates();
  $('#records-start-at').focus();
  window.onTaskFilterChange();
 };
 $('#records-prev').onclick=()=>{if(recordsPage>1){recordsPage--;window.refreshTaskRecords(true);}};
 $('#records-next').onclick=()=>{if(recordsPage<recordsPages){recordsPage++;window.refreshTaskRecords(true);}};
 document.addEventListener('click',event=>{
  if(event.target.closest('#clear-record-filters'))clearRecordFilters();
 });

 function updateBudget(){window.PlatformPlans?.updateBudget();}
 document.addEventListener('input',event=>{if(event.target.id==='batch-keywords')updateBudget();});
 document.addEventListener('change',event=>{if(event.target.closest('#batch-platforms'))updateBudget();});

 function comparisonCell(question, platform){
  const task=question.platforms[platform.id];
  const name=`<span class="insight-question-mobile-platform" aria-hidden="true">${esc(platform.name)}</span>`;
  if(!task)return `<td role="cell">${name}<span class="insight-question-no-record">无记录</span></td>`;
  const status=task.status ?? 'completed';
  const completed=status==='completed';
  const label=completed
   ? (task.brand_mentioned?'提及品牌':task.company_mentioned?'提及企业':'未提及')
   : (shortQuestionStatus[status]||labels[status]||'待确认');
  const excluded=task.included===false;
  const detail=[platform.name,labels[status]||label,completed?label:'',excluded?(task.reason_text||'未计入当前范围'):'已计入当前范围',task.at?dateText(task.at):''].filter(Boolean).join(' · ');
  const classes='insight-question-result'+(task.brand_mentioned&&completed?' has-brand':'');
  return `<td role="cell">${name}<button type="button" class="${classes}" data-task="${esc(task.id)}" title="${esc(detail)}" aria-label="查看记录 · ${esc(detail)}">
   <span>${esc(label)}</span>${excluded?'<small>未计入</small>':''}</button></td>`;
 }
 function comparisonTable(rows, platforms){
  if(!rows.length)return '<div class="empty"><b>当前筛选没有任务</b><p>创建任务后，这里自动显示该问题在各平台的最新进度。</p><a class="btn light" href="#overview">创建检查任务 →</a></div>';
  const columns=platforms.map(platform=>`<th role="columnheader" scope="col">${esc(platform.name)}</th>`).join('');
  const results=rows.map(question=>`<tr role="row"><th role="rowheader" scope="row">
   <span>${esc(question.keyword)}</span><small>${question.task_count??question.sample_count??0} 条任务</small></th>
   ${platforms.map(platform=>comparisonCell(question,platform)).join('')}</tr>`).join('');
  return `<table class="insight-question-table" role="table" data-platform-count="${platforms.length}" aria-labelledby="insight-question-title">
   <thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col">同一问题</th>${columns}</tr></thead>
   <tbody role="rowgroup">${results}</tbody></table>`;
 }
 function showComparison(report){
  const comparison=report.comparison||report.questions;
  const pagination=report.comparison_pagination;
  const total=pagination?.total??comparison.length;
  comparisonPages=pagination?.pages??Math.max(1,Math.ceil(total/comparisonPageSize));
  comparisonPage=pagination?.page??Math.min(comparisonPage,comparisonPages);
  const start=(comparisonPage-1)*(pagination?.page_size??comparisonPageSize);
  const rows=pagination?comparison:comparison.slice(start,start+comparisonPageSize);
  const markup=comparisonTable(rows,report.platforms);
  if(markup!==lastComparisonMarkup){
   const container=$('#insights-questions');
   const focusedTask=container.contains(document.activeElement)?document.activeElement.dataset.task:null;
   container.innerHTML=markup;
   lastComparisonMarkup=markup;
   if(focusedTask){
    Array.from(container.querySelectorAll('[data-task]'))
     .find(button=>button.dataset.task===focusedTask)?.focus({preventScroll:true});
   }
  }
  const status=$('#insight-question-page');
  const totalLabel=!pagination&&total===50?`最近 ${total} 个问题`:`共 ${total} 个问题`;
  const text=total?`${totalLabel} · 第 ${comparisonPage} / ${comparisonPages} 页`:totalLabel;
  if(status.textContent!==text)status.textContent=text;
  $('#insight-question-prev').disabled=comparisonPage<=1;
  $('#insight-question-next').disabled=comparisonPage>=comparisonPages;
 }

 function showComparisonMessage(message){
  $('#insight-question-page').textContent=message;
  $('#insights-questions').replaceChildren();
  lastComparisonMarkup='';
  $('#insight-question-prev').disabled=$('#insight-question-next').disabled=true;
 }

 function setInsightExport(params){
  const link=$('#insights-export');
  if(params)link.href='/api/export/visibility.md?'+params;
  else link.removeAttribute('href');
  link.setAttribute('aria-disabled',String(!params));
 }

 function clearInsightValues(){
  for(const id of ['insight-samples','insight-brand-rate','insight-company-count','insight-link-count'])$('#'+id).textContent='—';
  for(const id of ['insight-questions','insight-brand-count','insights-platform-table','insights-actions','insights-exclusions'])$('#'+id).replaceChildren();
  $('#insight-filter-period').hidden=true;
 }

 function showInsights(report, key){
  const t=report.totals,f=report.filters;
  $('#insights-brand').textContent=report.brand_name||'尚未设置品牌名称';$('#insights-company').textContent=report.company_name;
  $('#insight-samples').textContent=t.samples;$('#insight-questions').textContent=`覆盖 ${t.questions} 个不同问题`;
  $('#insight-brand-rate').textContent=t.brand_rate===null?'—':t.brand_rate+'%';
  $('#insight-brand-count').textContent=t.samples?`${t.brand_mentions} / ${t.samples} 条回答提及品牌`:'品牌提及 0 条 · 暂无样本';
  $('#insight-company-count').textContent=t.samples?t.company_mentions+' / '+t.samples:'0 条';
  $('#insight-link-count').textContent=t.samples?t.official_links+' / '+t.samples:'0 条';
  insightTools.showPeriod(f);
  $('#insights-feedback').textContent=`读取 ${report.task_count} 条记录 · 更新于 ${dateText(report.generated_at)}`;
  $('#insights-scope-note').textContent=f.scope==='all'?'含指名核对，提及率按回答中出现名称计算。':'自然发现口径排除指名核对、指定渠道、资料研读和连续会话。';
  $('#insights-rules').innerHTML=`<b>企业名称匹配：</b>${esc(report.matching_rules.company_names.join('、'))}<br><b>合作品牌匹配：</b>${esc(report.matching_rules.brand_names.join('、'))}<br>只检查回答，不因问题里有名称就算提及；简称须在企业设置中登记。名称出现在否定句中也属于文本提及，不等于推荐。`;
  const count=(n,total)=>total?`${n} / ${total}`:'—';
  const reasonLabels={branded:'指名问题',materials:'资料研读',continuation:'连续会话',unreviewed:'未完成/未核对',empty_answer:'空回答',source_directed:'来源核验'};
  const platformFields=['计入样本','提及品牌','提及企业','官网链接','最近样本'];
  const platformHead=platformFields.map(label=>`<th scope="col" role="columnheader">${label}</th>`).join('');
  const platformRows=report.platforms.map(p=>`<tr role="row"><th scope="row" role="rowheader"><b>${esc(p.name)}</b><small>共 ${p.total_tasks} 条 · 已核对 ${p.recorded_answers} 条</small>${p.samples===0?`<small>${esc(Object.entries(p.exclusions).map(([k,v])=>`${reasonLabels[k]||k} ${v}条`).join('；')||'当前筛选没有任务')}</small>`:''}</th>
   ${[p.samples,count(p.brand_mentions,p.samples),count(p.company_mentions,p.samples),
    count(p.official_links,p.samples),dateText(p.last_sample_at)].map((value,index)=>
     `<td role="cell"><span class="insight-cell-label" aria-hidden="true">${platformFields[index]}</span><span>${esc(value)}</span></td>`).join('')}</tr>`).join('');
  $('#insights-platform-table').innerHTML=`<div class="table-wrap"><table class="task-table insight-table" role="table" aria-label="各平台检查结果">
   <thead role="rowgroup"><tr role="row"><th scope="col" role="columnheader">平台 / 记录情况</th>${platformHead}</tr></thead><tbody role="rowgroup">${platformRows}</tbody></table></div>`;
  window.InsightsDashboard.render(report,key);
  $('#insights-actions').innerHTML=report.actions.length?report.actions.map(a=>`<a class="insight-action" href="#${esc(a.target)}"><b>${esc(a.title)} <span>→</span></b><p>${esc(a.body)}</p></a>`).join(''):'<p class="empty">本区间已有检查记录，可以继续用相同问题观察变化。</p>';
  if(insightTools.acceptsComparison(report.comparison_filters))showComparison(report);
  else showComparisonMessage('当前后台尚未支持同题自定义时间。');
  $('#insights-method').textContent=report.measurement_note;
  const e=report.excluded;$('#insights-exclusions').textContent=`本区间排除：资料研读 ${e.materials} 条，带品牌提示 ${e.branded} 条，未完成或未核对 ${e.unreviewed} 条，空回答 ${e.empty_answer} 条，连续会话 ${e.continuation||0} 条，来源核验 ${e.source_directed||0} 条。`;
 }
 async function refreshInsights(){
  if(!data||location.hash!=='#insights')return;
  const ticket=++insightRequest,params=insightParams(),key=params.toString();
  const comparisonKey=insightTools.comparisonKey(params);
  const newComparison=comparisonKey!==comparisonFilterKey;
  if(newComparison){
   comparisonFilterKey=comparisonKey;
   comparisonPage=comparisonPages=1;
   showComparisonMessage('正在读取同题记录…');
  }
  const requestParams=new URLSearchParams(params);
  for(const [name,value] of Object.entries(insightTools.comparisonParams()))requestParams.set(name,value);
  requestParams.set('comparison_page',comparisonPage);
  requestParams.set('comparison_page_size',comparisonPageSize);
  if(key!==lastExportKey){
   setInsightExport(null);
   clearInsightValues();
   $('#insights-feedback').textContent='正在读取当前筛选的记录…';
  }
  window.InsightsDashboard.begin(key);
  $('#insights').setAttribute('aria-busy','true');
  try{
   const report=await api('/api/insights?'+requestParams);
   if(ticket!==insightRequest)return;
   if(!insightTools.acceptsMain(report.filters)){
    setInsightExport(null);
    clearInsightValues();
    $('#insights-feedback').textContent='本地服务尚未支持自定义时间，请更新后台后重试或选择最近天数。';
    showComparisonMessage('统计时间未能应用。');
    window.InsightsDashboard.fail(key);
    return;
   }
   setInsightExport(params);
   lastExportKey=key;
   showInsights(report,key);
  }
  catch(error){
   if(ticket!==insightRequest)return;
   $('#insights-feedback').textContent='读取失败：'+error.message;
   if(!lastComparisonMarkup)showComparisonMessage('同题记录读取失败，可点击刷新重试。');
   window.InsightsDashboard.fail(key);
  }
  finally{if(ticket===insightRequest)$('#insights').setAttribute('aria-busy','false');}
 }
 for(const id of ['insights-channel','insights-platform','insights-scope'])$('#'+id).addEventListener('change',refreshInsights);
 $('#insights-refresh').onclick=refreshInsights;
 $('#insight-question-prev').onclick=()=>{if(comparisonPage>1){comparisonPage--;refreshInsights();}};
 $('#insight-question-next').onclick=()=>{if(comparisonPage<comparisonPages){comparisonPage++;refreshInsights();}};
 window.refreshInsights=refreshInsights;
 window.renderImprovements=()=>{
  if(!data)return;
  if(!platformOptionsInitialized){for(const id of ['task-platform','insights-platform'])for(const p of data.platforms){const o=document.createElement('option');o.value=p.id;o.textContent=p.name;$('#'+id).append(o);}platformOptionsInitialized=true;}
  if(!brandFieldsInitialized){$('#company-brand').value=data.profile.brand_name||'';$('#company-brand-aliases').value=(data.profile.brand_aliases||[]).join('\n');$('#company-brand-relation').value=data.profile.brand_relation||'';brandFieldsInitialized=true;}
  if(!executionSettingsInitialized){$('#parallel-platforms').value=data.settings.parallel_platforms||6;$('#auto-verify').checked=data.settings.auto_verify!==false;executionSettingsInitialized=true;}
  updateBudget();refreshInsights();
 };
 window.onWorkspaceView=name=>{if(name==='insights')refreshInsights();if(name==='results')window.refreshTaskRecords(true);};
 if(data){window.renderImprovements();window.onWorkspaceView(location.hash.slice(1));}
})();
