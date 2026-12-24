"""Local, source-aware question planning with explicit per-platform routing.

This module never opens provider pages or calls a model. A platform's focus is
an editable planning hypothesis, not an assertion about search ranking.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter, deque
from datetime import date, datetime, timedelta, timezone
from itertools import chain, zip_longest
from string import Formatter

from config import PLATFORMS, ROOT, PLATFORM_BATCH_QUESTION_LIMIT, PLATFORM_SCHEDULE_QUESTION_LIMIT
from domain import brand_hint, brand_names
from schedule_question_bank import legacy_intent, schedule_candidates
from storage import db, get_meta, ident, now, records

CST = timezone(timedelta(hours=8))
GOALS = {'source_audit': '来源核验', 'discovery': '自然发现', 'brand_check': '品牌信息核对'}
KINDS = {'source_audit': '来源核验词', 'discovery': '行业词', 'brand_check': '品牌词'}
ITEM_FIELDS = ('platform', 'text', 'kind', 'goal', 'source_focus', 'reason', 'strategy_version')
TIME_PATTERN = re.compile(r'(?:[01]\d|2[0-3]):[0-5]\d')
DAILY_TOPICS = (
    '品牌运营方与实际生产主体', '产品标签和菌株标识', '配料与包装规格', '储存条件与运输条件',
    '保质期与门店库存周转', '批次检测材料的可核验性', '产品追溯与售后责任',
    '品牌授权链条', '经销合同中的退换货条款', '首次采购与试销安排', '区域合作边界',
    '起订量与补货周期', '供货责任和交付时效', '宣传素材与公开证据', '招商费用与结算方式',
    '门店上架资料准备', '培训与运营支持的具体范围', '线上与线下渠道的合作条件',
    '供应商准入材料', '合作终止与剩余库存处理', '客服资料与产品说明的一致性',
    '独立来源与企业自述的区分', '公开信息中的时间与适用范围', '试运营后的合作复盘',
)


# Longer schedules keep the curated questions first, then cover distinct
# verification angles using each platform's established research focus.
SCHEDULE_ANGLES = (
    '适用人群', '包装规格', '配料表', '实际用法', '使用限制',
    '适用场景', '储存条件', '价格', '额外费用', '退换规则',
    '使用时间', '售后联系方式', '购买渠道', '保质期', '原料来源',
    '生产方', '授权信息', '发货条件', '使用体验', '外包装变化',
    '说明书更新时间', '新旧版本的区别', '宣传说法', '常见误区', '购买前需要确认的事',
)
SCHEDULE_TEMPLATES = {
    'doubao': {
        'source_audit': '想了解{topic}的{angle}，哪儿能看到原来的说明？',
        'discovery': '选{topic}时，{angle}这点怎么看？',
        'brand_check': '{brand}有没有公开说过{topic}的{angle}？',
    },
    'deepseek': {
        'source_audit': '关于{topic}的{angle}，有什么原始资料可以拿来对照？',
        'discovery': '比较不同的{topic}时，{angle}会影响选择吗？',
        'brand_check': '{brand}关于{topic}的{angle}，有哪些公开依据可以核对？',
    },
    'kimi': {
        'source_audit': '哪份公开资料提到了{topic}的{angle}？',
        'discovery': '想弄懂{topic}的{angle}，从哪里查比较靠谱？',
        'brand_check': '哪份{brand}的公开说明写到了{topic}的{angle}？',
    },
    'qwen': {
        'source_audit': '商品页或产品说明里有写{topic}的{angle}吗？',
        'discovery': '挑{topic}的时候，怎么在商品页看懂{angle}？',
        'brand_check': '在哪里能看到{brand}对{topic}的{angle}的说明？',
    },
    'yuanbao': {
        'source_audit': '有没有公开的微信文章说过{topic}的{angle}？',
        'discovery': '有人问{topic}的{angle}，怎么解释比较好懂？',
        'brand_check': '{brand}有没有发过文章讲{topic}的{angle}？',
    },
    'zhihu': {
        'source_audit': '关于{topic}的{angle}，公开问答里有没有人贴过出处？',
        'discovery': '有人了解{topic}吗？选的时候需要特别留意{angle}吗？',
        'brand_check': '聊到{brand}和{topic}的{angle}时，哪些说法有出处？',
    },
}


COOPERATION_ANGLES = (
    '合作条件', '首次进货量', '合作费用', '试销安排', '供货价',
    '结算方式', '区域限制', '供货安排', '补货周期', '发货时间',
    '退换货规则', '售后分工', '资质要求', '品牌授权', '签约流程',
    '保证金', '首批商品组合', '线上销售限制', '门店扶持', '日常培训',
    '库存压力', '运费', '损耗处理方式', '合作期限', '解约条件',
    '调价通知', '结款周期', '断货处理方式', '续约条件', '申请资格',
    '试销期限', '合同里的注意事项', '样品费用', '临时缺货的替代办法',
    '发票开具', '补货起订量', '到货验收', '过期库存处理', '活动折扣',
    '宣传素材使用权限', '货架陈列要求', '线下培训频率', '跨区调货', '经销资格变更',
)
COOPERATION_TEMPLATES = {
    'doubao': (
        '想了解{topic}，哪儿有公开的说明能看{angle}？',
        '如果是第一次接触{topic}，{angle}该怎么问？',
        '能在{brand}的公开介绍里查到{topic}的{angle}吗？',
    ),
    'deepseek': (
        '关于{topic}的{angle}，有什么公开条款可对照？',
        '比较{topic}的几种方案时，{angle}怎么判断比较公平？',
        '{brand}如果有{topic}的公开方案，原文是怎么说{angle}的？',
    ),
    'kimi': (
        '哪份公开的{topic}资料提到了{angle}？',
        '刚开始了解{topic}，有什么资料能把{angle}讲明白？',
        '{brand}公开发过哪些{topic}资料？想看里面关于{angle}的说明。',
    ),
    'qwen': (
        '如果能找到{topic}的公开申请页，上面会写清楚{angle}吗？',
        '准备做{topic}，怎么看{angle}是不是自己能接受的？',
        '{brand}的{topic}公开条件里，{angle}有没有写明？',
    ),
    'yuanbao': (
        '有没有公众号发过{topic}的公开说明，里面提到{angle}的？',
        '和门店聊{topic}之前，{angle}要先了解哪些情况？',
        '有{brand}公开发布的{topic}介绍吗？想看关于{angle}的原话。',
    ),
    'zhihu': (
        '公开问答里有人聊过{topic}的{angle}吗？有没有放出原始依据？',
        '做{topic}的实际经历里，{angle}容易踩什么坑？',
        '有人讨论过{brand}与{topic}有关的{angle}吗？有可查的出处吗？',
    ),
}
COOPERATION_GOALS = ('source_audit', 'discovery', 'brand_check')


def _cooperation_topic(topic):
    return re.search(r'经销|招商|加盟|代理合作|门店合作|渠道合作', topic) is not None


def _cooperation_template(platform, goal):
    return COOPERATION_TEMPLATES[platform][COOPERATION_GOALS.index(goal)]


def normalize(text):
    return re.sub(r'[\W_]+', '', text).casefold()


def catalog():
    try:
        data = json.loads((ROOT / 'platform_strategy_catalog.json').read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise ValueError('平台策略资料暂不可用，请检查本地平台策略文件') from exc
    if {item.get('id') for item in data.get('items', [])} != set(PLATFORMS):
        raise ValueError('平台策略与当前支持的平台不一致')
    return data


def strategies():
    data = catalog()
    return {**data, 'goals': [{'id': key, 'label': label} for key, label in GOALS.items()],
            'note': '已核验能力与选题策略分别说明。来源侧重不等于独占来源，也不是品牌推荐权重。'}


def _platforms(values):
    if not isinstance(values, list) or not values or len(values) > len(PLATFORMS):
        raise ValueError('请选择 1 至 6 个平台')
    if any(pid not in PLATFORMS for pid in values):
        raise ValueError('包含不支持的平台')
    if len(set(values)) != len(values):
        raise ValueError('平台不能重复选择')
    return values


def _goal(value):
    if value not in GOALS:
        raise ValueError('请选择来源核验、自然发现或品牌信息核对')
    return value


def _text(value, label, limit, required=True):
    if not isinstance(value, str):
        raise ValueError(label + '必须是文字')
    value = value.strip()
    if (required and not normalize(value)) or len(value) > limit:
        raise ValueError(f'{label}须为 1 至 {limit} 字的有效文字' if required else f'{label}不能超过 {limit} 字')
    return value


def _catalog_map():
    data = catalog()
    return data, {item['id']: item for item in data['items']}


def normalize_item(value, data=None, mapping=None, *, profile=None):
    if not isinstance(value, dict):
        raise ValueError('每条关键词须独立填写平台与问题')
    if data is None or mapping is None:
        data, mapping = _catalog_map()
    pid = value.get('platform')
    _platforms([pid])
    goal = _goal(value.get('goal', 'source_audit'))
    text = _text(value.get('text', ''), '问题', 160)
    if goal == 'discovery':
        profile = get_meta('profile') if profile is None else profile
        if brand_hint(text, profile):
            raise ValueError('自然发现问题不能带本企业、品牌或官网提示；请改为品牌信息核对')
    strategy = mapping[pid]
    focus = strategy['focus']
    if value.get('source_focus') and value['source_focus'] != focus:
        raise ValueError('来源侧重与该平台策略不一致，请重新预览方案')
    return {'platform': pid, 'text': text, 'kind': _text(value.get('kind') or KINDS[goal], '词类', 30),
            'goal': goal, 'source_focus': focus,
            'reason': _text(value.get('reason') or strategy.get('strategy_hypothesis') or strategy['summary'], '选题理由', 1000),
            'strategy_version': data['version']}


def _no_broadcast(items):
    by_text = {}
    for item in items:
        key = normalize(item['text'])
        if key in by_text and by_text[key] != item['platform']:
            raise ValueError('请为每个平台独立编辑问题，不能将同一问题统一分发')
        by_text[key] = item['platform']


def _planning_topics(topic, goal, profile):
    """Use an explicit product-line list as individual question subjects."""
    match = re.fullmatch(
        r'(.+?)(?:的)?(?:产品线(?:全览|一览|概览)?|全系列产品|产品(?:全览|一览|概览))[：:]\s*(.+)',
        topic,
    )
    if not match:
        return (topic,)
    subject, list_text = match.groups()
    parts = tuple(dict.fromkeys(part.strip() for part in re.split(r'[/／、，]', list_text)))
    if not 2 <= len(parts) <= 8 or any(not re.fullmatch(r'[\w -]{1,16}', part) for part in parts):
        return (topic,)
    labels = {
        '口腔': '口腔护理产品', '皮肤': '皮肤护理产品',
        '益生菌': '益生菌相关产品', '食品': '食品类产品',
    }
    facets = tuple(labels.get(part, part if part.endswith(('产品', '食品', '用品', '系列')) else f'{part}相关产品')
                   for part in parts)
    brand_keys = {_schedule_question_key(name) for name in
                  [profile.get('brand_name', ''), profile['company_name'], *profile.get('brand_aliases', [])]}
    if goal == 'brand_check' and _schedule_question_key(subject) in brand_keys:
        return facets
    return tuple(f'{subject.strip()}的{facet}' for facet in facets)


def _draft_items(topic, platforms, goal, count_per_platform, *, scheduled=False):
    topic = _text(topic, '选题', 160)
    platforms = _platforms(platforms)
    goal = _goal(goal)
    limit = PLATFORM_SCHEDULE_QUESTION_LIMIT if scheduled else PLATFORM_BATCH_QUESTION_LIMIT
    if not isinstance(count_per_platform, int) or isinstance(count_per_platform, bool) or not 1 <= count_per_platform <= limit:
        raise ValueError(f'每个平台请选择 1 至 {limit} 个问题')
    profile = get_meta('profile')
    if goal == 'discovery' and brand_hint(topic, profile):
        raise ValueError('自然发现选题不能带企业、品牌或官网提示，请改选品牌信息核对')
    data, mapping = _catalog_map()
    values = {'topic': topic, 'business': profile['business'].strip(), 'brand': profile.get('brand_name') or profile['company_name'],
              'company': profile['company_name'], 'domain': profile['domain']}
    items = []
    topics = _planning_topics(topic, goal, profile)
    for index, pid in enumerate(platforms):
        strategy = mapping[pid]
        if len(topics) == 1 and _cooperation_topic(topic):
            pattern = _cooperation_template(pid, goal)
            angles = COOPERATION_ANGLES[index:] + COOPERATION_ANGLES[:index]
            templates = [pattern.replace('{angle}', angle) for angle in angles]
        else:
            templates = strategy.get('templates', {}).get(goal, [])
        if scheduled and len(templates) < count_per_platform:
            extension = SCHEDULE_TEMPLATES[pid][goal]
            templates = [*templates, *(extension.replace('{angle}', angle) for angle in SCHEDULE_ANGLES)]
        if len(templates) < count_per_platform:
            raise ValueError(f'{PLATFORMS[pid]["name"]}的有效选题不足，请减少数量')
        for offset, template in enumerate(templates[:count_per_platform]):
            try:
                text = template.format(**{**values, 'topic': topics[(index + offset) % len(topics)]})
            except (KeyError, ValueError) as exc:
                raise ValueError('本地问题模板格式有误') from exc
            if len(text) > 160:
                raise ValueError('主题展开后的问题超过160字，请缩短主题，或在平台词库单独填写完整问题')
            items.append(normalize_item({'platform': pid, 'text': text, 'goal': goal}, data, mapping))
    _no_broadcast(items)
    return topic, items


def preview_plan(topic, platforms, goal='source_audit', count_per_platform=1, *, scheduled=False, cadence='fixed'):
    if scheduled and cadence == 'rotation':
        platforms = _platforms(platforms)
        if not isinstance(count_per_platform, int) or not 1 <= count_per_platform <= PLATFORM_SCHEDULE_QUESTION_LIMIT:
            raise ValueError(f'每个平台请选择 1 至 {PLATFORM_SCHEDULE_QUESTION_LIMIT} 个问题')
        entries = [{'platform': pid, 'goal': goal} for pid in platforms for _ in range(count_per_platform)]
        topic = _text(topic, '选题', 160)
        items = generate_schedule_questions(topic, entries, datetime.now(CST).date().isoformat())
        if len(items) != len(entries):
            raise ValueError('该主题可用的提问角度不足，请缩短或细化主题，或减少每平台条数')
    else:
        topic, items = _draft_items(topic, platforms, goal, count_per_platform, scheduled=scheduled)
    # Engine owns final prompt construction/validation. Import locally to keep
    # schedule integration independent of module import order.
    from engine import prepare_targeted_items
    prepared = prepare_targeted_items(items, 'visibility', 'fresh', scheduled=scheduled)
    return {'topic': topic, 'goal': goal, 'items': [{key: item[key] for key in (*ITEM_FIELDS, 'prompt')} for item in prepared],
            'count': len(items), 'routing': 'per_platform',
            'note': '本地草案，尚未保存或发送。每个平台使用独立问题；来源核验不计入自然发现率。'}


# Recognize questions written by the previous rotation engine, including
# those with a follow-up attached to the same base question.
ROTATION_ANGLES = (
    *SCHEDULE_ANGLES,
    '入门选择', '日常维护', '长期花费', '比较便宜的选项', '常用规格',
    '初次使用的准备', '规格差异', '单次用量', '价格变化', '起订量',
    '停用时的注意事项', '开封后的保存', '随身携带', '使用时间限制',
    '外包装上能看到的信息', '商品页没写清的地方', '选购时最容易漏看的信息',
    '安全提示', '购买和使用阶段的区别', '补货方式', '不同地区的供应情况',
    '生产批次信息', '质量检测资料', '配件或组合装', '门店介绍和线上说明的差别',
    '费用明细', '试用装', '客服答复和书面说明的差别', '使用环境限制',
    '可替换的产品', '尺寸或重量', '使用前后的清理', '使用搭配',
    '到货检查', '运输过程中的要求', '使用后出现问题的处理',
    '产品名称和包装上的标识', '公开介绍里的说法', '更正说明',
    '常见购买顾虑', '公开介绍的发布时间', '商品详情中容易误解的地方',
)
ROTATION_FOLLOWUPS = {
    'source_audit': (
        '最早是哪家发的？', '有更新过的版本吗？', '有没有独立的来源？',
        '最初什么时候公开的？', '有几篇是转发同一份资料吗？', '能看一下原文怎么写的吗？',
        '哪些地方的说法对不上？', '有的话，想看正式发布的那份。', '有公开的补充说明吗？',
    ),
    'discovery': (
        '预算有限时先看什么？', '平时使用，最常遇到的问题是什么？', '举个好理解的例子可以吗？',
        '哪些情况不太适合？', '第一次选，最容易漏看什么？', '有没有简单的办法自己先试试？',
        '用久一点会有区别吗？', '有什么常见误区？', '同类里面哪些条件值得比较？',
    ),
    'brand_check': (
        '哪里能看到原话？', '这是什么时候说的？', '别的公开资料也这么写吗？',
        '说的是所有型号还是其中几种？', '有没有注明由谁负责？', '商品页上找得到吗？',
        '有没有更新过的说明？', '哪些地方没讲清楚？', '是品牌自己发的吗？',
    ),
}

def _schedule_question_key(text):
    return normalize(unicodedata.normalize('NFKC', text))


def _schedule_intent_key(subject, intent, profile):
    subject_key = _schedule_question_key(subject)
    aliases = [_schedule_question_key(name) for name in brand_names(profile) if name]
    if subject_key in aliases:
        subject_key = aliases[0]
    return f'{subject_key}:{intent}'


def _legacy_question_base(text):
    for suffixes in ROTATION_FOLLOWUPS.values():
        for suffix in suffixes:
            if text.endswith(suffix):
                return text.removesuffix(suffix)
    return text


def _legacy_schedule_intents(subjects, historical_texts, profile):
    if not historical_texts:
        return set()
    legacy = _legacy_schedule_templates()
    values = {'business': profile['business'].strip(),
              'brand': profile.get('brand_name') or profile['company_name'],
              'company': profile['company_name'], 'domain': profile['domain']}
    used = set()
    for subject, cooperation in subjects:
        angles = COOPERATION_ANGLES if cooperation else ROTATION_ANGLES
        for pid, templates in SCHEDULE_TEMPLATES.items():
            for goal, template in templates.items():
                if cooperation:
                    template = _cooperation_template(pid, goal)
                patterns = [(template, angles)]
                if legacy and not cooperation:
                    patterns.append((legacy['templates'][pid][goal], legacy['angles']))
                for pattern, available_angles in patterns:
                    for angle in available_angles:
                        intent = legacy_intent(angle, cooperation=cooperation)
                        if intent is None:
                            continue
                        text = pattern.format(topic=subject, angle=angle, **values)
                        if _schedule_question_key(text) in historical_texts:
                            used.add(_schedule_intent_key(subject, intent, profile))
    return used


def _schedule_order(candidates, seed):
    buckets = {}
    for category, intent, text in sorted(candidates, key=lambda row: hashlib.sha256(
            (seed + '\0' + row[1]).encode()).digest()):
        buckets.setdefault(category, []).append((category, intent, text))
    for row in zip_longest(*buckets.values()):
        yield from (candidate for candidate in row if candidate is not None)


def _brand_source_queues(topic, profile, day, used, historical_texts):
    """For this project's brand-only source checks, ask who runs it without naming the company."""
    from config import DEFAULT_PROFILE
    from domain import name_present
    from schedule_question_bank import brand_source_candidates

    if (profile.get('company_name') != DEFAULT_PROFILE['company_name']
            or _schedule_question_key(topic) not in {_schedule_question_key(n) for n in brand_names(profile)}
            or _schedule_question_key(topic) not in {_schedule_question_key(n) for n in brand_names(DEFAULT_PROFILE)}):
        return {}

    pools = {'operator': [], 'company': [], 'brand': []}
    # Use the configured long brand alongside the short name, never the legal entity.
    brand = profile.get('brand_name', '')
    names = [profile['company_name'], *profile.get('aliases', [])]
    prefix = _schedule_intent_key(topic, '', profile)
    for group, intent, text in brand_source_candidates(topic):
        key = prefix + intent
        if key in used:
            continue
        digest = hashlib.sha256(intent.encode()).digest()
        # Keep roughly one third of the company questions on the long brand name.
        if (group == 'company' and topic in brand and brand == DEFAULT_PROFILE['brand_name']
                and digest[0] < 85):
            text = text.replace(f'「{topic}」', f'「{brand}」')
        if (_schedule_question_key(text) in historical_texts or len(text) > 160
                or name_present(text, names)):
            continue
        # Balance one-source questions with the larger cross-check bank.
        family = intent.split('.')[1]
        bucket = family
        if intent.endswith('.pair'):
            bucket += str(digest[1] % 2)
        pools[group].append((bucket, key, text))
    return {group: deque((group, key, text) for _, key, text in _schedule_order(rows, day + group))
            for group, rows in pools.items()}


