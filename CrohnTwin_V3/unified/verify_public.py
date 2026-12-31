"""Opt-in data-free tests of the released HTML with and without WebGL."""
from pathlib import Path
import argparse
import re
from playwright.sync_api import sync_playwright

from assemble import build, PUBLIC, MARKER
cli=argparse.ArgumentParser(description=__doc__)
cli.add_argument('--chromium')
args=cli.parse_args()
html=PUBLIC.read_bytes()
assert html==build().encode('utf-8')
assert html.count(MARKER.encode())==1
assert not re.search(rb'\bP_?\d{1,3}\b|GSM\d{5,}|train_patients|test_patients|__LOCAL_V3_JSON__',html)
print('PASS reproducible public build with the demo input only.')
with sync_playwright() as pw:
    for webgl in (True,False):
        flags=['--enable-webgl','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'] if webgl else ['--disable-webgl']
        browser=pw.chromium.launch(executable_path=args.chromium,headless=True,args=flags)
        page=browser.new_page(offline=True,viewport={'width':1366,'height':845})
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.set_default_timeout(30000)
        page.goto(PUBLIC.as_uri())
        page.wait_for_selector('#root[data-ready=yes]')
        assert page.locator('#patient option').count()==4
        assert page.locator('#mode').text_content()=='Synthetic demo'
        assert page.locator('#score').inner_text()=='0.8190'
        page.locator('#next').click()
        assert page.locator('#score').inner_text()=='0.4010'
        page.locator('#clinical').click()
        assert page.locator('#score').inner_text()=='0.4020'
        page.locator('#mixed').click()
        page.locator('#sort').select_option('high')
        page.locator('#forecast').click()
        assert page.locator('#score').inner_text()=='0.6680'
        page.locator('#studyBtn').click()
        assert page.locator('#study').is_visible()
        page.locator('#close').click()
        if webgl:
            assert page.locator('#align').text_content()=='All three views agree'
            page.locator('#focus').click()
            page.locator('#reset').click()
            page.locator('#expand').click()
            page.keyboard.press('Escape')
            assert not page.locator('.big').count()
            page.locator('#play').click()
            page.wait_for_function('document.getElementById("visit").textContent==="Month 12"')
            page.locator('[data-step="1"]').click()
            with page.expect_download() as info:
                page.locator('#save').click()
            assert info.value.path().read_bytes().startswith(b'\x89PNG')
        else:
            assert page.locator('#save').is_disabled()
            assert page.locator('#noGut').is_visible() and page.locator('#noTime').is_visible()
            assert page.locator('#align').text_content()=='3D unavailable'
        for width in (1366,1024,390,320):
            page.set_viewport_size({'width':width,'height':820})
            page.wait_for_timeout(160)
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
        assert not errors,errors[:1]
        browser.close()
        print('PASS synthetic controls, score changes, mobile and desktop with', 'WebGL, playback and PNG export.' if webgl else '3D unavailable and fallback labels.')

