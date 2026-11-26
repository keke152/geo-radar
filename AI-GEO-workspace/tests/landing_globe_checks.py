"""Isolated regression for the WebGL globe's longitude sampling near a pole."""
from pathlib import Path
import struct
import unittest
from urllib.parse import urlsplit
import zlib

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
ORIGIN = 'http://127.0.0.1:8020'
WIDTH, HEIGHT = 646, 460
TEST_PAGE = f'''<!doctype html><meta charset="utf-8">
<style>
  body {{ margin:0 }}
  .landing-globe, #geo-earth {{ display:block; width:{WIDTH}px; height:{HEIGHT}px }}
</style>
<div class="landing-globe" role="img"><canvas id="geo-earth"></canvas></div>
<script src="/static/landing-interactive.js"></script>'''


def texture_png(stripe, dark):
    """Bright away from the atan branch and flat around it at the initial yaw."""
    width, height = 2048, 1024
    values = bytes(dark if not stripe or .20 <= x / width <= .36 else 235
                   for x in range(width))
    row = b'\x00' + values

    def chunk(name, payload):
        return (struct.pack('!I', len(payload)) + name + payload
                + struct.pack('!I', zlib.crc32(name + payload)))

    return (b'\x89PNG\r\n\x1a\n'
            + chunk(b'IHDR', struct.pack('!IIBBBBB', width, height, 8, 0, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(row * height))
            + chunk(b'IEND', b''))


class LandingGlobeChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(
            channel='msedge', headless=True,
            args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def test_near_pole_has_no_false_meridian_stripe(self):
        script = (ROOT / 'static' / 'landing-interactive.js').read_bytes()
        for striped_layer in ('surface', 'clouds'):
            with self.subTest(layer=striped_layer):
                resources = {
                    '/': ('text/html', TEST_PAGE),
                    '/static/landing-interactive.js': ('text/javascript', script),
                    '/static/globe-earth.jpg': ('image/png', texture_png(striped_layer == 'surface', 31)),
                    '/static/globe-clouds.jpg': ('image/png', texture_png(striped_layer == 'clouds', 0)),
                }
                with self.browser.new_context(viewport={'width': 800, 'height': 600}) as context:
                    def serve(route):
                        parsed = urlsplit(route.request.url)
                        if not route.request.url.startswith(ORIGIN + '/') or parsed.path not in resources:
                            route.abort()
                            return
                        content_type, body = resources[parsed.path]
                        route.fulfill(content_type=content_type, body=body)

                    context.route('**/*', serve)
                    # Retain the pixels for inspection after the renderer presents the frame.
                    context.add_init_script("""(() => {
                      const getContext = HTMLCanvasElement.prototype.getContext;
                      HTMLCanvasElement.prototype.getContext = function (type, attributes) {
                        return getContext.call(this, type, type === 'webgl2'
                          ? {...attributes, preserveDrawingBuffer: true} : attributes);
                      };
                    })();""")
                    page = context.new_page()
                    page.goto(ORIGIN + '/')
                    globe = page.locator('.landing-globe')
                    expect(globe).to_have_attribute('data-globe-texture', 'ready')
                    expect(globe).to_have_attribute('data-globe-clouds', 'ready')
                    globe.focus()
                    for _ in range(9):
                        globe.press('ArrowUp')
                    stats = page.locator('#geo-earth').evaluate("""async canvas => {
                      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
                      const gl = canvas.getContext('webgl2');
                      const count = 12, rowCount = 12;
                      const pixels = new Uint8Array(count * rowCount * 4);
                      // At steep north latitude the meridian crosses the atan cut above the pole.
                      // The even width places the center cut inside the 2×2 derivative group.
                      gl.readPixels(canvas.width / 2 - 6, Math.floor(canvas.height * .72),
                        count, rowCount, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
                      let maxJump = 0;
                      let maxFlank = 0;
                      let fractionOpaque = 0;
                      for (let row = 0; row < rowCount; row++) {
                        const red = col => pixels[4 * (row * count + col)];
                        const flank = (red(1) + red(10)) / 2;
                        maxFlank = Math.max(maxFlank, flank);
                        maxJump = Math.max(maxJump, Math.abs(red(5) - flank), Math.abs(red(6) - flank));
                        fractionOpaque += pixels[4 * (row * count + 6) + 3] / 255 / rowCount;
                      }
                      return {width: canvas.width, height: canvas.height, maxFlank, maxJump, fractionOpaque};
                    }""")
                    self.assertEqual((stats['width'], stats['height']), (WIDTH, HEIGHT))
                    self.assertGreater(stats['fractionOpaque'], .99, stats)
                    self.assertLess(stats['maxFlank'], 70, stats)
                    self.assertLess(stats['maxJump'], 12, stats)


if __name__ == '__main__':
    unittest.main()
