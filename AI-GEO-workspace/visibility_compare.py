"""Project-local, two-period comparisons over the same reviewed answer population."""
import json
import unicodedata
from datetime import datetime, timedelta

from config import PLATFORMS
from domain import brand_hint, brand_names, company_names, normalized_name
from insights import CST, _page_rows, _platform_ids, _report_window, _task_entries, eligibility
from storage import db, get_meta, set_meta

META_KEY = 'visibility_competitors'


def _names(values):
    return {normalized_name(word) for word in values if word and len(normalized_name(word)) >= 2}


def _own_names(profile):
    return _names(brand_names(profile)), _names(company_names(profile))


def _validated(groups, profile):
    if len(groups) > 5:
        raise ValueError('最多对比 5 个竞品。')
    taken = set.union(*_own_names(profile))
    cleaned = []
    for group in groups:
        if not 1 <= len(group) <= 6:
            raise ValueError('每行填写一个竞品，最多附加 5 个别名。')
        words = []
        for value in group:
            word = value.strip()
            key = normalized_name(word)
            if (len(word) > 40 or sum(c.isalnum() for c in key) < 2 or '|' in word or '｜' in word
                    or any(unicodedata.category(c) in ('Cc', 'Cs', 'Zl', 'Zp') for c in value)):
                raise ValueError('每个名称限 40 个字符，至少包含两个文字或数字。请检查分隔符。')
            if any(other in key or key in other for other in taken):
                raise ValueError(f'「{word}」与本项目或其他竞品名称重合，请使用独立的名称。')
            if key not in _names(words):
                words.append(word)
        taken.update(_names(words))
        cleaned.append(words)
    return cleaned


def project_competitors(conn, profile):
    """Use one validation rule even after the project names or aliases change."""
    setting = conn.execute('SELECT value FROM meta WHERE key=?', (META_KEY,)).fetchone()
    groups = json.loads(setting['value']) if setting else []
    try:
        return _validated(groups, profile), ''
    except ValueError as exc:
        return groups, str(exc)


def save_competitors(groups):
    cleaned = _validated(groups, get_meta('profile'))
    set_meta(META_KEY, cleaned)
    return cleaned


def _matches(text, names):
    return any(word in text for word in names)


def _period(window):
    return [stamp.isoformat(timespec='minutes')[:16] for stamp in window]


def _stat(total, count, available):
    return {'count': count if available else None,
            'rate': round(count * 100 / total, 1) if total and available else None}


def comparison_report(*, days=1, channel='web', platform='all', scope='all',
                      start_at=None, end_at=None, group='missing', page=1, clock=None):
    ids = _platform_ids(channel, platform, scope)
    now = clock or datetime.now(CST)
    start, end = _report_window(days, None, None, now.date(), start_at, end_at)
    # Preserve clock times even for a selected hour. Compare partial days up to the same instant.
    span = timedelta(days=(end.date() - start.date()).days + 1)
    if start <= now < end:
        end = now
    current = (start, end)
    try:
        previous = (start - span, end - span)
    except OverflowError as exc:
        raise ValueError('时间过早，无法计算上期。') from exc
    profile = get_meta('profile')
    brand, company = _own_names(profile)
    with db() as conn:
        groups, conflict = project_competitors(conn, profile)
        if conflict:
            return {'competitors': groups, 'conflict': conflict}
        tasks = (dict(row) for row in conn.execute(
            """SELECT id, platform, channel, mode, keyword, prompt, metrics, status, reviewed,
                      created_at, sent_at, answer FROM tasks
               WHERE deleted_at IS NULL AND status='completed' AND reviewed=1 AND channel=?""", (channel,)))
        entries = _task_entries(tasks, channel, ids, current, previous)

    targets = [('brand', '品牌', brand), ('company', '企业（含别名）', company),
               ('full', '企业全称', _names([profile['company_name']]))]
    rivals = [('peer'+str(i), names[0], _names(names)) for i, names in enumerate(groups)]
    targets.extend(rivals)
    all_names = set().union(*(names for _, _, names in targets))
    topic = profile.get('business', '').strip()
    if len(topic) > 60 or brand_hint(topic, profile) or _matches(normalized_name(topic), all_names):
        topic = ''
    samples = [0, 0]
    natural_samples = 0
    hits = {key: [0, 0] for key, _, _ in targets}
    buckets = {'missing': [], 'joint': [], 'gap': []}
    buckets.update({key: [] for key, _, _ in rivals})
    if group not in buckets:
        raise ValueError('请选择有效的问题分组。')
    for task, stamp in entries:
        if not task['answer'].strip():
            continue
        prompt = normalized_name(task['prompt'] or task['keyword'])
        named = _matches(prompt, all_names) or _matches(normalized_name(task['keyword']), all_names)
        index = int(stamp < start)
        if not index or scope == 'natural':
            natural = not named and eligibility(task, profile) == 'eligible'
            if scope == 'natural' and not natural:
                continue
            if not index and natural:
                natural_samples += 1
        samples[index] += 1
        answer = normalized_name(task['answer'])
        present = {key for key, _, names in targets if _matches(answer, names)}
        for key in present:
            hits[key][index] += 1
        if index or not brand:
            continue
        matched = [(key, name) for key, name, _ in rivals if key in present]
        record = {'id': task['id'], 'keyword': task['keyword'], 'at': stamp.isoformat(timespec='minutes'),
                  'platform': PLATFORMS[task['platform']]['name'], 'peers': [name for _, name in matched],
                  'prompt_named': named, 'company_prompt': _matches(prompt, company), 'full': 'full' in present}
        if 'brand' in present and company:
            buckets['joint' if 'company' in present else 'missing'].append(record)
        elif 'brand' not in present and matched:
            buckets['gap'].append(record)
            for key, _ in matched:
                buckets[key].append(record)

    stats = []
    for key, name, names in targets:
        current_count, past_count = hits[key]
        delta = None
        if names and all(samples):
            delta = round((current_count / samples[0] - past_count / samples[1]) * 100, 1)
        stats.append({'id': key, 'label': name, 'current': _stat(samples[0], current_count, names),
                      'previous': _stat(samples[1], past_count, names), 'delta': delta})
    items, pagination = _page_rows(buckets[group], page, 5)
    return {'brand': next((name for name in brand_names(profile) if name), ''), 'company': profile['company_name'],
            'natural_samples': natural_samples, 'topic': topic,
            'current': _period(current), 'previous': _period(previous), 'samples': samples,
            'scope': scope, 'channel': channel, 'platform': PLATFORMS[platform]['name'] if platform != 'all' else '全部平台',
            'competitors': groups, 'metrics': stats, 'group': group, 'items': items, 'pagination': pagination,
            'counts': {key: len(rows) for key, rows in buckets.items()}}