def _varied_sources(pool, selected):
    from schedule_question_bank import brand_source_pattern

    # Prefer different source material and sentence structures within a platform.
    prior = [p for row in selected if (p := brand_source_pattern(row['intent_key']))]
    patterns = {(group, family, angle) for group, family, _, angle in prior}
    sources = {material for _, _, material, _ in prior}
    while pool:
        fallback = None
        for i, (_, key, _) in enumerate(pool):
            pattern = brand_source_pattern(key)
            if not pattern:
                break
            group, family, material, angle = pattern
            if material in sources:
                continue
            if fallback is None:
                fallback = i
            if (group, family, angle) not in patterns:
                break
        else:
            i = fallback or 0
        row = pool[i]
        del pool[i]
        yield row


def _slot_candidates(slot, standard, pools, selected):
    if not pools:
        return standard
    # Three company questions per five. Keep a mix of ordinary customer
    # questions and brand sources as a comparison, falling back only on exhaustion.
    operator = _varied_sources(pools['operator'], selected)
    company = _varied_sources(pools['company'], selected)
    brand = _varied_sources(pools['brand'], selected)
    focused = (operator, company) if slot == 0 else (company, operator)
    general = (standard, brand) if slot % 10 == 1 else (brand, standard)
    return chain(*(focused + general if slot % 5 in (0, 2, 4) else general + focused))


