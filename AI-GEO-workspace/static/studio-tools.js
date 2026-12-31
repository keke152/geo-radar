(() => {
  const E = esc;
  const writing = window.GeoWriting;
  const clean = value => String(value||'').toLowerCase().replace(/[\s·•・*_`？?。！!]/gu,'');
  const day = new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'});
  function templates(workspace) {
    const names = new Map(workspace.platforms.map(item=>[item.id,item.name]));
    return '<div class="st-templates">'+writing.guide(workspace.profile).map((plan,i)=>
      `<button type="button" data-cs-action="template" data-index="${i}">
        <span>${E(plan.name)}<i aria-hidden="true">↗</i></span><strong>${E(plan.title)}</strong>
        <small>${plan.targets.map(id=>E(names.get(id))).join(' · ')}</small>
      </button>`).join('')+'</div>';
  }
  function start(workspace) {
    return `<section class="st-start">
      <div class="st-prompt">
        <div class="st-overline">从读者的问题开始</div>
        <h2>这篇文章要回答什么？</h2>
        <div class="st-inline">
          <input type="text" maxlength="240" data-st-question aria-label="读者问题" placeholder="例如，怎么核对一家店是不是品牌授权的？">
          <button type="button" class="btn primary" data-cs-action="quick">生成写作简报 →</button>
        </div>
        <p>也可以从 <a href="#operations">监测问题</a> 选题，或去 <a href="#sources">来源分析</a> 查找资料线索。</p>
      </div>
      <div class="st-title"><h2>写作模板</h2><small>选择写法，带入结构、所需资料和建议平台</small></div>
      ${templates(workspace)}
    </section>`;
  }
  function available(ref) {
    return ['长期','永久','长期有效'].includes(ref.expires) || ref.expires >= day.format(new Date());
  }
  function referenceList(refs) {
    return `<p>从「品牌事实库」的快速添加表中选取有出处且在有效期内的条目。请核对它是否适用于本文。</p>
      <div class="st-references">${refs.map((item,i)=>available(item)?
        `<div><strong>${E(item.statement)}</strong><small>${E(item.source)} · 有效期至 ${E(item.expires)}</small>
         <button type="button" class="btn small" data-cs-action="cite" data-index="${i}">追加到主稿</button></div>`:'').join('') ||
         '<p>暂无可插入条目。请在事实库中添加一条可公开的事实，填好来源和有效期后保存。</p>'}</div>
      <button class="btn" type="button" data-cs-action="facts">编辑品牌事实库</button>`;
  }
  function missing(article, text) {
    const normalized = clean(text);
    return writing.questions(article).filter(q=>!normalized.includes(clean(q)));
  }
  function coverage(article, text, profile) {
    const body = clean(text.replace(/<!--[\s\S]*?-->/g,'').replace(/\{\{[^{}]*\}\}/g,'')
      .replace(/^#{1,6}\s+.*$/gm,'').replace(/https?:\/\/[^\s<>，。]+/gi,''));
    const names = [profile.brand_name,...(profile.brand_aliases||[])].map(clean).filter(v=>v.length>=2);
    const company = clean(profile.company_name);
    const chips = [];
    if(names.length) chips.push(names.some(v=>body.includes(v))?'正文含品牌名':'正文未见品牌名');
    if(company.length>=2) chips.push(body.includes(company)?'正文含企业全称':'正文未见企业全称');
    const questions = writing.questions(article);
    return `<div class="st-checks">${chips.map(v=>`<span>${v}</span>`).join('')}
      <span>问题原句 ${questions.length-missing(article,text).length} / ${questions.length}</span></div>`;
  }
  function helper(article,stage) {
    const master = stage==='master';
    return `<div class="st-aids">
      <button type="button" class="btn small" data-cs-action="brief">写作简报 · ${writing.questions(article).length} 题</button>
      ${stage==='topics'?'<button type="button" class="btn small" data-cs-action="topic-list">填入选题清单</button>':''}
      ${master?'<button type="button" class="btn small" data-cs-action="references">引用事实库</button>':''}
      ${master?'<button type="button" class="btn small" data-cs-action="faq">补齐问答小标题</button>':''}
    </div>`;
  }
  function brief(article) {
    return `<p>主问句和子问句来自稿件设置。正文检查仅匹配文本，不判断回答质量和事实真伪。</p>
      <ol class="st-questions">${writing.questions(article).map(q=>`<li>${E(q)}</li>`).join('')}</ol>
      <div class="st-brief">${E(article.brief||'还没有写作简报，可在稿件设置中补充写作要求。')}</div>
      <button type="button" class="btn" data-cs-action="edit">编辑稿件设置</button>`;
  }
  function topicList(article, workspace) {
    const names = workspace.platforms.filter(p=>article.platforms.includes(p.id)).map(p=>p.name+' · '+p.structure);
    return ['# '+article.title,'## 读者问题',writing.questions(article).map((q,i)=>`${i+1}. ${q}`).join('\n'),
      '## 写作要求',article.brief||'用可公开的原始资料回答主问句，写清适用范围。','## 平台角度',names.map(v=>'- '+v).join('\n')].join('\n\n');
  }
  window.StudioTools={templates,start,coverage,helper,brief,topicList,referenceList,missing,available};
})();
