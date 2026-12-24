"""Local question bank for daily schedule rotation.

Intent IDs describe the question's information need. Keep them stable when
editing the wording so prior tasks still prevent that question from recurring.
"""
from __future__ import annotations

from collections.abc import Iterator


# Each direct question has a canonical ID and the older planner angle names it
# supersedes. Broader phrases with a different meaning stay separate.
PRODUCT_QUESTIONS = {
    'identity': {
        'manufacturer': ('「{subject}」是哪个厂生产的？包装上印的全名是什么？', ('生产方',)),
        'license': ('手上只有「{subject}」的生产许可证编号，怎么核对它和包装上的厂家是不是同一家？', ()),
        'authorization': ('「{subject}」的销售授权一般发给谁？哪里能看到授权范围？', ('授权信息',)),
        'operator': ('「{subject}」的运营方是谁？商品页和包装上分别写的是谁？', ()),
        'brand-owner': ('「{subject}」的商标归谁？同名店铺能说明是同一个品牌吗？', ()),
        'private-label': ('如果「{subject}」有委托生产，包装上能分清谁委托、谁生产吗？', ()),
        'rebrand': ('「{subject}」的公司主体曾经改过名字吗？哪份公开材料能核对新旧名称？', ()),
    },
    'label': {
        'ingredient-list': ('想对一下「{subject}」的配料，有能看清整张配料表的包装照片吗？', ('配料表',)),
        'ingredient-origin': ('「{subject}」如果写了原料产地，是说全部原料，还是指其中某一种？', ('原料来源',)),
        'specs': ('「{subject}」有哪些包装规格？一盒几件，每件多少？', ('包装规格', '常用规格')),
        'packaging-information': ('手边只有「{subject}」的外盒，哪些商品信息能直接从包装上核对？', ('外包装上能看到的信息',)),
        'label-markings': ('「{subject}」的包装上有哪些标识是产品名称的一部分？', ('产品名称和包装上的标识',)),
        'safety-notice': ('「{subject}」包装上有哪些安全提示容易漏看？', ('安全提示',)),
        'inspection-report': ('「{subject}」如果有公开的质量检测资料，能查到样品和检测项目吗？', ('质量检测资料',)),
        'batch-identification': ('「{subject}」的批号在包装什么位置？一盒里的小包装也印这个号吗？', ('生产批次信息',)),
        'has-unit-amount': ('「{subject}」标的用量是按一整盒算，还是按一小包算？', ('单次用量',)),
    },
    'purchase': {
        'entry-choice': ('第一次了解「{subject}」，有没有适合先试试的规格？', ('入门选择',)),
        'price': ('想知道「{subject}」现在多少钱，哪儿有可以核对的公开标价？', ('价格',)),
        'order-minimum': ('买「{subject}」通常能不能按单件下单？如果有起订量，哪里写清了？', ('起订量',)),
        'overlooked-info': ('选「{subject}」时，有哪些容易漏掉却会影响下单的信息？', ('选购时最容易漏看的信息',)),
        'price-history': ('「{subject}」如果涨过价，能找到同一规格以前的标价吗？', ('价格变化',)),
        'ongoing-cost': ('如果经常买「{subject}」，除了单次售价，还要把哪些长期费用算进去？', ('长期花费',)),
        'extra-fee': ('买「{subject}」时，商品标价之外还可能产生哪些费用？', ('额外费用', '费用明细')),
        'same-spec-reorder': ('想按上次的规格回购「{subject}」，订单里哪个编号能避免买到新包装的另一款？', ()),
        'reorder-price': ('同样的「{subject}」回购价和首单价差很多，能查到首单优惠的适用条件吗？', ()),
        'group-order-threshold': ('朋友凑单买「{subject}」，某个人退出后还算达到团购条件吗？', ()),
        'group-return': ('团购买的「{subject}」有一件发错，个人能直接联系卖家，还是得由团长办理？', ()),
        'group-pickup': ('团购的「{subject}」要先送到自提点，在哪里能查取货期限和暂存条件？', ()),
        'split-invoice': ('单位买「{subject}」要走报销，发票能按实际收到的批次开吗？', ()),
        'office-quote': ('单位采购「{subject}」时，报价里怎样分清商品、运输和上门服务？', ()),
        'office-stock': ('单位要分给多个人的「{subject}」一次寄不齐，怎样核对后续发货明细？', ()),
        'gift-receipt': ('想把「{subject}」直接寄给别人，包裹里可以避开显示付款价格吗？', ()),
        'gift-return': ('收到别人赠送的「{subject}」不合适，拿不到付款订单还能换吗？', ()),
        'gift-options': ('买「{subject}」送人时，商品页的礼盒和普通包装差在哪儿？', ()),
        'points-rule': ('用积分换「{subject}」时，取消订单以后会退回积分还是现金？', ()),
        'points-delivery': ('积分换购「{subject}」是全额兑换还是要补运费？可以在哪里确认？', ()),
        'subscription-pause': ('订了定期配送的「{subject}」，要出远门时可以暂停一期吗？', ()),
        'subscription-price': ('定期收「{subject}」期间，卖家改价会影响已经排好的配送吗？', ()),
        'subscription-change': ('「{subject}」选择定期配送后，地址或规格要在什么时候前修改？', ()),
        'bundled-unit-prices': ('「{subject}」几件一起买时，怎么从订单里看出折扣分到了哪几件？', ()),
        'bundled-promo': ('「{subject}」和别的商品凑套餐时，满减、赠品和免运费可以一起用吗？', ()),
        'first-order-refund': ('首次买「{subject}」用了新人券，取消订单后新人资格还保留吗？', ()),
        'presale-deposit': ('预订「{subject}」如果要付定金，从哪儿能找到取消和补付尾款的规则？', ()),
        'trial-size': ('「{subject}」有没有单独出售的试用装？能找到试用装的包装说明吗？', ('试用装',)),
        'less-expensive': ('想找价格低一些的「{subject}」款式，先看哪些规格的实际单价？', ('比较便宜的选项',)),
        'purchase-concerns': ('买「{subject}」之前，大家最常拿不准的几件事是什么？', ('常见购买顾虑', '购买前需要确认的事')),
    },
    'channel': {
        'buying-channels': ('「{subject}」平时在哪些渠道买得到？怎么确认店铺和品牌的关系？', ('购买渠道',)),
        'regional-availability': ('「{subject}」在不同地区的供货方式有区别吗？有没有对外说明？', ('不同地区的供应情况',)),
        'retailer-listing': ('想去实体店看「{subject}」，有没有可以核对的门店名单？', ()),
        'platform-to-shop': ('在一个平台看到「{subject}」的介绍，跳到另一个店下单，怎么核对是否为同一款？', ()),
        'unlisted-seller': ('卖「{subject}」的店找不到品牌授权，消费者可以从哪里核对？', ()),
    },
    'storage': {
        'storage-conditions': ('「{subject}」平时要放在哪儿？包装上的保存条件怎么写？', ('储存条件', '使用环境限制')),
        'shelf-life': ('「{subject}」包装上的保质期从哪一天开始算？', ('保质期',)),
        'open-storage': ('开了封的「{subject}」还要另外密封吗？说明书怎么写的？', ('开封后的保存',)),
        'travel-storage': ('出门带「{subject}」时，可以把小包装拿出来单独带吗？', ('随身携带',)),
        'transport-storage': ('「{subject}」在运输途中要保持什么温度？包装上有没有写防潮要求？', ('运输过程中的要求',)),
    },
    'use': {
        'usage': ('「{subject}」的说明书是怎么写具体用法的？', ('实际用法',)),
        'compatibility': ('「{subject}」能和哪些同类用品搭配？说明书有没有提到限制？', ('使用搭配',)),
        'usage-limit': ('「{subject}」的包装有没有写明哪些情况不适合用？', ('使用限制',)),
        'maintenance': ('用了「{subject}」以后，有哪些清洁或维护步骤是说明书里写明的？', ('日常维护', '使用前后的清理')),
        'usage-timing': ('「{subject}」的用法说明里对使用时段有要求吗？', ('使用时间', '使用时间限制')),
        'first-use': ('第一次拿到「{subject}」，有没有使用前要做的准备？', ('初次使用的准备',)),
        'stop-use': ('如果已经停用一段时间，剩下的「{subject}」该怎么处理？有原包装说明吗？', ('停用时的注意事项',)),
        'audience': ('「{subject}」本来面向什么人？能从商品说明里找到原话吗？', ('适用人群',)),
        'common-situations': ('一般是在什么场景下用到「{subject}」？现有的产品介绍列过例子吗？', ('适用场景',)),
    },
    'variants': {
        'comparison': ('「{subject}」几个规格的主要区别是容量，还是内容也不一样？', ('规格差异', '尺寸或重量')),
        'alternative': ('如果常买的「{subject}」没货，比较类似选择时先对哪些实物信息？', ('可替换的产品',)),
        'bundle': ('「{subject}」组合装里有哪些正装和配件？有没有清楚的装箱清单？', ('配件或组合装',)),
        'old-new': ('「{subject}」的旧版和新版差在哪儿？包装变了，里面的东西也变了吗？', ('新旧版本的区别',)),
        'repackaging': ('我看到两张不同的「{subject}」包装图，怎么判断只是改版，还是不同的型号？', ('外包装变化',)),
    },
    'delivery': {
        'dispatch': ('「{subject}」从发货到收货有没有公开写清楚的配送条件？', ('发货条件',)),
        'arrival-check': ('刚收到「{subject}」，现场要核对哪些项目？', ('到货检查', '到货验收')),
        'restock': ('门店要补货「{subject}」，有没有公开的补货入口和配送周期？', ('补货方式', '补货周期')),
    },
    'service': {
        'returns': ('「{subject}」的退换条件是什么？拆封前后的规则有区别吗？', ('退换规则', '退换货规则')),
        'contact': ('买到的「{subject}」有问题，包装上列了哪些售后联系方式？', ('售后联系方式',)),
        'complaint-handoff': ('用了「{subject}」发现商品有问题，应该先找店家还是生产方？', ('使用后出现问题的处理',)),
        'service-stage': ('购买前咨询和买到「{subject}」之后求助，应该找的是同一家吗？', ('购买和使用阶段的区别',)),
    },
    'evidence': {
        'first-publication': ('「{subject}」最早的公开介绍出自哪儿？能确认发布者和日期吗？', ('公开介绍的发布时间',)),
        'manual-revision': ('「{subject}」的说明书最近什么时候有更新？新旧版上有日期可以核对吗？', ('说明书更新时间',)),
        'claims': ('有人拿「{subject}」的宣传说法做判断，那些说法的最初出处在哪？', ('宣传说法', '公开介绍里的说法')),
        'source': ('找「{subject}」的资料时，有能直接打开的原始出处吗？', ('原文来源',)),
        'correction': ('关于「{subject}」的公开材料出现过更正吗？被改掉的是哪一句？', ('更正说明',)),
        'shop-online-difference': ('门店和商品页对「{subject}」的介绍有出入，该从哪份有日期的资料核对？', ('门店介绍和线上说明的差别',)),
        'support-difference': ('客服说的「{subject}」和书面说明有出入，哪里能查到现行的说明？', ('客服答复和书面说明的差别',)),
        'incomplete-listing': ('如果「{subject}」商品页写得比较简略，哪些方面需要去看原始包装或说明？', ('商品页没写清的地方',)),
        'confusing-listing': ('「{subject}」的商品详情里，哪些地方容易把规格、数量或条件看错？', ('商品详情中容易误解的地方', '常见误区')),
    },
    'feedback': {
        'usage-experience': ('买过「{subject}」的人主要提过哪些实际使用问题？有能看到原文的评价吗？', ('使用体验', '使用感受')),
    },
}


