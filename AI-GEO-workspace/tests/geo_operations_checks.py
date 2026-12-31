"""Isolated Edge smoke test. No live profiles, remote AI or publishing credentials."""
from contextlib import contextmanager
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@contextmanager
def fixture():
    import uvicorn

    with tempfile.TemporaryDirectory(prefix="geo-ui-") as home:
        os.environ.update(JUNHE_HOME=home, JUNHE_DISABLE_WORKER="1", GEO_SERVER_MODE="")
        from storage import db, init, now, ident
        import app
        init({"brand_name": "山岚", "company_name": "山岚器物", "business": "咖啡器具",
              "domain": "example.test"}, seed=False)
        with db() as conn:
            for i, question in enumerate([
                "刚开始喝手冲咖啡，怎么选一把顺手的壶？", "新手买手冲壶，细嘴和普通壶嘴差别大吗？",
                "滤杯的材质会影响冲煮温度吗？", "手冲壶的容量选多少比较实用？",
                "有没有适合办公室的咖啡器具？", "咖啡壶怎么保养？", "山岚是哪里的品牌？",
            ] + [f"手冲壶的容量怎么选，场景 {i}？" for i in range(10)]):
                conn.execute("""INSERT INTO tasks
                  (id,batch_id,platform,channel,mode,keyword,prompt,status,answer,reviewed,sent_at,created_at,updated_at)
                  VALUES(?,?,?,'web','visibility',?,?,'completed',?,1,?,?,?)""",
                  (ident(), ident(), ["doubao","qwen","deepseek"][i % 3], question, question,
                   "可参考山岚的介绍。" if i % 2 else "购买前可以看看使用说明。", now(), now(), now()))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            server = uvicorn.Server(uvicorn.Config(app.app, log_level="error", loop="asyncio"))
            thread = threading.Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
            thread.start()
            try:
                for _ in range(100):
                    if server.started:
                        break
                    time.sleep(.05)
                assert server.started
                yield f"http://127.0.0.1:{port}"
            finally:
                server.should_exit = True
                thread.join(timeout=8)


def smoke(base):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width":1222, "height":893}, permissions=["clipboard-read","clipboard-write"])
        page.set_default_timeout(4500)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("response", lambda r: print(r.status, r.url) if r.status >= 400 else None)
        page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base + "/") else r.abort())
        find = page.locator
        def capture(name):
            if len(sys.argv) > 1:
                page.screenshot(path=str(Path(sys.argv[1]) / ("ops-"+name+".png")))
        try:
            page.goto(base+"/#operations")
            find('[data-go="tab"][data-index="opportunities"]').click()
            find('[data-go="topic"]').first.wait_for()
            for w in [1222, 940, 390]:
                page.set_viewport_size({"width":w,"height":893})
                page.wait_for_timeout(250)
                capture(str(w))
                assert find("#operations").evaluate("(e)=>e.scrollWidth <= e.clientWidth + 1"), w
            page.set_viewport_size({"width":1222, "height":893})
            jump = find('[data-go-page]')
            assert jump.get_attribute("max") == "4"
            jump.fill("4")
            jump.press("Enter")
            assert find(".go-row").count() == 1
            last = find(".go-row h3").first.inner_text()
            find('[data-go-search]').fill(last)
            assert find(".go-row").count() == 1 and find(".go-row h3").first.inner_text() == last
            find('[data-go-search]').fill("")
            find('[data-go="copy"]').click()
            assert len(page.evaluate("navigator.clipboard.readText()").splitlines()) == 4
            find('[data-go="facts"]').first.click()
            form = find('[data-cs-form="facts"]')
            form.locator("summary").click()
            form.locator("[name=statement]").fill("示例壶的容量为 500 ml")
            form.locator("[name=source]").fill("说明书第 1 页")
            form.locator("[name=permanent]").check()
            form.locator('[data-cs-action="append-fact"]').click()
            assert "说明书第 1 页" in form.locator("[name=facts]").input_value()
            form.locator('[type="submit"]').click()
            form.wait_for(state="hidden")
            page.goto(base+"/#operations")
            find("[data-go-body]:not([aria-busy]) .go-row").first.wait_for()
            first = find(".go-row h3").first.inner_text()
            find('[data-go="topic"]').first.click()
            form = find('[data-cs-form="article"]')
            assert first == form.locator("[name=query]").input_value()
            assert form.locator('[name="platform"]:checked').count()
            capture("brief")
            form.locator('[type="submit"]').click()
            find('[data-cs-action="stage"][data-step="master"]').click()
            find('[data-cs-action="outline"]').click()
            editor = find("[data-cs-editor]")
            assert first in editor.input_value()
            editor.fill("已完成的工作")
            find('[data-cs-action="outline"]').click()
            assert editor.input_value() == "已完成的工作"
            page.wait_for_timeout(280)
            capture("editor")
            page.goto(base+"/#operations")
            find("[data-go-body]:not([aria-busy]) .go-row").first.wait_for()
            assert find('[data-go="topic"]').first.inner_text() == "继续写稿"
            for tab in ["directed", "publication", "guide"]:
                find('[data-go="tab"][data-index="'+tab+'"]').click()
            assert find('.go-guide button').count() == 9
            capture("guide")
            find('[data-go="tab"][data-index="opportunities"]').click()
            find('.go-row [data-task]').first.click()
            assert first == find("#modal .task-detail-question").inner_text()
            page.keyboard.press("Escape")
            find('[data-go="recheck"]').first.click()
            find("#task-composer[open]").wait_for()
            rows = page.evaluate("window.PlatformPlans.items()")
            assert len(rows) == 1 and rows[0]["text"] == first and rows[0]["goal"] == "discovery"
            assert not errors, errors
            print("GEO operations UI checks passed")
        except Exception:
            print(errors, find("body").inner_text()[:1200])
            capture("failure")
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    with fixture() as base_url:
        smoke(base_url)
