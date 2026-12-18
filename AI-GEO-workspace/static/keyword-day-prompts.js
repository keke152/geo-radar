(() => {
  const trigger = document.getElementById('keyword-day-view-prompts');
  if (!trigger) return;

  const dateInput = document.getElementById('keyword-mentions-date');
  const platformSelect = document.getElementById('keyword-mentions-platform');
  const dialog = document.createElement('dialog');
  dialog.id = 'keyword-day-prompts-dialog';
  dialog.className = 'insight-tools-dialog insight-prompts-dialog';
  dialog.setAttribute('aria-labelledby', 'keyword-day-prompts-title');
  dialog.innerHTML = [
    '<div class="modal-head">',
    '  <h2 id="keyword-day-prompts-title">当天提示词</h2>',
    '  <button type="button" class="icon-btn" aria-label="关闭提示词" data-prompt-close autofocus>×</button>',
    '</div>',
    '<div class="insight-tools-body">',
    '  <p data-prompt-context></p>',
    '  <p data-prompt-status role="status"></p>',
    '  <div data-prompt-content></div>',
    '  <div class="insight-tools-actions" data-prompt-pager hidden>',
    '    <button type="button" class="btn" data-prompt-prev>上一页</button>',
    '    <button type="button" class="btn" data-prompt-next>下一页</button>',
    '  </div>',
    '</div>',
  ].join('\n');
  document.body.append(dialog);

  const select = name => dialog.querySelector('[data-prompt-' + name + ']');
  const context = select('context');
  const status = select('status');
  const content = select('content');
  const pager = select('pager');
  const previous = select('prev');
  const next = select('next');
  const close = select('close');
  const formatter = new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  });

  let request = 0;
  let filters;
  let result;

  const promptTime = value => {
    const time = Date.parse(value);
    return Number.isFinite(time) ? formatter.format(time) : '';
  };
  const taskMeta = task => [task.platform_name, promptTime(task.at),
    task.sent ? '已发送' : '无发送记录'].filter(Boolean).join(' · ');
  const current = ticket => ticket === request && dialog.open;

  function renderPage(focusIndex) {
    const {total, page, pages, items} = result;
    status.textContent = total
      ? '共 ' + total + ' 条 · 第 ' + page + ' / ' + pages + ' 页'
      : '当天在所选平台没有任务记录。';
    pager.hidden = pages <= 1;
    previous.disabled = page <= 1;
    next.disabled = page >= pages;
    content.replaceChildren();
    if (!items.length) return;

    const list = document.createElement('ul');
    list.className = 'insight-prompt-list';
    for (const [index, task] of items.entries()) {
      const row = document.createElement('li');
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'insight-prompt-choice';
      button.dataset.promptIndex = index;
      const title = document.createElement('span');
      title.textContent = task.keyword || '任务问题';
      const meta = document.createElement('small');
      meta.textContent = taskMeta(task);
      title.append(meta);
      const arrow = document.createElement('span');
      arrow.setAttribute('aria-hidden', 'true');
      arrow.textContent = '›';
      button.append(title, arrow);
      button.addEventListener('click', () => showPrompt(task, index));
      row.append(button);
      list.append(row);
    }
    content.append(list);
    if (focusIndex !== undefined) list.querySelector('[data-prompt-index="' + focusIndex + '"]')?.focus();
  }

  async function loadPage(page, focusRow = false) {
    const ticket = ++request;
    const params = new URLSearchParams({...filters, page: String(page), page_size: '8'});
    previous.disabled = next.disabled = true;
    status.textContent = '正在读取当天的任务…';
    try {
      const response = await api('/api/keyword-mentions/prompts?' + params);
      if (!current(ticket)) return;
      result = response;
      renderPage(focusRow ? 0 : undefined);
    } catch (error) {
      if (!current(ticket)) return;
      if (result) {
        renderPage(focusRow ? 0 : undefined);
      } else {
        const retry = document.createElement('button');
        retry.className = 'btn';
        retry.type = 'button';
        retry.textContent = '重新读取';
        retry.addEventListener('click', () => loadPage(page, true));
        content.replaceChildren(retry);
      }
      status.textContent = '读取当天提示词失败。' + error.message;
    }
  }

  async function showPrompt(task, index) {
    const ticket = ++request;
    pager.hidden = true;
    status.textContent = '正在读取提示词快照…';
    const back = document.createElement('button');
    back.type = 'button';
    back.className = 'btn';
    back.textContent = '返回提示词列表';
    back.addEventListener('click', () => {
      request++;
      renderPage(index);
    });
    const detail = document.createElement('div');
    detail.className = 'insight-prompt-detail';
    content.replaceChildren(back, detail);
    back.focus();
    try {
      const record = await api('/api/tasks/' + encodeURIComponent(task.id));
      if (!current(ticket)) return;
      const title = document.createElement('h3');
      title.textContent = record.keyword || task.keyword || '任务问题';
      const description = document.createElement('p');
      description.textContent = taskMeta(task) + ' · 保存的提示词快照';
      const prompt = document.createElement('pre');
      prompt.className = 'prompt-box';
      prompt.tabIndex = 0;
      prompt.textContent = record.prompt || '这条任务未保存提示词。';
      detail.append(title, description, prompt);
      status.textContent = '';
    } catch (error) {
      if (current(ticket)) status.textContent = '读取提示词失败。' + error.message;
    }
  }

  trigger.addEventListener('click', () => {
    if (dialog.open || !dateInput.value) return;
    filters = {date: dateInput.value, platform: platformSelect.value};
    context.textContent = filters.date + ' · 北京时间 · ' + platformSelect.selectedOptions[0].textContent;
    result = null;
    content.replaceChildren();
    pager.hidden = true;
    dialog.showModal();
    loadPage(1);
  });
  previous.addEventListener('click', () => loadPage(result.page - 1, true));
  next.addEventListener('click', () => loadPage(result.page + 1, true));
  close.addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', () => {
    request++;
    if (trigger.isConnected && !trigger.disabled && !trigger.hidden) trigger.focus({preventScroll: true});
  });
  window.addEventListener('workspace-project-changed', () => {
    request++;
    result = null;
    content.replaceChildren();
    if (dialog.open) dialog.close();
  });
})();
