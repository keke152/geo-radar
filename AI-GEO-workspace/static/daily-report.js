/* Local work reports: dates and notes belong to this page's bound project. */
(() => {
 const dialog=document.getElementById('daily-report-dialog');
 if(!dialog)return;
 const get=id=>document.getElementById('daily-report-'+id);
 const form=get('notes'),dayInput=get('date'),work=get('work'),next=get('next'),copy=get('copy'),save=get('save'),status=get('status'),preview=get('preview');
 const activityFields=[['created','当日创建'],['sent','当日发送'],['reviewed','已核对回答'],['waiting_setup','待配置任务'],['answer_unconfirmed','待确认回答']];
 const visibilityFields=[['samples','计入样本'],['brand_mentions','提及品牌'],['company_mentions','提及企业'],['official_links','出现官网链接']];
 const platformNames={doubao:'豆包',deepseek:'DeepSeek',kimi:'Kimi',qwen:'千问',yuanbao:'腾讯元宝',zhihu:'知乎直答'};
 const numberFormat=new Intl.NumberFormat('zh-CN',{maximumFractionDigits:1});
 const format=value=>numberFormat.format(value);
 const percent=(hits,samples)=>format(hits*100/samples)+'%';
 let report=null,ticket=0,saving=false,copying=false,drafts={},draftProject=null,storageAvailable=true;
 const projectId=()=>window.WorkspaceProjects?.state.id||'default';
 const isStale=()=>Boolean(window.WorkspaceProjects?.state.stale||window.WorkspaceProjects?.state.switching);
 const notes=()=>({work:work.value,next_steps:next.value});
 const same=(a,b)=>a.work===b.work&&a.next_steps===b.next_steps;
 const notesOf=value=>({work:typeof value?.work==='string'?value.work:'',next_steps:typeof value?.next_steps==='string'?value.next_steps:''});
 const today=window.WorkspaceDay.today;
 const resetDay=window.WorkspaceDay.bind(dayInput,get('today'),()=>{
  if(dialog.open&&!isStale())load();
 });
 const validDay=value=>/^\d{4}-\d{2}-\d{2}$/.test(value)&&Number(value.slice(0,4))>0&&!Number.isNaN(Date.parse(value+'T00:00:00Z'))&&new Date(value+'T00:00:00Z').toISOString().slice(0,10)===value;
 const storageKey=()=>window.WorkspaceProjects?.storageKey('geo-daily-report-drafts-v1')||'geo-daily-report-drafts-v1:default';
 function setStatus(message,kind=''){status.textContent=message;status.dataset.kind=kind;}
 function syncDirty(){if(Object.keys(drafts).length)window.WorkspaceVersion?.dirtySet?.add(form);else window.WorkspaceVersion?.saved(form);}
 function loadDrafts(){
  if(draftProject===projectId())return;
  drafts={};
  draftProject=projectId();
  try{
   const stored=JSON.parse(sessionStorage.getItem(storageKey())||'null');
   if(stored?.project_id===draftProject&&stored.dates&&typeof stored.dates==='object'){
    for(const [date,value] of Object.entries(stored.dates)){
     if(validDay(date)&&typeof value?.work==='string'&&typeof value.next_steps==='string'){
      drafts[date]={...notesOf(value),base:notesOf(value.base)};
     }
    }
   }
  }catch{
   storageAvailable=false;
  }
  syncDirty();
 }
 function storeDrafts(){
  try{
   if(Object.keys(drafts).length){
    sessionStorage.setItem(storageKey(),JSON.stringify({project_id:projectId(),dates:drafts}));
   }else{
    sessionStorage.removeItem(storageKey());
   }
   storageAvailable=true;
  }catch{
   storageAvailable=false;
  }
  syncDirty();
 }
 function remember(){
  if(!report)return;
  const current=notes(),base=notesOf(report.notes);
  if(same(current,base))delete drafts[report.date];
  else drafts[report.date]={...current,base};
  storeDrafts();
 }
 function projectTitle(){return report.project.brand_name||report.project.company_name||window.WorkspaceProjects?.state.projects.find(item=>item.id===projectId())?.name||'当前品牌项目';}
 function platformName(id){return report.platforms.find(item=>item.id===id)?.name||platformNames[id]||id||'未指定平台';}
 function text(){
  if(!report)return '';
  const {activity,visibility}=report;
  const day=report.date===today()?'今日':report.date+' ';
  const lines=[
   '各大 AI 平台品牌数据投喂：',
   `（1）${day}铺设数据 ${format(activity.sent)} 条，覆盖 ${format(activity.sent_questions)} 个不同问题；`,
  ];
  if(visibility.samples){
   lines.push(`（2）已核对回答 ${format(visibility.samples)} 条，合作品牌提及 ${format(visibility.brand_mentions)} 条，占 ${percent(visibility.brand_mentions,visibility.samples)}；企业主体提及 ${format(visibility.company_mentions)} 条，占 ${percent(visibility.company_mentions,visibility.samples)}；`);
  }else{
   lines.push('（2）暂无已核对回答，品牌和企业提及率暂不计算；');
  }
  const summaryName=item=>String(item.id==='qwen'?'通义千问':item.name||platformNames[item.id]||item.id).replace(/[\r\n]+/g,' ');
  // Sort unrounded rates; equal rates have no first/second or winner wording.
  const ranked=report.platforms.filter(item=>item.samples>0)
   .sort((a,b)=>b.brand_mentions/b.samples-a.brand_mentions/a.samples)
   .map(item=>`${summaryName(item)} ${percent(item.brand_mentions,item.samples)}`);
  const withoutSamples=report.platforms.filter(item=>!item.samples)
   .map(item=>`${summaryName(item)} 暂无已核对样本`);
  const comparison=[ranked.join('，'),withoutSamples.join('，')].filter(Boolean).join('；');
  lines.push(`（3）按已核对样本中的品牌提及率排序：${comparison||'各平台暂无已核对样本'}。`);
  return lines.join('\n');
 }
 function sync(){
  const unavailable=!report||isStale();
  work.disabled=next.disabled=unavailable;
  save.disabled=unavailable||saving||work.value.length>2000||next.value.length>2000;
  copy.disabled=unavailable||copying;
  save.textContent=saving?'正在保存…':'保存草稿';
  copy.textContent=copying?'正在复制…':'复制日报';
  get('note-count').textContent=`本日工作 ${work.value.length}/2000 · 下一步 ${next.value.length}/2000`;
  const value=text();
  // Keep the selection intact when manual clipboard fallback is active.
  if(preview.value!==value)preview.value=value;
 }
 function checkResponse(value,day){
  if(value?.date!==day||!value.project||!value.activity||!value.visibility||!Array.isArray(value.platforms)||!Array.isArray(value.highlights))throw Error('日报数据格式异常，请重试。');
  for(const [key] of activityFields)if(!Number.isSafeInteger(value.activity[key])||value.activity[key]<0)throw Error('日报活动计数异常，请重试。');
  if(!Number.isSafeInteger(value.activity.sent_questions)||value.activity.sent_questions<0||value.activity.sent_questions>value.activity.sent)throw Error('日报问题覆盖计数异常，请重试。');
  for(const [key] of visibilityFields)if(!Number.isSafeInteger(value.visibility[key])||value.visibility[key]<0)throw Error('日报样本计数异常，请重试。');
  for(const item of value.platforms)for(const key of ['created','sent','reviewed','samples','brand_mentions'])if(!Number.isSafeInteger(item[key])||item[key]<0)throw Error('平台明细计数异常，请重试。');
  return {...value,notes:notesOf(value.notes)};
 }
 // Count answers, but show each question only once across platforms.
 const jointPanel=get('joint'),jointCopy=get('joint-copy'),jointText=get('joint-text');
 const jointList=get('joint-list'),jointStatus=get('joint-status');
 function renderJoint(){
  const joint=report.joint_mentions;
  jointPanel.hidden=!joint;
  if(!joint)return;
  const {answers,full_name_answers:full,unique_questions:count,examples}=joint;
  const samples=report.visibility.samples;
  get('joint-rate').textContent=samples?answers+' 条 · '+percent(answers,samples):'暂无已核对回答';
  get('joint-info').textContent=answers
   ?'其中 '+full+' 条含企业全称，'+(answers-full)+' 条仅含简称或别名。'+
    (count?'共 '+count+' 个不同问题'+(count>examples.length?'，展示最近 '+examples.length+' 个。':'。'):'未保存对应问题。')
   :samples?'当天没有回答同时提及品牌和企业。':'当天暂无已核对回答，暂不计算占比。';
  jointCopy.hidden=!examples.length;
  jointCopy.disabled=!examples.length||isStale();
  jointCopy.textContent='复制 '+examples.length+' 个问题';
  jointList.innerHTML=examples.map((item,index)=>{
   const hint=item.company_in_prompt===null?'无提示词记录':item.company_in_prompt?'提示词已写企业名':'提示词未写企业名';
   return `<li><div class="daily-joint-row"><div><span>${esc(item.title)}</span>
    <small>${esc(platformName(item.platform))} · ${item.channel==='api'?'API':'网页'} · ${item.company_full_name?'企业全称':'简称或别名'} · ${hint}</small></div>
    <button type="button" class="btn small" aria-expanded="false" aria-controls="joint-answer-${index}" data-answer-index="${index}">查看原回答</button></div>
    <div id="joint-answer-${index}" class="daily-joint-answer" hidden tabindex="0"></div></li>`;
  }).join('');
 }
 jointList.addEventListener('click',async event=>{
  const button=event.target.closest('[data-answer-index]');
  if(!button||button.disabled||!report||isStale())return;
  const item=report.joint_mentions.examples[Number(button.dataset.answerIndex)];
  const box=document.getElementById(button.getAttribute('aria-controls'));
  if(!box.hidden){
   box.hidden=true;
   button.setAttribute('aria-expanded','false');
   button.textContent='查看原回答';
   return;
  }
  const source=report;
  button.disabled=true;
  button.textContent='读取中…';
  try{
   const task=await api('/api/tasks/'+encodeURIComponent(item.task_id));
   if(report!==source||!dialog.open||isStale())return;
   if(task.id!==item.task_id||task.status!=='completed'||!task.reviewed||!task.answer?.trim()){
    throw Error('回答状态已变化，请重新读取日报。');
   }
   box.textContent=task.answer;
   box.hidden=false;
   button.setAttribute('aria-expanded','true');
   jointStatus.textContent='';
  }catch(error){
   if(report===source&&dialog.open&&!isStale())jointStatus.textContent='读取原回答失败。'+error.message;
  }finally{
   button.disabled=false;
   button.textContent=box.hidden?'查看原回答':'收起原回答';
  }
 });
 jointCopy.onclick=async()=>{
  if(!report||isStale()||jointCopy.disabled)return;
  const source=report;
  const lines=source.joint_mentions.examples.map((item,index)=>
   '（'+(index+1)+'）'+platformName(item.platform)+' · '+item.title);
  const value=[source.date+' 品牌与企业同时提及的问题',...lines].join('\n');
  const current=()=>dialog.open&&source===report&&!isStale();
  jointCopy.disabled=true;
  jointText.hidden=true;
  try{
   await navigator.clipboard.writeText(value);
   if(current())jointStatus.textContent='已复制 '+lines.length+' 个问题。';
  }catch{
   if(!current())return;
   jointText.hidden=false;
   jointText.value=value;
   jointText.focus();
   jointText.select();
   jointStatus.textContent='已选中问题清单，可按 Ctrl+C 或长按复制。';
  }finally{
   if(current())jointCopy.disabled=false;
  }
 };
 function render(){
  renderJoint();
  get('project').textContent=projectTitle();get('company').textContent=report.project.company_name||'当前品牌项目';get('company').hidden=report.project.company_name===projectTitle();
  get('activity').innerHTML=activityFields.map(([key,label])=>`<div><span>${esc(label)}</span><strong>${report.activity[key]}</strong><small>条</small></div>`).join('');
  get('visibility').innerHTML=visibilityFields.map(([key,label])=>`<div><span>${esc(label)}</span><strong>${report.visibility[key]}</strong><small>${key==='samples'||!report.visibility.samples?'条':'条 · '+percent(report.visibility[key],report.visibility.samples)}</small></div>`).join('');
  get('measurement').textContent=report.measurement_note||'创建、发送按对应事件日期统计；回答按发送日期（缺失时按创建日期）归日，并使用当前核对状态。';
  get('platforms').innerHTML=report.platforms.length?`<div class="daily-report-table-wrap"><table><caption>各平台活动与样本明细</caption><thead><tr><th>平台</th><th>创建</th><th>发送</th><th>已核对样本</th><th>提及品牌</th></tr></thead><tbody>${report.platforms.map(item=>`<tr><th scope="row">${esc(item.name)}</th><td>${item.created}</td><td>${item.sent}</td><td>${item.samples}</td><td>${item.brand_mentions}</td></tr>`).join('')}</tbody></table></div>`:'<p class="daily-report-empty">当天暂无平台活动记录。</p>';
  get('highlights').innerHTML=report.highlights.length?`<h3>任务摘要</h3><ul>${report.highlights.map(item=>`<li><span>${esc(platformName(item.platform))}</span><div>${esc(item.title||'未命名任务')}<small>${esc(typeof labels!=='undefined'&&labels[item.status]||item.status||'状态待确认')}</small></div></li>`).join('')}</ul>`:'';
  get('empty').hidden=activityFields.some(([key])=>report.activity[key]>0)||report.visibility.samples>0;
  get('content').hidden=false;
 }
 async function load(){
  remember();
  const day=dayInput.value,request=++ticket,boundProject=projectId();
  report=null;
  jointList.replaceChildren();
  jointText.value=jointStatus.textContent='';
  jointText.hidden=true;
  work.value=next.value='';
  get('content').hidden=true;
  get('fallback').hidden=true;
  dialog.setAttribute('aria-busy','true');
  sync();
  if(!validDay(day)){
   setStatus('请选择完整、有效的日期。','error');
   dialog.setAttribute('aria-busy','false');
   return;
  }
  setStatus('正在读取所选日期的工作记录…');
  try{
   const response=await api('/api/reports/daily?'+new URLSearchParams({date:day}));
   if(request!==ticket||!dialog.open||boundProject!==projectId()||isStale())return;
   report=checkResponse(response,day);
   const draft=drafts[day];
   let message='日报已更新。';
   if(draft&&!same(draft,report.notes)){
    work.value=draft.work;
    next.value=draft.next_steps;
    message=same(draft.base,report.notes)
     ?'已恢复本标签页尚未保存的补充内容。'
     :'已恢复本标签页补充内容；服务器草稿有更新，请核对后保存。';
   }else{
    work.value=report.notes.work;
    next.value=report.notes.next_steps;
    delete drafts[day];
    storeDrafts();
   }
   render();
   setStatus(message);
  }catch(cause){
   if(request===ticket&&dialog.open)setStatus(cause.message,'error');
  }finally{
   if(request===ticket){dialog.setAttribute('aria-busy','false');sync();}
  }
 }
 get('open').addEventListener('click',async()=>{
  try{
   await window.WorkspaceProjects?.ensureReady();
   window.WorkspaceProjects?.assertCurrent();
   loadDrafts();
   resetDay();
   if(!dialog.open){
    jointPanel.open=false;
    dialog.showModal();
    dialog.querySelector('.daily-report-body').scrollTop=0;
   }
   load();
  }catch(cause){
   if(typeof toast==='function')toast(cause.message);
  }
 });
 get('close').onclick=()=>dialog.close();get('refresh').onclick=()=>load();
 form.addEventListener('submit',event=>event.preventDefault());
 dialog.addEventListener('beforetoggle',event=>{if(event.newState==='closed'){remember();ticket++;}});
 for(const input of [work,next])input.addEventListener('input',()=>{remember();sync();setStatus(storageAvailable?'补充内容尚未保存；已暂存本标签页。':'补充内容尚未保存，本机临时存储不可用，请使用「保存草稿」。','unsaved');});
 save.onclick=async()=>{
  if(!report||saving||isStale())return;
  const source=report,day=source.date,boundProject=projectId(),sent=notes();
  if(sent.work.length>2000||sent.next_steps.length>2000){
   setStatus('本日工作和下一步各最多2000字。','error');
   return;
  }
  remember();
  saving=true;
  sync();
  setStatus('正在保存补充内容…');
  try{
   const response=await api('/api/reports/daily?'+new URLSearchParams({date:day}),{
    method:'PUT',body:JSON.stringify(sent),
   });
   if(boundProject!==projectId())return;
   const saved=notesOf(response.notes);
   if(!response.notes||!same(saved,sent))throw Error('保存结果与提交内容不一致，请重试确认。');
   source.notes=saved;
   const draft=drafts[day];
   if(draft){
    if(same(draft,saved))delete drafts[day];
    else drafts[day]={...draft,base:saved};
   }
   storeDrafts();
   if(dialog.open&&report===source){
    remember();
    setStatus(same(notes(),saved)?'草稿已保存到当前项目。':'已保存提交时的内容；新修改仍未保存。');
   }
  }catch(cause){
   if(dialog.open&&report===source)setStatus(cause.message,'error');
  }finally{
   saving=false;
   sync();
  }
 };
 copy.onclick=async()=>{
  if(!report||copying||isStale())return;
  const value=text(),source=report,boundProject=projectId();
  const current=()=>dialog.open&&report===source&&projectId()===boundProject&&!isStale();
  copying=true;
  sync();
  get('fallback').hidden=true;
  try{
   if(navigator.clipboard?.writeText){
    try{
     await navigator.clipboard.writeText(value);
     if(current())setStatus('日报已复制，可直接粘贴。','success');
     return;
    }catch{
     // Native permission can be denied; continue with visible selected text.
    }
   }
   if(!current())return;
   preview.value=value;
   get('text-details').open=true;
   preview.focus();
   preview.select();
   preview.setSelectionRange(0,value.length);
   let copied=false;
   try{copied=document.execCommand('copy');}catch{}
   if(copied){
    setStatus('日报已复制，可直接粘贴。','success');
   }else{
    get('fallback').hidden=false;
    setStatus('浏览器未允许自动复制。全文已选中，可按 Ctrl+C 或长按复制。','error');
   }
  }finally{
   copying=false;
   sync();
  }
 };
 get('select-text').onclick=()=>{get('text-details').open=true;preview.focus();preview.select();preview.setSelectionRange(0,preview.value.length);};
 addEventListener('workspace-project-changed',()=>{remember();ticket++;jointPanel.hidden=true;jointList.replaceChildren();jointText.value='';dialog.setAttribute('aria-busy','false');sync();if(dialog.open)setStatus('品牌项目已切换，请重新加载后查看日报。','error');});
 sync();
})();
