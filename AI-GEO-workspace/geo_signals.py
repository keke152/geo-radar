"""Read-only editorial signals from a project's observed consumer-web answers."""

from collections import defaultdict
from datetime import datetime
from typing import NamedTuple

from config import PLATFORMS
from domain import brand_names, name_present
from insights import date_window, event_time, measurement

MAX_QUESTIONS = 12


class _Sample(NamedTuple):
    at: datetime
    task_id: str
    platform: str
    kind: str
    mentioned: bool
    linked: bool


def _summarize(groups, has_brand, has_domain, limit):
    samples = mentions = links = 0
    gaps = []
    for keyword, answers in groups.items():
        count = len(answers)
        named = sum(item.mentioned for item in answers)
        linked = sum(item.linked for item in answers)
        samples += count
        mentions += named
        links += linked

        # The detail link should show a real example of the gap, even if the
        # newest answer mentions the brand. Missing configuration isn't a gap.
        if has_brand and named * 2 <= count:
            reason = '未提及品牌' if named == 0 else '仅部分回答提及品牌'
            examples = [item for item in answers if not item.mentioned]
        elif has_domain and not linked:
            reason = '未见官网链接'
            examples = answers
        else:
            continue
        if not keyword:
            continue
        example = max(examples, key=lambda item: (item.at, item.task_id))
        platforms = {item.platform for item in answers}
        kinds = {item.kind for item in answers}
        row = {
            'keyword': keyword, 'samples': count, 'mentions': named, 'official_links': linked,
            'platforms': [cfg['name'] for pid, cfg in PLATFORMS.items() if pid in platforms],
            'task_id': example.task_id, 'platform': example.platform, 'reason': reason,
            'kind': example.kind if len(kinds) == 1 else 'mixed',
        }
        # Observed counts and dates only. No estimate of search demand or rank.
        gaps.append(((len(examples), example.at, example.task_id), row))

    gaps.sort(key=lambda pair: pair[0], reverse=True)
    return samples, mentions, links, len(gaps), [row for _, row in gaps[:limit]]


def build_signals(tasks, profile, days=30, today=None, *, limit=MAX_QUESTIONS, observe=None, named_terms=()):
    """Group comparable, reviewed observations by exact question in Beijing time.

    reviewed matches the all-answer scope. Natural and directed samples exclude
    materials and follow-ups. Survey counts are never capped by the display limit.
    """
    if type(days) is not int or not 1 <= days <= 366:
        raise ValueError('统计天数须为 1 至 366 的整数')
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("问题数量须为正整数")
    start, end = date_window(days, today=today)
    natural, directed = defaultdict(list), defaultdict(list)
    reviewed = 0
    for task in tasks:
        if (task.get('deleted_at') is not None or task.get('channel') != 'web'
                or task.get('platform') not in PLATFORMS or task.get('status') != 'completed'
                or not task.get('reviewed') or not (task.get('answer') or '').strip()):
            continue
        if not isinstance(task.get('sent_at') or task.get('created_at'), str):
            continue
        stamp = event_time(task)
        if stamp is None or not start <= stamp.date() <= end:
            continue

        info = measurement(task, profile, scope='all')
        if not info['included']:
            continue
        reviewed += 1
        kind = info['natural_reason']
        # Keep the editorial detail lists and the topic explorer on the same population.
        if kind == 'eligible' and named_terms and any(
            name_present(task.get(field) or '', named_terms) for field in ('keyword', 'prompt')
        ):
            kind = 'branded'
        if kind == 'eligible':
            target = natural
            kind = 'natural'
        elif kind in ('branded', 'source_directed'):
            target = directed
        else:
            continue
        analysis = info['analysis']
        if observe is not None:
            observe(task, stamp, kind, analysis)
        target[task['keyword'].strip()].append(_Sample(
            stamp, task['id'], task['platform'], kind,
            analysis['brand_name_mentioned'], analysis['official_link_present'],
        ))

    has_brand = any(name_present(name, [name]) for name in brand_names(profile) if name)
    has_domain = bool(profile.get('domain', '').strip())
    samples, mentions, links, gap_count, opportunities = _summarize(natural, has_brand, has_domain, limit)
    checks, checked_names, checked_links, check_count, check_rows = _summarize(directed, has_brand, has_domain, limit)
    return {
        'start_date': start.isoformat(), 'end_date': end.isoformat(), 'reviewed': reviewed,
        'natural': samples, 'mentions': mentions, 'official_links': links,
        'directed_samples': checks, 'directed_mentions': checked_names,
        'directed_official_links': checked_links,
        'opportunity_count': gap_count, 'opportunities': opportunities,
        'directed_count': check_count, 'directed': check_rows,
    }