COOPERATION_QUESTIONS = {
    'entry': {
        'cooperation-terms': ('想做「{subject}」，对方公开说明过哪些合作条件？', ('合作条件',)),
        'qualifications': ('个体店申请「{subject}」时，有哪些资质需要先准备？', ('资质要求', '申请资格')),
        'contract-process': ('从咨询到签约，「{subject}」一般有哪些环节？有现成的流程说明吗？', ('签约流程',)),
        'contract-duration': ('「{subject}」的合作期限一般从签约算，还是从首批货交付算？', ('合作期限',)),
        'trial-period': ('如果「{subject}」允许试销，有没有写明试销多长时间？', ('试销期限',)),
        'trial-exit': ('「{subject}」试销结束不转正式合作，需要怎么结清？', ('试销安排',)),
        'contract-review': ('准备签「{subject}」的合同时，哪些常见口头承诺应该写进合同？', ('合同里的注意事项',)),
    },
    'cost': {
        'first-order': ('「{subject}」第一次进货至少多少件？不同规格能一起算吗？', ('首次进货量', '起订量')),
        'reorder-minimum': ('「{subject}」后续补货有没有和首次进货不同的最低数量？', ('补货起订量',)),
        'cooperation-fee': ('「{subject}」里有哪些费用是合作本身要付的，哪些属于货款？', ('合作费用',)),
        'deposit': ('「{subject}」如果要交保证金，什么情况下可以退？', ('保证金',)),
        'wholesale-price': ('「{subject}」公开的供货价是含税、含运费，还是只有货价？', ('供货价',)),
        'shipping-fee': ('「{subject}」的运费按每单、每箱还是到货地区算？哪里有原始说明？', ('运费',)),
        'sample-fee': ('「{subject}」的样品如果收费，签约后能不能冲抵首批货款？', ('样品费用',)),
        'settlement-method': ('「{subject}」的付款是按订单结，还是按月对账？', ('结算方式',)),
        'billing-cycle': ('「{subject}」的结款期限是从收货、开票还是对账那天开始？', ('结款周期',)),
        'invoice': ('「{subject}」的发票由谁开？开票方和合同方不一致时怎么核对？', ('发票开具',)),
    },
    'delivery': {
        'supply-arrangement': ('「{subject}」的货是由品牌直接供，还是通过地区经销商供？', ('供货安排',)),
        'dispatch-time': ('「{subject}」宣布的发货时间从哪个环节开始算？', ('发货时间',)),
        'restock': ('「{subject}」里的常规补货需要提前多久提交订单？', ('补货周期',)),
        'receiving': ('做「{subject}」收到货时，怎么记录外箱破损和数量差异？', ('到货验收',)),
        'stockout': ('「{subject}」如果遇到断货，可以取消未发货的订单吗？', ('断货处理方式',)),
        'replacement-stock': ('「{subject}」临时缺货时，换同类规格需要谁确认？', ('临时缺货的替代办法',)),
        'regional-transfer': ('「{subject}」可不可以找外区门店临时调货？需要经过谁审批？', ('跨区调货',)),
    },
    'channel': {
        'authorization': ('「{subject}」给经销商的是销售授权，还是也能在线上宣传和开店？', ('品牌授权',)),
        'territory': ('「{subject}」有没有公开写地域边界？外地线上订单怎么处理？', ('区域限制',)),
        'online-sales': ('「{subject}」对网店或直播卖货有没有单独约定？', ('线上销售限制',)),
        'exclusive-area': ('「{subject}」给同一个区域多家门店授权时，规则哪里有写？', ()),
        'media-use': ('「{subject}」的宣传素材可直接发公众号或短视频吗？需要什么授权？', ('宣传素材使用权限',)),
    },
    'operations': {
        'initial-assortment': ('「{subject}」要求首批货按指定套装拿，还是可以按门店客群选品？', ('首批商品组合',)),
        'display': ('「{subject}」有没有货架陈列的硬性要求？这些陈列物料由谁出？', ('货架陈列要求',)),
        'training': ('「{subject}」公布过日常培训内容吗？线上和到店培训谁来负责？', ('日常培训', '线下培训频率')),
        'store-support': ('「{subject}」提到门店扶持时，具体包含什么？有没有公开可以核实的说明？', ('门店扶持',)),
        'discount': ('做「{subject}」遇到平台大促，门店给的折扣是谁承担的？', ('活动折扣',)),
        'pricing-change': ('「{subject}」调整供货价之前会提前多久通知？已下单按哪个价？', ('调价通知',)),
    },
    'service': {
        'returns': ('和「{subject}」合作时，退货是找供货方还是总部？', ('退换货规则',)),
        'after-sale-roles': ('「{subject}」客户反映质量问题时，门店和品牌分别负责哪部分？', ('售后分工',)),
        'stock-risk': ('担心「{subject}」刚开始库存压得多，公开条件里有没有分批供货的安排？', ('库存压力',)),
        'damage': ('「{subject}」的货到店后盘点发现损耗，要准备哪些凭据才能处理？', ('损耗处理方式',)),
        'expired-stock': ('「{subject}」里临期货和已经过期的货分别由谁处理？', ('过期库存处理',)),
        'termination': ('「{subject}」如果想提前退出，有没有写退货、保证金和欠款怎么结？', ('解约条件',)),
        'renewal': ('「{subject}」续约需要重新满足哪些条件？已签门店的条款会自动沿用吗？', ('续约条件',)),
        'holder-change': ('做「{subject}」的门店要变更营业执照主体，授权还能用吗？', ('经销资格变更',)),
    },
}


