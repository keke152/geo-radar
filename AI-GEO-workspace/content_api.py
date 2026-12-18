"""Project-scoped API for the content product, separate from question dispatch."""

from collections.abc import Callable
from hashlib import sha256
import json
import os

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from content_markup import article_preview
import content_publisher as publisher
import content_studio as studio
from geo_operations import operations
from browser_bridge import NeedsSetup
from config import PLATFORMS
from insights import build_insights
from projects import current_project_id
from providers import api_send
from storage import db, get_meta, now, records, set_meta


router = APIRouter()
ROOT = '/api/content-studio'
ARTICLE = ROOT + '/articles/{article_id}'
# These sets are used only on the API event loop. SQLite revisions guard local writes.
_generating = set()
_sending_draft = set()


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Facts(Input):
    facts: str = Field(max_length=60000)
    expected: str | None = Field(default=None, max_length=60000)


class Preview(Input):
    text: str = Field(max_length=100000)


class ArticleFields(Input):
    title: str = Field(min_length=1, max_length=160)
    query: str = Field(default='', max_length=240)
    brief: str = Field(default='', max_length=12000)
    author: str = Field(default='', max_length=100)
    platforms: list[str] = Field(default_factory=list, max_length=16)


class CreateArticle(ArticleFields):
    request_key: str = Field(default='', max_length=120)


class EditArticle(ArticleFields):
    revision: int = Field(ge=1)


class Stage(Input):
    step: str = Field(min_length=1, max_length=16)
    platform: str = Field(default='', max_length=32)


class Artifact(Stage):
    revision: int = Field(ge=1)
    text: str = Field(max_length=100000)


class Generate(Stage):
    revision: int = Field(ge=1)
    provider: str = Field(min_length=1, max_length=24)


class Review(Input):
    revision: int = Field(ge=1)
    platform: str = Field(min_length=1, max_length=32)
    confirm: bool = False
    scores: dict[str, int] | None = None


class Metrics(Input):
    likes: int | None = Field(default=None, ge=0, le=10**9)
    impressions: int | None = Field(default=None, ge=0, le=10**9)
    reads: int | None = Field(default=None, ge=0, le=10**9)
    saves: int | None = Field(default=None, ge=0, le=10**9)
    comments: int | None = Field(default=None, ge=0, le=10**9)
    followers: int | None = Field(default=None, ge=0, le=10**9)


class Publication(Input):
    revision: int = Field(ge=1)
    platform: str = Field(min_length=1, max_length=32)
    publish_at: str | None = Field(default=None, max_length=45)
    url: str | None = Field(default=None, max_length=1000)
    metrics: Metrics | None = None


class Draft(Input):
    revision: int = Field(ge=1)


def _call(action: Callable, *args, **kwargs):
    try:
        return action(*args, **kwargs)
    except studio.ContentError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def _model_for(provider_id):
    platform = PLATFORMS.get(provider_id)
    if not platform or not platform.get('api') or not os.getenv(platform['env'], '').strip():
        return ''
    model = os.getenv('GEO_CONTENT_' + provider_id.upper() + '_MODEL', '').strip()
    return model or get_meta('platform:' + provider_id).get('model', '').strip()


def _article_key(article_id):
    return current_project_id(), article_id


def _require_editable(article_id):
    if _article_key(article_id) in _sending_draft:
        raise HTTPException(409, '正在向 WordPress 保存草稿，请等本次操作结束后再编辑。')


def _current_article(article_id, revision):
    article = _call(studio.get_article, article_id)
    if article['revision'] != revision:
        raise HTTPException(409, '内容已更新，请重新打开稿件后再操作。')
    return article


@router.post(ROOT + '/preview')
def preview_content(body: Preview):
    return article_preview(body.text)


@router.get(ROOT + '/operations')
def content_operations(days: int = Query(30, ge=1, le=90)):
    return _call(operations, days)


@router.get(ROOT)
def content_workspace():
    models = [
        {'id': pid, 'name': cfg['name'], 'model': model}
        for pid, cfg in PLATFORMS.items() if (model := _model_for(pid))
    ]
    return {
        **_call(studio.workspace),
        'models': models,
        'wordpress': publisher.wordpress_status(),
        'rubric': [{'id': key, 'label': label, 'weight': weight, 'hint': hint}
                   for key, label, weight, hint in studio.EDITORIAL_RUBRIC],
        'stages': [{'id': step, 'name': name} for step, name in studio.STEPS.items()],
    }