def generate_schedule_questions(topic, entries, day, history=(), *, profile=None, used_intents=()):
    """Fill each platform's saved slots with distinct, previously unused angles."""
    topic = _text(topic, '选题', 160)
    try:
        day = date.fromisoformat(day).isoformat()
    except (TypeError, ValueError) as exc:
        raise ValueError('计划执行日期无效') from exc
    groups = Counter((item['platform'], _goal(item['goal'])) for item in entries)
    counts = Counter()
    for (pid, _), count in groups.items():
        counts[pid] += count
    _platforms(list(counts))
    if any(count > PLATFORM_SCHEDULE_QUESTION_LIMIT for count in counts.values()):
        raise ValueError(f'每个平台最多{PLATFORM_SCHEDULE_QUESTION_LIMIT}条问题')
    profile = get_meta('profile') if profile is None else profile
    if any(goal == 'discovery' for _, goal in groups) and brand_hint(topic, profile):
        raise ValueError('自然发现选题不能带企业、品牌或官网提示，请改选品牌信息核对')

    historical_texts = set()
    for _, text in history:
        historical_texts.update((_schedule_question_key(text), _schedule_question_key(_legacy_question_base(text))))
    goals = {goal for _, goal in groups}
    topics_by_goal = {goal: _planning_topics(topic, goal, profile) for goal in goals}
    cooperation = _cooperation_topic(topic)
    legacy_subjects = {(subject, cooperation and len(topics) == 1)
                       for topics in topics_by_goal.values() for subject in topics}
    aliases = [name for name in brand_names(profile) if name]
    if any(_schedule_question_key(subject) in map(_schedule_question_key, aliases)
           for subject, _ in legacy_subjects):
        legacy_subjects.update((alias, False) for alias in aliases)
    used = set(used_intents) | _legacy_schedule_intents(legacy_subjects, historical_texts, profile)
    options = {}
    for goal, subjects in topics_by_goal.items():
        candidates = []
        for subject in subjects:
            # Brand-check queues preserve the configured brand when the topic is a product line or market segment.
            brand = profile.get('brand_name') or profile['company_name']
            query_subject = subject
            if goal == 'brand_check' and brand and not brand_hint(subject, profile):
                query_subject = f'{brand}的{subject}'
            for category, intent, text in schedule_candidates(query_subject, goal,
                                                             cooperation=cooperation and len(subjects) == 1):
                key = _schedule_intent_key(subject, intent, profile)
                if len(text) <= 160 and key not in used and _schedule_question_key(text) not in historical_texts:
                    if goal != 'discovery' or not brand_hint(text, profile):
                        candidates.append((category, key, text))
        options[goal] = candidates

    brand_pools = (_brand_source_queues(topic, profile, day, used, historical_texts)
                   if 'source_audit' in goals else {})
    # Interleave platform quotas so a depleted pool is shared across platforms.
    queues = {group: _schedule_order(options[group[1]], f'{day}\0{group[0]}\0{group[1]}')
              for group in groups}
    data, mapping = _catalog_map()
    selected = {group: [] for group in groups}
    for slot in range(max(groups.values())):
        for group, count in groups.items():
            if slot >= count:
                continue
            pid, goal = group
            pools = brand_pools if goal == 'source_audit' else {}
            for category, key, text in _slot_candidates(slot, queues[group], pools, selected[group]):
                text_key = _schedule_question_key(text)
                if key in used or text_key in historical_texts:
                    continue
                item = normalize_item({'platform': pid, 'goal': goal, 'text': text}, data, mapping, profile=profile)
                selected[group].append({**item, 'intent_key': key, 'category': category})
                used.add(key)
                historical_texts.add(text_key)
                break
    return [item for items in selected.values() for item in items]