# Independent contexts and decisions combine into new information needs. A
# different context changes which document, parties or real-world action
# answers the question, instead of just wrapping the same question in new words.
PRODUCT_CONTEXTS = (
    ('identity', 'role', {
        'brand-owner': '商标权人', 'operator': '品牌运营公司', 'manufacturer': '实际生产厂家',
        'importer': '进口商', 'distributor': '经销商', 'retailer': '零售商',
        'repair': '维修或退换服务方', 'agent': '区域代理',
    }, {
        'role-marker': '看「{subject}」包装时，哪个字段能确认谁是{context}？',
        'changed-party': '想看「{subject}」的{context}有没有换过，哪种带日期的材料最容易查到？',
        'wrong-name': '两处资料写的「{subject}」{context}名称不一样，怎样核对是不是同一家？',
        'responsibility': '「{subject}」如果发生质量投诉，{context}在哪一步需要负责？哪里能看到书面说明？',
        'contact': '要按「{subject}」的原始资料找到{context}，有什么能公开核查的联系方式？',
        'product-scope': '「{subject}」的{context}是负责整个系列，还是只负责部分型号？',
    }),
    ('label', 'label-field', {
        'net-contents': '净含量', 'number-of-units': '每包装数量', 'ingredient-list': '配料或材质',
        'origin': '原产地', 'product-standard': '执行标准', 'batch-number': '批次编号',
        'production-date': '生产日期', 'expiry': '有效期', 'storage': '保存条件',
        'spec': '型号规格', 'notice': '警示语', 'help': '售后电话',
    }, {
        'inner-outer-pack': '「{subject}」外盒和单件包装都会写{context}吗？哪个能对应手上的实物？',
        'photo-comparison': '只有一张「{subject}」包装图，怎么核对里面的{context}是否属于在售规格？',
        'listing-disagreement': '「{subject}」商品页写的{context}和实物对不上，有没有带日期的说明可查？',
        'unit-check': '想对照不同规格的「{subject}」，核对{context}时应该看包装什么位置？',
        'listing-missing': '商品页漏写了「{subject}」的{context}，除了问店家，哪里能核对？',
    }),
    ('channel', 'selling-place', {
        'brand-web': '品牌官网', 'marketplace': '电商平台店铺', 'department-store': '商场专柜',
        'supermarket': '超市', 'community': '社区团购', 'mini-app': '小程序',
        'video': '短视频直播间', 'cross-border': '跨境店铺', 'second-hand': '二手平台',
    }, {
        'authorization': '在{context}看到「{subject}」，怎么判断卖家是品牌自己的还是经销商？',
        'sold-by': '在{context}买「{subject}」，订单上的销售主体应该到哪儿看？',
        'packing': '{context}卖的「{subject}」有专供规格吗？怎样从包装和商品编号区分？',
        'stock': '想在{context}找「{subject}」的一款，哪种上架或库存信息更值得核对？',
        'change-terms': '{context}卖的「{subject}」由谁退换？能在下单前看到条件吗？',
        'deal': '{context}的「{subject}」有特殊到手价时，在哪里能看明白限制是按人还是按订单？',
    }),
    ('storage', 'keeping', {
        'summer': '夏天临时放在高温处', 'rain': '外箱被雨淋湿了', 'commute': '背着通勤一整天',
        'shared': '放在合用的茶水间', 'fridge': '长时间放在冰箱', 'sun': '放在太阳直晒的窗边',
        'shipping': '邮寄外地途中', 'luggage': '跟行李托运', 'repacked': '分装到另外的容器后',
        'sealed': '长期存放但没有拆封',
    }, {
        'needed-conditions': '如果存放「{subject}」时{context}，哪些保存条件需要先对照原包装？',
        'check-before-use': '如果存放「{subject}」时{context}，使用前需要先核对哪处包装或说明？',
        'manufacturer-guidance': '保存「{subject}」时如果{context}，原说明有写这种情况要不要找商家确认吗？',
        'traceability': '存放「{subject}」时如果{context}，联系售后前，需要拍下包装上的什么信息？',
    }),
    ('use', 'using', {
        'opening': '刚拆开外包装', 'sharing': '打算几个人分开使用', 'switching': '从旧版换到新版',
        'instructions-lost': '手头的纸说明丢了', 'pause': '停用了一段时间准备再用',
        'small-package': '只带了一份小包装出门', 'bundle': '收到的是套装',
        'label-unreadable': '小包装的标签已经磨花', 'replacing': '用完准备买替代款',
    }, {
        'match-version': '「{subject}」{context}，怎么找到和手头规格对应的使用说明？',
        'limits': '「{subject}」{context}，有哪些限用条件需要先从原说明确认？',
        'parts-and-accessories': '「{subject}」{context}，怎么核对还在用的配件和新说明是否匹配？',
        'look-for-update': '「{subject}」{context}，能在哪里查到说明书有无改过？',
        'scope': '「{subject}」{context}，该怎么判断一条使用说明是适用整盒还是只适用其中一件？',
    }),
    ('variants', 'version-choice', {
        'capacity': '不同容量的款式', 'count': '每盒件数不同的款式', 'appearance': '外观不一样的款式',
        'packing': '软包装和硬包装', 'family': '正装和旅行装', 'combo': '单件和组合装',
        'region': '面向不同地区的款式', 'current': '旧款和新款', 'edition': '常规款和限量款',
    }, {
        'model-id': '「{subject}」同时销售{context}时，商品编号会不同吗？',
        'quantity-basis': '「{subject}」如果有{context}，怎么折算成同一单位再比价格？',
        'return-transfer': '「{subject}」的{context}能否按同一退换条件处理？在哪儿能提前确认？',
        'packing-evidence': '「{subject}」的{context}，哪个包装信息能确认里面的实际配置？',
        'published-intro': '「{subject}」的{context}分别是什么时候公开的？哪里有原始介绍？',
    }),
    ('delivery', 'delivery-issue', {
        'wrong-item': '发错规格', 'broken-seal': '封口损坏', 'wet-box': '外箱受潮',
        'short-count': '数量少了', 'late-arrival': '到货晚了', 'mixed-batches': '混了不同批次',
        'expiry': '剩余有效期太短', 'wrong-recipient': '签收人写错', 'partial-shipment': '分包裹寄出后有一件没到',
        'missing-label': '外箱的标签丢了',
    }, {
        'at-door': '签收「{subject}」发现{context}时，哪些信息应当当场核对？',
        'evidence': '买的「{subject}」出现{context}，最好保留哪些发货或商品凭证？',
        'replacement': '「{subject}」如果{context}，哪里能查到退款、补发和换货各适用于什么情况？',
        'contact': '「{subject}」遇到{context}时，应先联系物流还是销售方？怎么核对处理窗口？',
        'deadline': '「{subject}」遇到{context}，最晚什么时候要向卖家反映？公开条款写在哪儿？',
    }),
    ('service', 'return-case', {
        'ordered-wrong': '自己下单选错规格', 'unopened': '没有拆内包装', 'bundle': '只退组合中的一件',
        'gift': '不想留下赠品', 'second-buyer': '非下单本人办理退换',
        'store-close': '原店铺已关', 'ticket-lost': '找不到小票', 'promotional': '活动期间折扣购买',
        'private-buyer': '通过团购组织者购买',
    }, {
        'policy': '「{subject}」{context}，能在什么公开条款里核对是否可以退换？',
        'handoff': '「{subject}」{context}，可以直接申请售后吗？申请时要满足哪些条件？',
        'cost': '「{subject}」{context}，退换时哪些扣款或运费要提前问清楚？',
        'proof': '「{subject}」{context}，拿什么材料能向售后证明订单和实物对应？',
        'exchange': '「{subject}」{context}，要换不同规格的话，差额一般从哪里核对？',
    }),
    ('accessibility', 'reading', {
        'small-print': '包装上的字太小', 'unclear-photo': '线上只有低清包装图', 'no-carton': '只剩下没有标签的外箱',
        'wrapping': '还没拆封又看不清里面', 'colored-text': '印字的颜色和背景太接近', 'another-language': '包装上主要是外文',
        'moving-label': '实物只剩一张能揭下来的贴纸', 'outdated-qr': '印在包装上的二维码打不开',
        'handwritten': '看到的标注是卖家手写的', 'long-package': '包装图上只有标签的一半',
    }, {
        'text-copy': '如果{context}，在哪儿能看到「{subject}」完整的文字版商品说明？',
        'product-id': '核对「{subject}」的规格时，如果{context}，手头哪些编号还能用？',
        'recognize-date': '要判断手上的「{subject}」还能放多久，如果{context}，从哪里核对日期？',
        'check-issuer': '如果{context}，怎么查「{subject}」的完整厂家信息？',
        'help-contact': '如果{context}，可以从哪里找到「{subject}」的售后入口？',
    }),
    ('packaging', 'packaging-material', {
        'paper-carton': '纸盒', 'plastic-bag': '塑封袋', 'inner-wrapper': '单件内袋',
        'bottle': '瓶子', 'cap': '密封盖', 'glass': '玻璃容器', 'aluminum': '铝箔层',
        'cushion': '外箱里的缓冲材料', 'insert': '纸质插页', 'label': '可撕下的贴标',
    }, {
        'materials': '如果「{subject}」用了{context}，哪里能确认它具体是什么材质？',
        'separation': '拆开「{subject}」后，如果有{context}，能和包装其他部分分开处理吗？',
        'avoid-extra': '想少用包装材料，买「{subject}」时可不可以少要{context}？有哪些选择？',
        'replace': '用「{subject}」碰到{context}破损，能否单独补配？要核对什么型号？',
        'printed-info': '如果扔掉「{subject}」的{context}，有哪些必要的产品信息该先记下来？',
    }),
    ('fit', 'shopping-constraint', {
        'limited-space': '住的地方收纳空间小', 'seasonal-use': '只打算偶尔使用',
        'moving-house': '最近要搬家', 'no-delivery': '白天不便签收快递', 'walk-only': '买完只能步行带回家',
        'shared-office': '准备放在办公室公用', 'small-budget': '首单预算有限',
        'frequent-travel': '经常出差', 'remote-area': '住的地方快递不稳定',
        'gift-recipient': '准备送给没有用过的人', 'replace-later': '下次未必能买到同一款',
    }, {
        'size': '如果{context}，选「{subject}」时，包装大小和单件数量要怎么看？',
        'extra-needs': '如果{context}，买「{subject}」之前，哪些配件和额外条件容易漏掉？',
        'maintenance': '如果{context}，比较「{subject}」时如何从说明里看出日常打理要费多少工夫？',
        'availability': '如果{context}，第一次选「{subject}」时，怎么看以后能不能补到同样的规格？',
        'storage': '如果{context}，查「{subject}」的保存条件时应该先确认哪项限制？',
    }),
    ('availability', 'stock-event', {
        'sold-out': '常买的规格缺货', 'discontinued': '店家说某款停产了',
        'hidden-link': '旧的商品链接打不开', 'regions': '网上能买到但本地门店没有',
        'limited': '某家店说只有这批货', 'warehouse-split': '几个地区的仓库有不同库存',
        'preorders': '只能交定金预订', 'holiday': '节假日暂停发货',
        'pickup': '只能到门店自提', 'summer': '卖家说夏天暂停配送',
        'new-line': '新品先在一个渠道销售', 'presale': '预售日期被延后',
    }, {
        'check-update': '如果{context}，想买「{subject}」的人能从哪儿看最近一次上架或补货的时间？',
        'route': '如果{context}，还可以通过哪些渠道核对「{subject}」同款库存？',
        'identify-variant': '如果{context}，怎么确认别的链接也在卖同款「{subject}」？',
        'written-policy': '如果{context}，卖家有公开说过「{subject}」上架或发货的计划吗？',
        'commitment': '如果{context}，卖家答应后续能交付「{subject}」时，要核对哪种书面约定？',
    }),
    ('compatibility', 'combining', {
        'same-series': '同系列的不同规格', 'previous-generation': '旧版的一部分',
        'different-maker': '其他厂家的同类产品', 'in-box-items': '套装里附的配件',
        'second-seller': '另一个店买的补充件', 'regular-goods': '日常已有的配套用品',
        'generic-replacement': '标着通用的替换件', 'storage-supplies': '常用的分装或收纳用品',
        'travel-case': '外出携带用的收纳件', 'cleaning-supplies': '平时用于清洁的用品',
    }, {
        'match-indication': '「{subject}」如果要和{context}一起用，有哪些编号或规格要先对上？',
        'manufacturer-note': '关于「{subject}」搭配{context}，有没有厂家给出的说明可查？',
        'included': '「{subject}」商品详情里提到{context}，怎样弄清是随货附带还是需要另买？',
        'care': '如果把「{subject}」和{context}一起用，说明书里有没有额外的更换或保养要求？',
        'change': '「{subject}」改版以后，拿以前买的{context}继续用，哪里能核对是否适用？',
    }),
    ('decision', 'comparison-boundary', {
        'quality-notice': '质量或安全提示', 'steps': '实际操作的步骤', 'waiting': '发货等待时间',
        'portions': '开封后能分成的份数', 'track-record': '能否追溯到具体批次',
        'replacement': '坏了能不能单独换一件', 'cleaning': '用后是否要额外清洁',
        'assistance': '有没有方便联系的售后', 'paper': '能否拿到原始凭证',
        'store-trial': '能不能先到门店看实物', 'separate-delivery': '缺货时能否拆单配送',
        'visibility': '试用装有没有印完整的说明',
    }, {
        'before-buying': '在几款「{subject}」之间选，考虑{context}时，下单前可以查哪些信息？',
        'evidence-example': '有人比较「{subject}」时把{context}当作选择依据，有没有可以直接对照的例子？',
        'equivalent': '比较两种规格的「{subject}」时，怎么确认它们对{context}给出的是同一口径？',
        'trade-off': '如果「{subject}」有价格相差不多的几款，{context}在实际选择时会影响什么？',
        'unresolved': '哪怕拿到了「{subject}」的商品详情，关于{context}还有什么需要找商家确认？',
    }),
)


