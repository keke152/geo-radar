(() => {
  const E = esc;
  const n = value => value.toLocaleString('zh-CN');
  const rate = (part, total) => total ? (100 * part / total).toFixed(1).replace(/\.0$/, '') + '%' : '—';
  const count = (rows, test) => rows.filter(test).length;
  const scopes = {all:'全部问法', natural:'自然发现', directed:'指名与核查'};
  const issues = {
    all:['全部回答', () => true, '直接回应读者的核心问题，区分可查事实与个人经验。'],
    company:['提品牌，未提企业', r => r.brand && !r.company, '查找证明企业与品牌关系的材料，写明企业名称、角色与责任范围。'],
    full:['提品牌，缺企业全称', r => r.brand && !r.full, '用公开登记或授权文件核对企业法定全称，说明相关主体各自的职责。'],
    brand:['未提品牌', r => !r.brand, '从使用场景和选择依据出发，只在有资料支持时引入品牌案例。'],
    rival:['竞品出现，本品牌缺席', r => !r.brand && r.rivals.length, '按同一标准查证产品差异，说明适用条件，不作无依据的优劣判断。'],
    official:['未见官网链接', (r,d) => !r.domains.includes(d.official), '核实官网是否有可访问的原始说明，列出标题、发布日期与查找路径。'],
    empty:['未见独立链接', r => !r.domains.length, '补充原始文件的发布方、日期与查询方式，注明缺少依据的部分。'],
  };
  const options = (items, current) => Object.entries(items).map(([id,label]) =>
    `<option value="${E(id)}"${id===current?' selected':''}>${E(label)}</option>`).join('');
  function groupsFor(rows, sources) {
    const groups = new Map();
    for (const row of rows) {
      const keys = sources ? row.domains : [row.theme];
      for (const key of keys) {
        if (!groups.has(key)) groups.set(key, {key, items:[]});
        groups.get(key).items.push(row);
      }
    }
    return Array.from(groups.values()).sort((a,b) => b.items.length - a.items.length || a.key.localeCompare(b.key,'zh'));
  }
  function distinct(rows) {
    const seen = new Map();
    for (const row of rows) {
      const key = row.query.replace(/[\s?？。！!]+/gu,'').toLowerCase();
      if (key && !seen.has(key)) seen.set(key,row);
    }
    return Array.from(seen.values());
  }
  function mount(root, report, sources, stat) {
    const data = report.research;
    const rows = data.rows;
    const totalHosts = new Set();
    for (const row of rows) {
      row.theme = window.GeoWriting.theme(row.query);
      row.domains.forEach(host=>totalHosts.add(host));
    }
    const allowed = {all:true,company:data.has_company&&data.has_brand,full:data.has_full&&data.has_brand,
      brand:data.has_brand,rival:data.has_brand&&data.competitors.length,official:!!data.official,empty:!sources};
    const labels = Object.fromEntries(Object.keys(issues).filter(key=>allowed[key]).map(key=>[key,issues[key][0]]));
    const state = {platform:'all', scope:'all', issue:'all',
      search:'', page:0, index:0, detail:0};
    const find = sel => root.querySelector(sel);
    const limit = 7, detailLimit = 4;
    let filtered, groups, focused, denominator, picked;
    root.innerHTML = `<section class="gr-filter" aria-label="分析筛选">
      <div class="gr-switch" role="group" aria-label="问法">${Object.entries(scopes).map(([id,text])=>
        `<button type="button" data-scope="${id}" aria-pressed="${id===state.scope}">${text}</button>`).join('')}</div>
      <select data-gr-platform aria-label="观测平台">${options({all:'全部平台',...data.platforms},state.platform)}</select>
      <select data-gr-issue aria-label="筛选内容缺口">${options(labels,state.issue)}</select>
      <input type="search" data-gr-search aria-label="搜索分析结果" maxlength="120" placeholder="${sources?'搜索域名或问题':'搜索主题或问题'}">
      </section><section class="go-stats" aria-label="当前筛选数据"></section>
      <div class="gr-note" role="status"></div>
      <div class="gr-grid"><section class="gr-list" aria-label="按回答数排序"></section>
      <section class="gr-detail" aria-label="关联问题"></section></div>
      <details class="go-notes"><summary>统计口径与使用说明</summary>
        <p>仅含当前项目已核对的独立网页回答，按北京时间和发送时间筛选，未记录发送时间时按创建时间。排除资料研读和连续对话。自然发现另排除指名、来源核查及提问中出现已配置竞品的记录。企业简称与品牌名或品牌别名重名时，只计品牌。企业全称单独匹配。</p>
        <p>主题按问题关键词归类，每条回答计入一个主题。每条回答内同一域名只计一次，去掉 www 前缀，排除提问里已有的相同网址。域名占比以筛选后含链接回答为分母，可多选命中。仅分析回答正文中可识别的网址，不推断来源页内容、真实引用或推荐。</p>
        <p>列表按回答数排序，样本量不代表市场搜索量。选择原问题生成可编辑简报，创建前可修改主问句、目标平台和写作方向。</p>
      </details>`;
    const panel = find('.gr-detail');
    const list = find('.gr-list');
    const range = report.signals.start_date+' 至 '+report.signals.end_date;
    const context = () => [range,data.platforms[state.platform]||'全部平台',scopes[state.scope],labels[state.issue],
      state.search && '搜索「'+state.search+'」'].filter(Boolean).join(' · ');

    function update() {
      const query = state.search.toLowerCase();
      const inScope = rows.filter(row => (state.platform==='all' || row.platform===state.platform) &&
        (state.scope==='all' || row.natural===(state.scope==='natural')));
      filtered = inScope.filter(row => issues[state.issue][1](row,data) &&
        (!query || [row.query,row.theme,...row.rivals,...(sources?row.domains:[])].some(v=>v.toLowerCase().includes(query))));
      groups = groupsFor(filtered,sources);
      if (sources && query) {
        groups = groups.filter(g=>g.key.includes(query) || g.items.some(row=>
          [row.query,row.theme,...row.rivals].some(v=>v.toLowerCase().includes(query))));
      }
      const linked = count(filtered,r=>r.domains.length);
      denominator = sources ? linked : filtered.length;
      const mentions = count(filtered,r=>r.brand);
      const full = count(filtered,r=>r.full);
      const company = count(filtered,r=>r.company);
      const official = count(filtered,r=>r.domains.includes(data.official));
      find('.go-stats').innerHTML =
        stat('已核对网页回答',n(filtered.length),'含自然发现 '+n(count(filtered,r=>r.natural))+' 条','go-accent') +
        (sources ?
          stat('含链接回答',n(linked),'占当前筛选 '+rate(linked,filtered.length)) +
          stat('来源域名',n(groups.length),'同一回答按域名去重') +
          stat('出现官网',data.official?n(official):'—',data.official?'按项目域名匹配':'请在设置填写官网','go-positive') :
          stat('提及品牌',data.has_brand?n(mentions):'—',data.has_brand?'占当前筛选 '+rate(mentions,filtered.length):'未设置品牌') +
          stat('提及企业',data.has_company?n(company):'—',data.has_full?'含全称 '+n(full)+' 条':'按已设置名称匹配') +
          stat('含链接回答',n(linked),'占当前筛选 '+rate(linked,filtered.length),'go-positive'));
      const note = find('.gr-note');
      const gaps = count(filtered,issues.company[1]);
      note.innerHTML = data.conflict ? '竞品名称有重合，请在「统计 → 提及对比」检查设置。' :
        sources ? '仅统计回答正文中的网址，已排除问题自带的相同网址。链接出现不代表平台确认引用。' :
        state.issue==='all' && allowed.company && gaps ?
          '<span>有 <b>'+n(gaps)+'</b> 条回答提到品牌，未提到企业。</span><button type="button" class="go-link" data-gr-gap>查看相关选题 →</button>' +
            (!count(filtered,r=>r.natural)?'<span>暂无自然发现样本。</span>':'') :
          state.issue!=='all' ? '<span>'+E(labels[state.issue])+'</span><button type="button" class="go-link" data-gr-all>查看全部回答 →</button>' :
          !count(filtered,r=>r.natural) && filtered.length ? '当前没有自然发现样本，指名与核查的结果请单独解读。' : '';
      state.page=0;
      showList();
      choose(0);
    }
    function pager(total,size,index,target) {
      if (total<=size) return '';
      const pages = Math.ceil(total/size);
      return `<div class="gr-pager"><span>第 <input type="number" min="1" max="${pages}" value="${index+1}"
          aria-label="${target==='gr-list-page'?'列表':'回答'}页码" data-gr-jump="${target}"> / ${pages} 页</span>
        <button type="button" class="btn small" data-${target}="${index-1}" ${index?'':'disabled'}>上一页</button>
        <button type="button" class="btn small" data-${target}="${index+1}" ${index+1>=pages?'disabled':''}>下一页</button></div>`;
    }
    function showList() {
      const start = state.page*limit;
      const bars = groups.slice(start,start+limit).map(({key,items},offset)=>{
        const first = items.length / (sources ? denominator : groups[0].items.length);
        const meta = sources ? rate(items.length,denominator) : new Set(items.map(r=>r.platform)).size+' 个平台';
        return `<button type="button" class="gr-bar" data-gr-index="${start+offset}" aria-pressed="false">
          <span class="gr-name">${E(key)}${sources&&key===data.official?'<em>官网</em>':''}</span>
          <strong>${n(items.length)}</strong><span class="gr-track"><i style="width:${Math.max(.8,first*100)}%"></i></span>
          <small>${meta}</small></button>`;
      }).join('');
      list.innerHTML = `<div class="gr-title"><h2>${sources?'回答中的域名':'选题方向'}</h2><small>${groups.length} 项 · 按回答数</small></div>
        <p>${sources?'占比按含链接的回答计算，同一回答可有多个域名。':'按问句中的关键词归类，点击查看问题。'}</p>
        ${bars || '<p class="gr-none">当前条件下暂无'+(sources?'可统计的域名':'问题')+'。</p>'}
        ${pager(groups.length,limit,state.page,'gr-list-page')}`;
    }
    function choose(i) {
      state.index=i;
      state.detail=0;
      list.querySelectorAll('[data-gr-index]').forEach(button=>button.setAttribute('aria-pressed',Number(button.dataset.grIndex)===i));
      focused=groups[i];
      picked=new Map();
      if (focused) {
        // Prefer different platforms for the initial brief. Always let the editor change the selection.
        const candidates = distinct(focused.items).filter(r=>!r.article);
        const platforms = new Set();
        for (const row of candidates) {
          if (platforms.has(row.platform)) continue;
          platforms.add(row.platform);
          picked.set(row.query,row);
          if (picked.size===3) break;
        }
        for (const row of candidates) {
          if (picked.size===3) break;
          picked.set(row.query,row);
        }
      }
      showDetail();
    }
    function showDetail() {
      if (!focused) {
        const reason = !rows.length ? '所选时段没有可用于分析的独立网页回答。' :
          state.scope==='natural' && !rows.some(r=>r.natural) ? '所选时段暂无自然样本。指名与核查类问题不会计入自然发现。' :
          sources && !totalHosts.size ? '回答正文中暂无可识别的独立网址。平台的来源卡片可能没有写入正文。' :
          '可以清空条件，或选择其他时间和平台。';
        panel.innerHTML = `<div class="go-empty"><h2>暂无匹配记录</h2><p>${reason}</p>
          <button type="button" class="btn" data-gr-reset>清空筛选</button>
          <a href="#insights" class="btn">查看统计</a></div>`;
        return;
      }
      const {items,key}=focused;
      const start=state.detail*detailLimit;
      const hosts = groupsFor(items,true).slice(0,2).map(g=>E(g.key));
      const platforms = Object.entries(data.platforms).map(([id,name])=>[name,count(items,r=>r.platform===id)])
        .filter(([,total])=>total).sort((a,b)=>b[1]-a[1]);
      const missing = count(items,r=>r.brand && !r.company);
      const meta = [n(items.length)+' 条回答',platforms.length+' 个平台'];
      if (data.has_brand&&data.has_company) meta.push(n(missing)+' 条提品牌未提企业');
      panel.innerHTML = `<div class="gr-title"><h2>${E(key)}</h2>
          <button type="button" class="btn primary" data-gr-create>生成写作简报 →</button></div>
        <p>${meta.join(' · ')}</p>
        <div class="gr-hint">${sources?'平台分布　'+platforms.map(([name,total])=>E(name)+' '+n(total)).join(' · '):
          E(state.issue==='all' ? window.GeoWriting.direction(items[0].query,report) : issues[state.issue][2])}
        ${!sources && hosts.length?'<small>常见域名　'+hosts.join(' · ')+'</small>':''}</div>
        <div class="gr-title gr-choice"><h3 data-gr-selected role="status"></h3>
          <button type="button" data-gr-clear class="go-link">清空选择</button></div>
        <details data-gr-summary><summary>查看已选问题，调整主问句</summary><ol></ol></details>
        ${items.slice(start,start+detailLimit).map((row,j)=>{
          const tags=[data.platforms[row.platform],row.at.slice(5,10),row.natural?'自然':'指名与核查',
            row.full?'企业全称':row.company?'企业简称':row.brand?'提品牌未提企业':'',...row.rivals];
          return `<div class="gr-row"><label><input type="checkbox" data-gr-check="${start+j}" ${row.query?'':'disabled'}>
            <span>${E(row.query||'未记录问题')}<small>${E(tags.filter(Boolean).join(' · '))}</small></span></label>
            <div><button type="button" class="go-link" data-task="${E(row.id)}">查看回答</button>
            ${row.article?`<button type="button" class="go-link" data-gr-open="${start+j}">继续写稿</button>`:''}</div></div>`;
        }).join('')}
        ${pager(items.length,detailLimit,state.detail,'gr-detail-page')}`;
      selection();
    }
    function selection() {
      panel.querySelectorAll('[data-gr-check]').forEach(box=>{
        const row=focused.items[box.dataset.grCheck];
        box.checked=picked.get(row.query)?.id===row.id;
        box.disabled=!row.query || (picked.size>=5 && !picked.has(row.query));
      });
      find('[data-gr-create]').disabled=!picked.size;
      find('[data-gr-selected]').textContent=picked.size ? `已选 ${picked.size} / 5 题 · 首题为主问句` : '选择 1 至 5 个问题写简报';
      find('[data-gr-clear]').hidden=!picked.size;
      find('[data-gr-summary]').hidden=!picked.size;
      find('[data-gr-summary] ol').innerHTML=Array.from(picked.values()).map((r,i)=>
        `<li>${E(r.query)}${i?` <button type="button" class="go-link" data-gr-first="${i}">设为主问句</button>`:''}
          <button type="button" class="go-link" data-gr-remove="${i}">移除</button></li>`).join('');
    }
    function jump(input) {
      const page=Math.min(input.max,Math.max(1,Math.floor(Number(input.value)||1)))-1;
      input.value=page+1;
      if (input.dataset.grJump==='gr-list-page') {
        if(state.page!==page) {state.page=page;showList();choose(page*limit);}
      } else if(state.detail!==page) {state.detail=page;showDetail();}
    }
    root.onkeydown = event => {
      if (event.key==='Enter' && event.target.matches('[data-gr-jump]')) {
        event.preventDefault();
        jump(event.target);
      }
    };
    root.onchange = event => {
      if (event.target.matches('[data-gr-jump]')) return jump(event.target);
      const b=event.target;
      if (b.matches('[data-gr-check]')) {
        const row=focused.items[b.dataset.grCheck];
        if (!b.checked) picked.delete(row.query);
        else if (picked.size<5 || picked.has(row.query)) picked.set(row.query,row);
        selection();
      }
      if (b.matches('[data-gr-platform]')) {state.platform=b.value;update();}
      if (b.matches('[data-gr-issue]')) {state.issue=b.value;update();}
    };
    root.oninput = event => {
      if (!event.target.matches('[data-gr-search]')) return;
      state.search=event.target.value.trim();
      update();
    };
    root.onclick = event => {
      const b=event.target.closest('button');
      if (!b || b.disabled) return;
      try {
        window.WorkspaceProjects.assertCurrent();
        const d=b.dataset;
        if ('grReset' in d || d.scope) {
          if ('grReset' in d) {
            state.search=find('[data-gr-search]').value='';
            state.issue=find('[data-gr-issue]').value='all';
            state.platform=find('[data-gr-platform]').value='all';
          }
          state.scope=d.scope || 'all';
          root.querySelectorAll('[data-scope]').forEach(el=>el.setAttribute('aria-pressed',el.dataset.scope===state.scope));
          update();
        }
        if ('grGap' in d || 'grAll' in d) {
          state.issue=find('[data-gr-issue]').value='grGap' in d?'company':'all';
          update();
        }
        if ('grListPage' in d) {state.page=Number(d.grListPage);showList();choose(state.page*limit);}
        if ('grIndex' in d && Number(d.grIndex)!==state.index) {
          choose(Number(d.grIndex));
          if(panel.offsetTop>list.offsetTop+list.offsetHeight-5) panel.scrollIntoView({block:'start'});
        }
        if ('grDetailPage' in d) {state.detail=Number(d.grDetailPage);showDetail();}
        if ('grClear' in d) {picked.clear();selection();}
        if ('grFirst' in d || 'grRemove' in d) {
          const entries=[...picked];
          const [item]=entries.splice(Number(d.grFirst??d.grRemove),1);
          if ('grFirst' in d) entries.unshift(item);
          picked=new Map(entries);
          selection();
        }
        if ('grOpen' in d) window.WorkspaceContent.open({articleId:focused.items[d.grOpen].article});
        if ('grCreate' in d && picked.size) {
          const seed=window.GeoWriting.researchBrief([...picked.values()],report,context(),issues[state.issue][2]);
          window.WorkspaceContent.open({create:seed});
        }
      } catch(error) {toast(error.message);}
    };
    update();
    return () => [
      (report.brand||'当前项目')+' · '+(sources?'来源分析':'GEO 选题')+'（'+context()+'）',
      '（1）匹配 '+filtered.length+' 条已核对网页回答，其中自然发现 '+count(filtered,r=>r.natural)+' 条，指名与核查 '+count(filtered,r=>!r.natural)+' 条。',
      '（2）'+(groups.length ? (sources?'常见域名':'主要选题')+'按回答数排序，'+groups.slice(0,3).map(g=>g.key+' '+g.items.length+' 条').join('、')+'。':'暂无可列出的'+(sources?'域名':'选题')+'。'),
      '（3）'+(picked.size ? '拟围绕「'+[...picked.keys()][0]+'」'+(picked.size>1?'等 '+picked.size+' 个问题':'')+'整理资料。' :
        sources?'已排除提问中已有的相同网址。链接出现不代表引用。':'核对资料后再选题。')
    ].join('\n');
  }
  window.GeoResearch={mount};
})();
