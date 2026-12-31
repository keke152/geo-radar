(() => {
  const root = document.getElementById('content');
  if (!root) return;

  const base = '/api/content-studio';
  const tools = window.StudioTools;
  const stages = [
    ['topics', '选题'], ['master', '主稿'], ['schema', '结构化'],
    ['variant', '平台稿'], ['review', '审核'], ['publish', '分发'], ['retro', '复盘'],
  ];
  const hints = {
    topics: '从读者问句出发，整理选题、子问题和平台角度。',
    master: '围绕主问句写 Markdown 主稿。结论前置，保留可核实的来源。',
    schema: '保存摘要、实体卡与 JSON-LD。结构化数据应与正文一致。',
    variant: '同一主稿可以有不同角度。针对当前平台重写标题、开头与结构。',
    retro: '记录分发效果、AI 提及表现，以及下一轮调整。',
  };
  const stateNames = {planned: '已排期', draft: '远端草稿', published: '已发布', manual: '待人工发布', sending: '处理中', failed: '需处理', uncertain: '结果待核实'};
  const articleStates = {draft: '写作中', review: '待审核', ready: '待分发', published: '已发布'};
  const metricFields = [['impressions', '展现'], ['reads', '阅读'], ['likes', '点赞'], ['saves', '收藏'], ['comments', '评论'], ['followers', '涨粉']];
  const E = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]));
  const asText = value => typeof value === 'string' ? value : value == null ? '' : JSON.stringify(value, null, 2);
  const stamp = new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  });
  const localDateTime = new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  });
  const dateLabel = value => {
    const time = Date.parse(value);
    return Number.isNaN(time) ? '' : stamp.format(time);
  };
  const safeLink = value => {
    try {
      const url = new URL(value);
      return ['http:', 'https:'].includes(url.protocol) && !url.username && !url.password ? url.href : '';
    } catch { return ''; }
  };

  root.innerHTML = [
    '<div class="cs-heading">',
    '  <div><h1>内容工作室</h1><p>围绕真实问题写出品牌主稿，再按平台改稿、审核与分发。</p></div>',
    '  <div class="cs-actions"><button type="button" class="btn" data-cs-action="templates">写作模板</button><button type="button" class="btn" data-cs-action="facts">品牌事实库</button>',
    '  <button type="button" class="btn primary" data-cs-action="new">＋ 新建文章</button></div>',
    '</div>',
    '<p class="cs-feedback" data-cs-feedback role="status"></p>',
    '<div class="cs-layout">',
    '  <div class="cs-library" role="region" aria-label="稿件库"><div class="cs-library-head"><h2>稿件库</h2><small data-cs-count role="status"></small></div>',
    '    <div class="cs-library-filters" data-cs-filters hidden><label><span class="cs-sr">搜索标题、主问句或平台</span><input type="search" data-cs-search placeholder="搜索标题、主问句或平台"></label>',
    '    <label><span class="cs-sr">稿件进度</span><select data-cs-status><option value="">全部进度</option>' +
      Object.entries(articleStates).map(([id, name]) => '<option value="' + id + '">' + name + '</option>').join('') + '</select></label></div>',
    '    <div data-cs-library></div></div>',
    '  <div data-cs-work></div>',
    '</div>',
    '<dialog class="cs-dialog" data-cs-dialog aria-labelledby="cs-dialog-title">',
    '  <div class="modal-head"><h2 id="cs-dialog-title"></h2><button type="button" class="icon-btn" data-cs-action="dismiss" aria-label="关闭">×</button></div>',
    '  <div class="cs-dialog-body" data-cs-dialog-body></div><p class="cs-feedback cs-dialog-feedback" data-cs-dialog-feedback role="status"></p>',
    '</dialog>',
  ].join('\n');
  const find = selector => root.querySelector(selector);
  const library = find('[data-cs-library]');
  const work = find('[data-cs-work]');
  const dialog = find('[data-cs-dialog]');
  let workspace = null, article = null, stage = 'topics', platform = '', busy = false, loading = false, epoch = 0;
  let provider = '', factsDraft = null, draftStore = '';
  const drafts = new Map();
  const draftBases = new Map();
  let factsBase = null;

  function feedback(message = '', error = false) {
    const box = find(dialog.open ? '[data-cs-dialog-feedback]' : '[data-cs-feedback]');
    box.textContent = message;
    box.classList.toggle('is-error', error);
  }

  function syncDirty() {
    if (draftStore) {
      try {
        if (drafts.size || factsDraft !== null) sessionStorage.setItem(draftStore, JSON.stringify({drafts: [...drafts], draftBases: [...draftBases], factsDraft, factsBase}));
        else sessionStorage.removeItem(draftStore);
      } catch {}
    }
    if (drafts.size || (factsDraft !== null && factsDraft !== workspace?.facts)) {
      window.WorkspaceVersion?.dirtySet?.add(root);
    } else {
      window.WorkspaceVersion?.saved(root);
    }
  }

  function loadDrafts() {
    if (draftStore) return;
    draftStore = window.WorkspaceProjects?.storageKey?.('geo-content-drafts-v1') || 'geo-content-drafts-v1';
    try {
      const stored = JSON.parse(sessionStorage.getItem(draftStore) || 'null');
      if (!stored) return;
      if (typeof stored.factsDraft === 'string') factsDraft = stored.factsDraft;
      if (typeof stored.factsBase === 'string') factsBase = stored.factsBase;
      for (const [key, value] of stored.draftBases || []) {
        if (typeof key === 'string' && typeof value === 'string') draftBases.set(key, value);
      }
      for (const [key, value] of stored.drafts || []) {
        if (typeof key === 'string' && typeof value === 'string') drafts.set(key, value);
      }
    } catch {}
  }

  const articleUrl = (id = article?.id) => base + '/articles/' + encodeURIComponent(id);
  const platformInfo = id => workspace?.platforms?.find(item => item.id === id);
  const platformName = id => platformInfo(id)?.name || id;
  const scopedStage = () => ['variant', 'review', 'publish'].includes(stage);
  const artifactKey = () => scopedStage() ? stage + ':' + platform : stage;
  const draftKey = () => article.id + '/' + artifactKey();
  const approved = (id = platform) => Boolean(article?.approvals?.[id]);

  function availableActions() {
    const stale = window.WorkspaceProjects?.state?.stale;
    root.querySelectorAll('[data-cs-action], [data-cs-lock]').forEach(element => {
      const dialogClose = element.dataset.csAction === 'dismiss';
      element.disabled = (!dialogClose && (busy || loading || stale)) || element.hasAttribute('data-cs-unavailable');
    });
    find('[data-cs-dialog-body]').querySelectorAll('form input, form textarea').forEach(element => {
      element.disabled = busy || stale;
    });
  }

  function renderLibrary() {
    const entries = workspace?.articles || [];
    const search = find('[data-cs-search]').value.trim().toLocaleLowerCase();
    const status = find('[data-cs-status]').value;
    const matches = entries.filter(item => {
      const text = [item.title, item.query, ...item.platforms.map(platformName)].join(' ').toLocaleLowerCase();
      return (!status || status === item.progress?.status) && (!search || text.includes(search));
    });
    find('[data-cs-filters]').hidden = !entries.length;
    find('[data-cs-count]').textContent = (search || status ? matches.length + ' / ' : '') + entries.length + ' 篇';
    library.innerHTML = matches.map(item => {
      const current = item.id === article?.id;
      const platforms = item.platforms?.map(platformName) || [];
      return '<button type="button" class="cs-entry" data-cs-action="open" data-id="' + E(item.id) +
        '" aria-current="' + current + '"><strong>' + E(item.title || '未命名文章') + '</strong><small>' +
        E(platforms.join(' · ') || '待选平台') + '</small><span class="cs-entry-meta"><span class="cs-entry-status">' +
        E(articleStates[item.progress?.status] || '写作中') + '</span><time>' + E(dateLabel(item.updated_at)) + '</time></span></button>';
    }).join('') || (entries.length
      ? '<p class="cs-library-empty">没有匹配的稿件。</p><button class="btn small" type="button" data-cs-action="clear-filter">清除筛选</button>'
      : '<p class="cs-library-empty">当前品牌暂无稿件。</p>');
  }

  function platformProgress(id) {
    const publication = article.publications?.[id]?.state;
    if (publication === 'published') return ['retro', '已发布'];
    if (publication === 'draft') return ['publish', '远端草稿'];
    if (article.approvals?.[id]) return ['publish', article.plans?.[id] ? '已排期' : '待分发'];
    if (article.artifacts?.['variant:' + id]) return ['review', '待审核'];
    return [article.artifacts?.master ? 'variant' : 'master', '待写稿'];
  }

  function resumeArticle(item) {
    // Local writing in this tab takes priority over the next server-side task.
    const unsaved = [...drafts.keys()].reverse().find(key => key.startsWith(item.id + '/') &&
      (!key.includes('/variant:') || item.platforms.includes(key.split('/variant:')[1])));
    const [step, id] = unsaved ? unsaved.slice(item.id.length + 1).split(':') :
      [item.progress?.next_step, item.progress?.next_platform];
    stage = stages.some(([known]) => known === step) ? step : 'topics';
    platform = item.platforms.includes(id) ? id : item.platforms[0] || '';
  }

  function render() {
    renderLibrary();
    const empty = workspace && !workspace.articles.length;
    find('.cs-layout').classList.toggle('st-blank', Boolean(empty));
    find('[data-cs-action="templates"]').hidden = Boolean(empty);
    if (empty) {
      work.innerHTML = tools.start(workspace);
      availableActions();
      return;
    }
    if (!workspace || !article) {
      work.innerHTML = '<section class="cs-paper cs-empty"><h2>' + (workspace ? '从一篇主稿开始' : '内容工作室') +
        '</h2><p>' + (workspace ? '新建文章，填写要回答的问题和目标平台。' : '正在读取当前品牌的内容工作区。') + '</p>' +
        (workspace ? '<a class="btn" href="#operations">从监测问题选题 →</a>' : '') + '</section>';
      availableActions();
      return;
    }
    const platforms = article.platforms || [];
    const platformLinks = platforms.map(id => {
      const [target, label] = platformProgress(id);
      return '<button type="button" data-cs-action="platform-progress" data-platform="' + E(id) + '" data-step="' + target +
        '" title="' + E(platformName(id) + ' · ' + label) + '"><strong>' + E(platformName(id)) + '</strong><span>' + label + '</span></button>';
    }).join('');
    const steps = stages.map(([id, label]) => '<button type="button" data-cs-action="stage" data-step="' + id +
      '" aria-current="' + (id === stage ? 'step' : 'false') + '">' + label + '</button>').join('');
    const platformChoices = platforms.map(id => '<option value="' + E(id) + '"' + (id === platform ? ' selected' : '') +
      '>' + E(platformName(id)) + '</option>').join('');
    work.innerHTML = '<div class="cs-paper"><div class="cs-article-head"><div><h2>' + E(article.title) +
      '</h2><p>' + E(article.query || '待补主问句') + '</p></div><button type="button" class="btn small" data-cs-action="edit">稿件设置</button></div>' +
      '<div class="cs-platform-progress" role="group" aria-label="各平台稿件进度">' + platformLinks + '</div>' +
      '<div class="cs-steps" role="navigation" aria-label="内容流程">' + steps + '</div>' +
      (scopedStage() || stage === 'retro' && platforms.length ? '<div class="cs-stage-selector"><label>目标平台<select data-cs-platform data-cs-lock>' +
        platformChoices + '</select></label></div>' : '') + '<div class="cs-stage-body" data-cs-stage></div></div>';
    renderStage();
    availableActions();
  }

  function stageHead(label, description, canPrompt = true) {
    return '<div class="cs-stage-head"><div><h3>' + E(label) + '</h3><p>' + E(description) +
      '</p></div>' + (canPrompt ? '<button type="button" class="btn small" data-cs-action="prompt">查看阶段提示词</button>' : '') + '</div>';
  }

  function renderStage() {
    const panel = find('[data-cs-stage]');
    const stageLabel = stages.find(([id]) => id === stage)[1];
    if (scopedStage() && !platform) {
      panel.innerHTML = stageHead(stageLabel, '请在稿件设置里选择至少一个目标平台。', false);
      return;
    }
    if (stage === 'review') {
      const savedReview = readReview(article.artifacts?.[artifactKey()]);
      const ready = savedReview?.verdict === 'pass';
      panel.innerHTML = stageHead('发布前审核', '本地检查会标出可识别的问题。发布前请核对事实、平台要求、授权和 AI 标识。') +
        reviewSummary(savedReview) + (ready ? renderRubric(savedReview) : '') +
        (ready && !approved() ? '<div class="cs-audit"><label><input type="checkbox" data-cs-check> 已核对稿件中的事实及来源</label>' +
        '<label><input type="checkbox" data-cs-check> 已确认平台要求、图片及署名授权</label>' +
        '<label><input type="checkbox" data-cs-check> 已添加适用的 AI 内容标识</label></div>' : '') +
        '<div class="cs-actions"><button class="btn" type="button" data-cs-action="check">运行质检</button>' +
        (ready && !approved() ? '<button class="btn primary" type="button" data-cs-action="approve">确认审核</button>' : '') + '</div>';
      return;
    }
    if (stage === 'publish') {
      const publication = article.publications?.[platform];
      const plan = article.plans?.[platform];
      const status = publication?.state || publication?.status || '';
      const href = safeLink(publication?.url);
      const allowed = approved();
      const canDraft = platform === 'wordpress' && workspace.wordpress?.configured;
      const remoteDraft = platform === 'wordpress' && status === 'draft' && publication.channel === 'api';
      const planned = plan?.publish_at || publication?.publish_at;
      const dateValue = dateLabel(planned) ? localDateTime.format(new Date(planned)).replace(' ', 'T') : '';
      panel.innerHTML = stageHead('分发与留档', allowed
        ? (canDraft ? '可发送到自有 WordPress 草稿箱，发布后回来登记文章链接。' : '将审核通过的平台稿复制到发布后台，发布后回来登记文章链接。')
        : '当前平台稿需通过审核后才能生成发布载荷。') +
        (publication ? '<p class="cs-review-state">' + E(stateNames[status] || status || '已记录') +
          (publication.published_at ? ' · ' + E(dateLabel(publication.published_at)) + '（北京时间）' : '') +
          (href ? ' · <a href="' + E(href) + '" target="_blank" rel="noopener noreferrer">查看链接</a>' : '') + '</p>' : '') +
        '<div class="cs-publish-grid"><label>计划时间（北京时间）<input type="datetime-local" data-cs-publish-time data-cs-lock value="' + E(dateValue) + '"' +
        (allowed ? '' : ' data-cs-unavailable disabled') + '></label><label>发布后填写文章链接<input type="url" data-cs-publish-url data-cs-lock maxlength="1000" placeholder="https://…" value="' + E(status === 'published' ? href : '') + '"' +
        (allowed ? '' : ' data-cs-unavailable disabled') + '></label></div>' +
        '<div class="cs-actions"><button class="btn" type="button" data-cs-action="plan"' + (allowed ? '' : ' data-cs-unavailable') +
        '>保存排期</button>' + (remoteDraft ? '<button class="btn primary" type="button" data-cs-action="wp-status">核对 WordPress 发布状态</button>' :
        !status ? '<button class="btn" type="button" data-cs-action="published"' + (allowed ? '' : ' data-cs-unavailable') + '>登记已发布</button>' : '') +
        (canDraft && !status ? '<button class="btn primary" type="button" data-cs-action="wp-confirm"' +
        (allowed ? '' : ' data-cs-unavailable') + '>发送到 WordPress 草稿</button>' : '') +
        (allowed ? '<button class="btn" type="button" data-cs-action="copy-article">复制平台稿</button><a class="btn" download href="' + E(window.WorkspaceProjects?.url('/api/export/content-studio/' +
          encodeURIComponent(article.id) + '.zip') || '/api/export/content-studio/' + encodeURIComponent(article.id) + '.zip') +
          '">导出内容包</a>' : '') + '</div>';
      return;
    }

    const original = asText(article.artifacts?.[artifactKey()]);
    const text = drafts.get(draftKey()) ?? original;
    const models = workspace.models || [];
    if (models.length && !models.some(item => item.id === provider)) provider = models[0].id;
    const modelOptions = models.map(item => '<option value="' + E(item.id) + '"' + (item.id === provider ? ' selected' : '') +
      '>' + E(item.name + (item.model ? ' · ' + item.model : '')) + '</option>').join('');
    panel.innerHTML = stageHead(stageLabel, hints[stage]) + (stage === 'variant' ? platformGuidance(platformInfo(platform)) : '') +
      (stage === 'retro' ? renderMetrics() : '') +
      (['topics','master','variant'].includes(stage) ? tools.helper(article,stage) : '') +
      (['master', 'variant'].includes(stage) ? '<div data-st-coverage></div><div data-cs-checks></div>' : '') +
      '<label class="cs-editor-label">阶段产出<textarea data-cs-editor data-cs-lock rows="14" maxlength="100000" placeholder="' +
      (stage === 'schema' ? '输入或粘贴结构化 JSON。' : '输入草稿，或把生成的内容粘贴到这里。') + '">' + E(text) +
      '</textarea></label><div class="cs-editor-footer"><p data-cs-draft-note>' + (text !== original ? '有草稿尚未保存' : text ? '已保存' : '尚无产出') +
      '</p><div class="cs-actions">' +
      (stage === 'master' ? '<button type="button" class="btn" data-cs-action="outline">插入写作提纲</button>' : '') +
      (['master', 'variant'].includes(stage) ? '<button class="btn" type="button" data-cs-action="preview">预览排版</button>' : '') +
      (models.length ? '<label class="cs-model-label"><span class="cs-sr">生成模型</span><select data-cs-provider data-cs-lock aria-label="生成模型">' +
      modelOptions + '</select></label><button class="btn" type="button" data-cs-action="generate">用 API 生成</button>' : '') +
      '<button class="btn primary" type="button" data-cs-action="save">保存产出</button></div></div>' +
      (!models.length ? '<p class="cs-plain-note">可复制阶段提示词，使用你选定的工具生成，再把产出粘贴回来。</p>' : '');
    refreshChecks();
  }

  let checksTimer;
  function refreshChecks() {
    clearTimeout(checksTimer);
    const target = find('[data-cs-checks]');
    if (!target || !article || !window.GeoEditorChecks) return;
    find('[data-st-coverage]').innerHTML = tools.coverage(article,find('[data-cs-editor]').value,workspace.profile);
    const open = Boolean(target.querySelector('details[open]'));
    target.innerHTML = window.GeoEditorChecks.render({
      text: find('[data-cs-editor]').value, query: article.query, step: stage, open,
      config: stage === 'variant' ? platformInfo(platform) : null,
    });
  }

  function readReview(value) {
    if (typeof value !== 'string') return value;
    try { return JSON.parse(value); } catch { return null; }
  }

  function reviewSummary(review) {
    if (!review) return '<p class="cs-review-state">待运行质检</p>';
    const label = {pass: '本地质检通过', revise: '建议修订', block: '需要修订后重审'}[review.verdict] || '待核对';
    const issueList = (title, rows) => rows?.length
      ? '<section class="cs-issues"><h4>' + title + '</h4><ul>' + rows.map(item =>
        '<li><strong>' + E(item.detail) + '</strong><p>' + E(item.fix) + '</p></li>').join('') + '</ul></section>' : '';
    return '<div class="cs-review-state"><strong>' + (approved() ? '已人工确认' : label) +
      '</strong> · 本地检查 ' + E(review.score) + ' / 100</div>' + issueList('需先修复', review.blocking) +
      issueList('可改进项', review.warnings);
  }

  function renderRubric(review) {
    const rubric = workspace.rubric || [];
    const savedScores = approved() ? review.editorial : null;
    if (approved() && !savedScores) return '';
    const items = rubric.map(item => {
      const score = savedScores?.items[item.id];
      return '<label><span><strong>' + E(item.label) + '</strong><small>' + E(item.hint) + '</small></span>' +
        (savedScores ? '<b>' + E(score) + '</b>' : '<input type="number" data-cs-grade="' + E(item.id) + '" aria-label="' +
          E(item.label) + '" data-cs-lock min="0" max="' + E(item.weight) + '" step="1" required>') + '<span>/ ' + E(item.weight) + '</span></label>';
    }).join('');
    return '<details class="cs-guidance cs-rubric"' + (savedScores ? '' : ' open') + '><summary>编辑评分 · ' +
      (savedScores ? E(savedScores.total) + ' / 100' : '通过线 85 分') + '</summary>' + items + '</details>';
  }

  function renderMetrics() {
    const publication = article.publications?.[platform];
    const published = (publication?.state || publication?.status) === 'published' && safeLink(publication?.url);
    return '<details class="cs-guidance cs-metrics"><summary>平台表现</summary>' +
      (published ? '<form data-cs-form="metrics"><div>' + metricFields.map(([key, label]) =>
        '<label>' + label + '<input type="number" name="' + key + '" min="0" max="1000000000" data-cs-lock value="' +
        E(publication.metrics?.[key]) + '"></label>').join('') +
        '</div><button class="btn" type="submit" data-cs-lock>保存平台数据</button></form>'
        : '<p>可在分发页面登记已发布链接，再补录平台表现。</p>') +
      '<p><a href="#insights">查看 AI 提问监测统计</a></p></details>';
  }

  function platformGuidance(config) {
    if (!config) return '';
    const length = config.min_chars && config.max_chars ? config.min_chars + '–' + config.max_chars + ' 字' : '';
    const tags = Array.isArray(config.tags) ? config.tags.join('、') : config.tags;
    const fields = [['篇幅', length], ['语气', config.voice], ['结构', config.structure], ['话题', tags],
      ['首图比例', config.cover_ratio], ['外链', config.links]];
    return '<details class="cs-guidance"><summary>平台写作要求</summary><dl>' + fields.filter(([, value]) => value)
      .map(([label, value]) => '<div><dt>' + label + '</dt><dd>' + E(value) + '</dd></div>').join('') + '</dl></details>';
  }

  function useArticle(result) {
    article = result;
    if (draftStore) {
      try { sessionStorage.setItem(draftStore + ':article', result.id); } catch {}
    }
    const index = workspace.articles.findIndex(item => item.id === result.id);
    if (index < 0) workspace.articles.unshift(result);
    else workspace.articles[index] = result;
    if (!result.platforms.includes(platform)) platform = result.platforms[0] || '';
    render();
  }

  async function loadWorkspace() {
    if (loading || location.hash !== '#content') return;
    if (workspace) { openPending(); return; }
    loading = true;
    availableActions();
    const started = epoch;
    try {
      await window.WorkspaceProjects?.ensureReady();
      loadDrafts();
      const result = await api(base);
      if (started !== epoch) return;
      workspace = result;
      if (factsDraft === workspace.facts) factsDraft = null;
      syncDirty();
      if (result.articles.length) {
        try {
          let recentId = '';
          try { recentId = sessionStorage.getItem(draftStore + ':article'); } catch {}
          const recent = result.articles.find(item => item.id === recentId) || result.articles[0];
          const first = await api(articleUrl(recent.id));
          if (started === epoch) { resumeArticle(first); useArticle(first); }
        } catch (error) {
          if (started === epoch) feedback(error.message, true);
        }
      }
    } catch (error) {
      if (started === epoch) feedback(error.message, true);
    } finally {
      loading = false;
      if (started === epoch) { render(); openPending(); }
    }
  }

  // Keep hand-offs in this tab only. Never put a question or a draft into a URL.
  let pending = null;
  window.WorkspaceContent = {
    open(request) {
      if (busy || dialog.open) { toast('请先完成当前稿件操作。'); return; }
      window.WorkspaceProjects.assertCurrent();
      pending = request;
      if (location.hash === '#content') loadWorkspace();
      else location.hash = 'content';
    }
  };
  async function openPending() {
    if (!pending || !workspace || loading || busy || location.hash !== '#content') return;
    const route = pending;
    pending = null;
    if (route.facts) return showFacts();
    if (route.create) return articleForm(false, route.create);
    if (route.articleId) {
      await perform(async () => {
        const selected = await api(articleUrl(route.articleId));
        resumeArticle(selected);
        if (route.platform && selected.platforms.includes(route.platform)) platform = route.platform;
        if (route.step && stages.some(([id]) => id === route.step)) stage = route.step;
        return selected;
      });
      if (route.step === 'retro' && article?.id === route.articleId) {
        const metrics = find('.cs-metrics');
        if (metrics) metrics.open = true;
      }
    }
  }

  function showDialog(title, html) {
    find('[data-cs-feedback]').textContent = '';
    find('#cs-dialog-title').textContent = title;
    find('[data-cs-dialog-feedback]').textContent = '';
    find('[data-cs-dialog-body]').innerHTML = html;
    if (!dialog.open) dialog.showModal();
    availableActions();
  }

  function articleForm(editing, seed = {}) {
    const source = editing ? article : seed;
    const checks = workspace.platforms.map(item => {
      const selected = source.platforms?.includes(item.id);
      return '<label><input type="checkbox" name="platform" value="' + E(item.id) + '"' + (selected ? ' checked' : '') +
        '> ' + E(item.name) + '</label>';
    }).join('');
    showDialog(editing ? '稿件设置' : '新建文章',
      '<form data-cs-form="article"><label>稿件名称<input name="title" required maxlength="160" value="' + E(source.title) +
      '"></label><label>主问句<input name="query" required maxlength="240" value="' + E(source.query) +
      '" placeholder="读者真正想问的问题"></label><label>写作简报<textarea name="brief" rows="4" maxlength="12000" placeholder="目标人群、文章角度、想覆盖的子问句">' +
      E(source.brief) + '</textarea></label><label>署名<input name="author" maxlength="100" value="' + E(source.author) +
      '"></label><fieldset><legend>目标发布平台（可多选）</legend><div class="cs-platform-checks">' + checks +
      '</div></fieldset><button type="submit" class="btn primary" data-cs-lock>' + (editing ? '保存设置' : '创建稿件') + '</button></form>');
  }

  function showFacts() {
    showDialog('品牌事实库', '<form data-cs-form="facts"><p>填写允许用于创作的事实、来源与有效期。尚未确认的价格、案例和资质请标明。</p>' +
      '<details class="cs-quick-fact"><summary>添加一条带出处的事实</summary><div class="cs-fact-fields">' +
      '<label>可公开事实<input name="statement" maxlength="400" placeholder="例如某一规格的包装信息"></label>' +
      '<label>来源<input name="source" maxlength="600" placeholder="原文网址或文件名、页码"></label>' +
      '<label>有效期至<input name="expiry" type="date"></label>' +
      '<label class="cs-permanent"><input type="checkbox" name="permanent">长期有效</label>' +
      '<button type="button" class="btn" data-cs-action="append-fact">加入下方草稿</button></div></details>' +
      '<label>事实库（Markdown）<textarea name="facts" rows="13" maxlength="60000">' + E(factsDraft ?? workspace.facts) +
      '</textarea></label><button type="submit" class="btn primary" data-cs-lock>保存事实库</button></form>');
  }

  async function perform(action, success = '') {
    if (busy) return;
    const started = epoch;
    busy = true;
    availableActions();
    feedback('处理中…');
    try {
      const result = await action();
      if (started !== epoch) return;
      if (result?.id) useArticle(result);
      feedback(success);
    } catch (error) {
      if (started === epoch) feedback(error.message, true);
    } finally {
      busy = false;
      if (started === epoch) availableActions();
    }
  }

  function applyStage(action) {
    const payload = {revision: article.revision, step: stage};
    if (scopedStage()) payload.platform = platform;
    return action(payload);
  }

  async function showPrompt() {
    const prompt = await applyStage(payload => {
      const {step, platform} = payload;
      return post(articleUrl() + '/prompt', {step, ...(platform ? {platform} : {})});
    });
    showCopy('阶段提示词', '系统角色与阶段指令', [prompt.system, prompt.prompt].filter(Boolean).join('\n\n'), '复制提示词');
  }

  function showCopy(title, label, text, button) {
    showDialog(title, '<label>' + E(label) + '<textarea rows="17" data-cs-prompt readonly>' +
      E(text) + '</textarea></label><button class="btn primary" type="button" data-cs-action="copy">' + E(button) + '</button>');
  }

  async function copyPreview() {
    const preview = find('.cs-reading-preview');
    if (!preview) return;
    const text = preview.innerText;
    try {
      await navigator.clipboard.write([new ClipboardItem({
        'text/html': new Blob([preview.innerHTML], {type: 'text/html'}),
        'text/plain': new Blob([text], {type: 'text/plain'}),
      })]);
      feedback('已复制排版，可粘贴到发布编辑器。');
    } catch {
      try {
        await navigator.clipboard.writeText(text);
        feedback('此环境仅支持纯文本复制，已复制正文。');
      } catch {
        const selection = window.getSelection();
        const range = document.createRange();
        range.selectNodeContents(preview);
        selection.removeAllRanges();
        selection.addRange(range);
        feedback('已选中正文，按 Ctrl+C 复制。');
      }
    }
  }

  async function copyPrompt() {
    const text = find('[data-cs-prompt]');
    try {
      await navigator.clipboard.writeText(text.value);
      feedback('已复制。');
    } catch {
      text.focus();
      text.select();
      feedback('已选中文本，按 Ctrl+C 复制。');
    }
  }

  function compareDraft(label, current, local, limit, onInput, onAccept) {
    showDialog('核对' + label, '<form data-cs-compare><p>请对照两个版本编辑下方文字，确认后可回到编辑区保存。</p>' +
      '<label>已保存的最新版本<textarea rows="6" readonly>' + E(current) + '</textarea></label>' +
      '<label>本页草稿（可合并修改）<textarea name="merged" rows="6" maxlength="' + limit + '">' + E(local) +
      '</textarea></label><button type="submit" class="btn primary" data-cs-lock>采用核对稿，继续编辑</button></form>');
    const form = find('[data-cs-compare]');
    const editor = form.elements.merged;
    form.addEventListener('input', () => { onInput(editor.value); syncDirty(); });
    form.addEventListener('submit', event => {
      event.preventDefault();
      if (!busy && !window.WorkspaceProjects?.state?.stale) onAccept(editor.value);
    });
    throw new Error('已保留本页草稿，请核对后再保存。');
  }

  async function saveArtifact() {
    const key = draftKey();
    const artifact = artifactKey();
    const local = find('[data-cs-editor]').value;
    const original = asText(article.artifacts?.[artifact]);
    const expected = drafts.has(key) ? draftBases.get(key) : original;
    function compareWith(current) {
      if (current === local || current === expected) return;
      drafts.set(key, local);
      syncDirty();
      compareDraft('稿件版本', current, local, 100000, text => drafts.set(key, text), text => {
        if (text === current) { drafts.delete(key); draftBases.delete(key); }
        else { drafts.set(key, text); draftBases.set(key, current); }
        syncDirty();
        dialog.close();
        render();
      });
    }
    compareWith(original);
    let saved;
    try {
      saved = await applyStage(payload => put(articleUrl() + '/artifact', {...payload, text: local}));
    } catch (error) {
      if (error.status !== 409 || window.WorkspaceProjects?.state?.stale) throw error;
      const previousRevision = article.revision;
      const fresh = await api(articleUrl());
      if (fresh.revision === previousRevision) throw error;
      const platformRemoved = scopedStage() && !fresh.platforms.includes(platform);
      useArticle(fresh);
      if (platformRemoved) throw new Error('此平台已从稿件设置移除，本页草稿已保留。');
      compareWith(asText(fresh.artifacts?.[artifact]));
      throw new Error('稿件其他内容已有更新，已加载最新版本。请核对后再次保存。');
    }
    drafts.delete(key);
    draftBases.delete(key);
    syncDirty();
    return saved;
  }

  async function generate() {
    if (drafts.has(draftKey())) throw new Error('请先保存当前编辑，再调用模型生成。');
    return applyStage(payload => post(articleUrl() + '/generate', {...payload, provider}));
  }

  function savePublication(isPublished) {
    const time = find('[data-cs-publish-time]').value;
    const url = find('[data-cs-publish-url]').value.trim();
    if (isPublished && !safeLink(url)) throw new Error('请填写有效的文章链接。');
    if (!isPublished && !time) throw new Error('请选择计划时间。');
    return post(articleUrl() + '/publication', {
      revision: article.revision, platform,
      ...(!isPublished && time ? {publish_at: time + ':00+08:00'} : {}),
      ...(isPublished ? {url} : {}),
    });
  }

  root.addEventListener('click', async event => {
    const button = event.target.closest('[data-cs-action]');
    if (!button || (busy && button.dataset.csAction !== 'dismiss')) return;
    const action = button.dataset.csAction;
    if (action === 'dismiss') { dialog.close(); return; }
    if (!workspace) {
      await loadWorkspace();
      if (!workspace) return;
    }
    if (action === 'new' || action === 'edit') { articleForm(action === 'edit'); return; }
    if (action === 'facts') { showFacts(); return; }
    if (action === 'quick') {
      const input=find('[data-st-question]');
      if (!input.value.trim()) {input.focus();feedback('请先写下一个读者会问的问题。', true);return;}
      articleForm(false,window.GeoWriting.brief({query:input.value},workspace.profile));
      return;
    }
    if (action === 'templates') { showDialog('选择写作模板',tools.templates(workspace));return; }
    if (action === 'template') {
      const plan=window.GeoWriting.guide(workspace.profile)[button.dataset.index];
      articleForm(false,window.GeoWriting.brief(plan,workspace.profile));
      return;
    }
    if (action === 'brief' && article) {showDialog('写作简报',tools.brief(article));return;}
    if (action === 'references' && article && stage==='master') {
      if (factsDraft!==null) {showFacts();feedback('请先处理尚未保存的事实库草稿。');return;}
      await perform(async()=>{
        const started=epoch;
        const current=await api(base);
        if (started!==epoch || location.hash!=='#content') return;
        if (current.facts!==workspace.facts) throw new Error('事实库已在其他页面更新，请保存当前稿件后刷新。');
        workspace.references=current.references||[];
        showDialog('引用有出处的事实',tools.referenceList(workspace.references));
      });
      return;
    }
    if (action === 'topic-list' && stage==='topics') {
      const editor=find('[data-cs-editor]');
      if (editor.value.trim()) return feedback('选题已有内容，已保留。可以打开写作简报查看原问题。',true);
      editor.value=tools.topicList(article,workspace);
      editor.dispatchEvent(new Event('input',{bubbles:true}));
      editor.focus();
      feedback('已填入选题和平台写法，编辑后请保存。');
      return;
    }
    if ((action==='cite' || action==='faq') && article && stage==='master') {
      const editor=find('[data-cs-editor]');
      let block;
      if (action==='cite') {
        const ref=workspace.references[button.dataset.index];
        if (!ref || !tools.available(ref)) return feedback('这条事实已过期，请核对有效期。',true);
        block=ref.statement+'\n\n来源 · '+ref.source;
        if (editor.value.includes(block)) return feedback('这条事实已在主稿中。');
      } else {
        const missing=tools.missing(article,editor.value);
        if (!missing.length) return feedback('稿中已包含简报中的全部问题原句。');
        block=(/^## 常见问题\s*$/m.test(editor.value)?'':'## 常见问题\n\n')+window.GeoWriting.faq(missing);
      }
      if (editor.value.length+block.length+2>editor.maxLength) return feedback('主稿接近长度上限，请整理正文后再试。',true);
      if (dialog.open) dialog.close();
      editor.setRangeText((editor.value?'\n\n':'')+block,editor.value.length,editor.value.length,'end');
      editor.dispatchEvent(new Event('input',{bubbles:true}));
      editor.focus();
      editor.scrollTop=editor.scrollHeight;
      feedback('已追加到主稿末尾，核对后请保存。');
      return;
    }
    if (action === 'append-fact') {
      const fields = find('[data-cs-form="facts"]').elements;
      const cell = key => fields[key].value.trim().replaceAll('|', '｜');
      const statement = cell('statement'), source = cell('source');
      const expiry = fields.permanent.checked ? '长期' : fields.expiry.value;
      if (!statement || !source || !expiry) return feedback('请填写可公开事实、出处，并注明有效期。', true);
      if (expiry !== '长期' && expiry < localDateTime.format(new Date()).slice(0,10)) {
        return feedback('这条事实已经过期，请核对有效期。', true);
      }
      const row = '| ' + statement + ' | ' + source + ' | ' + expiry + ' |';
      const current = fields.facts.value.trimEnd();
      if (current.split('\n').includes(row)) return feedback('相同事实已经在草稿中。', true);
      const header = '## 补充事实\n\n| 可公开事实 | 来源 | 有效期至 |\n|---|---|---|';
      const block = current.slice(current.lastIndexOf('\n## ') + 1);
      const next = [current, block.startsWith(header) && current.endsWith('|') ? '' : '\n' + header, row].filter(Boolean).join('\n');
      if (next.length > fields.facts.maxLength) return feedback('事实库已达长度上限，请先整理过期条目。', true);
      fields.facts.value = next;
      fields.facts.dispatchEvent(new Event('input', {bubbles:true}));
      fields.facts.scrollTop = fields.facts.scrollHeight;
      fields.statement.value = fields.source.value = fields.expiry.value = '';
      fields.permanent.checked = fields.expiry.disabled = false;
      feedback('已加入草稿，保存事实库后生效。');
      return;
    }
    if (action === 'outline' && article && stage === 'master') {
      const editor = find('[data-cs-editor]');
      if (editor.value.trim()) return feedback('主稿已有内容，未覆盖。可清空编辑框后再插入提纲。', true);
      editor.value = window.GeoWriting.outline(article, workspace.profile);
      editor.dispatchEvent(new Event('input', {bubbles:true}));
      editor.focus();
      feedback('已插入可编辑提纲。请用核实后的内容替换双花括号中的提示。');
      return;
    }
    if (action === 'copy') { copyPrompt(); return; }
    if (action === 'copy-preview') { copyPreview(); return; }
    if (action === 'copy-article') {
      showCopy('复制平台稿', platformName(platform) + '平台稿', asText(article.artifacts?.['variant:' + platform]), '复制平台稿');
      return;
    }
    if (action === 'clear-filter') {
      find('[data-cs-search]').value = '';
      find('[data-cs-status]').value = '';
      renderLibrary();
      find('[data-cs-search]').focus();
      return;
    }
    if (action === 'platform-progress') platform = button.dataset.platform;
    if (action === 'stage' || action === 'platform-progress') {
      stage = button.dataset.step;
      feedback();
      render();
      return;
    }
    if (action === 'open') {
      perform(async () => {
        const selected = await api(articleUrl(button.dataset.id));
        resumeArticle(selected);
        return selected;
      });
      return;
    }
    if (action === 'wp-confirm') {
      showDialog('发送草稿到 WordPress', '<p>这篇已审核的文章会保存到 <strong>' + E(workspace.wordpress.site) + '</strong> 的草稿箱。</p>' +
        '<button class="btn primary" type="button" data-cs-action="wp-send">确认发送草稿</button>');
      return;
    }

    const actions = {
      preview: [async () => {
        const text = find('[data-cs-editor]').value;
        if (!text.trim()) throw new Error('请先输入正文，再预览排版。');
        const requestEpoch = epoch;
        const preview = await post(base + '/preview', {text});
        if (requestEpoch !== epoch || location.hash !== '#content') return;
        showDialog('排版预览', '<p class="cs-preview-meta">' + E(stage === 'master' ? '主稿' : platformName(platform)) +
          ' · ' + E(preview.characters) + ' 字</p><div class="cs-reading-preview">' + preview.html +
          '</div><button class="btn primary" type="button" data-cs-action="copy-preview">复制排版</button>');
      }, ''],
      prompt: [showPrompt, ''],
      save: [saveArtifact, '产出已保存。'],
      generate: [generate, '模型产出已保存，请核对内容。'],
      check: [() => post(articleUrl() + '/review', {revision: article.revision, platform, confirm: false}), '质检已完成。'],
      approve: [() => {
        if (drafts.has(article.id + '/variant:' + platform) || drafts.has(article.id + '/master')) {
          throw new Error('有尚未保存的稿件修改，请先保存再确认审核。');
        }
        if ([...root.querySelectorAll('[data-cs-check]')].some(input => !input.checked)) throw new Error('请逐项确认审核事项。');
        const inputs = [...root.querySelectorAll('[data-cs-grade]')];
        const invalid = inputs.find(input => !Number.isInteger(input.valueAsNumber) || input.valueAsNumber < 0 || input.valueAsNumber > Number(input.max));
        if (invalid) { invalid.focus(); throw new Error('请在各项满分范围内填写整数评分。'); }
        const scores = Object.fromEntries(inputs.map(input => [input.dataset.csGrade, input.valueAsNumber]));
        return post(articleUrl() + '/review', {revision: article.revision, platform, confirm: true, scores});
      }, '审核状态已保存，请查看审核结果。'],
      plan: [() => savePublication(false), '排期已保存。'],
      published: [() => savePublication(true), '已登记发布链接。'],
      'wp-status': [() => post(articleUrl() + '/wordpress-status', {revision: article.revision}), '已从 WordPress 取回公开链接。'],
      'wp-send': [async () => {
        const result = await post(articleUrl() + '/wordpress-draft', {revision: article.revision});
        dialog.close();
        return result;
      }, '已更新 WordPress 草稿状态。'],
    };
    if (actions[action]) perform(...actions[action]);
  });

  root.addEventListener('submit', event => {
    const form = event.target.closest('[data-cs-form]');
    if (!form) return;
    event.preventDefault();
    if (form.dataset.csForm === 'facts') {
      if (form.elements.statement.value.trim() || form.elements.source.value.trim()) {
        feedback('上方还有未加入草稿的事实，请先加入或清空。', true);
        return;
      }
      const facts = new FormData(form).get('facts');
      perform(async () => {
        const expected = factsDraft === null || facts === workspace.facts ? workspace.facts : factsBase;
        function compareFacts(current) {
          if (current === facts || current === expected) return;
          compareDraft('事实库版本', current, facts, 60000, text => { factsDraft = text; }, text => {
            factsBase = current;
            factsDraft = text === current ? null : text;
            syncDirty();
            showFacts();
          });
        }
        compareFacts(workspace.facts);
        try {
          await put(base + '/facts', {facts, expected});
        } catch (error) {
          if (error.status !== 409 || window.WorkspaceProjects?.state?.stale) throw error;
          workspace = await api(base);
          compareFacts(workspace.facts);
          throw error;
        }
        factsDraft = factsBase = null;
        syncDirty();
        dialog.close();
        workspace = await api(base);
        if (article) return api(articleUrl());
        render();
      }, '事实库已保存。');
      return;
    }
    const values = new FormData(form);
    if (form.dataset.csForm === 'metrics') {
      const pairs = [...values].filter(([, value]) => value !== '').map(([key, value]) => [key, Number(value)]);
      if (!pairs.length) { feedback('请至少填写一项平台数据。', true); return; }
      perform(() => post(articleUrl() + '/publication', {
        revision: article.revision, platform, metrics: Object.fromEntries(pairs),
      }), '平台数据已保存。');
      return;
    }
    const editing = find('#cs-dialog-title').textContent === '稿件设置';
    const payload = Object.fromEntries(['title', 'query', 'brief', 'author'].map(key => [key, values.get(key)]));
    payload.platforms = values.getAll('platform');
    perform(async () => {
      const result = editing
        ? await put(articleUrl(), {...payload, revision: article.revision})
        : await post(base + '/articles', {...payload, request_key: form.dataset.requestKey ||= crypto.randomUUID()});
      if (!editing) {
        find('[data-cs-search]').value = '';
        find('[data-cs-status]').value = '';
        resumeArticle(result);
      }
      dialog.close();
      return result;
    }, editing ? '稿件设置已保存。' : '稿件已创建。');
  });

  root.addEventListener('keydown',event=>{
    if (event.key==='Enter' && !event.isComposing && event.target.matches('[data-st-question]')) {
      event.preventDefault();
      find('[data-cs-action="quick"]').click();
    }
  });
  find('[data-cs-search]').addEventListener('input', renderLibrary);
  find('[data-cs-status]').addEventListener('change', renderLibrary);

  root.addEventListener('input', event => {
    if (event.target.closest('[data-cs-form="facts"]') && event.target.name === 'facts') {
      if (factsDraft === null) factsBase = workspace.facts;
      factsDraft = event.target.value === workspace.facts ? null : event.target.value;
      syncDirty();
    }
    if (!event.target.matches('[data-cs-editor]')) return;
    const value = event.target.value;
    clearTimeout(checksTimer);
    checksTimer = setTimeout(refreshChecks, 160);
    const original = asText(article.artifacts?.[artifactKey()]);
    const key = draftKey();
    if (value === original) {
      drafts.delete(key);
      draftBases.delete(key);
    } else {
      if (!drafts.has(key)) draftBases.set(key, original);
      drafts.set(key, value);
    }
    find('[data-cs-draft-note]').textContent = value === original ? (value ? '已保存' : '尚无产出') : '有草稿尚未保存';
    syncDirty();
  });
  root.addEventListener('change', event => {
    if (event.target.name === 'permanent') event.target.form.elements.expiry.disabled = event.target.checked;
    if (event.target.matches('[data-cs-platform]')) { platform = event.target.value; render(); }
    if (event.target.matches('[data-cs-provider]')) provider = event.target.value;
  });

  const priorView = window.onWorkspaceView;
  window.onWorkspaceView = name => {
    priorView?.(name);
    if (name === 'content') loadWorkspace();
  };
  window.addEventListener('workspace-project-ready', loadWorkspace);
  window.addEventListener('workspace-project-changed', () => {
    epoch++;
    workspace = article = pending = null;
    loading = false;
    if (dialog.open) dialog.close();
    render();
    feedback('品牌项目已切换。重新加载后可查看当前项目稿件。', true);
  });
  loadWorkspace();
})();
