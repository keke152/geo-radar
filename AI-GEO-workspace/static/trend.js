/* Keep chart previews, the selected period, and the visible counts in sync. */
(() => {
 const series = [
  {key:'samples', label:'计入样本', color:'#8ed7ff', style:'samples', dash:''},
  {key:'brand_mentions', label:'提及品牌', color:'#baa9ff', style:'brand', dash:'7 4'},
  {key:'company_mentions', label:'提及企业', color:'#77ddc5', style:'company', dash:'2 4'},
  {key:'official_links', label:'官网链接', color:'#f5c48a', style:'links', dash:'9 4 2 4'},
 ];

 function setTooltipPosition(tooltip, anchor, vertical, bounds){
  const gap = 12;
  const rightEdge = bounds.width - tooltip.offsetWidth;
  const preferred = anchor + gap <= rightEdge ? anchor + gap : anchor - tooltip.offsetWidth - gap;
  tooltip.style.left = Math.max(0, Math.min(rightEdge, preferred)) + 'px';
  tooltip.style.top = Math.max(0, Math.min(bounds.height - tooltip.offsetHeight, vertical - tooltip.offsetHeight / 2)) + 'px';
 }

 function dailyTrend(container, report, selectedDate){
  const rows = report.trend;
  if (!report.totals.samples || !rows.length){
   container.innerHTML = '<div class="dashboard-trend-empty"><p class="dashboard-empty-copy">当前范围暂无符合口径的回答。可调整时间、范围或平台。</p></div>';
   return;
  }
  const width = 620, height = 200, left = 40, right = 28, top = 16, bottom = 27;
  const ceiling = Math.max(4, Math.ceil(Math.max(...rows.map(row => row.samples)) / 4) * 4);
  const span = width - left - right;
  const x = i => left + span * (rows.length === 1 ? .5 : i / (rows.length - 1));
  const y = n => top + (height - top - bottom) * (1 - n / ceiling);
  const legend = series.map(s => `<span class="dashboard-series-${s.style}"><i style="--series:${s.color}" aria-hidden="true"></i>${s.label}</span>`).join('');
  const grid = Array.from({length:5}, (_, i) => {
   const n = i * ceiling / 4;
   return `<line class="chart-grid" x1="${left}" x2="${width-right}" y1="${y(n)}" y2="${y(n)}"/><text x="${left-7}" y="${y(n)+4}" text-anchor="end" class="chart-axis">${n}</text>`;
  }).join('');
  const dates = [...new Set([0, Math.round((rows.length-1)/2), rows.length-1])].map(i =>
   `<text x="${x(i)}" y="${height-6}" text-anchor="middle" class="chart-axis">${esc(rows[i].date.slice(5))}</text>`).join('');
  const lines = series.map(s => {
   const points = rows.map((row, i) => `${x(i)},${y(row[s.key])}`).join(' ');
   return `<polyline points="${points}" fill="none" stroke="${s.color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="${s.dash}"/>`;
  }).join('');

  container.innerHTML = `<div class="dashboard-chart-legend" aria-label="趋势图例">${legend}</div>
   <div class="dashboard-trend-plot">
    <svg class="dashboard-trend-svg" viewBox="0 0 ${width} ${height}" role="img" aria-label="每日计入样本、品牌、企业和官网链接的回答数">
     <desc>各指标可在同一条回答中同时出现。移动鼠标或触摸图表可预览，点击或使用日期控件可选定一天。</desc>
     ${grid}${dates}${lines}
     <line class="dashboard-cursor" x1="0" x2="0" y1="${top}" y2="${height-bottom}"/>
     ${series.map(s => `<circle class="dashboard-point" r="3.6" fill="${s.color}" stroke="#102238" stroke-width="1.3"/>`).join('')}
    </svg>
    <div class="dashboard-trend-tooltip" data-dashboard-tooltip hidden aria-hidden="true">
     <strong></strong>
     ${series.map(s => `<div class="dashboard-tooltip-row"><span><i style="--series:${s.color}"></i>${s.label}</span><b></b></div>`).join('')}
    </div>
   </div>
   <div class="dashboard-day-control">
    <label for="dashboard-trend-date">查看日期</label>
    <div class="dashboard-day-picker">
     <button type="button" data-dashboard-step="-1" aria-label="前一天" title="前一天">‹</button>
     <input id="dashboard-trend-date" type="date" data-dashboard-day min="${esc(rows[0].date)}" max="${esc(rows[rows.length-1].date)}">
     <button type="button" data-dashboard-step="1" aria-label="后一天" title="后一天">›</button>
    </div>
    <button type="button" class="btn small dashboard-focus-day" data-dashboard-focus-day>查看当天</button>
   </div>
   <div class="dashboard-day-detail" data-dashboard-day-detail aria-live="polite" aria-atomic="true"></div>`;
  const svg = container.querySelector('svg');
  const cursor = container.querySelector('.dashboard-cursor');
  const points = [...container.querySelectorAll('.dashboard-point')];
  const dateInput = container.querySelector('[data-dashboard-day]');
  const previous = container.querySelector('[data-dashboard-step="-1"]');
  const next = container.querySelector('[data-dashboard-step="1"]');
  const detail = container.querySelector('[data-dashboard-day-detail]');
  const tooltip = container.querySelector('[data-dashboard-tooltip]');
  const tooltipDate = tooltip.querySelector('strong');
  const tooltipValues = [...tooltip.querySelectorAll('b')];
  let selectedIndex = -1, cursorIndex = -1, tooltipIndex = -1;
  function drawCursor(index){
   if (index === cursorIndex) return;
   cursorIndex = index;
   const cx = x(index);
   cursor.setAttribute('x1', cx);
   cursor.setAttribute('x2', cx);
   points.forEach((point, i) => {
    point.setAttribute('cx', cx);
    point.setAttribute('cy', y(rows[index][series[i].key]));
   });
  }
  function closePreview(){
   tooltip.hidden = true;
   drawCursor(selectedIndex);
  }
  function select(index){
   const row = rows[index];
   if (!row) return;
   dateInput.value = row.date;
   tooltip.hidden = true;
   drawCursor(index);
   if (index === selectedIndex) return;
   selectedIndex = index;
   previous.disabled = index === 0;
   next.disabled = index === rows.length - 1;
   detail.innerHTML = `<time datetime="${esc(row.date)}">${esc(row.date)}</time>`
    + (row.samples
     ? series.map(s => `<span>${s.label} <b>${row[s.key]}</b> 条</span>`).join('')
     : '<span>当天暂无符合口径的回答</span>');
  }
  const selected = rows.findIndex(row => row.date === selectedDate);
  select(selected >= 0 ? selected : rows.findLastIndex(row => row.samples > 0));
  dateInput.addEventListener('input', () => {
   select(rows.findIndex(row => row.date === dateInput.value));
  });
  dateInput.addEventListener('blur', () => {
   dateInput.value = rows[selectedIndex].date;
  });
  previous.addEventListener('click', () => select(selectedIndex - 1));
  next.addEventListener('click', () => select(selectedIndex + 1));
  container.querySelector('[data-dashboard-focus-day]').addEventListener('click', () => {
   window.InsightTools?.viewDay?.(rows[selectedIndex].date);
  });
  function preview(event, commit = false){
   const bounds = svg.getBoundingClientRect();
   const relative = ((event.clientX - bounds.left) / bounds.width * width - left) / span;
   const index = Math.max(0, Math.min(rows.length - 1, Math.round(relative * (rows.length - 1))));
   if (commit) select(index);
   drawCursor(index);
   if (index !== tooltipIndex){
    tooltipIndex = index;
    tooltipDate.textContent = rows[index].date;
    tooltipValues.forEach((value, i) => {
     value.textContent = rows[index][series[i].key] + ' 条';
    });
   }
   tooltip.hidden = false;
   const anchor = x(index) / width * bounds.width;
   setTooltipPosition(tooltip, anchor, event.clientY - bounds.top, bounds);
  }
  svg.addEventListener('pointerdown', event => {
   if (event.isPrimary && event.pointerType === 'touch') preview(event);
  });
  svg.addEventListener('pointermove', event => {
   if (event.isPrimary) preview(event);
  });
  svg.addEventListener('pointerup', event => {
   if (event.isPrimary && event.pointerType === 'touch') preview(event, true);
  });
  svg.addEventListener('click', event => {
   if (event.pointerType !== 'touch') preview(event, true);
  });
  svg.addEventListener('pointerleave', event => {
   if (event.isPrimary && event.pointerType !== 'touch') closePreview();
  });
  svg.addEventListener('pointercancel', event => {
   if (event.isPrimary) closePreview();
  });
 }

 function hourLabel(hour){
  return String(hour).padStart(2,'0');
 }

 function hourInterval(hour, filters){
  const prefix = hourLabel(hour);
  const selectedStart = filters.start_at?.slice(11,16), selectedEnd = filters.end_at?.slice(11,16);
  const from = selectedStart?.startsWith(prefix) ? selectedStart : prefix + ':00';
  const to = selectedEnd?.startsWith(prefix) ? selectedEnd : prefix + ':59';
  return from === to ? from : `${from}–${to}`;
 }

 function periodCounts(report, label){
  return `<dl class="dashboard-period-counts" aria-label="${esc(label)}">${series.map(item => `
   <div data-period-metric="${item.key}"><dt><i style="--series:${item.color}" aria-hidden="true"></i>${item.label}</dt><dd>${report.totals[item.key]} <small>条</small></dd></div>`).join('')}</dl>`;
 }

 function hourDetail(container, report){
  const label = hourInterval(Number(report.filters.start_at?.slice(11,13) || report.hourly_trend?.[0]?.hour || 0), report.filters);
  const note = !report.task_count ? '这个时段没有任务记录。'
   : !report.totals.samples ? '这个时段暂无符合统计口径的回答。'
   : `这个时段共读取 ${report.task_count} 条任务记录。`;
  container.innerHTML = `<div class="dashboard-hour-detail" data-dashboard-hour-detail>
   <p>${note}</p>
   ${periodCounts(report,label)}
  </div>`;
 }

 let hourMetric = 'samples';

 function hourlyTrend(container, report){
  const rows = report.hourly_trend;
  if (window.InsightTools.hasFocusedHour() || rows?.length === 1){
   hourDetail(container,report);
   return;
  }
  if (!rows?.length){
   container.innerHTML = '<div class="dashboard-trend-empty"><p>本地服务尚未返回分时统计。</p></div>';
   return;
  }
  const width = 520, height = 188, left = 38, right = 22, top = 12, bottom = 25;
  const baseline = height - bottom, slot = (width - left - right) / rows.length;
  const barWidth = Math.min(26, slot * .65);
  const x = index => left + slot * (index + .5);
  const intervals = rows.map(({hour}) => hourInterval(hour, report.filters));
  const labels = rows.length <= 7 ? rows.map((_,index) => index)
   : [0,Math.floor(rows.length / 4),Math.floor(rows.length / 2),Math.floor(rows.length * 3 / 4),rows.length-1];
  const axis = labels.map(index => `<text x="${x(index)}" y="${height-6}" text-anchor="middle" class="chart-axis">${intervals[index].slice(0,5)}</text>`).join('');
  const grid = Array.from({length:5},() => `<line class="chart-grid" x1="${left}" x2="${width-right}"/><text x="${left-6}" text-anchor="end" class="chart-axis dashboard-hour-tick"></text>`).join('');
  const bars = rows.map((row,index) => `<rect class="dashboard-hour-bar" data-chart-hour="${row.hour}" x="${x(index)-barWidth/2}" width="${barWidth}" rx="2"/>`).join('');
  const metrics = series.map(item => `<button type="button" data-dashboard-hour-metric="${item.key}" style="--hour-color:${item.color}" aria-pressed="false">${item.label}</button>`).join('');
  const fullDay = rows.length === 24 && intervals[0] === '00:00–00:59' && intervals.at(-1) === '23:00–23:59';
  const label = fullDay ? '全天合计' : '所选时段合计';
  container.innerHTML = `<div class="dashboard-tabs dashboard-hour-metrics" role="group" aria-label="分时趋势指标">${metrics}</div>
   <div class="dashboard-trend-plot dashboard-hour-plot">
    <svg class="dashboard-trend-svg" viewBox="0 0 ${width} ${height}" role="img">
     <desc>按北京时间显示每小时的回答数。移动鼠标预览，点击图表或使用统计时段选择器筛选整页。</desc>
     <rect class="dashboard-hour-selection" y="${top}" height="${baseline-top}" width="${slot}" visibility="hidden"/>
     ${grid}${axis}${bars}
    </svg>
    <div class="dashboard-trend-tooltip" data-dashboard-hour-tooltip hidden aria-hidden="true">
     <strong></strong>${series.map(item => `<div class="dashboard-tooltip-row"><span><i style="--series:${item.color}"></i>${item.label}</span><b></b></div>`).join('')}
    </div>
   </div>
   <div class="dashboard-hour-total"><b>${label}</b>${periodCounts(report,label)}</div>`;

  const svg = container.querySelector('svg');
  const selection = svg.querySelector('.dashboard-hour-selection');
  const gridLines = [...svg.querySelectorAll('.chart-grid')];
  const ticks = [...svg.querySelectorAll('.dashboard-hour-tick')];
  const barElements = [...svg.querySelectorAll('.dashboard-hour-bar')];
  const metricButtons = [...container.querySelectorAll('[data-dashboard-hour-metric]')];
  const tooltip = container.querySelector('[data-dashboard-hour-tooltip]');
  const tooltipTime = tooltip.querySelector('strong');
  const tooltipValues = [...tooltip.querySelectorAll('b')];
  let previewed = -1;

  function drawMetric(){
   const active = series.find(item => item.key === hourMetric);
   const maximum = Math.max(...rows.map(row => row[active.key]));
   const step = Math.max(1, Math.ceil(maximum / 4));
   const y = number => baseline - (baseline - top) * number / (4 * step);
   svg.setAttribute('aria-label', `每小时${active.label}的回答数`);
   svg.style.setProperty('--hour-color', active.color);
   metricButtons.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.dashboardHourMetric === active.key)));
   gridLines.forEach((line,index) => {
    const value = index * step, position = y(value);
    line.setAttribute('y1', position);
    line.setAttribute('y2', position);
    ticks[index].setAttribute('y', position + 4);
    ticks[index].textContent = value;
   });
   barElements.forEach((bar,index) => {
    const position = y(rows[index][active.key]);
    bar.setAttribute('y', position);
    bar.setAttribute('height', baseline - position);
   });
  }

  function indexAt(event,bounds){
   if (!bounds.width) return -1;
   const offset = (event.clientX-bounds.left)/bounds.width*width-left;
   if (offset < 0 || offset >= slot*rows.length) return -1;
   return Math.floor(offset / slot);
  }

  function closePreview(){
   tooltip.hidden = true;
   selection.setAttribute('visibility','hidden');
  }

  function previewInterval(event){
   const bounds = svg.getBoundingClientRect(), index = indexAt(event,bounds);
   if (index < 0){
    closePreview();
    return;
   }
   selection.setAttribute('x', x(index)-slot/2);
   selection.setAttribute('visibility','visible');
   if (index !== previewed){
    previewed = index;
    tooltipTime.textContent = intervals[index];
    tooltipValues.forEach((value,metric) => {value.textContent = rows[index][series[metric].key] + ' 条';});
   }
   tooltip.hidden = false;
   setTooltipPosition(tooltip,x(index)/width*bounds.width,event.clientY-bounds.top,bounds);
  }

  drawMetric();
  metricButtons.forEach(button => button.addEventListener('click',() => {
   hourMetric = button.dataset.dashboardHourMetric;
   drawMetric();
  }));
  svg.addEventListener('pointermove',event => {if (event.isPrimary) previewInterval(event);});
  svg.addEventListener('pointerdown',event => {if (event.isPrimary && event.pointerType === 'touch') previewInterval(event);});
  svg.addEventListener('click',event => {
   const index = indexAt(event,svg.getBoundingClientRect());
   if (index >= 0) window.InsightTools.selectHour(rows[index].hour);
  });
  svg.addEventListener('pointerleave',closePreview);
  svg.addEventListener('pointercancel',closePreview);
 }

 window.renderVisibilityTrend = (container, report, selectedDate) => {
  if (report.filters.start_date === report.filters.end_date) hourlyTrend(container,report);
  else dailyTrend(container,report,selectedDate);
 };
})();