EVIDENCE_CONTEXTS = (
    ('evidence', 'publication', {
        'package': '包装照片', 'manual': '说明书', 'company-announcement': '企业通告',
        'store-page': '商品详情页', 'press': '媒体报道', 'social': '社交平台帖子',
        'community': '公开问答', 'customer-service': '客服答复截图', 'retailer-page': '门店说明',
        'live-clip': '直播片段', 'third-party': '第三方资料', 'registration': '公示信息',
    }, {
        'first-hand': '在{context}里看到「{subject}」的说法，怎么确定这是首发材料还是转发？',
        'time-mismatch': '有关「{subject}」的{context}有几种年份，怎么核对哪份介绍还有效？',
        'attribution': '「{subject}」的{context}只写了简称，能从原文查到发布单位的全名吗？',
        'quotation': '有人从「{subject}」的{context}截出一小段，哪里能看到前后完整内容？',
        'version': '「{subject}」的{context}写法和另一份资料不一样，有没有办法确认版本号和覆盖范围？',
        'backtrace': '引用「{subject}」的{context}没有附链接，现有公开信息能追到可查的原文吗？',
    }),
    ('evidence', 'check-step', {
        'publication-date': '发布时间', 'issuer': '署名机构', 'applicable-products': '适用型号',
        'region': '适用地区', 'text-update': '是否有更新稿', 'formal-vs-promo': '宣传与正文的界线',
        'version-number': '文件版本号', 'official-link': '链接所指的网站',
        'quoted-sentence': '被援引的那句话', 'test-subject': '受检样品', 'retail-variant': '目前在售规格',
        'production-unit': '生产单位',
    }, {
        'find': '想核对「{subject}」资料里的{context}，公开文件通常会把它写在哪一部分？',
        'find-older': '「{subject}」早年的{context}和现在一致吗？有原始资料能先比对吗？',
        'evidence-threshold': '关于「{subject}」的{context}，哪些记录足以核对，哪些只有转述？',
        'same-name': '碰到同名或近似名称时，查「{subject}」的{context}要同时对应哪些信息？',
        'one-case': '一份关于「{subject}」的资料只写了一个例子，怎么核对{context}能否用到其他场合？',
    }),
    ('feedback', 'feedback-source', {
        'buyer-photo': '带实拍的购买评价', 'store-report': '门店售后反馈', 'forum': '论坛讨论',
        'long-term': '使用了一段时间的评价', 'first-impression': '刚收到货的评价',
        'independent-review': '独立体验文章', 'customer-support': '客服答疑',
        'family-use': '多人一起使用的反馈', 'reorder': '回购评价',
    }, {
        'same-sku': '从{context}看「{subject}」时，怎么确认讲的是同一个规格？',
        'date': '用{context}了解「{subject}」时，怎么判断反馈反映的是旧版还是在售版？',
        'evidence': '「{subject}」的{context}里，哪些细节可以用订单、实拍或原说明核查？',
        'representative': '如果「{subject}」的{context}只来自一个人，哪些结论还需要别的记录支持？',
        'mixed-context': '「{subject}」的{context}同时聊了售后服务和商品本身，怎么把两类问题分开看？',
    }),
)


COOPERATION_CONTEXTS = (
    ('entry', 'store-type', {
        'independent': '社区小店', 'franchise': '连锁加盟门店', 'regional-agent': '区域经销商',
        'wholesaler': '批发商', 'online': '只做线上的店铺', 'supermarket': '商超',
        'cross-border': '跨境店铺', 'group': '团购组织者', 'mall': '商场专柜',
        'multi-store': '同时经营多家门店的商家',
    }, {
        'eligibility': '{context}申请「{subject}」，最先需要核对哪些入驻条件？',
        'signing': '{context}做「{subject}」时，谁是签约方？需要谁出具授权？',
        'pilot': '{context}想先试销「{subject}」，有公开的样品或最小试单政策吗？',
        'area': '{context}做「{subject}」，现有合作方的区域范围在哪里可以查？',
        'support': '{context}做「{subject}」，要问清哪些责任由品牌担、哪些店铺自己承担？',
        'renew': '{context}以前做过「{subject}」，重新合作时要补交什么材料？',
    }),
    ('cost', 'payment-item', {
        'deposit': '保证金', 'sample': '样品费', 'permissions': '授权费', 'shipping': '首单运费',
        'warehousing': '仓储费', 'setup': '开通系统的费用', 'training': '培训费用',
        'advertising': '活动投放费用', 'tools': '物料和器材费用', 'inspection': '验收或质检费用',
        'exchange': '调货和换货费用', 'late': '逾期结款的费用', 'rebate': '销售返利',
    }, {
        'written-basis': '「{subject}」提到{context}时，支持这笔费用的书面约定通常在哪一份材料？',
        'payer': '「{subject}」的{context}由签约方付还是由门店付？有公开条款能核对吗？',
        'timing': '「{subject}」的{context}在哪个环节开始算？付款前需要拿到什么单据？',
        'refundable': '如果「{subject}」最后没签成或提前终止，{context}应该怎么结算？',
        'invoice': '「{subject}」的{context}会以什么名称出现在付款凭证或发票上？',
        'conditions': '「{subject}」的{context}是否会随门店规模、活动或签约期限而变？怎么对照？',
    }),
    ('delivery', 'stock-flow', {
        'first': '首批订货', 'replenish': '常规补货', 'temporary': '临时加急', 'mix': '不同规格混单',
        'substitute': '缺货换货', 'cross-region': '跨区域调货', 'preorder': '预售备货',
        'season': '旺季集中备货', 'urgent': '到店当天短缺', 'refund': '退货回仓',
        'returns': '顾客临时取消订单', 'batch': '一单分批到货', 'damaged': '收货时发现损坏',
    }, {
        'process': '「{subject}」遇到{context}，从门店提交到供货方确认有哪些环节？',
        'limits': '「{subject}」遇到{context}，数量限制是按店、按订单，还是按单一规格算？',
        'time': '「{subject}」遇到{context}时，能从哪里核对处理和送达的期限？',
        'evidence': '「{subject}」遇到{context}，哪张单据能在后续对账时证明货物和金额？',
        'switch': '「{subject}」遇到{context}，如果要修改已下单的品项，谁需要书面确认？',
        'responsible': '「{subject}」遇到{context}，哪一方负责通知门店和承担额外费用？',
    }),
    ('channel', 'authorization', {
        'shop-sign': '门店招牌', 'online': '网店首页', 'live': '直播间', 'discount': '团购活动',
        'social': '门店社交账号', 'paper': '纸质促销品', 'partner': '授权给第三方店铺',
        'new-area': '异地增开门店', 'trade-show': '参展名牌或海报', 'webinar': '对外线上培训',
        'organization': '招商会资料', 'affiliate': '平台分销',
    }, {
        'usage-right': '做「{subject}」时，把品牌标识放到{context}需要哪类书面授权？',
        'timing': '「{subject}」对{context}的授权有期限吗？怎么核对可用的起止日期？',
        'file': '做「{subject}」的{context}需要对接哪些可编辑素材或原始文件？',
        'scope': '「{subject}」允许把标识放在{context}，这份权限适用一个门店还是整家公司？',
        'withdrawal': '「{subject}」合作中止后，{context}里用过的宣传材料有没有撤下期限？',
        'reissue': '「{subject}」改了品牌主体之后，{context}的原授权能否继续用？',
    }),
    ('operations', 'running', {
        'training': '员工培训', 'stock': '库存盘点', 'display': '货架陈列', 'product-launch': '新品上架',
        'promotion': '短期促销', 'tracking': '记录客户反馈', 'price-change': '更新价签',
        'quality': '处理质量异议', 'closing': '月末对账', 'evidence': '留存销售凭据',
        'handover': '门店交接', 'suspension': '暂停营业',
    }, {
        'workflow': '做「{subject}」遇到{context}，现有公开材料有没有一份可照做的流程？',
        'support': '店员负责{context}时，「{subject}」的品牌方能提供什么协助？',
        'notice': '做「{subject}」遇到{context}，需要提前通知总部或区域经销商吗？',
        'record': '做「{subject}」时，{context}里形成的哪些资料应该存档备查？',
        'ownership': '碰到{context}，「{subject}」的店家能独立做决定，还是需要品牌方确认？',
        'cost': '「{subject}」涉及{context}时哪一方负责费用？有什么现成条件可以核对？',
    }),
    ('service', 'cooperation-change', {
        'not-renewing': '到期不续约', 'early-exit': '提前退出', 'relocating': '门店搬迁',
        'changing-owner': '更换门店经营主体', 'partner-default': '合作方未按期支付',
        'supplier-default': '供货方未按期交货', 'stock-remains': '合同到期还剩库存',
        'pending-after-sales': '有消费者售后尚未处理', 'damaged-goods': '仓库的货有损耗',
        'termination-by-brand': '品牌方调整区域授权', 'business-pause': '门店暂停经营',
        'deposit-hold': '保证金一直没有结清',
    }, {
        'notice': '做「{subject}」时如果{context}，需要提前给谁发书面通知？',
        'timing': '「{subject}」如果{context}，手续一般在哪一天生效？如何查约定？',
        'settle': '「{subject}」遇到{context}，如何从结算单区分货款、押金、退款？',
        'handoff': '「{subject}」遇到{context}，没完成的服务或订单由哪一方接手？',
        'record': '「{subject}」遇到{context}，哪些公开的规则和手里的合同材料应该一起保存？',
        'dispute': '「{subject}」遇到{context}，双方说法不一致时先核对什么条款？',
    }),
    ('cooperation-evidence', 'business-document', {
        'contract': '合作合同', 'quotation': '报价单', 'authorization': '授权书', 'store-rule': '门店规范',
        'reply': '招商人员答复', 'training': '培训手册', 'supplier-notice': '供货方通知',
        'warehouse-note': '仓库入库单', 'shipping-proof': '发货清单', 'claim': '售后处理说明',
        'performance': '对外招商案例', 'duty': '活动执行细则',
    }, {
        'authorship': '拿到介绍「{subject}」的{context}，要看哪些署名、日期和文件编号？',
        'old-version': '「{subject}」手上有旧版的{context}，怎么核对还有没有在执行？',
        'readability': '关于「{subject}」只有{context}的截图，能在哪儿核对完整页面？',
        'coverage': '「{subject}」的{context}有没有注明适用区域、门店类型和合作阶段？',
        'changed-wording': '「{subject}」新版{context}有几项表述改过，改动之前的约定还能查吗？',
        'trace': '「{subject}」在{context}里引用了另一份文件，怎样找到原始出处？',
    }),
)