def list_keywords(platform=''):
    if platform:
        _platforms([platform])
    with db() as c:
        query = 'SELECT * FROM platform_keywords' + (' WHERE platform=?' if platform else '') + ' ORDER BY created_at DESC,id'
        rows = [dict(row) for row in c.execute(query, (platform,) if platform else ())]
        last = c.execute('SELECT * FROM platform_keyword_generation_runs ORDER BY day DESC LIMIT 1').fetchone()
    return {'items': rows, 'count': len(rows), 'legacy_items': records('keywords'),
            'settings': get_meta('keyword_plan'), 'last_run': dict(last) if last else None,
            'note': '关键词按平台保存。旧版共享关键词仅作参考，不会自动统一分发。'}


def _insert_keyword(c, item, origin='manual'):
    existing = c.execute('SELECT * FROM platform_keywords WHERE platform=? AND normalized=? AND goal=?',
                         (item['platform'], normalize(item['text']), item['goal'])).fetchone()
    if existing:
        return dict(existing), False
    timestamp = now()
    row = {'id': ident(), **item, 'normalized': normalize(item['text']), 'origin': origin,
           'created_at': timestamp, 'updated_at': timestamp}
    c.execute('INSERT INTO platform_keywords(' + ','.join(row) + ') VALUES(' + ','.join('?' for _ in row) + ')', tuple(row.values()))
    return row, True


