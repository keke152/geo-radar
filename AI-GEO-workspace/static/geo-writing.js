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
  function guide(profile) {
    const brand=clean(profile.brand_name || profile.brand,60)||'这个品牌';
    const category=clean(profile.business,36)||'这类产品';
    return formats.map(item=>({...item,title:item.title(brand,category),query:item.question(brand,category)}));
  }
  function match(query, profile) {
    const index=[/品牌关系|运营|全称|品牌介绍|哪家企业|哪家公司|主体/,/怎么选|哪个好|比较|区别|推荐|哪款/,/价格|单价|多少钱|规格|费用|优惠|渠道价/,/怎么用|使用|注意|保存|说明书|食用|用法|储存|保养|清洁|维护|怎么吃|能不能吃|可以吃|适用|用量|注意事项|有什么风险|禁忌/,/案例|体验|经历|用过|反馈/,/合作|经销|批发|代理|门店|加盟|招商/].findIndex(pattern=>pattern.test(query));
    return guide(profile)[index<0 ? 1 : index];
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
  function outline(article,profile) {
    const q=clean(article.query||article.title,240);
    const plan=guide(profile).find(angle=>(article.brief || '').split('\n').some(line=>line.startsWith('写法：'+angle.name+'。'))) || match(q,profile);
    const sections=plan.outline.map((heading,i)=>'## '+heading+'\n\n{{'+[
      '用一个具体场景解释读者面对的选择。','写清可复核的步骤，紧跟来源名称和日期。','交代边界和例外，说明如何进一步核实。'
    ][i]+'}}');
    return ['# '+clean(article.title,160),'{{直接回答「'+q+'」，说明适用对象和条件。}}',...sections,
      '## 常见问题\n\n### '+q+'\n\n{{给出能独立阅读的简短答案。}}',
      '## 参考来源\n\n- {{'+plan.evidence+'，填写可核实的原文和日期。}}'].join('\n\n');
  }
  window.GeoWriting={guide,brief,outline};
})();
