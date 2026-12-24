"""Exercise the actual connection wizard in an isolated Edge context."""
import mimetypes
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from insights_dashboard_checks import ORIGIN, ROOT, bootstrap_fixture


class WizardChecks(unittest.TestCase):
    def test_recovery_keeps_platform_holds_and_web_pause_separate(self):
        fixture = bootstrap_fixture()
        queue = fixture['queue']
        fixture['settings']['paused'] = False
        queue.update(state='web_paused', web_dispatch_paused=True, queued=23,
                     web_queued_by_platform={'doubao': 2, 'qwen': 15, 'yuanbao': 6},
                     verification_holds={
                         'doubao': {'code': 'composer_draft', 'detected_at': '2026-12-23T06:18:28Z'},
                         'yuanbao': {'code': 'composer_draft', 'draft_stage': 'after_fill'},
                         'qwen': {'code': 'new_chat_blocked'}})
        platforms = {p['id']: p for p in fixture['platforms']}
        for p in platforms.values():
            p.update(ready=True, connection={'profile_saved': True}, send_key='Enter')
        platforms['yuanbao']['browser_open'] = True
        errors, actions = [], []

        def intercept(route):
            request = route.request
            url = urlsplit(request.url)
            if f'{url.scheme}://{url.netloc}' != ORIGIN:
                errors.append(request.url)
                return route.abort()
            if request.method == 'GET':
                if url.path == '/api/bootstrap':
                    return route.fulfill(json=fixture)
                if url.path == '/api/platform-strategies':
                    return route.fulfill(json={'items': []})
                if url.path == '/' or url.path.startswith('/static/'):
                    asset = (ROOT / ('static/index.html' if url.path == '/' else url.path[1:])).resolve()
                    if (ROOT / 'static').resolve() in asset.parents and asset.is_file():
                        return route.fulfill(content_type=mimetypes.guess_type(asset.name)[0], body=asset.read_bytes())
                return route.fulfill(status=404)
            actions.append(url.path)
            if url.path == '/api/platforms/doubao/connect':
                platforms['doubao']['browser_open'] = True
                return route.fulfill(json={'connection': {'open': True}, 'message': '已打开'})
            if url.path == '/api/platforms/doubao/verification-resume':
                if actions.count(url.path) == 1:
                    return route.fulfill(status=409, json={'detail': '专用窗口还有未发送内容'})
                del queue['verification_holds']['doubao']
                return route.fulfill(json={'resumed': True, 'web_dispatch_paused': True,
                                           'message': '豆包检查通过，网页任务仍暂停。'})
            errors.append(url.path)
            return route.abort()

        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='msedge', headless=True)
            page = browser.new_page(viewport={'width': 1140, 'height': 901}, locale='zh-CN',
                                    timezone_id='UTC', service_workers='block')
            page.route('**/*', intercept)
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(ORIGIN + '/#platforms')
            guide = page.locator('#dispatch-guide')
            expect(guide).to_contain_text('23 条网页任务均需先检查')
            card = page.locator('.platform-card').filter(has=page.locator('[data-configure=doubao]'))
            expect(card).to_contain_text('排队 2 条')
            expect(card).to_contain_text('14:18')
            expect(card).to_contain_text('窗口已关闭')
            yuanbao = page.locator('.platform-card').filter(has=page.locator('[data-configure=yuanbao]'))
            expect(yuanbao).to_contain_text('问题已填入')
            expect(yuanbao).not_to_contain_text('豆包')
            resume = page.locator('[data-resume-verification=doubao]')
            expect(resume).to_have_count(0)
            self.assertFalse(actions)
            page.locator('[data-open-verification-window=doubao]').click()
            expect(resume).to_be_enabled()
            self.assertEqual(actions, ['/api/platforms/doubao/connect'])
            for width in (1140, 954, 390):
                page.set_viewport_size({'width': width, 'height': 901})
                self.assertTrue(page.locator('.platform-card').evaluate_all(
                    '(cards)=>cards.every(c=>c.scrollWidth<=c.clientWidth+1 && c.getBoundingClientRect().right<=innerWidth+1)'
                ), width)
                self.assertTrue(page.locator('#toast').evaluate(
                    '(el)=>{const r=el.getBoundingClientRect();return r.left>=0 && r.right<=innerWidth && el.scrollWidth<=el.clientWidth+1}'
                ), width)
            resume.click()
            outcome = page.locator('#dispatch-outcome')
            expect(outcome).to_contain_text('还有未发送内容')
            expect(resume).to_be_enabled()
            resume.click()
            expect(outcome).to_contain_text('网页任务仍暂停')
            expect(guide).to_contain_text('其中 21 条')
            expect(page.locator('#resume-platform-web-tasks')).to_be_visible()
            expect(resume).to_have_count(0)
            expect(yuanbao).to_contain_text('待处理草稿')
            self.assertEqual(actions, ['/api/platforms/doubao/connect'] + ['/api/platforms/doubao/verification-resume'] * 2)
            self.assertEqual(errors, [])
            browser.close()

    def test_enter_survives_detection_and_button_mode_can_be_restored(self):
        fixture = bootstrap_fixture()
        fixture['queue'].update(web_dispatch_paused=True, verification_holds={'doubao': {'code': 'composer_draft'}})
        p = next(row for row in fixture['platforms'] if row['id'] == 'doubao')
        p.update(browser_open=True, ready=True, composer='#editor', send_key='Enter',
                 send_button='#obsolete', new_chat_selector='#new')
        saves, checks, errors = [], [], []

        def intercept(route):
            request = route.request
            url = urlsplit(request.url)
            if f'{url.scheme}://{url.netloc}' != ORIGIN:
                errors.append(request.url)
                return route.abort()
            if url.path == '/api/bootstrap':
                return route.fulfill(json=fixture)
            if url.path == '/api/platform-strategies':
                return route.fulfill(json={'items': []})
            if url.path in ('/api/platforms/doubao/inspect', '/api/platforms/doubao/diagnose'):
                cfg = request.post_data_json['config']
                checks.append(cfg)
                return route.fulfill(json={'open': True, 'composer_editable': True, 'composer_empty': True,
                    'fresh_chat_ready': True, 'controls': {'send_button': {'state': 'missing_when_empty',
                    'message': '空输入时未找到'}}, 'suggestions': {'send_button': '#detected'}})
            if url.path == '/api/platforms/doubao' and request.method == 'PUT':
                cfg = request.post_data_json
                saves.append(cfg)
                p.update(cfg)
                return route.fulfill(json={'message': '已保存', 'saved_at': '2026-12-22T15:00:00+08:00',
                    'config': cfg, 'readiness': {'missing': [], 'enabled': True, 'visibility_ready': True}})
            if url.path == '/' or url.path.startswith('/static/'):
                asset = (ROOT / ('static/index.html' if url.path == '/' else url.path[1:])).resolve()
                if (ROOT / 'static').resolve() in asset.parents and asset.is_file():
                    return route.fulfill(content_type=mimetypes.guess_type(asset.name)[0], body=asset.read_bytes())
            if request.method != 'GET':
                errors.append(url.path)
            return route.fulfill(status=404)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='msedge', headless=True)
            page = browser.new_page(viewport={'width': 1212, 'height': 901}, locale='zh-CN')
            page.route('**/*', intercept)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(ORIGIN + '/#platforms')
            page.locator('[data-configure=doubao]').click()
            status = page.locator('#status-send_button')
            mode = page.locator('#cfg-send_key')
            button = page.locator('#cfg-send_button')
            detect = page.locator('#detect-controls')
            ready = page.locator('#cfg-ready')
            save = page.locator('#save-platform-config')
            expect(status).to_contain_text('Enter')
            expect(page.locator('#guide-inspect')).to_contain_text('当前输入框为空')
            expect(button).to_be_disabled()
            expect(page.locator('[data-pick=send_button]')).to_be_disabled()
            detect.click()
            expect(detect).to_be_enabled()
            expect(status).to_contain_text('Enter')
            expect(ready).to_be_checked()
            save.click()
            expect(page.locator('#save-feedback')).to_contain_text('已保存')
            expect(page.locator('#save-feedback')).to_contain_text('网页任务仍暂停')
            self.assertTrue(checks and all(not c['send_button'] for c in checks))
            self.assertEqual((saves[0]['send_key'], saves[0]['send_button']), ('Enter', ''))
            expect(save).to_be_enabled()
            mode.select_option('')
            expect(ready).not_to_be_checked()
            expect(button).to_be_enabled()
            detect.click()
            expect(button).to_have_value('#detected')
            expect(detect).to_be_enabled()
            ready.check()
            save.click()
            expect(page.locator('#save-feedback')).to_contain_text('已保存')
            self.assertEqual((saves[1]['send_key'], saves[1]['send_button']), ('', '#detected'))
            self.assertEqual(errors, [])
            browser.close()


if __name__ == '__main__':
    unittest.main()