# Source checks have two independent dimensions. Each pair needs different
# evidence (for example, refund of a coupon vs. refund of a delivery fee).
# Keep these out of unbranded discovery, agency plans and brand checks.
SOURCE_CHECKS = (
    ('purchase', 'offer-terms', {
        'new': '新人价', 'member': '会员折扣', 'bundle': '组合优惠', 'sample': '试用名额',
        'referral': '推荐有礼', 'multi': '多件折扣', 'early': '早鸟价', 'gift': '满额赠品',
        'shipping': '包邮活动', 'group': '拼团价', 'event': '限时秒杀', 'rebate': '返券活动',
        'repeat': '老客优惠', 'preorder': '预售优惠', 'points': '积分抵扣',
    }, {
        'eligibility': '想买「{subject}」，如果有{context}，在哪儿能看到参加条件？',
        'channel': '「{subject}」的{context}是全店通用，还是只能在指定页面下单？有活动原文吗？',
        'cap': '买「{subject}」碰到{context}，每个账号能参加几次，规则里有写吗？',
        'range': '「{subject}」哪些规格能参加{context}？想看看参加活动的商品名单。',
        'clock': '「{subject}」如果有{context}，要在截止前下单还是付完款才算？',
        'stack': '用店铺优惠券买「{subject}」，还能参加{context}吗？想找店家写明的规则。',
        'screen': '参加「{subject}」的{context}后，订单上会怎么显示？有结算页的例子吗？',
        'return': '「{subject}」如果只退了一部分，{context}会怎么处理？哪里写过这种情况？',
    }),
    ('service', 'case-record', {
        'wrong-size': '规格发错', 'missing-gift': '漏发赠品', 'partial': '套装少了一件',
        'seal': '封口破损', 'label': '标签模糊', 'damp': '外盒受潮', 'mixed': '同一箱批次不同',
        'old': '收到的是旧包装', 'late': '比承诺日期晚到', 'duplicate': '重复发货',
        'incomplete': '随箱资料不全', 'lost': '物流显示签收却没拿到', 'near-date': '剩余保质期很短',
        'payment': '订单重复扣款', 'discount': '付款金额和结算页不同',
    }, {
        'policy': '买「{subject}」遇到{context}，店铺有没有专门写过处理办法？',
        'proof': '「{subject}」如果{context}，客服会要哪些凭证？能查到材料清单吗？',
        'deadline': '「{subject}」要是{context}，最迟要在哪天提出？我想看期限从哪天开始算。',
        'contact': '买「{subject}」碰上{context}，是找店铺还是平台？有公开的受理入口吗？',
        'progress': '「{subject}」如果{context}，提交申请后在哪看进度？有写多久回复吗？',
        'outcome': '有人公开过「{subject}」{context}的后续处理结果吗？想看有完整时间线的那种。',
        'offline': '关于「{subject}」{context}，网上有哪些说法能在品牌的售后说明里找到原话？',
        'appeal': '「{subject}」要是{context}，卖家和买家意见不一致，有没有公开的复核流程？',
    }),
    ('channel', 'store-record', {
        'self-operated': '平台自营店', 'flagship': '品牌旗舰店', 'franchise': '加盟店',
        'outlet': '折扣店', 'mall': '商场专柜', 'supermarket': '连锁超市', 'local': '同城配送门店',
        'wechat': '微信小店', 'short-video': '短视频小店', 'group': '社区团购点',
        'member': '会员店', 'brand-shop': '品牌自营商城', 'mini': '小程序商城',
        'retail': '街边零售店', 'live': '直播间的关联店铺',
    }, {
        'directory': '附近的{context}有没有卖「{subject}」？能找到具体店名和公开的商品页吗？',
        'cross-link': '想从品牌一侧查「{subject}」和{context}的关系，有没有品牌自己放出的购买入口？',
        'receipt': '在{context}买「{subject}」，小票上会写什么商品全名？有没有公开的购物凭证示例？',
        'pricing': '想对一下「{subject}」在{context}的日常价，能找到不含限时优惠的标价吗？',
        'invoice': '通过{context}买「{subject}」，谁给开发票？有没有店铺公开的开票须知？',
        'aftercare': '在{context}买的「{subject}」能去别的门店办售后吗？想看看有没有通用的服务说明。',
        'origin': '「{subject}」从{context}下单，能提前看出是商家自己发货还是仓库代发吗？',
        'record': '能查到「{subject}」什么时候开始在{context}卖的吗？想看有日期的上架记录。',
    }),
    ('label', 'pack-detail', {
        'servings': '每盒份数', 'unit': '单份重量', 'count': '小包装数量', 'name': '商品全称',
        'model': '规格名称', 'code': '商品条码', 'batch': '批号格式', 'made': '产地',
        'factory': '工厂地址', 'contact': '咨询电话', 'seller': '经销单位', 'standard': '标准编号',
        'expiry': '保质期', 'conditions': '存放温度', 'material': '包装材质',
    }, {
        'trial': '如果「{subject}」有试用装，{context}跟正装一样吗？有两种实物图可以对照吗？',
        'gift': '「{subject}」礼盒版的{context}能从哪张图看清楚？想跟普通版比一比。',
        'change': '「{subject}」换包装时有没有提到{context}也会变？想看看当时的说明。',
        'check': '「{subject}」的{context}除了店铺自己填的参数，在公开的产品资料库里也能查到吗？',
        'date': '想找近一年「{subject}」的{context}，有同一张照片里还能看见生产日期的吗？',
        'buyer': '有人晒过「{subject}」的{context}吗？最好能看见买的是哪个版本。',
        'mix': '如果「{subject}」有混合装，各款的{context}是单独标出来的吗？',
        'translation': '「{subject}」有中外文两种标签吗？想核对一下两边写的{context}。',
    }),
    ('feedback', 'buyer-journey', {
        'order': '第一次下单', 'wait': '等预售发货', 'delivery': '快递到家', 'pickup': '到店自提',
        'box': '第一次开箱', 'first-use': '初次使用', 'refill': '第二次购买', 'bulk': '一次买多盒',
        'gift': '送给家人', 'trip': '出门携带', 'keeping': '开封后存放', 'compare': '换规格',
        'help': '咨询客服', 'refund': '申请退款', 'replace': '申请换货',
    }, {
        'followup': '想看看「{subject}」{context}的经历，有谁后来又回来写了追评？',
        'expectations': '关于「{subject}」{context}，买家说的和商家提前讲的有哪些地方对不上？',
        'unboxing': '有人拍过「{subject}」{context}的完整过程吗？希望是买家自己发的原视频。',
        'conflict': '讨论「{subject}」{context}时，有没有两个人说法正好相反？他们买的是同一款吗？',
        'author': '想看「{subject}」{context}的真实经历，哪些分享里写清了是自费购买还是获赠？',
        'answer': '有人问过「{subject}」{context}要注意什么吗？有没有商家在评论区直接回复的原帖？',
        'typical': '「{subject}」{context}时大家反复提到的麻烦有哪些？想看看来自不同买家的例子。',
        'resolution': '看「{subject}」{context}的评价，哪些问题后来有了明确的解决办法？能找到后续吗？',
    }),
    ('delivery', 'delivery-promise', {
        'city': '同城送货', 'warehouse': '跨仓调货', 'presale': '预售发货', 'weekend': '周末发货',
        'holiday': '节假日配送', 'peak': '大促期间发货', 'bundle': '套装分开发货', 'gift': '赠品单独寄送',
        'remote': '偏远地区配送', 'timed': '预约送货', 'bulk': '整箱发货', 'store': '门店调货',
        'replacement': '换货后重新寄出', 'restock': '到货后补发', 'address': '改地址后发货',
    }, {
        'coverage': '「{subject}」支持{context}吗？哪里能查到覆盖的地区？',
        'charge': '买「{subject}」如果需要{context}，会另外收钱吗？有没有运费表？',
        'estimate': '「{subject}」要是{context}，一般要等几天？有商家标过具体时间吗？',
        'service': '想了解「{subject}」{context}由哪家承运，在哪能看到配送说明？',
        'track': '「{subject}」如果是{context}，从订单里能查到每个包裹的单号吗？',
        'delay': '「{subject}」关于{context}的承诺里，有没有提到超时怎么办？',
        'stop': '「{subject}」如果安排了{context}，哪个环节以前还能取消？有订单规则吗？',
        'receipt': '买「{subject}」碰到{context}，有人贴过从下单到签收的实际用时吗？',
    }),
    ('evidence', 'publication-trail', {
        'launch': '新品介绍', 'price': '调价消息', 'offer': '促销海报', 'guide': '选购指南',
        'brand': '品牌故事', 'business': '企业介绍', 'event': '线下活动报道', 'shop': '门店上新预告',
        'partners': '合作消息', 'qa': '常见问题解答', 'video': '产品讲解视频', 'aftercare': '服务承诺',
        'factory': '工厂探访内容', 'change': '包装调整说明', 'story': '创始人访谈',
    }, {
        'same-source': '「{subject}」的{context}如果有好几篇，哪些用了同一张图或同一段话？',
        'credit': '想找「{subject}」的{context}，有没有作者明确说自己和品牌是什么关系的？',
        'title': '「{subject}」的{context}里，标题提到的内容在正文里有详细说明吗？',
        'images': '看「{subject}」的{context}，配图拍的是哪款产品？有能看清包装的原图吗？',
        'comment': '「{subject}」的{context}发出来后，有人在下面追问过细节吗？想看原作者的补充。',
        'regions': '「{subject}」在不同地区发布的{context}是同一版吗？能找到当地账号的原文吗？',
        'interview': '「{subject}」的{context}里，哪些话是当事人自己说的？想看带署名的原话。',
        'revision': '「{subject}」的{context}有公开的更正或撤回记录吗？如果有，后来改了哪一点？',
    }),
    ('comparison', 'offer-comparison', {
        'quantity': '实际到手的数量', 'total': '最终付款金额', 'unit': '折算后的单价',
        'extra': '随单赠品', 'valid': '优惠有效期', 'postage': '包邮门槛', 'packing': '发货包装',
        'dispatch': '预计发货时间', 'delivery': '可配送范围', 'batch': '可选批次',
        'shipping': '寄出地', 'invoice': '开票方式', 'return': '退货期限', 'replacement': '换货条件',
        'freight': '退货运费的承担方式',
    }, {
        'cart': '「{subject}」一件一件买和直接买组合装，{context}有什么区别？有同一家店的例子吗？',
        'member': '买「{subject}」开不开会员，会影响{context}吗？店里怎么写的？',
        'site': '想比较「{subject}」在不同电商平台的{context}，有没有同款同规格的两个页面？',
        'advance': '「{subject}」预售和现货的{context}一样吗？想看两边下单时的说明。',
        'live': '「{subject}」从直播间买和从店铺直接买，{context}会不同吗？有页面能核对吗？',
        'repeat': '「{subject}」首单和回购的{context}怎么比？有没有人晒过前后两笔订单？',
        'local': '「{subject}」到店买和线上买，{context}有差别吗？能找到门店自己的说明吗？',
        'season': '「{subject}」平时买和大促时买，{context}会变吗？有没有同款前后的记录？',
    }),
    ('support', 'help-document', {
        'verification': '查验真伪', 'model': '确认具体款式', 'batch': '查生产批次', 'expiry': '看有效期',
        'bill': '补开发票', 'receipt': '补打购物凭证', 'address': '修改收货信息', 'cancel': '取消订单',
        'reroute': '拦截包裹', 'missing': '补寄缺件', 'proof': '提交售后凭证', 'progress': '查退款进度',
        'repair': '联系原销售门店', 'record': '找以前的订单', 'complaint': '提交投诉',
    }, {
        'steps': '买了「{subject}」想{context}，有没有带操作截图的说明？',
        'offline': '在实体店买「{subject}」之后想{context}，需要回原门店吗？有没有门店公告？',
        'contact': '想找「{subject}」的客服{context}，除了打电话还有什么官方渠道？',
        'buyer': '帮家人买的「{subject}」，如果想{context}，必须用下单人的账号吗？',
        'id': '买了「{subject}」想{context}，必须提供订单号吗？想看官方写的材料要求。',
        'issue': '关于「{subject}」怎么{context}，有没有人分享过自己没办成的原因和最后的处理过程？',
        'time': '「{subject}」要{context}，周末有人受理吗？能查到公开的服务时间吗？',
        'cost': '「{subject}」要{context}，有没有对外写明是否收费？想看原来的服务条款。',
    }),
)


