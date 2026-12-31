"""Verify a bundled renderer. Requires Playwright with Chromium and Pillow.
Run from any directory. Optionally supply a Chromium executable as argument.
No study data, server or internet connection is needed.
"""
from io import BytesIO
from pathlib import Path
import sys

from PIL import Image
from playwright.sync_api import sync_playwright


def verify(page):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.set_content('<style>body{margin:0}#stage{position:relative;width:550px;height:420px}</style><div id="stage"></div>')
    page.add_script_tag(path=str(Path(__file__).with_name('anatomy.bundle.js')))
    page.evaluate("window.gut = window.mountGut(document.querySelector('#stage')); void 0")
    stage = page.locator('#stage')
    renders = []
    for score, month in [(0, 0), (0.3428, 12), (0.7431, 6), (1, 6), (0.7431, 18)]:
        page.evaluate('([score,month])=>gut.update(score,month)', [score, month])
        page.evaluate('() => new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok(1))))')
        assert stage.get_attribute('data-score') == f'{score:.4f}'
        assert stage.get_attribute('data-month') == str(month)
        # Inspect the projected join. Read rendered pixels rather than UI text.
        image = Image.open(BytesIO(stage.screenshot())).convert('RGB')
        renders.append(image.crop((141, 211, 181, 245)).tobytes())
    assert len(set(renders)) == 4 and renders[2] == renders[4]
    assert page.evaluate('''() => {
      for(const invalid of [NaN, undefined, null, Infinity, 1.1, -0.1, "0.6"]) {
        try { gut.update(invalid, 6); return false; }
        catch(err) { if(!(err instanceof RangeError)) return false; }
      }
      return true;
    }''')
    page.evaluate('gut.dispose()')
    assert stage.locator('canvas').count() == 0
    assert not errors, errors
    print('PASS Four synthetic scores produced four distinct renderings around the surgical join.')
    print('PASS The same score at months 6 and 18 produced identical site pixels.')
    print('PASS Invalid scores rejected and canvas released.')


if __name__ == '__main__':
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=sys.argv[1] if len(sys.argv) > 1 else None,
            args=['--enable-webgl', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
        )
        try:
            verify(browser.new_page(viewport={'width': 750, 'height': 500}, offline=True))
        finally:
            browser.close()
