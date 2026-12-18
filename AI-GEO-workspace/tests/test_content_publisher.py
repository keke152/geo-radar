"""Offline WordPress REST adapter tests using an explicit mock transport."""

import json
import os
import unittest
from hashlib import sha256
from unittest.mock import patch

import httpx

from content_publisher import (
    WordPressDraftError, send_wordpress_draft, wordpress_post_status, wordpress_status, wordpress_target_key,
)


ENV = {
    'GEO_WORDPRESS_URL': 'https://content.example.test/blog/',
    'GEO_WORDPRESS_USER': 'local-editor',
    'GEO_WORDPRESS_APP_PASSWORD': 'fixture app password',
}
PAYLOAD = {
    'content_id': 'geo-sample-20261209',
    'article_id': 'fixture-article-stable-id',
    'platform': 'wordpress',
    'title': 'Article <test>',
    'digest': 'An excerpt.',
    'body_markdown': '## Introduction\n\nA <script>alert(1)</script> example.\nSecond line.',
    'precheck': {'verdict': 'pass'},
}
SLUG = 'geo-radar-' + sha256(PAYLOAD['article_id'].encode()).hexdigest()[:32]
POST = {'id': 82, 'slug': SLUG, 'status': 'draft', 'link': 'https://ignored.example.test/outside'}


class WordPressPublisherTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ, ENV, clear=True)
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def test_settings_keep_credentials_local_and_fingerprint_ignores_password_rotation(self):
        self.assertEqual(wordpress_status(), {'configured': True, 'site': 'https://content.example.test/blog'})
        target = wordpress_target_key()
        self.assertRegex(target, r'^[0-9a-f]{64}$')
        with patch.dict(os.environ, {'GEO_WORDPRESS_APP_PASSWORD': 'rotated-credential'}):
            self.assertEqual(wordpress_target_key(), target)
        with patch.dict(os.environ, {'GEO_WORDPRESS_USER': 'another-editor'}):
            self.assertNotEqual(wordpress_target_key(), target)
        with patch.dict(os.environ, {'GEO_WORDPRESS_URL': 'http://content.example.test'}):
            self.assertEqual(wordpress_status(), {'configured': False})

    async def test_published_permalink_can_change_and_status_lookup_is_read_only(self):
        def handle(request):
            self.assertEqual(request.method, 'GET')
            self.assertEqual(request.url.path, '/blog/wp-json/wp/v2/posts/82')
            return httpx.Response(200, json={**POST, 'slug': 'editor-renamed', 'status': 'publish',
                                  'date_gmt': '2026-12-01T01:00:00', 'link': ENV['GEO_WORDPRESS_URL'] + 'article'})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            current = await wordpress_post_status('82', client=client)
        self.assertEqual(current['state'], 'published')
        self.assertEqual(current['url'], ENV['GEO_WORDPRESS_URL'] + 'article')
        self.assertEqual(current['published_at'], '2026-12-01T01:00:00+00:00')

    async def test_unapproved_content_makes_no_request(self):
        def handle(request):
            self.fail(f'Unexpected outgoing request: {request.method}')

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            with self.assertRaises(WordPressDraftError):
                await send_wordpress_draft({**PAYLOAD, 'precheck': {'verdict': 'revise'}}, client=client)

    async def test_creates_only_an_authenticated_draft_and_escapes_html(self):
        methods = []

        def handle(request):
            methods.append(request.method)
            self.assertEqual(request.url.path, '/blog/wp-json/wp/v2/posts')
            self.assertEqual(request.url.host, 'content.example.test')
            self.assertTrue(request.headers['Authorization'].startswith('Basic '))
            if request.method == 'GET':
                self.assertEqual(request.url.params['status'], 'any')
                self.assertEqual(request.url.params['slug'], SLUG)
                return httpx.Response(200, json=[])
            fields = json.loads(request.content)
            self.assertEqual(fields['status'], 'draft')
            self.assertEqual(fields['slug'], SLUG)
            self.assertIn('<h2>Introduction</h2>', fields['content'])
            self.assertIn('&lt;script&gt;', fields['content'])
            self.assertNotIn('<script>', fields['content'])
            self.assertNotIn(ENV['GEO_WORDPRESS_APP_PASSWORD'], request.content.decode())
            return httpx.Response(201, json=POST)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            result = await send_wordpress_draft(PAYLOAD, client=client)
        self.assertEqual(methods, ['GET', 'POST'])
        self.assertEqual(result['external_id'], 82)
        self.assertEqual(result['state'], 'draft')
        self.assertEqual(result['url'], 'https://content.example.test/blog/wp-admin/post.php?post=82&action=edit')
        self.assertFalse(result['reused'])

    async def test_existing_post_is_reused_without_sending_a_duplicate(self):
        calls = []

        def handle(request):
            calls.append(request.method)
            post = {**POST, 'status': 'publish', 'link': 'https://content.example.test/blog/published-post'}
            return httpx.Response(200, json=[post])

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            result = await send_wordpress_draft(PAYLOAD, client=client)
        self.assertEqual(calls, ['GET'])
        self.assertTrue(result['reused'])
        self.assertEqual(result['state'], 'published')
        self.assertEqual(result['url'], 'https://content.example.test/blog/published-post')

    async def test_lost_post_response_is_reconciled_by_lookup(self):
        methods = []

        def handle(request):
            methods.append(request.method)
            if request.method == 'POST':
                raise httpx.ReadTimeout('fixture network failure', request=request)
            return httpx.Response(200, json=[POST] if 'POST' in methods else [])

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            result = await send_wordpress_draft(PAYLOAD, client=client)
        self.assertEqual(methods, ['GET', 'POST', 'GET'])
        self.assertEqual(result['external_id'], POST['id'])
        self.assertTrue(result['reused'])

    async def test_uncertain_attempt_can_be_checked_but_is_never_posted_again(self):
        methods = []

        def handle(request):
            methods.append(request.method)
            if request.method == 'POST':
                raise httpx.ReadTimeout('fixture network failure', request=request)
            return httpx.Response(200, json=[])

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            with self.assertRaises(WordPressDraftError) as first_failure:
                await send_wordpress_draft(PAYLOAD, client=client)
            with self.assertRaises(WordPressDraftError) as second_failure:
                await send_wordpress_draft(PAYLOAD, client=client, recover_only=True)
        self.assertTrue(first_failure.exception.uncertain)
        self.assertTrue(second_failure.exception.uncertain)
        self.assertEqual(methods, ['GET', 'POST', 'GET', 'GET'])

    async def test_request_does_not_follow_redirect_to_another_host(self):
        routes = []

        def handle(request):
            routes.append(str(request.url))
            return httpx.Response(307, headers={'Location': 'https://not-our-site.example.test'})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle), follow_redirects=True) as client:
            with self.assertRaises(WordPressDraftError) as failure:
                await send_wordpress_draft(PAYLOAD, client=client)
        self.assertFalse(failure.exception.uncertain)
        self.assertEqual(len(routes), 1)
        self.assertNotIn('not-our-site', routes[0])
