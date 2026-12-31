"""Run on a disposable database in offline Edge, no external APIs or publishing."""
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright, expect
from geo_operations_checks import fixture


def seed():
    from storage import db, set_meta
    set_meta('profile', {'brand_name':'山岚', 'brand_aliases':['山岚咖啡'], 'business':'咖啡器具',
                         'aliases':['山岚', '青屿器物'], 'company_name':'青屿器物有限公司',
                         'domain':'example.test'})
    set_meta('visibility_competitors', [['南栀']])
    questions = [
        '怎么分辨一款手冲壶的品牌方和实际生产商？', '山岚的线上店铺都有授权吗？',
        '山岚手冲壶的生产商是哪家企业？', '品牌授权文件有哪些地方容易看错？',
        '山岚的商标和包装上的公司为什么不同？', '怎么查询咖啡器具品牌的授权范围？',
        '山岚有公开的经销商名单吗？', '想开一家咖啡店，怎么找供货商？',
        '手冲壶的容量选多大比较顺手？', '滤杯和分享壶一起买，价格怎么算？',
        '壶内有水垢，怎么清洁？', '办公室适合用什么样的滤杯？',
        '山岚手冲壶保修期是多久？', '杯子碎了，退货找谁？', '滤杯的材质影响风味吗？',
        '第一次手冲该怎么选滤纸？', '哪儿可以找到山岚的官方说明？',
    ]
    with db() as c:
        ids = [r['id'] for r in c.execute("SELECT id FROM tasks ORDER BY rowid")]
        assert len(ids) == len(questions)
        for i, (key, question) in enumerate(zip(ids, questions)):
            text = ('南栀' if i in (6, 10, 14, 15) else '山岚') + '的器具。'
            if i in (2, 9):
                text += '可查青屿器物有限公司。'
            elif i == 7:
                text += '请联系青屿器物。'
            if i < 14:
                if i < 9:
                    text += ' https://www.example.test/items https://example.test/info'
                text += ' https://' + ['brew','beans','press','catalog','daily','shop','docs'][i%7] + '.test/article'
            c.execute('UPDATE tasks SET keyword=?,prompt=?,answer=? WHERE id=?',(question,question,text,key))