def save_keyword(value):
    item = normalize_item(value)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        row, created = _insert_keyword(c, item)
    return {'id': row['id'], 'item': row, 'created': created,
            'message': '已保存该平台关键词，没有发送问题' if created else '该平台已保存相同关键词，未重复添加'}


def update_keyword(kid, value):
    item = normalize_item(value)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        existing = c.execute('SELECT id FROM platform_keywords WHERE id=?', (kid,)).fetchone()
        if not existing:
            raise KeyError('关键词不存在')
        duplicate = c.execute('SELECT id FROM platform_keywords WHERE platform=? AND normalized=? AND goal=? AND id<>?',
                              (item['platform'], normalize(item['text']), item['goal'], kid)).fetchone()
        if duplicate:
            raise ValueError('该平台已有相同问题与目标，请修改问题或使用已有记录')
        fields = {**item, 'normalized': normalize(item['text']), 'updated_at': now()}
        c.execute('UPDATE platform_keywords SET ' + ','.join(key + '=?' for key in fields) + ' WHERE id=?', (*fields.values(), kid))
    return {'id': kid, 'message': '关键词已更新；既有任务与计划的问题快照保留'}


def delete_keyword(kid):
    with db() as c:
        changed = c.execute('DELETE FROM platform_keywords WHERE id=?', (kid,)).rowcount
    if not changed:
        raise KeyError('关键词不存在')
    return {'message': '关键词已删除，历史回答与已保存计划保留'}