@router.put(ROOT + '/facts')
async def store_facts(body: Facts):
    if any(project == current_project_id() for project, _ in _sending_draft):
        raise HTTPException(409, '正在保存 WordPress 草稿，请稍后更新事实库。')
    return _call(studio.save_facts, body.facts, body.expected)


@router.post(ROOT + '/articles', status_code=201)
async def new_content_article(body: CreateArticle):
    return _call(studio.create_article, body.model_dump())


@router.get(ARTICLE)
def content_article(article_id: str):
    return _call(studio.get_article, article_id)


@router.put(ARTICLE)
async def update_content_article(article_id: str, body: EditArticle):
    _require_editable(article_id)
    return _call(studio.edit_article, article_id, body.model_dump())


@router.put(ARTICLE + '/artifact')
async def save_content_artifact(article_id: str, body: Artifact):
    _require_editable(article_id)
    return _call(studio.save_artifact, article_id, body.step, body.platform, body.text, body.revision)


def _stage_prompt(article_id, step, platform):
    result = _call(studio.stage_prompt, article_id, step, platform)
    if step == 'retro':
        report = build_insights(records('tasks'), get_meta('profile'), days=30, channel='web',
                                scope='natural', comparison_page_size=1)
        snapshot = {
            'period': {key: report['filters'][key] for key in ('start_date', 'end_date')},
            'totals': report['totals'],
            'platforms': [
                {key: entry[key] for key in ('id', 'name', 'samples', 'brand_mentions', 'official_links') if key in entry}
                for entry in report['platforms']
            ],
        }
        result['prompt'] += (
            '\n\n【AI 提问监测 · 最近 30 天，自然发现 · 消费端网页】\n'
            + json.dumps(snapshot, ensure_ascii=False)
            + '\n这是项目级观察数据。将它与文章阅读分开，勿把同期变化归因于本稿。'
        )
    return result


@router.post(ARTICLE + '/prompt')
def content_prompt(article_id: str, body: Stage):
    return _stage_prompt(article_id, body.step, body.platform)


@router.post(ARTICLE + '/generate')
async def generate_content_stage(article_id: str, body: Generate):
    if body.step not in ('topics', 'master', 'schema', 'variant', 'retro'):
        raise HTTPException(422, '此环节在工作室内完成检查或发布编排。')
    _require_editable(article_id)
    _current_article(article_id, body.revision)
    model = _model_for(body.provider)
    if not model:
        raise HTTPException(409, '请先配置该服务的本机环境密钥与模型。')
    key = _article_key(article_id) + (body.step, body.platform)
    if key in _generating:
        raise HTTPException(409, '此环节正在生成，请等待返回。')
    prompt = _stage_prompt(article_id, body.step, body.platform)
    _generating.add(key)
    try:
        messages = [{'role': 'system', 'content': prompt['system']}, {'role': 'user', 'content': prompt['prompt']}]
        text = await api_send(body.provider, {'model': model, 'search_enabled': False}, prompt['prompt'],
                              messages=messages, max_tokens=5500)
        _require_editable(article_id)
        if body.step == 'schema':
            text = text.strip()
            if text.startswith(('\x60\x60\x60json\n', '\x60\x60\x60\n')) and text.endswith('\x60\x60\x60'):
                text = text.split('\n', 1)[1][:-3].strip()
        return _call(studio.save_artifact, article_id, body.step, body.platform, text, body.revision,
                     provider=body.provider, model=model)
    except NeedsSetup as exc:
        raise HTTPException(409, str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, '模型调用未完成，请检查配置或稍后重试。现有稿件已保留。') from exc
    finally:
        _generating.discard(key)


@router.post(ARTICLE + '/review')
async def review_content(article_id: str, body: Review):
    _require_editable(article_id)
    result = _call(studio.review_article, article_id, body.platform, body.revision, body.confirm, body.scores)
    return result['article']


@router.post(ARTICLE + '/publication')
async def record_content_publication(article_id: str, body: Publication):
    _require_editable(article_id)
    metrics = body.metrics.model_dump(exclude_none=True) if body.metrics is not None else None
    if metrics is not None and not body.url:
        if body.publish_at or not metrics:
            raise HTTPException(422, '请单独提交至少一项平台数据。')
        return _call(studio.update_metrics, article_id, body.platform, body.revision, metrics)
    if body.url:
        return _call(studio.record_publication, article_id, body.platform, body.revision, body.url,
                     published_at=body.publish_at, metrics=metrics)
    if not body.publish_at:
        raise HTTPException(422, '请填写计划时间或已发布链接。')
    return _call(studio.plan_publication, article_id, body.platform, body.revision, body.publish_at)


