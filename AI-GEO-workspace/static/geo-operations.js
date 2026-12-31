(() => {
  const root = document.getElementById('operations');
  if (!root) return;
  const E = esc;
  const keys = {draft:'写作中',review:'待审核',ready:'待分发',published:'已发完'};
  const rate = (n,total) => total ? (100*n/total).toFixed(1).replace(/\.0$/,'')+'%' : '—';
  const num = n => n.toLocaleString('zh-CN');
  let report, ticket = 0, days = 30, page = 0, tab = '', search = '', pipelineFilter = '';
  let researchSummary = null;
  const size = 5;
  const isSource = () => location.hash==='#sources';
  const button = (action,text,primary=false,index='') =>
    '<button type="button" class="btn small'+(primary?' primary':'')+'" data-go="'+action+'" data-index="'+index+'">'+text+'</button>';
  const labelDate = value => {
    const stamp = Date.parse(value);
    return Number.isFinite(stamp) ? new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(stamp) : '';
  };
  const read = id => '<button class="go-link" type="button" data-task="'+E(id)+'">查看回答</button>';
  const entry = (label,value,note,style='') => '<div class="go-stat '+style+'"><span>'+label+'</span><strong>'+value+'</strong><small>'+note+'</small></div>';
  root.innerHTML = '<div class="page-heading"><div><h1>GEO 运营</h1><p class="muted" data-go-period>从读者的问题出发，补齐可核实的品牌内容。</p></div>' +
    '<div class="actions"><select aria-label="观测时间" data-go-days>'+[1,7,30,90].map(n=>'<option value="'+n+'"'+(days===n?' selected':'')+'>'+(n===1?'今天':'近 '+n+' 天')+'</option>').join('')+
    '</select>'+button('refresh','刷新')+button('copy','复制运营简报',true)+'</div></div>' +
    '<p class="go-message" role="status"></p><div data-go-body></div>';
  const body = root.querySelector('[data-go-body]');
  const message = text => root.querySelector('.go-message').textContent = text;
  function render() {
    const s=report.signals, pub=report.publication;
    root.querySelector('[data-go-period]').textContent=(report.brand || '当前项目')+'  ·  '+s.start_date+' 至 '+s.end_date+'  ·  北京时间';
    const sources=isSource();
    const title=sources?'来源分析':'GEO 运营';
    root.setAttribute('aria-label',title);
    root.querySelector('h1').textContent=title;
    root.querySelector('[data-go="copy"]').textContent=sources?'复制来源简报':tab==='research'?'复制选题简报':'复制运营简报';
    const labels = {research:'选题机会',opportunities:'复测清单',directed:'核查清单',guide:'写作指南',publication:'发布复盘'};
    const tabs=sources?'':'<div class="go-tabs" role="group" aria-label="运营视图">'+Object.entries(labels).map(([id,label])=>
      '<button type="button" data-go="tab" data-index="'+id+'" aria-pressed="'+(tab===id)+'">'+label+'</button>').join('')+'</div>';
    researchSummary=null;
    if (sources || tab==='research') {
      body.innerHTML=tabs+'<div data-go-research></div>';
      if (!report.research) {
        body.innerHTML+='<p>请重启本地后台，再刷新以查看选题与来源分析。</p>';
        return;
      }
      researchSummary=window.GeoResearch.mount(body.querySelector('[data-go-research]'),report,sources,entry);
      return;
    }
    body.innerHTML=tabs+'<section class="go-stats" aria-label="观测期表现">'+
      entry('自然提及率',rate(s.mentions,s.natural),s.natural?num(s.mentions)+' / '+num(s.natural)+' 条自然回答':'暂无自然样本','go-accent')+
      entry('出现官网链接',num(s.official_links),'按自然回答计数')+
      entry('登记发布',num(pub.published),'按发布平台分别计数')+
      entry('原文链接出现',num(pub.linked),'已核对的网页回答','go-positive')+
      '</section><div class="go-layout"><article class="go-board">'+
      '<div class="go-content"></div></article><div class="go-side"></div></div>'+
      '<details class="go-notes"><summary>这些数字怎么计算</summary><p>自然提及率 = 出现品牌名的自然回答数 ÷ 已核对的自然回答数。只统计消费端网页，排除指名提问（含已配置的竞品）、指定来源、资料研读和连续会话。官网链接按当前项目域名匹配。</p>'+
      '<p>内容机会来自本项目的监测样本，同一问题合并统计。样本数仅代表监测次数。链接出现只说明回答里出现了登记过的文章网址，不能据此判断推荐、收录或因果关系。</p></details>';
    renderSide();
    views();
  }
  function renderSide() {
    const rows = Object.entries(report.pipeline);
    const count = rows.reduce((n,[,v])=>n+v.count,0);
    const selected = report.pipeline[pipelineFilter];
    const pending = selected ? selected.items : ['review','ready','draft'].flatMap(key=>report.pipeline[key].items).slice(0,3);
    const next = !report.has_facts ? ['补充品牌事实','先录入一条有来源的公开事实，写稿和审核时都能用。','facts','填写事实库'] :
      !pipelineFilter && pending.length ? ['继续处理稿件','优先核对原始出处和适用条件，再登记各平台发布链接。','resume','打开稿件'] :
      ['准备下一篇','选择一个读者会问的问题，确定文章结构和证据来源。','new','新建文章'];
    root.querySelector('.go-side').innerHTML='<section class="go-next"><div class="go-eyebrow"><span></span>建议下一步</div><h2>'+next[0]+'</h2><p>'+next[1]+'</p>'+button(next[2],next[3]+' →')+'</section>'+
      '<section class="go-pipeline"><div class="go-between"><h2>稿件进度</h2><a href="#content">工作室 ↗</a></div><p>全部时间 · 共 '+count+' 篇</p>'+
      '<div class="go-pipe-states">'+rows.map(([key,row])=>'<button type="button" data-go="pipeline" data-index="'+key+'" aria-pressed="'+(pipelineFilter===key)+'"><strong>'+row.count+'</strong>'+keys[key]+'</button>').join('')+'</div>'+
      (pending.length ? pending.map((item,i)=>'<button class="go-resume" type="button" data-go="resume" data-index="'+i+'">'+E(item.title)+' <span>→</span></button>').join('') :
        '<p>'+(selected?'此进度暂无稿件。':count?'所有稿件均已登记发布。':'还没有稿件，可以从写作指南开始。')+'</p>')+
      '<div class="go-between go-tools">'+button('facts','品牌事实库')+button('new','＋ 新建文章')+'</div></section>';
  }
  function views() {
    const panel = root.querySelector('.go-content');
    if (tab==='guide') {
      panel.innerHTML='<div class="go-intro"><h2>这篇文章，读者看完能做什么？</h2><p>选一种写法生成简报，保存前可以调整主问句和发布平台。</p></div>'+
        '<div class="go-guide">'+window.GeoWriting.guide(report).map((row,i)=>
          '<button type="button" data-go="topic" data-index="'+i+'"><span>'+row.name+' <b>↗</b></span><strong>'+E(row.title)+'</strong><small>准备材料 · '+E(row.evidence)+'</small></button>').join('')+'</div>';
      return;
    }
    if (tab==='publication') {
      publicationView(panel);
      return;
    }
    const natural = tab==='opportunities';
    panel.innerHTML='<div class="go-intro"><div class="go-between"><h2>'+(natural?'值得补写的问题':'需要核实的问题')+'</h2>'+
      '<input type="search" data-go-search aria-label="筛选当前问题" placeholder="筛选问题或平台" value="'+E(search)+'"></div>'+
      '<p>'+(natural?'未指名品牌的独立提问。先看哪些回答没提到品牌，或缺少官网链接。':'来自指名提问和渠道核查，适合补充公开资料与常见问答。单独统计。')+'<br>共 '+(natural?report.signals.natural:report.signals.directed_samples)+' 条已核对回答，发现 '+(natural?report.signals.opportunity_count:report.signals.directed_count)+' 个问题可补充内容。</p></div>'+
      '<div class="go-rows"></div>';
    showRows();
  }
  function showRows() {
    const natural = tab==='opportunities';
    const rows=report.signals[tab].map((item,i)=>({item,i})).filter(({item})=>
      [item.keyword,...item.platforms].join(' ').toLowerCase().includes(search.trim().toLowerCase()));
    const view = root.querySelector('.go-rows');
    if (!rows.length) {
      view.innerHTML='<div class="go-empty"><h3>'+(search?'没有匹配的问题':'这段时间没有可列出的内容缺口')+'</h3><p>'+
        (search?'换个关键词试试。':'可以扩大时间范围，或从写作指南中选择一篇实用内容。')+'</p>'+
        (search?button('clear','清空筛选'):button('tab','查看写作指南',false,'guide'))+'</div>';
      return;
    }
    view.innerHTML = rows.slice(page*size,page*size+size).map(({item,i})=>
      '<div class="go-row"><div class="go-row-body"><div class="go-caption"><span>'+E(item.reason)+'</span>'+E(item.platforms.join('、'))+'</div>'+
      '<h3>'+E(item.keyword)+'</h3><div class="go-meta">样本 '+item.samples+' 条　品牌提及 '+item.mentions+' 条　官网链接 '+item.official_links+' 条</div></div>'+
      '<div class="go-row-actions">'+button('topic',item.article_id?'继续写稿':'转为选题',!item.article_id,i)+read(item.task_id)+(natural?'<button type="button" class="go-link" data-go="recheck" data-index="'+i+'">复测草稿</button>':'')+'</div></div>').join('')+pager(rows.length);
  }
  function pager(n) {
    const pages = Math.ceil(n/size);
    const current = pages<=2 ? page+1 : '<input type="number" aria-label="跳转页码" data-go-page min="1" max="'+pages+'" value="'+(page+1)+'">';
    return '<div class="go-pager"><span>共 '+n+' 项 · 第 '+current+' / '+pages+' 页</span><div>'+
      '<button class="btn small" data-go="prev" type="button"'+(page===0?' disabled':'')+'>上一页</button>'+
      '<button class="btn small" data-go="next" type="button"'+(page+1>=pages?' disabled':'')+'>下一页</button></div></div>';
  }
  function normalizePublication(p) {
    const seen = new Set();
    const items = [];
    for (const row of [...p.followups,...p.posts]) {
      const key=row.article_id+':'+row.platform;
      if (seen.has(key)) continue;
      seen.add(key);
      items.push({...row,id:row.article_id,planned:!row.published_at});
    }
    return {published:p.window_published, recorded:p.window_with_metrics, linked:p.linked_answers,
      total:p.published, pending:p.pending, due:p.due, missing:p.missing_metrics, items};
  }
  function publicationView(panel) {
    const p=report.publication;
    let html='<div class="go-intro"><div class="go-between"><h2>发布与跟进</h2><a href="#content">打开工作室 ↗</a></div>'+
      '<p>全部时间 · 已发布 '+p.total+' 篇次，待补数据 '+p.missing+' 篇次。待发布排期 '+p.pending+' 项，其中今天或更早 '+p.due+' 项。</p>'+
      '<p>最多列出 12 项跟进和最近 20 条发布记录。链接观察按所选时段统计，排除发布前和问题中已有该链接的回答。</p></div>';
    const names={impressions:'展现',reads:'阅读',likes:'点赞',saves:'收藏',comments:'评论',followers:'涨粉'};
    html+=p.items.slice(page*size,page*size+size).map((row,j)=>{
      const meta=Object.entries(row.metrics||{}).filter(([k])=>Object.hasOwn(names,k)).map(([k,v])=>names[k]+' '+num(v));
      const tag={due:'待确认发布',metrics:'待补数据',scheduled:'已排期',published:'已发布'}[row.reason];
      const date=labelDate(row.published_at||row.publish_at);
      return '<div class="go-row"><div class="go-row-body"><div class="go-caption"><span>'+E(tag)+'</span>'+E(report.platforms[row.platform]||row.platform)+' · '+E(date)+'</div>'+
        '<h3>'+E(row.title)+'</h3><div class="go-meta">'+(row.planned?'排期只作提醒，请到对应平台确认。':(meta.length?meta.join('　')+'　':'')+'原文链接出现在 '+row.link_hits+' 条回答中')+
        '</div></div><div class="go-row-actions">'+button('post',row.planned?'登记链接':row.has_metrics?'查看复盘':'补录数据',false,page*size+j)+
        (row.task_id?read(row.task_id):'')+'</div></div>';
    }).join('');
    panel.innerHTML=html+(p.items.length?pager(p.items.length):
      '<div class="go-empty"><h3>还没有排期或发布记录</h3><p>稿件通过审核后，在分发环节登记发布网址和时间，再回到这里观察。</p>'+button('new','新建文章',true)+'</div>');
  }
  async function loadReport() {
    const request=++ticket;
    const route=location.hash;
    const valid=()=>request===ticket && location.hash===route && !window.WorkspaceProjects?.state.stale;
    root.querySelector('h1').textContent=isSource()?'来源分析':'GEO 运营';
    if (root.dataset.route!==route) {
      body.replaceChildren();
      root.dataset.route=route;
      root.querySelector('[data-go-period]').textContent='正在读取网页回答';
    }
    const copy = root.querySelector('[data-go="copy"]');
    copy.disabled=true;
    message('正在汇总当前项目…');
    body.setAttribute('aria-busy','true');
    body.inert=true;
    try {
      await window.WorkspaceProjects.ensureReady();
      const result=await api('/api/content-studio/operations?days='+days);
      if (!valid()) return;
      report = result;
      report.publication = normalizePublication(result.publication);
      if (!tab) tab=report.research?'research':'opportunities';
      page=0; search='';
      render();
      copy.disabled=false;
      message('');
    } catch (error) {
      if (!valid()) return;
      report=null;
      body.replaceChildren();
      root.querySelector('[data-go-period]').textContent='无法读取运营数据';
      message(error.status===404?'当前后台尚未升级，请重启本地服务后刷新。':error.message);
    } finally {
      if (valid()) { body.removeAttribute('aria-busy'); body.inert=false; }
    }
  }

  function brief() {
    const s=report.signals, p=report.publication, flow=report.pipeline;
    return [
      (report.brand||'当前项目')+' · GEO 运营（'+s.start_date+' 至 '+s.end_date+'）',
      '（1）已核对网页回答 '+s.reviewed+' 条，'+(s.natural?'自然样本 '+s.natural+' 条，品牌提及 '+s.mentions+' 条（'+rate(s.mentions,s.natural)+'），出现官网链接 '+s.official_links+' 条。':'暂无自然样本。'),
      '（2）本期登记发布 '+p.published+' 篇次，已记录平台表现 '+p.recorded+' 篇次。'+(p.linked?'有 '+p.linked+' 条回答出现已登记的原文链接。':'未观察到已登记的原文链接。'),
      '（3）当前写作中 '+flow.draft.count+' 篇，待审核 '+flow.review.count+' 篇，待分发 '+flow.ready.count+' 篇。'+
        (s.opportunities.length?'建议补写「'+s.opportunities[0].keyword+'」。':''),
    ].join('\n');
  }
  function recheck(item) {
    const plans=window.PlatformPlans;
    if (!plans || !data || plans.busy() || plans.hasPending()) return toast('请先处理已有提交，稍后再试。');
    if (plans.items().length || document.querySelector('#batch-keywords').value.trim() ||
        document.querySelector('#conversation-mode').value!=='fresh' ||
        document.querySelector('input[name=mode]:checked')?.value!=='visibility') {
      toast('已保留当前任务草稿和会话设置，请先在任务页处理，再添加复测。');
      return;
    }
    if (!plans.names[item.platform] || !item.keyword.trim()) return toast('未找到原平台或问题。');
    document.querySelector('#plan-goal').value='discovery';
    plans.add({platform:item.platform, text:item.keyword, goal:'discovery', reason:'复测已核对的自然发现问题'});
    toast('已添加到原平台草稿。核对并确认后才会发送。');
  }
  root.addEventListener('click',async event=>{
    const b=event.target.closest('[data-go]');
    if (!b) return;
    const action=b.dataset.go, i=b.dataset.index || "0";
    try {
      if(action==='refresh') return loadReport();
      if(!report) return;
      window.WorkspaceProjects.assertCurrent();
      if(action==='copy') {
        const text=researchSummary ? researchSummary() : brief();
        try { await navigator.clipboard.writeText(text); toast('已复制'+b.textContent.slice(2)); }
        catch {
          showModal(b.textContent,'<textarea rows="9" readonly id="go-copy-text">'+E(text)+'</textarea>');
          document.getElementById('go-copy-text').select();
        }
      }
      if(action==='tab' && tab!==i) {tab=i;page=0;search='';render();}
      if(action==='clear'){page=0;search='';views();root.querySelector('[data-go-search]')?.focus();}
      if(action==='pipeline'){pipelineFilter=pipelineFilter===i?'':i;renderSide();}
      if(action==='next'||action==='prev'){
        page+=action==='next'?1:-1;
        views();root.querySelector('.go-board').scrollIntoView({block:'nearest'});
      }
      if(action==='facts') window.WorkspaceContent.open({facts:true});
      if(action==='new') window.WorkspaceContent.open({create:{}});
      if(action==='resume') {
        const list = pipelineFilter ? report.pipeline[pipelineFilter].items : ['review','ready','draft'].flatMap(k=>report.pipeline[k].items);
        window.WorkspaceContent.open({articleId:list[Number(i)].id});
      }
      if(action==='topic'){
        const item=(tab==='guide'?window.GeoWriting.guide(report):report.signals[tab])[i];
        if (item.article_id) return window.WorkspaceContent.open({articleId:item.article_id});
        window.WorkspaceContent.open({create:window.GeoWriting.brief(item,report)});
      }
      if(action==='recheck') recheck(report.signals.opportunities[i]);
      if(action==='post'){
        const row=report.publication.items[i];
        window.WorkspaceContent.open({articleId:row.id,step:row.planned?'publish':'retro',platform:row.platform});
      }
    } catch(error) {toast(error.message);}
  });
  root.addEventListener('change',event=>{
    const jump=event.target;
    if(!jump.matches('[data-go-page]'))return;
    if (!jump.value || !jump.validity.valid) {jump.value=page+1;return;}
    const index=jump.valueAsNumber-1;
    if(index!==page){
      page=index;
      views();
      root.querySelector('.go-board').scrollIntoView({block:'nearest'});
    }
  });
  root.addEventListener('keydown',event=>{
    if (event.key==='Enter' && event.target.matches('[data-go-page]')) event.target.blur();
  });
  root.addEventListener('input',event=>{
    if(event.target.matches('[data-go-search]')) {search=event.target.value;page=0;showRows();}
  });
  root.querySelector('[data-go-days]').onchange=event=>{days=Number(event.target.value);loadReport();};
  const prior=window.onWorkspaceView;
  window.onWorkspaceView=name=>{prior?.(name);if(name==='operations'||name==='sources') loadReport();};
  window.addEventListener('workspace-project-changed',()=>{ticket++;report=null;researchSummary=null;body.replaceChildren();});
  if(location.hash==='#operations'||isSource())loadReport();
})();
