"""Official WordPress REST adapter for reviewed, unpublished drafts."""

from hashlib import sha256
from html import escape
import os
import re
from urllib.parse import urlsplit

import httpx

from content_markup import article_html


class WordPressDraftError(RuntimeError):
    """A sanitized failure. An uncertain attempt may only be reconciled by lookup."""

    def __init__(self, message, *, uncertain=False):
        super().__init__(message)
        self.uncertain = uncertain


def _site_url():
    url = os.getenv('GEO_WORDPRESS_URL', '').strip().rstrip('/')
    try:
        parsed = urlsplit(url)
        parsed.port  # Reject malformed ports even before the first request.
    except ValueError as exc:
        raise WordPressDraftError('请在本机配置有效的 WordPress HTTPS 站点地址。') from exc
    if (
        parsed.scheme != 'https' or not parsed.hostname or parsed.username is not None
        or parsed.password is not None or parsed.query or parsed.fragment
        or any(char.isspace() or char == chr(92) for char in url)
        or any(part in ('.', '..') for part in parsed.path.split('/'))
    ):
        raise WordPressDraftError('请在本机配置有效的 WordPress HTTPS 站点地址。')
    return url


def _configuration():
    site = _site_url()
    username = os.getenv('GEO_WORDPRESS_USER', '').strip()
    password = os.getenv('GEO_WORDPRESS_APP_PASSWORD', '').strip()
    if not username or ':' in username or not password:
        raise WordPressDraftError('请在本机配置 WordPress 用户名和应用密码。')
    return site, username, httpx.BasicAuth(username, password)


def wordpress_status():
    """Expose readiness and destination without exposing credentials."""
    try:
        site, _, _ = _configuration()
    except WordPressDraftError:
        return {'configured': False}
    return {'configured': True, 'site': site}


def wordpress_target_key():
    """Identify a handoff destination without storing its password."""
    site, username, _ = _configuration()
    return sha256((site + chr(0) + username).encode('utf-8')).hexdigest()


def _draft_fields(payload):
    review = payload.get('precheck')
    if payload.get('platform') != 'wordpress' or not isinstance(review, dict) or review.get('verdict') != 'pass':
        raise WordPressDraftError('请先对 WordPress 稿件完成审核。')
    content_id = payload.get('article_id') or payload.get('content_id')
    title, markdown = payload.get('title'), payload.get('body_markdown')
    if not all(isinstance(value, str) and value.strip() for value in (content_id, title, markdown)):
        raise WordPressDraftError('WordPress 草稿需要可识别的稿件编号、标题和正文。')
    slug = 'geo-radar-' + sha256(content_id.encode('utf-8')).hexdigest()[:32]
    return slug, {
        'slug': slug,
        'title': escape(title.strip()),
        'excerpt': escape(str(payload.get('digest') or '').strip()),
        'content': article_html(markdown),
        'status': 'draft',
    }


def _result(post, slug, site, *, reused):
    if not isinstance(post, dict) or post.get('slug') != slug:
        raise WordPressDraftError('WordPress 返回的稿件与本地草稿无法对应。', uncertain=True)
    post_id, status = post.get('id'), post.get('status')
    if type(post_id) is not int or post_id < 1 or status not in ('draft', 'pending', 'private', 'future', 'publish'):
        raise WordPressDraftError('WordPress 返回的稿件状态需要核对。', uncertain=True)
    url = f'{site}/wp-admin/post.php?post={post_id}&action=edit'
    if status == 'publish':
        link = post.get('link')
        if not isinstance(link, str) or not link.startswith(site + '/') or any(ch.isspace() or ch == chr(92) for ch in link):
            raise WordPressDraftError('WordPress 已发布文章的公开链接需要核对。', uncertain=True)
        url = link
    return {'external_id': post_id, 'url': url, 'state': 'published' if status == 'publish' else 'draft',
            'remote_status': status, 'reused': reused}


def _read_json(response, message, *, uncertain=False):
    try:
        return response.json()
    except ValueError as exc:
        raise WordPressDraftError(message, uncertain=uncertain) from exc


