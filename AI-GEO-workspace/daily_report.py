"""Local work reports calculated from the current project's saved records."""
import json
import unicodedata
from datetime import date, datetime

from config import PLATFORMS
from domain import analyze, name_present
from insights import CST
from storage import db, get_meta, set_meta


MEASUREMENT_NOTE = (
    '按北京时间统计，覆盖当前品牌项目的网页和 API 任务。新建与发送按各自的记录日期统计。'
    '已核对回答归到发送当天，缺少发送时间时归到创建当天。待配置与待确认反映当天相关任务的当前状态。'
)


def daily_report_date(value=None):
    today = datetime.now(CST).date()
    if value is None:
        return today.isoformat()
    try:
        day = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError('日期请使用 YYYY-MM-DD 格式') from exc
    if day.isoformat() != value:
        raise ValueError('日期请使用 YYYY-MM-DD 格式')
    if day > today:
        raise ValueError('日报日期不能晚于今天')
    return value


def save_daily_notes(day, work, next_steps):
    notes = {'work': work, 'next_steps': next_steps}
    set_meta(f'daily-report:{day}', notes)
    return notes


def _joint_example(task, analysis, profile):
    # Keep full prompts and answers out of the report payload.
    prompt = task['prompt'] or ''
    names = [profile['company_name'], *profile.get('aliases', [])]
    return {
        'task_id': task['id'],
        'title': ' '.join(task['keyword'].split()),
        'platform': task['platform'],
        'channel': task['channel'],
        'company_full_name': profile['company_name'] in analysis['company_matches'],
        'company_in_prompt': name_present(prompt, names) if prompt.strip() else None,
    }


def read_daily_report(day):
    profile = get_meta('profile')
    with db() as conn:
        rows = conn.execute("""
            WITH dated AS (
                SELECT rowid AS sequence, id, platform, channel, keyword, prompt, status, answer, reviewed, sent_at,
                       date(created_at, '+8 hours') = :day AS created_today,
                       date(sent_at, '+8 hours') = :day AS sent_today,
                       julianday(coalesce(nullif(sent_at, ''), created_at)) AS event_time
                FROM tasks
                WHERE deleted_at IS NULL
            )
            SELECT * FROM dated
            WHERE created_today OR sent_today
            ORDER BY event_time DESC, sequence DESC
        """, {'day': day}).fetchall()
        draft = conn.execute(
            'SELECT value FROM meta WHERE key=?', (f'daily-report:{day}',)
        ).fetchone()

    activity = dict.fromkeys(('created', 'sent', 'reviewed', 'waiting_setup', 'answer_unconfirmed'), 0)
    visibility = dict.fromkeys(('samples', 'brand_mentions', 'company_mentions', 'official_links'), 0)
    platforms = {}
    highlights = []
    seen = set()
    sent_questions = set()
    joint = {'answers': 0, 'full_name_answers': 0, 'unique_questions': 0, 'examples': []}
    joint_questions = set()
    for task in rows:
        pid = task['platform']
        if pid not in PLATFORMS:
            continue
        if pid not in platforms:
            platforms[pid] = {
                'id': pid, 'name': PLATFORMS[pid]['name'], 'created': 0, 'sent': 0,
                'reviewed': 0, 'samples': 0, 'brand_mentions': 0,
            }

        by_platform = platforms[pid]
        for metric, field in (('created', 'created_today'), ('sent', 'sent_today')):
            if task[field]:
                activity[metric] += 1
                by_platform[metric] += 1

        status = task['status']
        if status == 'waiting_setup':
            activity['waiting_setup'] += 1
        if status in ('sent', 'needs_review', 'uncertain') or (status == 'interrupted' and task['sent_at']):
            activity['answer_unconfirmed'] += 1

        report_sample = task['sent_today'] or (not task['sent_at'] and task['created_today'])
        if report_sample and status == 'completed' and task['reviewed'] and task['answer'].strip():
            analysis = analyze(task['answer'], profile)
            brand = int(analysis['brand_name_mentioned'])
            activity['reviewed'] += 1
            visibility['samples'] += 1
            visibility['brand_mentions'] += brand
            visibility['company_mentions'] += int(analysis['company_mentioned'])
            visibility['official_links'] += int(analysis['official_link_present'])
            by_platform['reviewed'] += 1
            by_platform['samples'] += 1
            by_platform['brand_mentions'] += brand

            if brand and analysis['company_mentioned']:
                item = _joint_example(task, analysis, profile)
                joint['answers'] += 1
                joint['full_name_answers'] += int(item['company_full_name'])
                # The result set is newest first. Keep one representative across platforms.
                key = unicodedata.normalize('NFKC', item['title']).casefold().rstrip(' ?!。.')
                if key and key not in joint_questions:
                    joint_questions.add(key)
                    if len(joint['examples']) < 5:
                        joint['examples'].append(item)

        topic = task['keyword'].strip()
        if task['sent_today'] and topic:
            sent_questions.add(topic)
        key = (pid, topic)
        if len(highlights) < 5 and topic and key not in seen:
            seen.add(key)
            highlights.append({'title': topic, 'platform': PLATFORMS[pid]['name'], 'status': status})

    activity['sent_questions'] = len(sent_questions)
    joint['unique_questions'] = len(joint_questions)
    return {
        'date': day,
        'project': {key: profile.get(key, '') for key in ('brand_name', 'company_name')},
        'activity': activity,
        'visibility': visibility,
        'platforms': [platforms[pid] for pid in PLATFORMS if pid in platforms],
        'highlights': highlights,
        'joint_mentions': joint,
        'notes': json.loads(draft['value']) if draft else {'work': '', 'next_steps': ''},
        'measurement_note': MEASUREMENT_NOTE,
    }