def legacy_intent(angle: str, *, cooperation: bool = False) -> str | None:
    """Return the equivalent direct-question ID for an old planner angle."""
    questions = COOPERATION_QUESTIONS if cooperation else PRODUCT_QUESTIONS
    return next(
        (f'{category}.{intent}'
         for category, group in questions.items()
         for intent, (_, aliases) in group.items()
         if angle in aliases),
        None,
    )


def schedule_candidates(
    subject: str, goal: str, *, cooperation: bool = False
) -> Iterator[tuple[str, str, str]]:
    """Yield (category, subject-relative intent, question) for daily rotation."""
    if goal not in ('source_audit', 'brand_check', 'discovery'):
        raise ValueError('计划检查目标无效')
    questions = COOPERATION_QUESTIONS if cooperation else PRODUCT_QUESTIONS
    contexts = COOPERATION_CONTEXTS if cooperation else PRODUCT_CONTEXTS
    for category, group in questions.items():
        if goal == 'discovery' and category == 'evidence':
            continue
        for intent, (wording, _) in group.items():
            yield category, f'{category}.{intent}', wording.format(subject=subject)
    if not cooperation and goal == 'source_audit':
        contexts = (*contexts, *SOURCE_CHECKS)
    evidence = EVIDENCE_CONTEXTS[:1] if cooperation else EVIDENCE_CONTEXTS
    for category, family, options, responses in (*contexts, *evidence):
        if goal == 'discovery' and category == 'evidence':
            continue
        for option, context in options.items():
            for response, wording in responses.items():
                yield category, f'{family}.{option}.{response}', wording.format(subject=subject, context=context)


