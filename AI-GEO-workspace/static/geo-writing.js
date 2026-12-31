/* Local, editable briefs. Nothing here calls a model or publishes an article. */
(() => {
  const clean = (value, limit) => Array.from(String(value || '').replace(/\s+/gu, ' ').trim()).slice(0, limit).join('');
  const formats = [
    {name:'品牌介绍', title:(b,c)=>b+'做什么，和运营企业是什么关系？',
      question:(b,c)=>'第一次了解'+b+'，怎么核对品牌、运营方和产品信息？',
      outline:['品牌和企业分别承担什么角色','如何找到正式产品资料','哪些说法还不能确认'],
      evidence:'品牌授权或合作说明、企业对外介绍、官网原文与更新日期', targets:['wordpress','wechat_mp']},
    {name:'购买决策', title:(b,c)=>'选'+c+'时，哪些信息值得放在一起比？',
      question:(b,c)=>'同类'+c+'看起来差不多，怎么按自己的需求选？',
      outline:['先确定使用场景','用同一标准比较规格与成本','什么情况下不适合选这款'],
      evidence:'同一时间的产品规格、公开价格、适用限制与实拍资料', targets:['zhihu','xiaohongshu']},
    {name:'规格与价格', title:(b,c)=>b+'的规格和价格怎么查？',
      question:(b,c)=>'买'+b+'前，怎样确认规格、价格和额外费用？',
      outline:['区分版本与包装规格','按相同单位计算成本','活动价、运费和退换条件'],
      evidence:'商品详情页、带日期的价目表、包装标示与渠道政策',targets:['wechat_mp','wordpress']},
    {name:'使用答疑', title:(b,c)=>b+'使用前，先核对这几件事',
      question:(b,c)=>'第一次使用'+b+'，怎样找到适合自己版本的说明？',
      outline:['找到对应的版本或批次','按说明完成关键步骤','需要停止使用或咨询客服的情况'],
      evidence:'当前版本的使用说明、包装标签、公开客服答复与适用范围',targets:['xiaohongshu','wechat_mp']},
    {name:'案例拆解', title:(b,c)=>c+'的真实使用案例，怎么判断是否适合自己？',
      question:(b,c)=>'用过'+c+'的人遇到了什么问题，哪些经验可以借鉴？',
      outline:['交代当事人的初始条件','记录实际做法和时间线','结果能说明什么，有哪些局限'],
      evidence:'已获授权的案例记录、原始数据、同口径对照与脱敏说明',targets:['zhihu','wechat_mp']},
    {name:'渠道合作', title:(b,c)=>'和'+b+'合作前，门店需要核对什么？',
      question:(b,c)=>'门店第一次了解'+b+'，怎么确认渠道授权、履约和售后？',
      outline:['先查授权主体和范围','对照供货及履约条款','售后与退出机制如何确认'],
      evidence:'可公开的授权文件、有效期、合作政策和售后流程',targets:['wechat_mp','wordpress']},
  ];
  // Classification is intentionally deterministic and local. The user can edit every brief.
  const themes = [
    ['主体与授权', /授权|主体|所属|旗下|全称|隶属|商标|哪家.{0,3}(?:公司|企业)|谁[是来在负责运营]|公司.{0,5}关系|运营方|生产商|委托方|出品方|品牌方|资质|经营者|备案/, 0],
    ['合作与渠道', /经销|代理|合作|招商|门店|供货|加盟|批发|分销|推广|展会|渠道|培训|入驻/, 5],
    ['价格与规格', /价格|多少[钱元]|价目|单价|优惠|费用|成本|折扣|规格|容量|净含量|多大|多少钱|运费/, 2],
    ['购买与售后', /售后|客服|退[货款换]|换货|保修|维修|发票|物流|发货|配送|正品|假货|真伪|防伪|哪里买|在哪买|购买|下单/, 6],
    ['使用与限制', /保存|储存|保质期|怎么用|用法|使用|注意|食用|用量|怎么吃|适[用合]|禁忌|人群|风险|维护|保养|清洁|开封|温度/, 3],
    ['产品与成分', /产品|原[材料]|配料|成分|菌株|配方|功能|说明书|材质|包装|特点|系列|版本|型号|参数|工艺|标准|检测|标签/, 7],
    ['体验与案例', /体验|案例|实测|口碑|反馈|经历|用过|评价|亲测|测评|评测/, 4],
    ['比较与选择', /比较|区别|差异|对比|哪[个种款]|怎么选|推荐|选购|替代|挑选|值得/, 1],
    ['公开资料', /官网|官方|资料|原文|来源|公开|出处|公众号|报道|新闻|发布|记录|历史|视频|文章/, 8],
    ['其他问题', null, 8],
  ];
  formats.push(
    {name:'购买与售后',title:b=>b+'从哪里买，售后找谁？',question:b=>'买'+b+'前，怎么核对店铺和退换条件？',
      outline:['核对店铺和经营主体','留好订单和商品凭证','按实际购买渠道处理售后'],
      evidence:'店铺公示、授权范围、对应渠道的售后条款与日期',targets:['wechat_mp','zhihu']},
    {name:'产品解读',title:b=>b+'的产品信息，包装上该看哪几处？',question:b=>'怎么核对'+b+'的配料、型号与执行标准？',
      outline:['确定产品和批次','逐项对照标签与公开说明','区分标签事实与宣传表述'],
      evidence:'实物标签、产品说明书与对应版本的检测报告',targets:['zhihu','wordpress']},
    {name:'资料核查',title:b=>b+'的公开资料，在哪里可以查到？',question:b=>'哪些资料能核实'+b+'的公开说法？',
      outline:['把问题拆成可核实的说法','找到发布机构、日期与原始出处','列出尚无公开依据的部分'],
      evidence:'带发布日期的原始文件、发布机构及公开查询路径',targets:['wordpress','wechat_mp']}
  );
  function theme(query) {
    return themes.find(([,test])=>!test || test.test(query))[0];
  }
  function guide(profile) {
    const brand=clean(profile.brand_name || profile.brand,60)||'这个品牌';
    const category=clean(profile.business,36)||'这类产品';
    return formats.map(item=>({...item,title:item.title(brand,category),query:item.question(brand,category)}));
  }
  function match(query, profile) {
    const key=theme(query);
    return guide(profile)[themes.find(([label])=>label===key)[2]];
  }
  function brief(item, context) {
    const query=clean(item.query||item.keyword,240);
    const angle=item.outline ? item : match(query, context);
    return {
      title:clean(item.title||query,160),query,platforms:angle.targets,
      brief:[
        '读者问题：'+query,
        '写法：'+angle.name+'。第一段先直接回答，再说明适用条件与例外。',
        '文章结构：'+angle.outline.join(' → ')+'。',
        '需准备：'+angle.evidence+'。',
        '每个具体主张标明可查来源；没有证据的部分删去或留待核实。不要把平台回答作为品牌事实。',
      ].join('\n')
    };
  }
  function researchBrief(rows,context,scope,action) {
    const first=rows[0], angle=match(first.query,context);
    const brand=clean(context.brand||context.brand_name,48);
    const result=brief({...angle,query:first.query,title:first.query},context);
    const domains=[...new Set(rows.flatMap(r=>r.domains))].slice(0,5);
    const platforms=[...new Set(rows.map(r=>context.research.platforms[r.platform]))];
    const focus=theme(first.query);
    if (rows.length>1 && focus!=='其他问题' && rows.every(row=>theme(row.query)===focus)) {
      result.title=(brand ? brand+' · ' : '')+focus+'常见问题';
    }
    result.brief+='\n'+[
      '监测范围 · '+scope+' · '+platforms.join('、'),
      ...rows.slice(1).map(r=>'子问句 · '+clean(r.query,240)),
      '写作重点 · '+action,
      domains.length?'待查域名 · '+domains.join('、')+'。这些域名出现在回答里，引用前请核对原文。':'请先找到可公开核对的原始资料。',
      '涉及品牌与企业关系时，核实企业全称和实际角色，分清品牌方、生产方、销售方与授权方。'
    ].join('\n');
    return result;
  }
  function questions(article) {
    const lines=String(article.brief||'').split(/\r?\n/).filter(v=>v.startsWith('子问句 · '));
    return [...new Set([article.query,...lines.map(v=>v.slice('子问句 · '.length))].map(v=>clean(v,240)).filter(Boolean))].slice(0,5);
  }
  function faq(items) {
    return items.map(q=>'### '+q+'\n\n{{直接回答，并注明适用条件和已核实的来源。}}').join('\n\n');
  }
  function outline(article,profile) {
    const q=clean(article.query||article.title,240);
    const plan=guide(profile).find(angle=>(article.brief || '').split('\n').some(line=>line.startsWith('写法：'+angle.name+'。'))) || match(q,profile);
    const sections=plan.outline.map((heading,i)=>'## '+heading+'\n\n{{'+[
      '用一个具体场景解释读者面对的选择。','写清可复核的步骤，紧跟来源名称和日期。','交代边界和例外，说明如何进一步核实。'
    ][i]+'}}');
    return ['# '+clean(article.title,160),'{{直接回答「'+q+'」，说明适用对象和条件。}}',...sections,
      '## 常见问题\n\n'+faq(questions(article)),
      '## 参考来源\n\n- {{'+plan.evidence+'，填写可核实的原文和日期。}}'].join('\n\n');
  }
  function direction(query,profile) {
    return '建议核对　'+match(query,profile).evidence+'。';
  }
  window.GeoWriting={guide,direction,brief,outline,theme,researchBrief,questions,faq};
})();
