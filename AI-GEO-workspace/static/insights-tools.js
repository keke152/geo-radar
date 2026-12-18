/* Date-range controls and read-only access to the prompts behind each metric. */
(() => {
 const days = $('#insights-days');
 const editTime = $('#insights-edit-time');
 const returnRangeButton = $('#insights-return-range');
 const periodLabel = $('#insight-filter-period');
 const hourFilter = $('#dashboard-hour-filter');
 const hourPicker = $('#dashboard-trend-hour');
 const compareTime = $('#insights-comparison-time');
 const rangeDialog = $('#insight-time-dialog');
 const rangeTitle = $('#insight-time-title');
 const singleDate = $('#insight-single-date');
 const dayPanel = $('#insight-time-day');
 const timeFields = $('#insight-time-fields');
 const timeModes = [...rangeDialog.querySelectorAll('[data-insight-time-mode]')];
 const startTime = $('#insight-start-time');
 const endTime = $('#insight-end-time');
 const useMainTime = $('#insight-use-main-time');
 const timeFeedback = $('#insight-time-feedback');
 const beijingDate = new Intl.DateTimeFormat('sv-SE',{
  timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',
 });
 let mainRange = null, hourRange = null, comparisonRange = null, returnRange = null, displayedFilters, rangeTarget, rangeMode;
 let hourOptions = [], hourOptionsKey;
 let preset = days.querySelector('option[selected]').value;
 const todayInBeijing = () => beijingDate.format(new Date());
 const selectedRange = () => mainRange || (preset === '1' ? wholeDay(todayInBeijing()) : null);

 function labelRange(range) {
  return `${range.start_at.replace('T',' ')} 至 ${range.end_at.replace('T',' ')}`;
 }

 function wholeDay(day) {
  return {start_at:day+'T00:00',end_at:day+'T23:59'};
 }

 function isWholeDay(range) {
  if (!range) return false;
  const full = wholeDay(range.start_at.slice(0,10));
  return range.start_at === full.start_at && range.end_at === full.end_at;
 }

 function buildHourOptions(range) {
  const day = range?.start_at.slice(0,10);
  if (!day || range.end_at.slice(0,10) !== day) return [];
  const first = Number(range.start_at.slice(11,13)), last = Number(range.end_at.slice(11,13));
  return Array.from({length:last-first+1}, (_, index) => {
   const hour = first+index, prefix = day + 'T' + String(hour).padStart(2,'0');
   const start = hour === first ? range.start_at : prefix + ':00';
   const end = hour === last ? range.end_at : prefix + ':59';
   const label = start === end ? start.slice(11,16) : start.slice(11,16) + '–' + end.slice(11,16);
   return {hour,label,range:{start_at:start,end_at:end}};
  });
 }

 function syncHourOptions() {
  const range = selectedRange();
  const key = range ? labelRange(range) : '';
  if (key !== hourOptionsKey) {
   hourOptionsKey = key;
   if (hourRange?.start_at.slice(0,10) !== range?.start_at.slice(0,10)) hourRange = null;
   hourOptions = buildHourOptions(range);
   hourFilter.hidden = !hourOptions.length;
   hourPicker.replaceChildren(new Option(isWholeDay(range) ? '全天' : '全部所选时段','all'),
    ...hourOptions.map(option => new Option(option.label,option.hour)));
  }
  const selected = hourRange ? String(Number(hourRange.start_at.slice(11,13))) : 'all';
  if (hourPicker.value !== selected) hourPicker.value = selected;
 }

 function selectHour(value) {
  syncHourOptions();
  const chosen = hourOptions.find(option => String(option.hour) === String(value));
  if (value !== 'all' && !chosen) return;
  const next = chosen?.range || null;
  if (next === hourRange) return;
  hourRange = next;
  hourPicker.value = chosen ? String(chosen.hour) : 'all';
  window.refreshInsights();
 }

 function clearTimeFeedback() {
  timeFeedback.textContent = '';
  endTime.removeAttribute('aria-invalid');
 }

 function setRangeMode(mode) {
  rangeMode = mode;
  const day = mode === 'day';
  dayPanel.hidden = singleDate.disabled = !day;
  timeFields.hidden = startTime.disabled = endTime.disabled = day;
  timeModes.forEach(button => button.setAttribute('aria-pressed',String(button.dataset.insightTimeMode === mode)));
  clearTimeFeedback();
 }

 function openRange(target) {
  if (rangeDialog.open) return;
  rangeTarget = target;
  const comparing = target === 'comparison';
  rangeTitle.textContent = comparing ? '选择同题记录的时间' : '选择统计时间';
  const baseRange = selectedRange();
  const existing = comparing ? comparisonRange || hourRange || baseRange : baseRange;
  const today = todayInBeijing();
  startTime.value = existing?.start_at || (displayedFilters?.start_date || today)+'T00:00';
  endTime.value = existing?.end_at || (displayedFilters?.end_date || today)+'T23:59';
  singleDate.value = endTime.value.slice(0,10);
  useMainTime.hidden = !comparing;
  setRangeMode(isWholeDay(existing) ? 'day' : 'range');
  rangeDialog.showModal();
  rangeTitle.focus({preventScroll:true});
 }

 function showRanges() {
  days.value = mainRange ? 'custom' : preset;
  editTime.textContent = mainRange ? '修改时段' : '具体时间';
  returnRangeButton.hidden = !returnRange;
  compareTime.setAttribute('aria-label', '筛选同题记录时间');
  $('#insights-comparison-time-label').textContent = comparisonRange ? labelRange(comparisonRange) : '跟随统计时间';
  syncHourOptions();
 }

 days.onchange = () => {
  preset = days.value;
  mainRange = hourRange = returnRange = null;
  showRanges();
  window.refreshInsights();
 };
 editTime.onclick = () => openRange('main');
 compareTime.onclick = () => openRange('comparison');
 hourPicker.onchange = () => selectHour(hourPicker.value);
 timeModes.forEach(button => {
  button.onclick = () => setRangeMode(button.dataset.insightTimeMode);
 });
 $('#insight-time-today').onclick = () => { singleDate.value = beijingDate.format(new Date()); };
 $('#insight-time-yesterday').onclick = () => { singleDate.value = beijingDate.format(new Date(Date.now()-86400000)); };
 $('#insight-time-cancel').onclick = () => rangeDialog.close();
 [startTime,endTime].forEach(input => input.addEventListener('input',clearTimeFeedback));
 returnRangeButton.onclick = () => {
  if (!returnRange) return;
  ({preset,mainRange} = returnRange);
  returnRange = hourRange = null;
  showRanges();
  days.focus({preventScroll:true});
  window.refreshInsights();
 };
 showRanges();
 rangeDialog.addEventListener('close', () => {
  window.WorkspaceVersion?.saved($('#insight-time-form'));
 });
 $('#insight-time-form').onsubmit = event => {
  event.preventDefault();
  const range = rangeMode === 'day' ? wholeDay(singleDate.value) : {start_at:startTime.value,end_at:endTime.value};
  const {start_at:start,end_at:end} = range;
  const dayCount = (Date.parse(end.slice(0,10)) - Date.parse(start.slice(0,10))) / 86400000 + 1;
  const issue = start > end ? '结束时间须在开始时间之后或与之相同。'
   : dayCount > 366 ? '一次最多选择 366 天。' : '';
  if (issue) {
   endTime.setAttribute('aria-invalid','true');
   timeFeedback.textContent = issue;
   endTime.focus();
   return;
  }
  if (rangeTarget === 'main') {
   mainRange = range;
   hourRange = returnRange = null;
  }
  else comparisonRange = range;
  rangeDialog.close();
  showRanges();
  window.refreshInsights();
 };
 useMainTime.onclick = () => {
  comparisonRange = null;
  rangeDialog.close();
  showRanges();
  window.refreshInsights();
 };

 const promptDialog = $('#insight-prompts-dialog');
 const promptList = $('#insight-prompts-content');
 const promptStatus = $('#insight-prompts-status');
 const promptPager = $('#insight-prompts-pages');
 const previousPage = $('#insight-prompts-prev');
 const nextPage = $('#insight-prompts-next');
 let query, lastPage, trigger, promptRequest = 0;
 const promptDate = value => value ? new Date(value).toLocaleString('zh-CN',{
  timeZone:'Asia/Shanghai', month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit',
 }) : '';

 function showPromptList(result) {
  promptStatus.textContent = result.total ? `共 ${result.total} 条 · 第 ${result.page} / ${result.pages} 页` : '当前筛选下没有匹配的提示词。';
  promptPager.hidden = result.pages <= 1;
  previousPage.disabled = result.page <= 1;
  nextPage.disabled = result.page >= result.pages;
  promptList.innerHTML = result.items.length ? `<ul class="insight-prompt-list">${result.items.map((task,index)=>
   `<li><button type="button" class="insight-prompt-choice" data-insight-prompt-index="${index}">
    <span>${esc(task.keyword)}<small>${esc(promptDate(task.at))} · 查看提示词</small></span><span aria-hidden="true">›</span>
   </button></li>`).join('')}</ul>` : '';
 }

 async function loadPrompts(page) {
  const request = ++promptRequest, params = new URLSearchParams(query);
  params.set('page',page);
  promptStatus.textContent = '正在读取匹配的任务…';
  previousPage.disabled = nextPage.disabled = true;
  try {
   const result = await api('/api/insights/prompts?' + params);
   if (request !== promptRequest) return;
   lastPage = result;
   showPromptList(result);
  } catch (error) {
   if (request !== promptRequest) return;
   if (lastPage) showPromptList(lastPage);
   promptStatus.textContent = error.status === 404
    ? '本地服务尚未提供指标详情。更新后台后可查看。'
    : '读取提示词列表失败：' + error.message;
  }
 }

 async function showPrompt(task, index) {
  const request = ++promptRequest;
  promptPager.hidden = true;
  promptList.innerHTML = '<button type="button" class="btn" id="insight-prompts-back">返回提示词列表</button><div class="insight-prompt-detail"></div>';
  const back = $('#insight-prompts-back'), detail = promptList.querySelector('.insight-prompt-detail');
  back.onclick = () => {
   promptRequest++;
   showPromptList(lastPage);
   promptList.querySelector(`[data-insight-prompt-index="${index}"]`)?.focus();
  };
  back.focus();
  promptStatus.textContent = '正在读取任务快照…';
  try {
   const result = await api('/api/tasks/' + encodeURIComponent(task.id));
   if (request !== promptRequest) return;
   promptStatus.textContent = '';
   detail.innerHTML = `<h3>${esc(result.keyword || task.keyword)}</h3><p>实际发送的提示词快照</p>
    <pre class="prompt-box" tabindex="0">${esc(result.prompt || '这条记录没有保存提示词。')}</pre>
    <button type="button" class="btn" data-task="${esc(task.id)}">打开完整任务记录</button>`;
  } catch (error) {
   if (request === promptRequest) promptStatus.textContent = '读取任务失败：' + error.message;
  }
 }

 promptList.onclick = event => {
  const choice = event.target.closest('[data-insight-prompt-index]');
  if (choice) {
   const index = Number(choice.dataset.insightPromptIndex);
   showPrompt(lastPage.items[index], index);
  }
  if (event.target.closest('[data-task]')) promptDialog.close();
 };
 previousPage.onclick = () => loadPrompts(lastPage.page - 1);
 nextPage.onclick = () => loadPrompts(lastPage.page + 1);
 promptDialog.addEventListener('close', () => {
  promptRequest++;
  if (trigger?.isConnected) trigger.focus({preventScroll:true});
 });
 document.querySelectorAll('[data-close-insight-dialog]').forEach(button => {
  button.onclick = () => button.closest('dialog').close();
 });

 window.InsightTools = {
  viewDay(day) {
   if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) return;
   returnRange ||= {preset,mainRange};
   mainRange = wholeDay(day);
   hourRange = null;
   showRanges();
   window.refreshInsights();
  },
  selectHour,
  hasFocusedHour() { return Boolean(hourRange); },
  mainParams() {
   syncHourOptions();
   return {days:preset, ...(hourRange || mainRange)};
  },
  comparisonParams() {
   return comparisonRange ? {comparison_start_at:comparisonRange.start_at, comparison_end_at:comparisonRange.end_at} : {};
  },
  comparisonKey(params) {
   return JSON.stringify([params.get('channel'),params.get('platform'),params.get('scope'),
    comparisonRange || hourRange || mainRange || (preset === '1' ? todayInBeijing() : preset)]);
  },
  acceptsMain(filters) {
   const range = hourRange || mainRange;
   return !range || (filters.start_at === range.start_at && filters.end_at === range.end_at);
  },
  acceptsComparison(filters) {
   return !comparisonRange || (filters?.start_at === comparisonRange.start_at && filters?.end_at === comparisonRange.end_at);
  },
  showPeriod(filters) {
   displayedFilters = filters;
   const hasTime = filters.start_at && filters.end_at;
   const span = hasTime ? labelRange(filters) : preset === '1' ? `今天 · ${filters.start_date}`
    : `${filters.start_date} 至 ${filters.end_date}`;
   periodLabel.hidden = false;
   periodLabel.textContent = hasTime && isWholeDay(filters) ? `${filters.start_date} 全天` : span;
  },
  openPrompts(button, platform, metric, label, filters) {
   if (promptDialog.open) return;
   trigger = button;
   lastPage = null;
   promptPager.hidden = true;
   promptList.replaceChildren();
   query = new URLSearchParams({platform:platform.id,metric,scope:filters.scope,channel:filters.channel,page_size:'8'});
   const timeKeys = filters.start_at ? ['start_at','end_at'] : ['start_date','end_date'];
   for (const key of timeKeys) query.set(key,filters[key]);
   $('#insight-prompts-title').textContent = `${platform.name} · ${label}的提示词`;
   promptDialog.showModal();
   loadPrompts(1);
  },
 };
})();
