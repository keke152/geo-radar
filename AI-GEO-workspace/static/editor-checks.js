/* Editor hints inspect the text locally. Publication review runs separately. */
(() => {
  const count = value => Array.from(value.replace(/\s+/gu, '')).length;
  const normalize = value => value.replace(/[\s？?。！!*_]/gu, '').toLowerCase();
  const placeholder = /\{\{[^{}\n]*\}\}|待核实|待补来源|证据待补|未核验疗效|待填写|待补充|\b(?:TODO|TBD)\b/gi;
  const link = /https?:\/\/[^\s<>）)】\]，、；。"']+/gi;
  const sourceLabel = /^(?:参考(?:来源|资料|文献)|(?:数据|资料|信息)?来源(?:说明)?|出处|引用)(?=[\s:：]|$)/;

  function inspect(text) {
    const draft = text.replace(/<!--\s*【阶段回执】[\s\S]*?-->/g, '');
    const urls = draft.match(link) || [];
    const placeholders = (draft.match(placeholder) || []).length;
    const first = [];
    let fence = '', afterOpening = false, inSources = false, evidence = false;
    let headings = 0, questions = 0, answers = 0, awaitingAnswer = false;
    for (const raw of draft.replace(placeholder, '').split(/\r?\n/)) {
      const line = raw.trim();
      if (fence) {
        if (line.startsWith(fence) && /^(?:\x60+|~+)$/.test(line)) fence = '';
        continue;
      }
      const marker = line.match(/^(?:\x60{3,}|~{3,})/);
      if (marker) {
        fence = marker[0];
        continue;
      }
      if (!line) {
        if (first.length) afterOpening = true;
        continue;
      }

      const heading = line.match(/^(#{1,6})\s+(.+)$/);
      const content = (heading ? heading[2] : line).replace(/^(?:[-+*>]|\d+[.)、])\s+/, '').replace(/[*_]/g, '').trim();
      if (heading) {
        if (heading[1].length > 1) {
          headings++;
          afterOpening = true;
        }
        inSources = false;
        awaitingAnswer = false;
      }
      if (!content || /^[-=|: ]+$/.test(content)) continue;
      if (sourceLabel.test(content)) {
        const source = content.replace(sourceLabel, '').replace(/^[\s:：]+/, '');
        inSources = Boolean(heading) || !source;
        afterOpening = true;
        awaitingAnswer = false;
        if (source) evidence = true;
        continue;
      }
      if (inSources || /https?:\/\/[^\s)]+/i.test(content)) evidence = true;
      if (inSources || heading?.[1] === '#') continue;

      const question = /^(?:问(?:题)?|Q)\s*\d*\s*[:：]\s*\S/i.test(content) || /[？?]$/.test(content);
      if (question) {
        questions++;
        awaitingAnswer = true;
      } else if (!heading && awaitingAnswer && !/^(答|A)\s*\d*[:：]?$/i.test(content)) {
        answers++;
        awaitingAnswer = false;
      }
      if (!heading && !afterOpening && !line.startsWith('|')) first.push(content);
    }
    return {chars: count(draft), opening: first.join(' '), headings, questions, answers, evidence, placeholders, urls};
  }

  function render({text = '', query = '', step = 'master', config, open = false} = {}) {
    const {chars, opening, headings, questions, answers, evidence, placeholders, urls} = inspect(text);
    const platform = step === 'variant' ? config : null;
    const min = Number.isSafeInteger(platform?.min_chars) && platform.min_chars > 0 ? platform.min_chars : 0;
    const max = Number.isSafeInteger(platform?.max_chars) && platform.max_chars > 0 ? platform.max_chars : 0;
    const shortPost = max > 0 && max <= 800;
    const rows = [];
    // Only fixed copy and numeric observations are interpolated into the HTML.
    const add = (label, advice, attention = false) => {
      rows.push('<div' + (attention ? ' class="needs-edit"' : '') + '><dt>' + label + '</dt><dd>' + advice + '</dd></div>');
    };

    if (placeholders) add('占位提示', '还有 ' + placeholders + ' 处。核对后替换提示文字，缺少依据的内容请删去。', true);
    const length = count(opening);
    if (!length) add('首段回答', '在标题下先用一句话回答主问句，再交代适用条件。', true);
    else if (/[？?]$/.test(opening) || (query && normalize(opening) === normalize(query))) {
      add('首段回答', '首段像是提问。把答案放到开头，再解释原因。', true);
    } else if (length > 100) {
      add('首段回答', '首段约 ' + length + ' 字。前 100 字内先给结论，把背景移到下一段。', true);
    } else add('首段回答', '首段约 ' + length + ' 字。对照主问句，确认首句点明了结论。');

    if (!shortPost || headings) {
      add('小标题', headings ? '有 ' + headings + ' 个小标题。检查每一节是否只讲一个问题。' :
        '用“## 小标题”分节，每节围绕一个问题展开。', !headings);
    }
    if (questions > answers) {
      add('问答', '有 ' + (questions - answers) + ' 个问句后未见答文。请补上能单独读懂的回答。', true);
    } else if (questions) add('问答', '有 ' + answers + ' 个问句后接正文。逐一核对答案是否切题。');
    else if (!shortPost) add('问答', '把读者的追问写成“### …？”或“问：…”，下一段直接作答。', true);

    add('来源线索', evidence ? '发现网址或来源文字。请对照原文逐项核对数字、日期和适用范围。' :
      '在关键主张旁写明来源名称、日期和页码，方便读者核对。', !evidence);
    if (!placeholders) add('占位提示', '未发现常见占位符。');

    if (min || max) {
      const target = min && max ? min + '–' + max : min ? '至少 ' + min : '至多 ' + max;
      const advice = chars < min ? '还差 ' + (min - chars) + ' 字，可补充有依据的例子。' :
        max && chars > max ? '超出 ' + (chars - max) + ' 字，可删减重复段落。' : '篇幅在建议范围内。';
      add('平台篇幅', '建议 ' + target + ' 字。' + advice, chars < min || (max && chars > max));
    }
    if (platform?.links === 'none') {
      add('外链', urls.length ? '请移除 ' + urls.length + ' 处网址，保留来源名称和日期。' :
        '当前配置不允许添加网址。', urls.length > 0);
    } else if (platform?.links === 'internal') {
      const other = urls.filter(url => !url.toLowerCase().startsWith('https://mp.weixin.qq.com/')).length;
      add('外链', (other ? '请移除 ' + other + ' 处外部网址。' : '') + '当前配置仅保留 https://mp.weixin.qq.com/ 下的链接。', other > 0);
    } else if (platform?.links === 'limited' && urls.length) add('外链', '有 ' + urls.length + ' 处网址。按平台要求精简链接。');
    else if (platform?.links === 'sources' && urls.length) add('外链', '有 ' + urls.length + ' 处网址。请确认每条都指向引用来源。');

    const hint = placeholders ? placeholders + ' 处待替换' : !chars ? '输入正文后自动更新' :
      max && chars > max ? '超出 ' + (chars - max) + ' 字' : length ? '首段约 ' + length + ' 字' : '待补首段';
    return '<details class="cs-guidance cs-editor-checks"' + (open ? ' open' : '') +
      '><summary>写作自检 · 约 ' + chars + ' 字 <span>· ' + hint + '</span></summary><dl>' +
      rows.join('') + '</dl><p>本地按文本特征提示，字数含 Markdown 标记。事实和来源需人工核对。</p></details>';
  }

  window.GeoEditorChecks = {render};
})();