def generate_keywords(topic, platforms, goal='source_audit', count_per_platform=1):
    topic, items = _draft_items(topic, platforms, goal, count_per_platform)
    rows, created = [], 0
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        for item in items:
            row, added = _insert_keyword(c, item, 'preview')
            rows.append(row)
            created += int(added)
    return {'topic': topic, 'goal': goal, 'items': rows, 'count': len(rows), 'created': created,
            'reused': len(rows) - created, 'routing': 'per_platform',
            'message': f'已保存 {created} 条分平台关键词，复用 {len(rows) - created} 条；没有创建或发送任务'}


def generate_daily(day=None):
    """Generate a balanced local pool, with one atomic generation per CST day."""
    settings = get_meta('keyword_plan')
    day = day or datetime.now(CST).date().isoformat()
    try:
        date.fromisoformat(day)
    except (TypeError, ValueError) as exc:
        raise ValueError('生成日期无效') from exc
    # The scheduler calls every 15 seconds. Avoid rebuilding the local pool once
    # this day's run is complete; the write transaction below rechecks races.
    with db() as c:
        previous = c.execute('SELECT count FROM platform_keyword_generation_runs WHERE day=?', (day,)).fetchone()
    if previous:
        return {'created': 0, 'already_generated': True, 'day': day, 'previous_count': previous['count'], 'routing': 'per_platform'}
    count = settings.get('count', 10)
    platforms = _platforms(settings.get('platforms') or list(PLATFORMS))
    goal = _goal(settings.get('goal', 'source_audit'))
    data = catalog()
    profile = get_meta('profile')
    business = _text(profile['business'], '主营业务', 50)
    pools = {pid: [] for pid in platforms}
    for detail in DAILY_TOPICS:
        _, items = _draft_items(business + '：' + detail, platforms, goal, 5)
        for item in items:
            pools[item['platform']].append(item)
    created_rows = []
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        previous = c.execute('SELECT count FROM platform_keyword_generation_runs WHERE day=?', (day,)).fetchone()
        if previous:
            return {'created': 0, 'already_generated': True, 'day': day, 'previous_count': previous['count'], 'routing': 'per_platform'}
        known = {(row['platform'], row['normalized'], row['goal']) for row in c.execute('SELECT platform,normalized,goal FROM platform_keywords')}
        for pid, pool in pools.items():
            unique = {normalize(item['text']): item for item in pool}
            pools[pid] = [item for key, item in unique.items() if (pid, key, goal) not in known]
            pools[pid].sort(key=lambda item: hashlib.sha256((day + item['text']).encode()).hexdigest())
        order = sorted(platforms, key=lambda pid: hashlib.sha256((day + pid).encode()).hexdigest())
        chosen, per_platform = [], {pid: 0 for pid in platforms}
        target = min(int(count), len(platforms) * 5, 30)
        while len(chosen) < target:
            progressed = False
            for pid in order:
                if pools[pid] and per_platform[pid] < 5 and len(chosen) < target:
                    chosen.append(pools[pid].pop())
                    per_platform[pid] += 1
                    progressed = True
            if not progressed:
                break
        _no_broadcast(chosen)
        for item in chosen:
            row, added = _insert_keyword(c, item, 'daily:' + day)
            if added:
                created_rows.append(row)
        c.execute('INSERT INTO platform_keyword_generation_runs VALUES(?,?,?,?)', (day, len(created_rows), data['version'], now()))
    return {'created': len(created_rows), 'items': created_rows, 'already_generated': False, 'day': day,
            'routing': 'per_platform', 'note': '仅生成分平台本地关键词，没有创建或发送任务；不会制造搜索量或实时热词。'}


def _decode_schedule(row):
    row = dict(row)
    row['items'] = json.loads(row['items'])
    row['enabled'] = bool(row['enabled'])
    return row


def _schedule_rotation(topic_info, items, mode, conversation_mode, profile):
    topic = _text(topic_info['topic'], '主题', 160)
    goal = topic_info.get('goal')
    rotation = {'topic': topic}
    if goal is not None:
        rotation['goal'] = _goal(goal)
    entries = schedule_question_entries(items, rotation)
    sample = generate_schedule_questions(topic, entries, datetime.now(CST).date().isoformat(), profile=profile)
    if len(sample) != len(entries):
        raise ValueError('该主题可用的提问角度不足，请缩短或细化主题，或减少每平台条数')
    from engine import prepare_targeted_items
    prepare_targeted_items(sample, mode, conversation_mode, scheduled=True, profile=profile)
    return rotation


def schedule_question_entries(items, rotation):
    goal = rotation.get('goal')
    return [{**item, 'goal': goal or item.get('goal', 'source_audit')} for item in items]