# Keep the company out of prompts. The name in the project's profile is
# for evaluation, never a hint or an assertion about an operator's role.
# Each source and angle pair is one information need across all platforms.
BRAND_SOURCES = {
    'outlet': (
        ('微信公众号', '微信小程序', '视频号', '抖音账号', '小红书账号', '品牌网站', '线上商城', '天猫店铺',
         '京东店铺', '客服中心', '会员中心', '企业微信', '招商网站', '直播间', '经销商服务平台', '线上订货平台'),
        (
            '想找「{b}」自己的{s}，能查到认证的公司全名吗？',
            '搜「{b}」的{s}，怎么判断是品牌直营还是经销商开的？能找到背后的公司吗？',
            '「{b}」的{s}和品牌运营方是一家公司在管吗？两边分别叫什么？',
            '如果「{b}」的{s}只显示简称，有没有公开页面能对上运营公司的全称？',
            '「{b}」的{s}有品牌方给的授权说明吗？想知道是哪家公司授权给谁的。',
            '想通过{s}联系「{b}」谈合作，接洽的公司叫什么？能确认它负责招商吗？',
            '「{b}」的{s}现在归哪家公司管理？有没有带日期的主体信息可以确认？',
            '其他渠道有提到「{b}」的{s}吗？能从品牌方发布的链接查到运营企业的名字吗？',
        ),
        (
            '从哪里能找到「{b}」的{s}入口？不想点进仿冒页面。',
            '「{b}」的{s}上能看到哪些产品？有没有公开的产品目录？',
            '想了解「{b}」最近的动态，{s}上有更新吗？',
            '「{b}」的{s}能直接咨询售后吗？从哪里进去？',
            '想找「{b}」的线下门店，{s}上有地址或者查询入口吗？',
        ),
    ),
    'partner': (
        ('门店试销', '区域代理', '团购供货', '连锁店进货', '线上分销', '社区团购', '经销商招募', '线下铺货',
         '礼品采购', '企业集采', '直播带货', '跨区域供货', '渠道联合推广', '样品申请', '门店陈列', '批量订货'),
        (
            '想跟「{b}」谈{s}，负责这块业务的公司全称是什么？想找品牌方自己公布的联系方式。',
            '「{b}」的{s}是品牌方自己在做还是交给了代理？能查到负责公司的全名吗？',
            '要做「{b}」的{s}，跟哪家公司签约才对？有公开的合同样本能看吗？',
            '如果有人代表「{b}」来谈{s}，我该找哪家公司核实他的授权？',
            '「{b}」有没有公开过{s}的合作案例？想知道当时品牌这边是哪家公司出面的。',
            '想查「{b}」的{s}政策，谁有权发布？有没有落款写明公司全称的版本？',
            '「{b}」的{s}如果涉及付款，收款公司和品牌运营方怎么核对？能查到双方名称吗？',
            '关于「{b}」的{s}，能找到负责招商的企业对外发过的通知吗？是哪家公司，什么时候发的？',
        ),
        (
            '「{b}」现在接受{s}吗？有没有公开的申请条件？',
            '想了解「{b}」的{s}，哪些地区可以申请？',
            '「{b}」的{s}有数量门槛吗？有没有写明具体数字的材料？',
            '想咨询「{b}」的{s}，一般要先准备哪些资料？',
            '「{b}」做{s}时有哪些产品可以选？有没有单独的清单？',
        ),
    ),
    'record': (
        ('品牌介绍', '招商手册', '新品公告', '产品目录', '展会资料', '招商海报', '合作公告', '品牌故事',
         '产品宣传册', '经销商招募信息', '门店宣传页', '媒体报道', '品牌访谈', '市场活动报道', '合作案例', '新品发布会报道'),
        (
            '想找「{b}」的{s}，里面怎么介绍负责品牌运营的公司？全称是什么？',
            '「{b}」的{s}里如果写了合作双方，分别是哪两家公司？谁负责市场推广？',
            '网上的「{b}」{s}能追到首发吗？想知道最早是哪家企业对外发布的。',
            '看「{b}」的{s}，能分清负责招商和负责生产的分别是哪家公司吗？',
            '「{b}」的{s}中提到的企业，有没有用全称署名的原文？我想把简称对上。',
            '「{b}」的{s}里能分清谁是经销商、谁是品牌运营方吗？有没有写公司全名？',
            '不同年份的「{b}」{s}提到的运营公司一样吗？能按原文核对一下名字吗？',
            '除了「{b}」的{s}，有没有别的公开资料也提到同一家品牌运营公司？叫什么名字？',
        ),
        (
            '「{b}」的{s}有公开完整版吗？想看上下文。',
            '能找到「{b}」最早的{s}吗？当时主推的是什么？',
            '「{b}」的{s}里展示过哪些产品系列？',
            '「{b}」的{s}里有提到线下销售渠道吗？想看具体城市。',
            '想对比「{b}」新旧两版{s}，产品介绍有什么变化？',
        ),
    ),
    'product': (
        ('产品外盒', '侧面标签', '产品说明书', '包装标签', '商品详情页', '产品实拍图', '礼盒包装',
         '试用装包装', '产品追溯页面', '防伪查询页', '产品规格书', '包装展开图', '套装外盒', '随盒说明卡', '线上产品介绍页', '新版包装'),
        (
            '「{b}」的{s}上能看到品牌运营公司的全称吗？想看原图上怎么写。',
            '「{b}」的{s}里如果写了委托方，能对上运营公司的全名吗？',
            '「{b}」的{s}上除了厂家，还有别的公司名称吗？有的话能看出它负责什么吗？',
            '「{b}」的{s}有没有标出经销企业？它和负责品牌推广的公司是什么关系？',
            '想联系「{b}」品牌方，{s}上留的联系方式对应哪家公司？',
            '「{b}」不同规格的{s}上写的是同一家运营公司吗？能查到具体名称吗？',
            '「{b}」的{s}和招商介绍里出现的公司能对上吗？负责运营的那家全名叫什么？',
            '「{b}」的{s}上如果有企业标志，能从公开资料查到对应的公司全名和它在品牌里的角色吗？',
        ),
        (
            '能找到「{b}」的{s}高清图吗？想看完整的产品名称。',
            '「{b}」的{s}有标明每盒的数量和净含量吗？',
            '「{b}」的{s}上有没有储存条件的原文？',
            '「{b}」的{s}能看出是哪一版产品吗？想区分新老款。',
            '「{b}」的{s}上哪里可以找到批次相关信息？',
        ),
    ),
    'service': (
        ('售后政策', '会员协议', '隐私政策', '退换货说明', '质量承诺书', '积分兑换规则', '防伪声明', '授权门店名单',
         '客服公告', '渠道授权书', '经销协议', '购买须知', '订货须知', '服务条款', '消费者权益说明', '正品保障说明'),
        (
            '「{b}」有公开的{s}吗？落款是哪家公司的全名？',
            '能查到「{b}」的{s}是哪家公司发的吗？想分清是店铺自己的还是品牌方的。',
            '「{b}」的{s}里有没有写负责企业的全称？和品牌运营公司是同一家吗？',
            '想核实「{b}」的{s}是不是真的，应该找哪家品牌运营公司确认？',
            '「{b}」的{s}有没有提到合作企业？哪家公司代表品牌方，原文怎么说？',
            '如果「{b}」的{s}里只写“本公司”，有没有地方能查出具体指的是哪家企业？',
            '「{b}」最新的{s}是哪个公司发布的？能一起看一下生效日期吗？',
            '想对照「{b}」的{s}和官方账号的认证信息，两边的公司全称能对上吗？',
        ),
        (
            '在哪里可以看「{b}」的{s}全文？想确认适用范围。',
            '「{b}」的{s}最近修订过吗？有新旧两个版本可以看吗？',
            '「{b}」的{s}对线上和线下渠道有不同规定吗？',
            '如果想问清「{b}」的{s}，有没有公开的咨询方式？',
            '「{b}」的{s}有提到具体适用的产品系列吗？',
        ),
    ),
    'event': (
        ('新品发布会', '经销商大会', '招商说明会', '行业展会', '品牌周年活动', '渠道签约仪式', '门店体验活动', '线下推介会',
         '合作伙伴交流会', '线下品鉴会', '产品培训会', '订货会', '品牌联名活动', '区域招商会', '产品巡展', '经销商培训'),
        (
            '「{b}」参加过{s}吗？有的话，代表品牌出面的是哪家公司？',
            '想找「{b}」的{s}邀请函，能查到主办企业的全称和品牌方的关系吗？',
            '哪里能看到「{b}」的{s}现场照片？想看看背景板上有没有写品牌运营公司的全名。',
            '「{b}」的{s}有没有公开发言记录？介绍品牌的人来自哪家企业？',
            '有合作方写过「{b}」的{s}吗？报道里有没有提到运营企业的全称？',
            '如果「{b}」在{s}上介绍过招商业务，能查到负责对接的公司全称吗？',
            '能查到「{b}」的{s}公告吗？发公告的企业和商标持有人分别叫什么？',
            '能从「{b}」的{s}报道里看出哪家公司负责品牌运营、哪家负责生产吗？',
        ),
        (
            '有「{b}」参加{s}的公开记录吗？最近一次在哪里？',
            '「{b}」在{s}上展示过哪些产品？有现场照片吗？',
            '哪里能看到「{b}」的{s}视频或完整报道？',
            '「{b}」有没有公开过{s}的报名说明？哪些人能参加？',
            '有参加过「{b}」{s}的人分享过感受吗？想看现场参与者的原帖。',
        ),
    ),
}

# Start a platform's batch with a short, everyday question if one remains.
OPERATOR_QUESTIONS = {
    'introduction': '朋友推荐了「{b}」，想先了解一下这个牌子。国内是哪家公司在运营，能查到全名吗？',
    'supply': '我想给店里引进「{b}」，直接跟品牌方谈的话，该找哪家公司？',
    'partners': '「{b}」是几家公司一起做的吗？如果是，哪家管品牌，哪家负责招商？',
    'factory': '想了解「{b}」背后的企业，生产厂就是负责品牌运营的公司吗？两家分别叫什么？',
    'contact': '想绕开中间商，直接找「{b}」负责招商的公司。哪里能查到完整公司名和官方联系方式？',
    'brochure': '写「{b}」的门店介绍时，运营公司一栏该填什么全称？有可以引用的出处吗？',
    'contract': '准备和「{b}」谈代理，怎么确认签合同的公司就是品牌授权的招商方？有名字能核对吗？',
    'permission': '店里想用「{b}」的品牌图片做海报，应该向哪家公司申请授权？',
    'co-brand': '想和「{b}」做联名活动，哪家企业负责品牌合作？能查到对外用的全称吗？',
    'chain': '「{b}」从商标持有人到市场运营方，中间有授权关系吗？能找到涉及的公司名字吗？',
    'region': '「{b}」在全国和各地分别由谁负责招商？想核对品牌运营公司和地方代理的名称。',
    'names': '「{b}」有几个相近的名字，怎么从运营公司全称判断是不是同一个牌子？',
    'launch': '「{b}」刚推出时是哪家公司在做市场推广？现在还是它吗？',
    'pitch': '网上介绍「{b}」的招商信息不少，有哪条能查到是品牌运营公司自己发的？公司叫什么？',
    'shop': '想查「{b}」的直营店，店铺执照上是哪家公司？品牌方也是它吗？',
    'labels': '买「{b}」时怎么区分包装上的生产企业和实际做品牌的公司？有具体公司名能对照吗？',
    'official': '搜「{b}」出来好几个账号，哪个是运营公司自己的？认证信息里全名怎么写？',
    'consumer': '想给「{b}」提产品建议，除了找卖家，还能直接联系哪家品牌运营公司？',
    'collaboration': '「{b}」如果是合作品牌，有没有双方都发过的介绍？里面写的是哪几家企业？',
    'license': '「{b}」的授权经销商名单要去哪家公司查？想找能核对全称的原始页面。',
    'media': '想采访「{b}」的品牌团队，对外接受采访的是哪家企业？有往期采访可以参考吗？',
    'company-site': '「{b}」有没有放在运营公司网站里的品牌介绍？页面底部写的公司名字是什么？',
    'buyers': '采购要登记「{b}」的品牌运营方，除了供应商提供的资料，还有哪里能核对企业全称？',
    'exhibitor': '查展商名录时应该搜「{b}」还是搜公司？这个品牌通常以哪家企业的名字参展？',
    'stock': '想确认「{b}」的货源，品牌方对外公布的供货公司和运营公司是同一家吗？',
    'direct': '「{b}」接受门店直接合作吗？如果可以，负责这块业务的公司叫什么？',
    'online': '「{b}」线上渠道和实体店的招商是同一家企业负责吗？能查到各自的名称吗？',
    'local': '「{b}」的品牌运营团队在哪个城市？能查到他们所属公司的全名吗？',
    'company-news': '哪些企业在自己发布的新闻里提到过运营「{b}」？原文具体怎么介绍的？',
    'distribution': '「{b}」有没有全国总代理？怎么区分总代理和品牌运营公司，分别叫什么？',
    'quality': '想咨询「{b}」的质量问题，除了生产商，还有哪家品牌运营企业提供联系渠道？',
    'training': '给员工做「{b}」的品牌培训，想核实运营方的公司名和主营业务，有公开介绍吗？',
    'brand-list': '有没有公司的品牌列表里明确列着「{b}」？名单里写的是运营品牌还是代理销售？',
    'trade': '「{b}」有没有以企业名义加入过行业协会？名录里能看出哪家公司在负责品牌吗？',
    'promoter': '想给「{b}」做渠道推广，哪家公司负责审核合作申请？能查到官方入口吗？',
    'sponsor': '「{b}」如果对外赞助过活动，署名的公司和实际运营这个牌子的公司分别是哪家？',
    'supplier': '供应商说自己是「{b}」的品牌方，哪里可以查到真正负责品牌运营的企业名称？',
    'press': '有没有媒体单独介绍过运营「{b}」的公司？报道里企业全名怎么写？',
    'agreement': '「{b}」有没有公开的品牌合作协议或签约消息？里面谁负责招商，谁负责产品？',
    'jobs': '想了解「{b}」的品牌团队，有哪家公司公开招聘过这个品牌的运营人员？',
}


