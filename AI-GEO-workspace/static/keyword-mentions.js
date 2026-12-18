(() => {
  const summary = document.getElementById('keyword-mentions');
  if (!summary) return;

  const node = id => document.getElementById(id);
  const days = node('keyword-mentions-days');
  const date = node('keyword-mentions-date');
  const dateField = node('keyword-mentions-date-field');
  const title = node('keyword-mentions-title');
  const viewPrompts = node('keyword-day-view-prompts');
  const copyButton = node('keyword-day-copy');
  const abstract = node('keyword-day-abstract');
  const preview = node('keyword-day-preview');
  const copyStatus = node('keyword-day-copy-status');
  const copyText = node('keyword-day-copy-text');
  const platform = node('keyword-mentions-platform');
  const status = node('keyword-mentions-status');
  const table = node('keyword-mentions-table');
  const body = node('keyword-mentions-rows');
  const exportLink = node('keyword-mentions-export');
  const form = node('keyword-mentions-form');
  const input = node('keyword-mentions-terms');
  const defaults = node('keyword-mentions-defaults');
  const saveButton = node('keyword-mentions-save');
  const saveStatus = node('keyword-mentions-save-status');
  const percentage = new Intl.NumberFormat('zh-CN', {style: 'percent', maximumFractionDigits: 1});
  const beijingDate = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
  });
  const isDaily = () => days.value === 'day';
  const projectStale = () => Boolean(window.WorkspaceProjects?.state.stale || window.WorkspaceProjects?.state.switching);

  let requestId = 0;
  let opened = false;
  let saving = false;
  let termsLoaded = false;
  let savedTerms = '';
  let currentSummary = '';

  function resetCopy() {
    currentSummary = '';
    copyButton.disabled = true;
    abstract.hidden = true;
    copyStatus.textContent = '';
    copyText.hidden = true;
    copyText.value = '';
  }

  function showDailySummary(report) {
    const scope = platform.selectedOptions[0].textContent;
    const subject = `每日关键词提及（${report.date}，${scope}）`;
    const points = [];
    const {items, samples} = report;
    if (!samples) {
      points.push('当日暂无已核对回答。');
    } else {
      points.push(`已核对回答 ${samples} 条，${items.length ? items.length + ' 个关键词有提及' : '监测词暂无提及'}。`);
      if (items.length) {
        const mentions = items.slice(0, 5).map(item =>
          `「${item.term}」${item.mentions} 条，占 ${percentage.format(item.mentions / samples)}`);
        const extra = items.length - mentions.length;
        points.push(`按提及占比排序，${mentions.join('、')}${extra ? '，另有 ' + extra + ' 个词有提及' : ''}。`);
        if (platform.value === 'all') {
          const leading = items[0];
          const platforms = [...leading.platforms].sort((a, b) => b.mentions - a.mentions).slice(0, 3);
          const counts = platforms.map(item => `${item.name} ${item.mentions} 条`);
          const prefix = leading.platforms.length > platforms.length ? '提及数前三的平台为' : '的提及分布为';
          points.push(`「${leading.term}」${prefix}${counts.join('、')}。`);
        }
      }
    }
    currentSummary = [subject, ...points.map((point, index) => `（${index + 1}）${point}`)].join('\n');
    preview.textContent = currentSummary;
    abstract.hidden = false;
    copyButton.disabled = false;
  }

  function updatePlatforms() {
    const selected = platform.value;
    const options = [new Option('全部平台', 'all')];
    for (const item of data.platforms) options.push(new Option(item.name, item.id));
    platform.replaceChildren(...options);
    if (options.some(option => option.value === selected)) platform.value = selected;
  }

  function renderTerms(terms) {
    const isEditing = termsLoaded && input.value !== savedTerms;
    savedTerms = terms.custom.join('\n');
    if (!isEditing) input.value = savedTerms;
    defaults.textContent = terms.defaults.length
      ? '项目自动监测 · ' + terms.defaults.join('、')
      : '完善项目品牌、企业及主营业务资料后会自动加入相应监测词。';
    termsLoaded = true;
    input.disabled = saving;
    saveButton.disabled = saving;
  }

  function renderRows(report) {
    const items = report.items.filter(item => item.mentions > 0);
    body.innerHTML = items.map(item => {
      const platforms = item.platforms
        .filter(entry => entry.mentions > 0)
        .map(entry => `<span>${esc(entry.name)} <b>${entry.mentions}</b></span>`)
        .join('');
      return `<tr role="row">
        <th scope="row" role="rowheader">${esc(item.term)}</th>
        <td role="cell">
          <span class="keyword-mentions-cell-label" aria-hidden="true">命中数</span>
          <span>${item.mentions}</span>
        </td>
        <td role="cell">
          <span class="keyword-mentions-cell-label" aria-hidden="true">占比</span>
          <span>${percentage.format(item.mentions / report.samples)}</span>
        </td>
        <td role="cell"><div class="keyword-mentions-platforms">${platforms}</div></td>
      </tr>`;
    }).join('');
    table.hidden = !items.length;
    if (!report.samples) status.textContent = '当前范围暂无已核对回答。';
    else if (!items.length) status.textContent = `${report.samples} 条已核对回答，当前监测词暂无提及。`;
    else status.textContent = `${report.samples} 条已核对回答，${items.length} 个关键词有提及。`;
  }

  async function refresh() {
    if (!data || location.hash !== '#keywords') return;
    if (!opened) updatePlatforms();
    opened = true;
    const ticket = ++requestId;
    const daily = isDaily();
    dateField.hidden = !daily;
    viewPrompts.hidden = copyButton.hidden = !daily;
    viewPrompts.disabled = !daily || !date.value || projectStale();
    title.textContent = daily ? '每日关键词提及占比' : '关键词提及汇总';
    resetCopy();
    const params = new URLSearchParams({platform: platform.value});
    if (daily) params.set('date', date.value);
    else params.set('days', days.value);
    status.textContent = '正在读取提及汇总…';
    status.classList.remove('is-error');
    table.hidden = true;
    summary.setAttribute('aria-busy', 'true');
    exportLink.removeAttribute('href');
    exportLink.setAttribute('aria-disabled', 'true');
    try {
      if (daily && !date.value) {
        status.textContent = '请选择日期。';
        return;
      }
      const report = await api('/api/keyword-mentions?' + params);
      if (ticket !== requestId || projectStale()) return;
      if (daily && report.date !== params.get('date')) {
        status.textContent = '本地服务暂未返回所选日期的统计。请重连后刷新。';
        return;
      }
      renderRows(report);
      renderTerms(report.terms);
      if (daily) showDailySummary(report);
      const exportPath = '/api/export/keyword-mentions.csv?' + params;
      exportLink.href = window.WorkspaceProjects?.url(exportPath) ?? exportPath;
      exportLink.removeAttribute('aria-disabled');
    } catch (error) {
      if (ticket !== requestId) return;
      status.textContent = '读取提及汇总失败。' + error.message;
      status.classList.add('is-error');
    } finally {
      if (ticket === requestId) summary.setAttribute('aria-busy', 'false');
    }
  }

  date.value = beijingDate.format(new Date());
  date.addEventListener('change', refresh);
  days.addEventListener('change', refresh);
  copyButton.addEventListener('click', async () => {
    if (!currentSummary || projectStale()) return;
    const ticket = requestId;
    const value = currentSummary;
    copyText.hidden = true;
    try {
      await navigator.clipboard.writeText(value);
      if (ticket === requestId) copyStatus.textContent = '已复制，可粘贴到工作日报。';
    } catch {
      if (ticket !== requestId || projectStale()) return;
      copyText.value = value;
      copyText.hidden = false;
      copyText.focus();
      copyText.select();
      copyStatus.textContent = '摘要已选中，可按 Ctrl+C 复制。';
    }
  });
  window.addEventListener('workspace-project-changed', () => {
    requestId++;
    resetCopy();
    viewPrompts.disabled = true;
    exportLink.removeAttribute('href');
    exportLink.setAttribute('aria-disabled', 'true');
  });
  platform.addEventListener('change', refresh);
  node('keyword-mentions-refresh').addEventListener('click', refresh);
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (saveButton.disabled) return;
    const terms = [...new Set(input.value.split(/\r?\n/).map(term => term.trim()).filter(Boolean))];
    saveStatus.classList.remove('is-error');
    if (terms.length > 50 || terms.some(term => [...term].length > 40)) {
      saveStatus.textContent = '最多填写 50 个监测词，每个词最多 40 个字符。';
      saveStatus.classList.add('is-error');
      return;
    }
    saving = true;
    input.disabled = true;
    saveButton.disabled = true;
    saveStatus.textContent = '正在保存…';
    try {
      const result = await put('/api/keyword-mentions/terms', {terms});
      savedTerms = result.terms.join('\n');
      input.value = savedTerms;
      saveStatus.textContent = '监测词已保存。';
      window.WorkspaceVersion?.saved(form);
      await refresh();
    } catch (error) {
      saveStatus.textContent = '保存失败。' + error.message;
      saveStatus.classList.add('is-error');
    } finally {
      saving = false;
      input.disabled = false;
      saveButton.disabled = false;
    }
  });

  const onView = window.onWorkspaceView;
  window.onWorkspaceView = name => {
    onView?.(name);
    if (name === 'keywords') refresh();
  };
  const onRender = window.renderImprovements;
  window.renderImprovements = () => {
    onRender?.();
    if (!opened) refresh();
  };
})();