def _claim_wordpress(key, target, payload):
    # Identity covers the approved content, not transient timestamps or retry options.
    body = {field: payload.get(field) for field in ('content_id', 'title', 'digest', 'body_markdown')}
    fingerprint = sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    with db() as connection:
        connection.execute('BEGIN IMMEDIATE')
        row = connection.execute('SELECT value FROM meta WHERE key=?', (key,)).fetchone()
        prior = json.loads(row['value']) if row else None
        recover_only = bool(prior and prior['state'] != 'rejected')
        if prior and prior['target'] != target:
            raise HTTPException(409, '这篇稿已关联另一 WordPress 目标，请到原站点核对。')
        if recover_only and prior['fingerprint'] != fingerprint:
            raise HTTPException(409, '已有另一版本草稿待核对。请检查原站点，再登记对应链接。')
        attempts = prior['attempts'] if prior else 0
        if not recover_only and attempts >= 2:
            raise HTTPException(409, '接口操作已失败两次。可使用发布包，完成后登记发布链接。')
        entry = {'target': target, 'fingerprint': fingerprint, 'state': 'pending',
                 'attempts': attempts + int(not recover_only), 'updated_at': now()}
        connection.execute('INSERT OR REPLACE INTO meta VALUES (?, ?)', (key, json.dumps(entry)))
        return recover_only, entry


@router.post(ARTICLE + '/wordpress-draft')
async def create_content_wordpress_draft(article_id: str, body: Draft):
    _require_editable(article_id)
    article = _current_article(article_id, body.revision)
    key = _article_key(article_id)
    if any(job[:2] == key for job in _generating):
        raise HTTPException(409, '请等这篇稿件的生成操作完成。')
    existing = article['publications'].get('wordpress', {})
    if existing.get('state') in ('draft', 'published'):
        return article
    payload = {**_call(studio.publication_payload, article_id, 'wordpress'), 'article_id': article_id}
    ledger_key = 'content_wordpress:' + article_id
    _sending_draft.add(key)
    try:
        try:
            target = publisher.wordpress_target_key()
        except publisher.WordPressDraftError as exc:
            raise HTTPException(409, str(exc)) from exc
        recover_only, entry = _claim_wordpress(ledger_key, target, payload)
        try:
            response = await publisher.send_wordpress_draft(payload, recover_only=recover_only)
        except publisher.WordPressDraftError as exc:
            if not exc.uncertain and not recover_only:
                set_meta(ledger_key, {**entry, 'state': 'rejected', 'updated_at': now()})
            raise HTTPException(502, str(exc)) from exc
        return _call(studio.record_publication, article_id, 'wordpress', body.revision, response['url'],
                     state=response['state'], channel='api', external_id=response['external_id'])
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, 'WordPress 草稿写入结果待确认。再次操作会先核对站点已有草稿。') from exc
    finally:
        _sending_draft.discard(key)


@router.post(ARTICLE + '/wordpress-status')
async def sync_wordpress_status(article_id: str, body: Draft):
    _require_editable(article_id)
    article = _current_article(article_id, body.revision)
    existing = article['publications'].get('wordpress', {})
    if existing.get('state') != 'draft' or existing.get('channel') != 'api':
        raise HTTPException(409, '请先将这篇文章送入 WordPress 草稿箱。')
    ledger = get_meta('content_wordpress:' + article_id)
    try:
        if ledger.get('target') != publisher.wordpress_target_key():
            raise HTTPException(409, '请使用创建这份草稿时的 WordPress 站点和账号。')
        result = await publisher.wordpress_post_status(existing.get('external_id'))
    except publisher.WordPressDraftError as exc:
        raise HTTPException(502, str(exc)) from exc
    if result['state'] != 'published':
        raise HTTPException(409, 'WordPress 尚未公开发布这篇文章。')
    return _call(studio.record_publication, article_id, 'wordpress', body.revision, result['url'],
                 state='published', channel='api', published_at=result.get('published_at'), external_id=result['external_id'])


@router.get('/api/export/content-studio/{article_id}.zip')
def export_content_article(article_id: str):
    filename, data = _call(studio.package_article, article_id)
    return Response(data, media_type='application/zip',
                    headers={'Content-Disposition': f'attachment; filename="{filename}"'})
