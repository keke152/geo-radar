"""Offline Edge checks using the temporary GEO store. Optional arg is a screenshot folder."""
import os
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright, expect
from geo_operations_checks import fixture


def add_answers():
    from storage import db, ident, set_meta
    set_meta('profile', {'brand_name': '山岚', 'company_name': '青屿器物有限公司', 'domain': 'example.test',
                         'aliases': ['青屿器物'], 'brand_aliases': [], 'business': '咖啡器具', 'public_intro': '',
                         'audience': '', 'audience_confirmed': False, 'brand_relation': ''})
    questions = [
        '第一次买手冲壶，怎么分辨授权门店和普通经销商？',
        '滤杯的材质会影响冲煮温度吗？',
        '给朋友选一套入门手冲器具，哪些配件值得买？',
        '陶瓷滤杯开裂了，凭订单能直接找品牌售后吗？',
        '手冲壶的壶盖丢了，哪里能买到原装替换件？',
        '怎样确认咖啡壶的保修期从哪天开始算？',
        '一两个人用，多大容量的咖啡壶合适？',
        '手冲壶的使用说明里，哪里可以查到生产和运营信息？',
        '怎么核对品牌和店铺运营公司的关系？',
        '有哪些适合放在办公室的咖啡器具？',
        '旅行用的咖啡壶有轻便款吗？',
        '多大的滤杯适合新手用？',
    ]
    answers = ['山岚的介绍里有这条信息。'] * 8 + ['山岚由青屿器物有限公司运营。', '山岚和青屿器物。', '南栀、青松', '南栀器具']
    previous = ['山岚'] * 6 + ['青松'] * 3 + ['南栀', '青屿器物', '山岚和青屿器物有限公司']
    with db() as conn:
        for day, texts in [('11', answers), ('10', previous), ('09', ['山岚'])]:
            for i, text in enumerate(texts):
                stamp = f'2025-06-{day}T10:{30-i:02}:00+08:00'
                conn.execute("""INSERT INTO tasks
                  (id,batch_id,platform,channel,mode,keyword,prompt,status,answer,reviewed,sent_at,created_at,updated_at)
                  VALUES(?,?,?,'web','visibility',?,?,'completed',?,1,?,?,?)""",
                  (ident(), ident(), ['doubao', 'qwen', 'deepseek'][i % 3], questions[i], '山岚的手冲壶怎么选？' if day == '09' else questions[i], text, stamp, stamp, stamp))