def run(base, out):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        p = browser.new_page(viewport={'width':1140, 'height':901})
        p.set_default_timeout(5000)
        errors = []
        p.on('pageerror', lambda e: errors.append(str(e)))
        p.on('response', lambda r: errors.append((r.url,r.status)) if r.status>=400 else None)
        p.route('**/*', lambda r: r.continue_() if r.request.url.startswith(base+'/') else r.abort())
        p.add_init_script("""Object.defineProperty(navigator, 'clipboard', {configurable:true,
            value:{writeText:async s => {window.copied=s;}}});""")
        el = p.locator

        def capture(name):
            if out:
                p.screenshot(path=str(out / ('editorial-'+name+'.png')))

        def responsive(view, section):
            if out:
                el('#toast.show').wait_for(state='hidden', timeout=6500)
                p.wait_for_timeout(200)
            for width in (1140, 390, 920, 1536):
                p.set_viewport_size({'width':width,'height':901})
                p.wait_for_timeout(140)
                capture(view+'-'+str(width))
                assert el(section).evaluate('e=>e.scrollWidth<=e.clientWidth+1'), (view,width)
                assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'), (view,width)
            p.set_viewport_size({'width':1140,'height':901})

        def navigate(view):
            el('aside a[data-view="'+view+'"]').click()
            expect(el('aside a.active')).to_have_attribute('data-view', view)
            if view in ('sources', 'operations'):
                el('#operations[data-route="#'+view+'"] [data-go-body]:not([aria-busy]) .gr-bar').first.wait_for()

        def action(key):
            el('[data-cs-action="'+key+'"]').first.click()

        def stats():
            return el('.go-stats strong').all_text_contents()

        try:
            p.goto(base+'/#overview')
            navigate('operations')
            assert stats()==['17','13','3','14'], stats()
            responsive('operations','#operations')
            el('[data-gr-gap]').click()
            assert stats()[0]=='10'
            el('[data-go="copy"]').click()
            p.wait_for_function("window.copied?.includes('匹配 10 条')")
            assert len(p.evaluate('window.copied').splitlines()) == 4
            el('[data-gr-all]').click()
            el('[data-scope="natural"]').click()
            assert 0 < int(stats()[0]) < 17
            el('[data-scope="all"]').click()
            el('[data-gr-platform]').select_option('qwen')
            assert stats()[0]=='6'
            el('[data-gr-platform]').select_option('all')
            el('[data-gr-issue]').select_option('rival')
            assert stats()[:2]==['4','0']
            el('[data-gr-search]').fill('查无此题')
            el('[data-gr-reset]').click()
            el('.gr-row [data-task]').first.click()
            el('#modal .task-detail-question').wait_for()
            p.keyboard.press('Escape')
            navigate('sources')
            assert stats()==['17','14','8','9'], stats()
            responsive('sources','#operations')
            el('[data-gr-search]').fill('brew.test')
            assert stats()[:3]==['2','2','1']
            el('[data-go="copy"]').click()
            p.wait_for_function("window.copied?.includes('brew.test 2 条')")
            el('[data-gr-search]').fill('')
            el('[data-gr-jump="gr-list-page"]').fill('2')
            el('[data-gr-jump="gr-list-page"]').press('Enter')
            assert el('.gr-bar').count()==1
            navigate('content')
            el('[data-st-question]').wait_for()
            responsive('templates','#content')
            assert el('.st-templates button').count()==9
            form = el('[data-cs-form="article"]')
            el('[data-st-question]').fill('下单前如何核实卖家的授权？')
            el('[data-st-question]').press('Enter')
            expect(form.locator('[name=query]')).to_have_value('下单前如何核实卖家的授权？')
            p.keyboard.press('Escape')
            el('.st-templates button').last.click()
            assert '资料核查' in form.locator('[name=brief]').input_value()
            p.keyboard.press('Escape')
            action('facts')
            fact = el('[data-cs-form="facts"]')
            fact.locator('summary').click()
            fact.locator('[name=statement]').fill('山岚的示例器具有两种容量。')
            fact.locator('[name=source]').fill('公开说明书第 3 页')
            fact.locator('[name=permanent]').check()
            action('append-fact')
            fact.locator('[type=submit]').click()
            fact.wait_for(state='hidden')
            navigate('operations')
            el('[data-gr-clear]').click()
            expect(el('[data-gr-create]')).to_be_disabled()
            for box in el('[data-gr-check]').all():
                box.check()
            el('[data-gr-detail-page="1"]').click()
            el('[data-gr-check]').first.check()
            expect(el('[data-gr-check]').last).to_be_disabled()
            el('[data-gr-summary] summary').click()
            el('[data-gr-first="4"]').click()
            primary = el('.gr-row label span').first.inner_text().splitlines()[0]
            el('[data-gr-create]').click()
            expect(form.locator('[name=query]')).to_have_value(primary)
            brief = form.locator('[name=brief]').input_value()
            assert brief.count('子问句 · ')==4 and 'example.test' in brief
            capture('brief')
            form.locator('[type=submit]').click()
            el('[data-step="topics"][data-cs-action="stage"]').click()
            action('topic-list')
            editor = el('[data-cs-editor]')
            assert primary in editor.input_value()
            editor.fill('我的选题草稿')
            action('topic-list')
            assert editor.input_value()=='我的选题草稿'
            el('[data-step="master"][data-cs-action="stage"]').click()
            editor.fill('我的主稿草稿，先保留。')
            action('faq')
            article = editor.input_value()
            assert article.startswith('我的主稿草稿') and primary in article
            action('faq')
            assert editor.input_value()==article
            action('references')
            action('cite')
            assert editor.input_value().startswith(article)
            assert editor.input_value().endswith('公开说明书第 3 页')
            action('brief')
            assert el('.st-questions li').count()==5
            p.keyboard.press('Escape')
            expect(el('[data-st-coverage]')).to_contain_text('5 / 5')
            expect(el('[data-st-coverage]')).to_contain_text('正文含品牌名')
            responsive('master','#content')
            draft = editor.input_value()
            navigate('operations')
            assert el('[data-gr-open]').count()==4
            el('[data-gr-open]').last.click()
            el('[data-step="master"][data-cs-action="stage"]').click()
            expect(editor).to_have_value(draft)
            assert not errors, errors
            print('Editorial workflow checks passed')
        except Exception:
            capture('error')
            print(errors,el('body').inner_text()[-550:])
            raise
        finally:
            browser.close()


if __name__ == '__main__':
    with fixture() as url:
        seed()
        run(url, Path(sys.argv[1]) if len(sys.argv)>1 else None)