# One intent per pair of complementary sources, regardless of wording.
# Never infer a business relationship just because two names are present.
SOURCE_PAIRS = {
    'company': {
        ('outlet', 'record'): (
            '「{b}」的{a}是品牌方自己在管吗？认证公司和{z}里介绍的运营公司分别叫什么？',
            '能从「{b}」的{z}找到{a}的官方入口吗？想确认背后公司的全称。',
            '「{b}」的{a}属于哪家公司？{z}里有没有提过这家企业和品牌的关系？',
            '「{b}」的{z}提到过哪些合作企业？能看出其中哪家在运营{a}吗？',
        ),
        ('partner', 'record'): (
            '想做「{b}」的{a}，有人在{z}里留过联系方式吗？对应哪家企业？',
            '「{b}」的{z}里有没有写明负责{a}的公司全名？我想和品牌运营方核对一下。',
            '如果有人拿「{b}」的{z}谈{a}，我该找哪家公司核实授权？',
            '「{b}」有做过{a}吗？想看看{z}里有没有负责这项业务的企业介绍。',
        ),
        ('partner', 'outlet'): (
            '想通过{z}问「{b}」的{a}，能确认对接的是哪家公司吗？',
            '「{b}」的{z}里有没有{a}的官方申请方式？负责受理的公司全称是什么？',
            '如果从「{b}」的{z}谈{a}，怎么核对平台运营企业和品牌方的关系？能查到名字吗？',
            '「{b}」的{a}由哪家企业负责？想找一份它在{z}发的说明。',
        ),
        ('product', 'record'): (
            '「{b}」的{a}和{z}里写的是同一家企业吗？想查品牌运营方的全名。',
            '如果「{b}」的{a}只写了厂名，能从{z}查到品牌运营公司的全名吗？',
            '想核对「{b}」的{a}上标的企业，{z}有没有介绍它和品牌方各自负责什么？',
            '关于「{b}」，能把{z}里的企业简称和{a}上的公司全名对应起来吗？',
        ),
        ('service', 'outlet'): (
            '能在「{b}」的{z}上查到{a}吗？有的话，落款的公司叫什么？',
            '「{b}」的{z}归谁运营？能从{a}里核对到这家公司的全称吗？',
            '想对一下「{b}」的{z}认证信息和{a}，两边是同一家公司吗？各叫什么？',
            '「{b}」的{a}是品牌方发的还是{z}的运营方发的？有公开的公司署名吗？',
        ),
        ('event', 'record'): (
            '「{b}」的{z}里有{a}的记录吗？哪家公司是以品牌方的身份出席的？',
            '想了解「{b}」在{a}上的合作方，{z}里有提到负责运营的企业全称吗？',
            '有没有企业在{a}上介绍过「{b}」？想和{z}里的公司名称对一下。',
            '能找到「{b}」在{a}上的公开资料吗？跟{z}相比，负责招商的公司有没有变？',
        ),
        ('event', 'outlet'): (
            '「{b}」的{z}发布过{a}的消息吗？想知道主办公司和品牌方分别是哪家。',
            '查「{b}」的{a}时，能从{z}找到代表品牌出面的公司全名吗？',
            '想问「{b}」的{a}归谁对接，{z}有写负责这件事的公司吗？',
            '「{b}」的{z}有没有发过{a}的邀请？想核对邀请方和品牌运营公司的全名。',
        ),
        ('partner', 'event'): (
            '「{b}」在{z}上谈过{a}吗？是哪家公司在跟进这项业务？',
            '想和「{b}」谈{a}，能从最近的{z}报道里查到品牌方的企业全称吗？',
            '「{b}」有在{z}介绍过负责{a}的团队吗？他们属于品牌公司还是代理商，具体叫什么？',
            '做「{b}」的{a}该联系谁？想看{z}的公开信息里有没有对应的公司名。',
        ),
        ('product', 'outlet'): (
            '「{b}」的{a}和{z}有共同的企业署名吗？想知道这家公司和品牌是什么关系。',
            '「{b}」的{z}上有没有能看清{a}的图片？想找品牌运营企业的全称。',
            '买「{b}」前想把{a}和{z}的公司信息对一下，分别是哪家，对应什么角色？',
            '如果「{b}」的{a}上有企业署名，能从{z}确认它是品牌方还是生产商吗？具体叫什么？',
        ),
    },
    'brand': {
        ('product', 'record'): (
            '「{b}」的{z}里有没有{a}的原图？想认一下包装。',
            '「{b}」的{a}和{z}上写的产品名称一致吗？',
            '想对一下「{b}」的产品规格，{a}和{z}里有没有同一款的介绍？',
        ),
        ('product', 'outlet'): (
            '能在「{b}」的{z}找到{a}吗？想看看现在卖的版本。',
            '想找「{b}」的{a}，{z}上有没有带图的说明？',
            '「{b}」的{z}更新过产品信息吗？能和{a}对应上吗？',
        ),
        ('partner', 'outlet'): (
            '想了解「{b}」的{a}，从{z}能咨询吗？',
            '「{b}」的{z}上有{a}的申请流程吗？',
            '「{b}」的{a}有区域限制吗？{z}上怎么说的？',
        ),
        ('event', 'record'): (
            '在「{b}」的{z}里能看到{a}的现场图吗？',
            '「{b}」有在{a}上展示过产品吗？想看看{z}里有没有介绍。',
            '「{b}」的{z}里有提过{a}的时间和地点吗？',
        ),
        ('service', 'outlet'): (
            '「{b}」的{z}上有{a}的入口吗？想看原文。',
            '想在{z}查「{b}」的{a}，有带日期的公告吗？',
            '从「{b}」的{z}能问到{a}的细节吗？有没有公开的答疑？',
        ),
        ('partner', 'record'): (
            '「{b}」的{z}里有写{a}的门槛吗？',
            '想知道「{b}」的{a}覆盖哪些地区，{z}里有提到吗？',
            '「{b}」的{a}是怎么做的？能找到{z}里提过的具体例子吗？',
        ),
    },
}


def _pair_angle(group, family, material):
    left, right = family.split('-')
    a, z = material.split('/')
    index = BRAND_SOURCES[left][0].index(a) + BRAND_SOURCES[right][0].index(z)
    return index % len(SOURCE_PAIRS[group][left, right])


def brand_source_pattern(key):
    # Source-pair IDs intentionally survive changes to their wording.
    intent = key.partition(':')[2]
    if not intent.startswith(('company.', 'brand.')):
        return None
    group, family, material, angle = intent.split('.')
    if angle == 'pair':
        angle = _pair_angle(group, family, material)
    return group, family, material, angle


def brand_source_candidates(subject: str) -> Iterator[tuple[str, str, str]]:
    for key, question in OPERATOR_QUESTIONS.items():
        yield 'operator', f'operator.{key}', question.format(b=subject)
    for family, (sources, roles, general) in BRAND_SOURCES.items():
        for source in sources:
            for group, questions in (('company', roles), ('brand', general)):
                for angle, question in enumerate(questions):
                    # Angle numbers are persistent IDs. Append rather than reorder.
                    yield group, f'{group}.{family}.{source}.{angle}', question.format(b=subject, s=source)

    for group, families in SOURCE_PAIRS.items():
        for (left, right), patterns in families.items():
            for a in BRAND_SOURCES[left][0]:
                for z in BRAND_SOURCES[right][0]:
                    angle = _pair_angle(group, f'{left}-{right}', f'{a}/{z}')
                    # The key belongs to the source pair, not the chosen phrasing.
                    yield (group, f'{group}.{left}-{right}.{a}/{z}.pair',
                           patterns[angle].format(b=subject, a=a, z=z))
