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