async def _lookup(session, endpoint, auth, slug, site):
    try:
        reply = await session.get(endpoint, auth=auth, follow_redirects=False, params={
            'context': 'edit', 'status': 'any', 'slug': slug, 'per_page': 2, '_fields': 'id,slug,status,link',
        })
    except httpx.RequestError as exc:
        raise WordPressDraftError('无法与 WordPress 核对草稿，请检查连接。') from exc
    if not reply.is_success:
        raise WordPressDraftError(f'WordPress 无法读取草稿（HTTP {reply.status_code}），请检查站点或应用密码的权限。')
    posts = _read_json(reply, 'WordPress 返回的草稿列表无法读取。')
    if not isinstance(posts, list):
        raise WordPressDraftError('WordPress 返回的草稿列表格式不正确。')
    if len(posts) > 1:
        raise WordPressDraftError('WordPress 找到多条相同编号的稿件，请先在站点管理后台核对。', uncertain=True)
    return _result(posts[0], slug, site, reused=True) if posts else None


async def _send(session, site, auth, slug, draft, recover_only):
    endpoint = site + '/wp-json/wp/v2/posts'
    try:
        existing = await _lookup(session, endpoint, auth, slug, site)
    except WordPressDraftError as exc:
        if recover_only and not exc.uncertain:
            raise WordPressDraftError(str(exc), uncertain=True) from exc
        raise
    if existing:
        return existing
    if recover_only:
        raise WordPressDraftError('WordPress 暂未查到这份稿件，仍需在站点管理后台核对。', uncertain=True)

    try:
        response = await session.post(endpoint, auth=auth, follow_redirects=False, json=draft)
    except httpx.RequestError:
        response = None

    if response is not None:
        if response.is_success:
            try:
                data = _read_json(response, 'WordPress 返回的草稿状态无法读取。', uncertain=True)
                return _result(data, slug, site, reused=False)
            except WordPressDraftError:
                pass
        elif 300 <= response.status_code < 400:
            raise WordPressDraftError('WordPress 地址发生跳转，请在本机配置站点的最终 HTTPS 地址。')
        elif response.status_code in (401, 403, 404, 405):
            raise WordPressDraftError(f'WordPress 拒绝写入草稿（HTTP {response.status_code}），请检查站点或写入权限。')

    # The remote create may have completed. A second POST here could create a duplicate.
    try:
        recovered = await _lookup(session, endpoint, auth, slug, site)
    except WordPressDraftError as exc:
        raise WordPressDraftError(str(exc), uncertain=True) from exc
    if recovered:
        return recovered
    raise WordPressDraftError('WordPress 写入结果暂未确认，请先核对站点管理后台中的草稿。', uncertain=True)


async def wordpress_post_status(external_id, *, client=None):
    site, _, auth = _configuration()
    if not re.fullmatch(r'[1-9][0-9]{0,18}', str(external_id)):
        raise WordPressDraftError('缺少可核对的 WordPress 文章编号。')

    async def fetch(session):
        try:
            reply = await session.get(f'{site}/wp-json/wp/v2/posts/{external_id}', auth=auth, follow_redirects=False,
                                      params={'context': 'edit', '_fields': 'id,slug,status,link,date_gmt'})
        except httpx.RequestError as exc:
            raise WordPressDraftError('暂时无法读取 WordPress 文章。') from exc
        if not reply.is_success:
            raise WordPressDraftError(f'WordPress 无法读取这篇文章（HTTP {reply.status_code}）。')
        post = _read_json(reply, 'WordPress 文章状态无法读取。')
        if not isinstance(post, dict) or post.get('id') != int(external_id):
            raise WordPressDraftError('WordPress 返回了另一条记录，请检查站点配置。')
        result = _result(post, post.get('slug'), site, reused=True)
        date = post.get('date_gmt')
        if isinstance(date, str) and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}', date):
            result['published_at'] = date + '+00:00'
        return result

    if client is not None:
        return await fetch(client)
    async with httpx.AsyncClient(timeout=25, trust_env=False) as session:
        return await fetch(session)


async def send_wordpress_draft(payload, *, client=None, recover_only=False):
    """Send an approved snapshot or reconcile its previous handoff by lookup."""
    try:
        site, _, auth = _configuration()
        slug, fields = _draft_fields(payload)
    except WordPressDraftError as exc:
        if recover_only and not exc.uncertain:
            raise WordPressDraftError(str(exc), uncertain=True) from exc
        raise
    if client is not None:
        return await _send(client, site, auth, slug, fields, recover_only)
    async with httpx.AsyncClient(timeout=25, trust_env=False, follow_redirects=False) as session:
        return await _send(session, site, auth, slug, fields, recover_only)