def check(base):
    add_answers()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        p = browser.new_page(viewport={'width': 1140, 'height': 901}, locale='zh-CN',
                             timezone_id='America/New_York', reduced_motion='reduce')
        p.set_default_timeout(6500)
        errors, writes = [], []
        p.on('pageerror', lambda e: errors.append(str(e)))
        def route(req):
            request = req.request
            if request.method not in ('GET', 'HEAD'):
                writes.append((request.method, request.url))
            if request.url.startswith(base + '/'):
                req.continue_()
            else:
                req.abort()
        p.route('**/*', route)
        p.add_init_script("""Object.defineProperty(navigator, 'clipboard', {configurable:true,
            value:{writeText:async s => {window.copied=s;}}});""")
        find = p.locator
        def capture(name):
            if len(sys.argv) > 1:
                p.screenshot(path=str(Path(sys.argv[1]) / ('compare-' + name + '.png')))
        def open_compare():
            find('#compare-open').click()
            expect(find('#compare-copy')).to_be_enabled()
        def save(value):
            find('#compare-settings summary').click()
            find('#compare-names').fill(value)
            find('#compare-form button').click()
            expect(find('#compare-copy')).to_be_enabled()
        try:
            p.goto(base + '/#insights')
            expect(find('#insight-samples')).not_to_have_text('—')
            find('#insights-edit-time').click()
            find('[data-insight-time-mode=day]').click()
            find('#insight-single-date').fill('2025-06-11')
            find('#insight-time-form [type=submit]').click()
            expect(find('#insight-samples')).to_have_text('12')
            capture('insights')
            open_compare()
            expect(find('#compare-hint')).to_contain_text('10 条回答中，2 条')
            expect(find('#compare-count')).to_contain_text('共 8 条')
            expect(find('#compare-rows li')).to_have_count(5)
            find('#compare-next').click()
            expect(find('#compare-rows li')).to_have_count(3)
            find('#compare-prev').click()
            expect(find('#compare-rows li')).to_have_count(5)
            save('南栀 | 南栀器具\n青松')
            expect(find('.vc-row')).to_have_count(6)
            expect(find('#compare-metrics')).to_contain_text('+25 个百分点')
            for width in [1140, 790, 390, 320]:
                p.set_viewport_size({'width':width,'height':901})
                capture(str(width))
                assert find('#compare-context').evaluate('(e)=>e.getBoundingClientRect().bottom <= e.closest(".vc-head").getBoundingClientRect().bottom'), width
                for selector in ['#compare-dialog', '.vc-body', '#compare-metrics', '#compare-rows', '#insights']:
                    assert find(selector).evaluate('(e)=>e.scrollWidth <= e.clientWidth + 1'), (selector,width)
            p.set_viewport_size({'width':1200,'height':1030})
            capture('demo')
            p.set_viewport_size({'width':1140,'height':901})
            find('#compare-copy').click()
            p.wait_for_function("window.copied?.includes('未提本品牌 2 条')")
            assert '（3）' in p.evaluate('window.copied')
            assert '运营。' not in p.evaluate('window.copied')
            find('#compare-group').select_option('gap')
            expect(find('#compare-rows li')).to_have_count(2)
            find('#compare-group').select_option('peer1')
            expect(find('#compare-rows li')).to_have_count(1)
            find('#compare-group').select_option('joint')
            expect(find('#compare-rows li')).to_have_count(2)
            find('[data-read="0"]').click()
            expect(find('.vc-answer').first).to_contain_text('青屿器物有限公司运营')
            find('#compare-close').click()
            find('#insights-edit-time').click()
            find('#insight-single-date').fill('2025-06-09')
            find('#insight-time-form [type=submit]').click()
            expect(find('#insight-samples')).to_have_text('1')
            open_compare()
            expect(find('#compare-discovery')).to_be_visible()
            find('#compare-prepare').click()
            expect(find('#plan-goal')).to_have_value('discovery')
            expect(find('#batch-keywords')).to_have_value('咖啡器具')
            find('#client-compose-close').click()
            find('[data-view=insights]').click()
            open_compare()
            find('#compare-prepare').click()
            expect(find('#compare-status')).to_contain_text('已保留原任务草稿')
            find('#compare-close').click()
            find('#insights-edit-time').click()
            find('#insight-single-date').fill('2025-06-11')
            find('#insight-time-form [type=submit]').click()
            find('#insights-channel').select_option('api')
            expect(find('#insight-samples')).to_have_text('0')
            open_compare()
            expect(find('#compare-hint')).to_contain_text('本期暂无')
            capture('empty')
            find('#compare-week').click()
            expect(find('#compare-week')).to_contain_text('返回统计页时段')
            find('#compare-week').click()
            expect(find('#compare-periods')).to_contain_text('2025-06-11')
            find('#compare-close').click()
            find('#insights-channel').select_option('web')
            find('#insights-platform').select_option('doubao')
            expect(find('#insight-samples')).to_have_text('4')
            open_compare()
            expect(find('#compare-context')).to_contain_text('豆包')
            expect(find('#compare-rows li')).to_have_count(3)
            expect(find('#compare-names')).to_have_value('南栀 | 南栀器具\n青松')
            find('[data-brief="0"]').click()
            expect(find('[data-cs-form=article] input[name=query]')).to_have_value('第一次买手冲壶，怎么分辨授权门店和普通经销商？')
            assert '核对品牌和企业的关系' in find('[data-cs-form=article] textarea[name=brief]').input_value()
            assert writes == [('PUT', base+'/api/insights/competitors')], writes
            assert not errors, errors
            print('Comparison, period, peer groups, answer, clipboard, layout and studio handoff passed')
        finally:
            browser.close()


if __name__ == '__main__':
    os.environ['PYTHON_DOTENV_DISABLED'] = '1'
    with fixture() as server_url:
        check(server_url)