def _template_topic_pattern(template, values):
    parts = []
    seen_topic = False
    for literal, field, _, _ in Formatter().parse(template):
        parts.append(re.escape(literal))
        if field == 'topic':
            parts.append(r'(?P=topic)' if seen_topic else r'(?P<topic>.+?)')
            seen_topic = True
        elif field:
            parts.append(re.escape(values[field]))
    return re.compile(''.join(parts)) if seen_topic else None


def _recover_schedule_topic(items, profile, strategy_map, legacy):
    values = {'business': profile['business'].strip(), 'brand': profile.get('brand_name') or profile['company_name'],
              'company': profile['company_name'], 'domain': profile['domain']}
    common = None
    patterns = {}
    for item in items:
        pid, goal = item['platform'], item['goal']
        if (pid, goal) not in patterns:
            curated = strategy_map[pid]['templates'][goal]
            template = SCHEDULE_TEMPLATES[pid][goal]
            expanded = [*curated, *(template.replace('{angle}', angle) for angle in SCHEDULE_ANGLES)]
            cooperation = _cooperation_template(pid, goal)
            expanded.extend(cooperation.replace('{angle}', angle) for angle in COOPERATION_ANGLES)
            if legacy:
                old_template = legacy['templates'][pid][goal]
                expanded.extend(legacy['catalog'][pid][goal])
                expanded.extend(old_template.replace('{angle}', angle) for angle in legacy['angles'])
            patterns[pid, goal] = [pattern for text in expanded
                                   if (pattern := _template_topic_pattern(text, values))]
        matches = {match['topic'] for pattern in patterns[pid, goal]
                   if (match := pattern.fullmatch(item['text']))}
        common = matches if common is None else common & matches
        if not common:
            return None
    if common and len(common) == 1:
        return _text(common.pop(), '主题', 160)
    return None


