"""Count monitored keywords in saved, reviewed answers for the active project."""

import json
import re
import unicodedata
from collections import Counter
from datetime import date

from config import PLATFORMS
from domain import brand_names
from insights import date_window, event_time
from storage import db, set_meta

TERMS_KEY = 'keyword_mention_terms'
MAX_TERMS = 50
MAX_TERM_LENGTH = 40
# Follow the name matcher so aliases with formatting differences share a row.
NAME_SEPARATORS = re.compile(r'[\s·•・*_`]+')
TIME_RANGES = (0, 7, 30, 90)


def _normalized(text):
    return NAME_SEPARATORS.sub('', text).casefold()


def _distinct_terms(terms):
    distinct = {}
    for term in terms:
        word = term.strip()
        key = _normalized(word)
        if key:
            distinct.setdefault(key, word)
    return distinct


def save_keyword_mention_terms(terms):
    if not isinstance(terms, list) or len(terms) > MAX_TERMS:
        raise ValueError(f'最多可保存 {MAX_TERMS} 个自定义监测词。')
    for term in terms:
        if not isinstance(term, str):
            raise ValueError('每个监测词须为文字。')
        if not 1 <= len(term.strip()) <= MAX_TERM_LENGTH:
            raise ValueError(f'每个监测词须为 1–{MAX_TERM_LENGTH} 个字符。')
        if any(unicodedata.category(char) in ('Cc', 'Cs', 'Zl', 'Zp') for char in term):
            raise ValueError('每个监测词须填写在一行。')
        if not any(char.isalnum() for char in term):
            raise ValueError('监测词须包含文字或数字。')
    cleaned = list(_distinct_terms(terms).values())
    set_meta(TERMS_KEY, cleaned)
    return cleaned


def _default_terms(profile):
    terms = [*brand_names(profile), profile.get('company_name', ''), *profile.get('aliases', [])]
    business = profile.get('business', '').strip()
    if 0 < len(business) <= MAX_TERM_LENGTH and len(business.splitlines()) == 1:
        terms.append(business)
    return list(_distinct_terms(terms).values())


def _selected_platforms(platform):
    if platform != 'all' and platform not in PLATFORMS:
        raise ValueError('请选择有效的平台。')
    return list(PLATFORMS) if platform == 'all' else [platform]


def _report_day(value):
    try:
        day = date.fromisoformat(value)
        if day.isoformat() != value:
            raise ValueError
        return day
    except (ValueError, TypeError) as exc:
        raise ValueError('日期请使用 YYYY-MM-DD 格式。') from exc


def keyword_mentions_report(days=30, platform='all', *, report_date=None):
    platform_ids = _selected_platforms(platform)
    day = _report_day(report_date) if report_date is not None else None
    if day is not None:
        window = (day, day)
    else:
        if days not in TIME_RANGES:
            raise ValueError('请选择最近 7 天、30 天、90 天或全部时间。')
        window = date_window(days) if days else None

    with db() as conn:
        conn.execute('BEGIN')
        metadata = {
            row['key']: json.loads(row['value'])
            for row in conn.execute(
                "SELECT key, value FROM meta WHERE key IN ('profile', ?)", (TERMS_KEY,)
            )
        }
        defaults = _default_terms(metadata.get('profile', {}))
        custom = metadata.get(TERMS_KEY, [])
        monitored = _distinct_terms([*defaults, *custom])
        ascii_tokens = {
            key: re.compile(rf'(?<![a-z0-9]){key}(?![a-z0-9])')
            for key, term in monitored.items() if term.isascii() and term.isalnum()
        }
        counts = {key: Counter() for key in monitored}
        samples = 0
        placeholders = ','.join('?' for _ in platform_ids)
        tasks = conn.execute(
            f"""SELECT platform, answer, sent_at, created_at FROM tasks
                WHERE deleted_at IS NULL AND status = 'completed' AND reviewed = 1
                  AND answer <> '' AND platform IN ({placeholders})""",
            platform_ids,
        )
        for row in tasks:
            answer = row['answer'].strip()
            if not answer:
                continue
            if window:
                stamp = event_time(dict(row))
                if stamp is None or not window[0] <= stamp.date() <= window[1]:
                    continue
            samples += 1
            normalized_answer = _normalized(answer)
            answer_with_boundaries = answer.casefold()
            for key, by_platform in counts.items():
                token = ascii_tokens.get(key)
                found = token.search(answer_with_boundaries) is not None if token else key in normalized_answer
                if found:
                    by_platform[row['platform']] += 1

    items = []
    for key, term in monitored.items():
        by_platform = counts[key]
        if not by_platform:
            continue
        items.append({
            'term': term,
            'mentions': sum(by_platform.values()),
            'platforms': [
                {'id': pid, 'name': PLATFORMS[pid]['name'], 'mentions': by_platform[pid]}
                for pid in platform_ids if by_platform[pid]
            ],
        })
    items.sort(key=lambda row: (-row['mentions'], row['term'].casefold()))
    report = {'items': items, 'samples': samples, 'terms': {'defaults': defaults, 'custom': custom}}
    if day is not None:
        report['date'] = day.isoformat()
    return report


def keyword_day_prompts(report_date, platform='all', page=1, page_size=8):
    day = _report_day(report_date)
    platform_ids = _selected_platforms(platform)
    placeholders = ','.join('?' for _ in platform_ids)
    matches = []
    with db() as conn:
        rows = conn.execute(
            f'''SELECT rowid AS sequence, id, keyword, platform, status, sent_at, created_at
                FROM tasks
                WHERE deleted_at IS NULL AND platform IN ({placeholders})''',
            platform_ids,
        )
        for row in rows:
            stamp = event_time(dict(row))
            if stamp is not None and stamp.date() == day:
                matches.append((stamp, row))
    matches.sort(key=lambda item: (item[0], item[1]['sequence']), reverse=True)
    total = len(matches)
    pages = max(1, (total + page_size - 1) // page_size)
    current = min(page, pages)
    start = (current - 1) * page_size
    items = [
        {'id': row['id'], 'keyword': row['keyword'], 'platform': row['platform'],
         'platform_name': PLATFORMS[row['platform']]['name'], 'at': stamp.isoformat(),
         'status': row['status'], 'sent': bool(row['sent_at'])}
        for stamp, row in matches[start:start + page_size]
    ]
    return {'items': items, 'total': total, 'page': current, 'pages': pages,
            'date': day.isoformat(), 'platform': platform}

