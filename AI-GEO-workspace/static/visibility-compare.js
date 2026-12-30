/* Comparison works on a snapshot of the main filters, independent of the question table. */
(() => {
  const el = id => document.getElementById('compare-' + id);
  const dialog = el('dialog'), settings = el('settings'), group = el('group');
  const groupNames = {missing:'提到品牌，未提企业', joint:'品牌与企业同时提及', gap:'提到竞品，未提本品牌'};
  let filters, report, request = 0, loading = false, showWeek = false;
  const percent = n => n === null ? '—' : n + '%';
  const change = n => n === null ? '—' : n === 0 ? '持平' : (n > 0 ? '+' : '') + n + ' 个百分点';
  const range = ([a, b]) => a.slice(0,10) === b.slice(0,10)
    ? a.replace('T',' ') + '–' + b.slice(11) : a.replace('T',' ') + ' 至 ' + b.replace('T',' ');
  const rate = (part, total) => total ? (100 * part / total).toFixed(1).replace(/\.0$/, '') + '%' : '—';
  const context = r => [r.brand || '当前项目', r.platform, r.channel === 'web' ? '消费端网页' : '官方 API',
    r.scope === 'natural' ? '自然发现' : '全部已核对回答'].join(' · ');

  function status(text, error=false) {
    el('status').textContent = text;
    el('status').classList.toggle('vc-error', error);
  }
  function busy(value) {
    loading = value;
    for (const control of [el('names'), el('week'), el('form').querySelector('button'), group]) control.disabled = value;
    el('copy').disabled = value || !report;
    const p = report?.pagination;
    el('prev').disabled = value || !p || p.page <= 1;
    el('next').disabled = value || !p || p.page >= p.pages;
    el('report').setAttribute('aria-busy', String(value));
  }
  function summary(r) {
    const [brand,company,full,...peers] = r.metrics;
    const stat = m => m.current.count === null ? '未设置' : m.current.rate === null ? '暂无样本' :
      m.current.count + ' 条（' + percent(m.current.rate) + '）' +
      (m.delta === null ? '' : m.delta === 0 ? '，与上期持平' : '，较上期 ' + change(m.delta));
    const lines = [
      '提及对比 · ' + context(r),
      '本期 ' + range(r.current) + '（' + r.samples[0] + ' 条） · 上期 ' + range(r.previous) + '（' + r.samples[1] + ' 条） · 北京时间',
      '（1）品牌提及 ' + stat(brand) + '。企业提及 ' + stat(company) + '。企业全称 ' + stat(full) + '。',
    ];
    if (brand.current.count && company.current.count !== null)
      lines.push('（2）提到品牌的回答中，' + r.counts.joint + ' 条也提到企业（' +
        rate(r.counts.joint, brand.current.count) + '），' + r.counts.missing + ' 条未提企业。');
    if (peers.length) {
      const gap = r.samples[0] && brand.current.count !== null ? '。提到竞品但未提本品牌 ' + r.counts.gap + ' 条' : '';
      lines.push('（' + (lines.length - 1) + '）' + peers.map(m => m.label + ' ' + stat(m)).join('、') + gap + '。');
    }
    lines.push(r.scope === 'natural' ? '仅统计自然发现样本，排除指名竞品的提示词。' : '本期自然发现样本 ' + r.natural_samples + ' 条。名称出现不代表推荐。');
    return lines.join('\n');
  }
  function metric(m) {
    const curr = m.current, prev = m.previous;
    const dir = m.delta > 0 ? 'up' : m.delta < 0 ? 'down' : '';
    const value = curr.count === null ? '未设置' : percent(curr.rate);
    return `<div class="vc-row" role="row">
      <strong role="rowheader">${esc(m.label)}</strong>
      <span role="cell" class="vc-current"><b>${value}</b><small>${curr.rate === null ? '' : curr.count + ' 条'}</small>
        <i aria-hidden="true"><i style="width:${curr.rate ?? 0}%"></i></i></span>
      <span role="cell">${curr.rate === null ? '—' : curr.count + ' 条'}</span>
      <span role="cell">${percent(prev.rate)}</span>
      <span role="cell" data-change="${dir}">${change(m.delta)}</span></div>`;
  }
  function show(r, init) {
    if (init || r.conflict) {
      settings.hidden = false;
      settings.querySelector('summary').textContent = r.competitors.length ?
        '管理竞品（' + r.competitors.length + '）' : '添加竞品，查看提及差距';
      el('names').value = r.competitors.map(words => words.join(' | ')).join('\n');
    }
    if (r.conflict) {
      report = null;
      settings.open = true;
      el('report').hidden = true;
      el('periods').replaceChildren();
      el('week').hidden = true;
      status(r.conflict, true);
      return;
    }
    el('week').hidden = !showWeek && (r.samples[0] > 0 || filters.days === '7' && !filters.start_at);
    el('week').textContent = showWeek ? '返回统计页时段' : '改看最近 7 天';
    report = r;
    el('report').hidden = false;
    el('context').textContent = context(r);
    el('periods').innerHTML = [r.current, r.previous].map((period,i) =>
      `<div><b>${i ? '上期' : '本期'}</b><span>${esc(range(period))}</span><strong>${r.samples[i]} 条</strong></div>`).join('');
    el('metrics').innerHTML = `<div role="table" aria-label="两期提及率">
      <div role="row" class="vc-row vc-labels">${['统计对象','本期占比','本期提及','上期占比','变化'].map(s =>
        '<span role="columnheader">' + s + '</span>').join('')}</div>
      ${r.metrics.map(metric).join('')}</div>`;
    el('note').textContent = '按北京时间对比，每条回答中同一对象只计一次。' +
      (r.scope === 'natural' ? '自然发现另排除提示词指名本项目或竞品的样本。' : '包含指名提问，提及不代表推荐。') +
      (!r.samples[0] || !r.samples[1] ? '缺少样本时不计算变化。' : '两期问题可能不同。');
    el('discovery').hidden = r.channel !== 'web' || r.natural_samples > 0 || (!r.samples[0] && r.scope !== 'natural');
    if (r.scope === 'all' && r.natural_samples) el('note').textContent += ' 其中自然发现 ' + r.natural_samples + ' 条。';
    const options = {...groupNames};
    if (!r.competitors.length) delete options.gap;
    r.competitors.forEach(([name],i) => {options['peer'+i] = '提到' + name + '，未提本品牌';});
    group.replaceChildren(...Object.entries(options).map(([key,label]) => new Option(label + ' · ' + r.counts[key], key)));
    group.value = r.group;
    const [brand, company] = r.metrics;
    const peerGap = r.group === 'gap' || r.group.startsWith('peer');
    el('hint').textContent = brand.current.count === null || !peerGap && company.current.count === null ?
      '请先在设置中补齐品牌和企业名称。' :
      !r.samples[0] ? '本期暂无符合条件的回答，试试扩大时间范围或切换统计范围。' :
      peerGap ? '同一条回答命中多个竞品，在汇总中只计一次。' :
      brand.current.count ? '提到品牌的 ' + brand.current.count + ' 条回答中，' + r.counts.joint +
        ' 条也提到企业（' + rate(r.counts.joint, brand.current.count) + '）。' : '本期没有提到品牌的回答。';
    el('rows').innerHTML = r.items.map((row,i) => {
      const hint = peerGap ? row.peers.join('、') : r.group === 'joint' ? (row.full ? '含企业全称' : '仅含企业别名') : '';
      const prompt = r.group === 'joint' ? (row.company_prompt ? '提示词含企业名' : '提示词未写企业名') :
        (row.prompt_named ? '提示词含监测名称' : '');
      const info = [row.platform,row.at.slice(5,16).replace('T',' '),hint,prompt].filter(Boolean);
      return `<li><div><small>${esc(info.join(' · '))}</small><div>${esc(row.keyword)}</div></div>
        <div class="vc-buttons"><button type="button" class="btn small" data-read="${i}" aria-expanded="false">查看回答</button>
        <button type="button" class="btn small" data-brief="${i}">转为选题</button></div>
        <div hidden class="vc-answer" tabindex="0"></div></li>`;
    }).join('');
    const p = r.pagination;
    el('count').textContent = p.total ? '共 ' + p.total + ' 条 · 第 ' + p.page + ' / ' + p.pages + ' 页' : '本组暂无匹配回答';
    el('prev').hidden = el('next').hidden = p.pages === 1;
    status('');
  }
  async function load(groupId='missing', page=1, save=null, week=showWeek) {
    const ticket = ++request;
    el('fallback').hidden = true;
    busy(true);
    let saved = false;
    try {
      if (save) {
        status('正在保存竞品…');
        await api('/api/insights/competitors', {method:'PUT', body:JSON.stringify({groups:save})});
        if (ticket !== request) return;
        saved = true;
        window.WorkspaceVersion?.saved(el('form'));
        settings.open = false;
        el('report').hidden = true;
        report = null;
      }
      status('正在对比已核对的回答…');
      const params = {...filters, group:groupId, page};
      if (week) {
        params.days = 7;
        delete params.start_at;
        delete params.end_at;
      }
      const r = await api('/api/insights/compare?' + new URLSearchParams(params));
      if (ticket !== request) return;
      const init = !report;
      showWeek = week;
      show(r, init);
      if (!init && report) group.scrollIntoView({block:'nearest'});
    } catch (err) {
      if (ticket !== request) return;
      if (report) group.value = report.group;
      status((saved ? '竞品已保存，请重新打开对比。' : '') + err.message, true);
    } finally {
      if (ticket === request) busy(false);
    }
  }
  el('open').onclick = () => {
    showWeek = false;
    el('week').hidden = true;
    filters = {...window.InsightTools.mainParams(), scope:$('#insights-scope').value,
      platform:$('#insights-platform').value, channel:$('#insights-channel').value};
    report = null;
    el('context').textContent = '沿用当前统计筛选';
    el('report').hidden = settings.hidden = true;
    settings.open = false;
    el('periods').replaceChildren();
    dialog.showModal();
    dialog.querySelector('.vc-body').scrollTop = 0;
    load();
  };
  el('close').onclick = () => dialog.close();
  dialog.addEventListener('close', () => {
    ++request;
    report = null;
    window.WorkspaceVersion?.saved(el('form'));
  });
  el('week').onclick = () => load(group.value || 'missing', 1, null, !showWeek);
  window.addEventListener('hashchange', () => { if (dialog.open) dialog.close(); });
  el('form').onsubmit = event => {
    event.preventDefault();
    if (loading) return;
    const rows = el('names').value.split('\n').map(line => line.trim()).filter(Boolean);
    load('missing', 1, rows.map(line => line.split(/[|｜]/).map(word => word.trim())));
  };
  group.onchange = () => load(group.value);
  el('prev').onclick = () => load(group.value, report.pagination.page - 1);
  el('next').onclick = () => load(group.value, report.pagination.page + 1);
  el('prepare').onclick = () => {
    if (!report || loading) return;
    const plans = window.PlatformPlans;
    try {
      window.WorkspaceProjects.assertCurrent();
      if (!plans || plans.busy() || plans.hasPending()) throw Error('请先处理未完成的任务提交。');
      if (plans.items().length || $('#batch-keywords').value.trim() || $('#conversation-mode').value !== 'fresh' ||
          $('input[name=mode]:checked')?.value !== 'visibility') {
        throw Error('已保留原任务草稿和会话设置。请在任务页处理草稿，选择搜索检查和独立对话后再试。');
      }
      $('#plan-goal').value = 'discovery';
      $('#plan-goal').dispatchEvent(new Event('input', {bubbles:true}));
      plans.setTopic(report.topic);
      dialog.close();
      location.hash = 'overview';
      window.openTaskComposer();
    } catch (err) {
      status(err.message, true);
      el('status').scrollIntoView({block:'nearest'});
    }
  };
  el('copy').onclick = async () => {
    if (!report || loading) return;
    const text = summary(report), ticket = request;
    try {
      await navigator.clipboard.writeText(text);
      if (ticket === request) status('已复制对比简报。');
    } catch {
      if (ticket !== request) return;
      const area = el('fallback');
      status('简报已选中，可按 Ctrl+C 复制。');
      area.hidden = false;
      area.value = text;
      area.select();
    }
  };
  el('rows').onclick = async event => {
    const button = event.target.closest('button');
    if (!button || loading || !report) return;
    const item = report.items[Number(button.dataset.read ?? button.dataset.brief)];
    if (!item) return;
    if (button.hasAttribute('data-brief')) {
      const create = window.GeoWriting.brief(item, data.profile);
      const note = report.group === 'missing' ? '如与问题相关，请核对品牌和企业的关系，并附可查的授权或运营说明。'
        : report.group === 'joint' ? '核实回答中涉及的品牌与企业关系，保留公开出处和日期。'
        : '围绕读者的选择标准补充可核实的产品信息，避免无依据的优劣判断。';
      create.brief += '\n选题来源为' + item.platform + '的监测问题。' + note;
      try { window.WorkspaceContent.open({create}); }
      catch (err) { status(err.message, true); }
      return;
    }
    const box = button.closest('li').querySelector('.vc-answer');
    if (!box.hidden) {
      box.hidden = true;
      button.textContent = '查看回答';
      button.setAttribute('aria-expanded', 'false');
      return;
    }
    const snapshot = report;
    button.disabled = true;
    try {
      const task = await api('/api/tasks/' + encodeURIComponent(item.id));
      if (snapshot !== report) return;
      if (task.id !== item.id || !task.reviewed || task.status !== 'completed' || !task.answer?.trim())
        throw new Error('原回答已变动，请重新打开对比。');
      box.textContent = task.answer;
      box.hidden = false;
      button.textContent = '收起回答';
      button.setAttribute('aria-expanded', 'true');
    } catch (err) {
      if (snapshot === report) status(err.message, true);
    } finally { button.disabled = false; }
  };
})();