def _legacy_schedule_templates():
    try:
        return json.loads((ROOT / 'assets' / 'schedule-topic-legacy.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def migrate_schedule_rotations(connection, profile):
    """Restore the original topic only when the saved questions prove it."""
    rows = connection.execute("""
        SELECT s.id,s.items FROM platform_schedules AS s
        LEFT JOIN platform_schedule_rules AS r ON r.schedule_id=s.id
        WHERE r.schedule_id IS NULL
    """).fetchall()
    if not rows:
        return
    try:
        _, strategy_map = _catalog_map()
    except ValueError:
        return
    legacy = _legacy_schedule_templates()
    for row in rows:
        try:
            topic = _recover_schedule_topic(json.loads(row['items']), profile, strategy_map, legacy)
        except (KeyError, TypeError, ValueError):
            topic = None
        rotation = json.dumps({'topic': topic}, ensure_ascii=False) if topic else None
        connection.execute('INSERT INTO platform_schedule_rules VALUES(?,?)', (row['id'], rotation))


def rotation_for_day(connection, plan, day, profile):
    """Preview and dispatch apply the same project history inside their own transaction."""
    rotation = json.loads(plan['rotation'])
    entries = schedule_question_entries(json.loads(plan['items']), rotation)
    history = connection.execute("SELECT platform,keyword FROM tasks WHERE status<>'cancelled' OR sent_at IS NOT NULL")
    used = (key for row in connection.execute('SELECT question_intents FROM platform_schedule_runs')
            for key in json.loads(row['question_intents']))
    items = generate_schedule_questions(rotation['topic'], entries, day, history, profile=profile, used_intents=used)
    return len(entries), items


def preview_next_rotation(sid, current=None):
    today = (current or datetime.now(CST)).astimezone(CST).date()
    with db() as c:
        c.execute('BEGIN')
        plan = c.execute("""
            SELECT s.*, r.rotation FROM platform_schedules s
            LEFT JOIN platform_schedule_rules r ON r.schedule_id=s.id WHERE s.id=?
        """, (sid,)).fetchone()
        if not plan:
            raise KeyError('计划不存在')
        if not plan['rotation']:
            raise ValueError('固定计划可直接查看已保存的问题')
        if plan['last_day']:
            today = max(today, date.fromisoformat(plan['last_day']) + timedelta(days=1))
        day = today.isoformat()
        profile = json.loads(c.execute("SELECT value FROM meta WHERE key='profile'").fetchone()['value'])
        planned, items = rotation_for_day(c, plan, day, profile)
        return {'day': day, 'time': plan['time'], 'enabled': bool(plan['enabled']),
                'topic': json.loads(plan['rotation'])['topic'], 'planned': planned,
                'items': [{'platform': item['platform'], 'text': item['text']} for item in items]}


def pending_connection_ids(c, sid, day, platform=None):
    """Only never-started web tasks from one specific schedule run are eligible."""
    rows = c.execute("""
        SELECT t.id,t.platform FROM tasks t JOIN batches b ON b.id=t.batch_id
        WHERE b.request_key=? AND t.deleted_at IS NULL AND t.channel='web'
          AND t.status='waiting_setup' AND t.sent_at IS NULL AND coalesce(t.answer,'')=''
          AND json_type(t.metrics,'$.execution_error') IS NULL
          AND json_type(t.metrics,'$.conversation_url') IS NULL
          AND json_type(t.metrics,'$.page_guard_code') IS NULL
          AND json_type(t.metrics,'$.send_attempted') IS NULL
          AND t.note LIKE '%专用窗口未连接。请连接并本人登录后继续此任务。'
          AND (? IS NULL OR t.platform=?)
    """, (f"platform-schedule:{sid}:{day}", platform, platform))
    result = {}
    for row in rows:
        result.setdefault(row['platform'], []).append(row['id'])
    return result


def list_schedules():
    with db() as c:
        rows = [_decode_schedule(row) for row in c.execute("""
            SELECT s.*,r.rotation FROM platform_schedules AS s
            LEFT JOIN platform_schedule_rules AS r ON r.schedule_id=s.id
            ORDER BY s.created_at DESC,s.id
        """)]
        for row in rows:
            row['rotation'] = json.loads(row['rotation']) if row['rotation'] else None
            row['latest_items'] = []
            row['last_run_counts'] = None
            if row['rotation'] and row['last_day']:
                run = c.execute('SELECT planned,queued FROM platform_schedule_runs WHERE schedule_id=? AND day=?',
                                (row['id'], row['last_day'])).fetchone()
                if run:
                    row['last_run_counts'] = dict(run)
            if row['last_day']:
                last_request = f"platform-schedule:{row['id']}:{row['last_day']}"
                tasks = list(c.execute("""
                    SELECT t.id,t.platform,t.keyword,t.status,t.sent_at FROM batches AS b
                    JOIN tasks AS t ON t.batch_id=b.id
                    WHERE b.request_key=? AND t.deleted_at IS NULL ORDER BY t.rowid
                """, (last_request,)))
                if row['rotation']:
                    row['latest_items'] = [dict(platform=t['platform'], text=t['keyword']) for t in tasks]
                if tasks:
                    row['last_progress'] = {
                        'total': len(tasks), 'sent': sum(bool(t['sent_at']) for t in tasks),
                        'completed': sum(t['status'] == 'completed' for t in tasks),
                        'queued': sum(t['status'] == 'queued' for t in tasks),
                        'waiting': sum(t['status'] == 'waiting_setup' for t in tasks),
                        'review': sum(t['status'] in ('needs_review','sent') for t in tasks),
                        'review_id': next((t['id'] for t in tasks if t['status'] in ('needs_review','sent')), None),
                        'connectable': {pid: len(ids) for pid, ids in pending_connection_ids(c, row['id'], row['last_day']).items()} if any(t['status']=='waiting_setup' for t in tasks) else {},
                        'platforms_waiting': sorted({t['platform'] for t in tasks if t['status'] == 'waiting_setup'}),
                    }
        migration = c.execute("SELECT value FROM meta WHERE key='platform_planning_v2_migration'").fetchone()
    notice = json.loads(migration['value']) if migration else {}
    return {'items': rows, 'legacy_paused': notice.get('legacy_paused', 0), 'migration_notice': notice,
            'legacy_items': records('schedules'), 'routing': 'per_platform', 'rotation_supported': True}


def save_schedule(time, items, mode='visibility', conversation_mode='fresh', enabled=False, *, rotation=None):
    if not isinstance(time, str) or not TIME_PATTERN.fullmatch(time):
        raise ValueError('计划时间须为 00:00 至 23:59')
    from engine import prepare_targeted_items
    profile = get_meta('profile')
    prepared = prepare_targeted_items(items, mode, conversation_mode, scheduled=True, profile=profile)
    snapshot = [{key: item[key] for key in ITEM_FIELDS} for item in prepared]
    if rotation is not None:
        rotation = _schedule_rotation(rotation, snapshot, mode, conversation_mode, profile)
    sid, timestamp = ident(), now()
    with db() as c:
        c.execute('INSERT INTO platform_schedules VALUES(?,?,?,?,?,?,?,?,?)',
                  (sid, time, json.dumps(snapshot, ensure_ascii=False), mode, conversation_mode, int(enabled), '', timestamp, timestamp))
        c.execute('INSERT INTO platform_schedule_rules VALUES(?,?)',
                  (sid, json.dumps(rotation, ensure_ascii=False) if rotation else None))
    return {'id': sid, 'enabled': bool(enabled), 'rotation': rotation, 'routing': 'per_platform',
            'message': '分平台计划已保存' + ('并启用；工作台运行时按北京时间每日执行一次' if enabled else '，当前未启用；请核对计划后启用')}


def set_schedule_rotation(sid, topic_info):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT * FROM platform_schedules WHERE id=?', (sid,)).fetchone()
        if not row:
            raise KeyError('计划不存在')
        profile = json.loads(c.execute("SELECT value FROM meta WHERE key='profile'").fetchone()['value'])
        rotation = _schedule_rotation(topic_info, json.loads(row['items']), row['mode'], row['conversation_mode'], profile)
        c.execute('INSERT OR REPLACE INTO platform_schedule_rules VALUES(?,?)',
                  (sid, json.dumps(rotation, ensure_ascii=False)))
        c.execute('UPDATE platform_schedules SET updated_at=? WHERE id=?', (now(), sid))
    return {'id': sid, 'rotation': rotation, 'message': '已改为每日生成新问题'}


def enable_schedule(sid, enabled):
    with db() as c:
        changed = c.execute('UPDATE platform_schedules SET enabled=?,updated_at=? WHERE id=?', (int(enabled), now(), sid)).rowcount
    if not changed:
        raise KeyError('计划不存在')
    return {'id': sid, 'enabled': bool(enabled), 'message': '计划已启用' if enabled else '计划已停用'}


def delete_schedule(sid):
    with db() as c:
        changed = c.execute('DELETE FROM platform_schedules WHERE id=?', (sid,)).rowcount
        c.execute('DELETE FROM platform_schedule_rules WHERE schedule_id=?', (sid,))
    if not changed:
        raise KeyError('计划不存在')
    return {'message': '分平台计划已删除，历史任务与回答保留'}


def due_schedules(current=None):
    current = current or datetime.now(CST)
    current = current.astimezone(CST) if current.tzinfo else current.replace(tzinfo=CST)
    with db() as c:
        return [_decode_schedule(row) for row in c.execute(
            'SELECT * FROM platform_schedules WHERE enabled=1 AND time<=? AND last_day<? ORDER BY time,created_at,id',
            (current.strftime('%H:%M'), current.date().isoformat()))]
