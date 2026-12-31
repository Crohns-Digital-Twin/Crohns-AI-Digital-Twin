"""Test loopback Python inference against independently saved results and browser controls."""
import argparse
import json
from pathlib import Path
import urllib.request
import urllib.error
from playwright.sync_api import sync_playwright

cli=argparse.ArgumentParser(description=__doc__)
cli.add_argument('cases',type=Path)
cli.add_argument('--chromium')
cli.add_argument('--port',type=int,default=8765)
args=cli.parse_args()
base=f'http://127.0.0.1:{args.port}/'
rows=json.loads(args.cases.read_bytes())
assert len(rows)==196
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=args.chromium,headless=True,args=['--enable-webgl','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
    page=b.new_page(viewport={'width':1300,'height':840})
    errors=[]
    page.on('pageerror',lambda err:errors.append(str(err)))
    page.on('console',lambda m:errors.append(m.text[:65]) if m.type=='error' else None)
    page.set_default_timeout(25000)
    page.goto(base)
    def ready():
        page.wait_for_selector('#root[data-ready="yes"]')
        assert page.locator('#align').text_content()=='All three views agree'
        assert page.locator('#mode').inner_text()=='Private · live V3'
    ready()
    indices=[next(i for i,r in enumerate(rows) if r['split']==s and r['sample']==has) for has in [True,False] for s in ['train','test']]
    for i in indices:
        row=rows[i]
        with page.expect_response(base+'case?i='+str(i)):
            page.locator('#patient').select_option(value=row['id'])
        ready()
        assert page.locator('#caseName').text_content()==row['id']
        for model in ('clinical','mixed'):
            page.locator('#'+model).evaluate('(el)=>el.click()')
            for lane in ('forecast','updated'):
                page.locator('#'+lane).evaluate('(el)=>el.click()')
                for step,v in enumerate(row['models'][model][lane]):
                    check=page.evaluate("""i=>{
                      document.querySelector('[data-step="'+i+'"]').click();
                      return [document.querySelector('#score').textContent, ...['gut','gl'].map(id=>document.getElementById(id).dataset.score)]
                    }""",step)
                    assert check==[f'{v:.4f}']*3
    with page.expect_response(lambda r:'/case?' in r.url):
        page.locator('#run').click()
    ready()
    assert not errors, errors[:2]
    page.evaluate("""()=>{for(const i of [0,1,2,3]){const x=document.getElementById('patient');x.selectedIndex=i;x.dispatchEvent(new Event('change'))}}""")
    ready()
    assert page.locator('#caseName').text_content()==rows[3]['id']
    assert not errors, errors[:2]
    print("PASS real WebGL and Python on 80 states across the 4 split and sample combinations. Recompute and rapid case changes passed.")
    b.close()
for i,row in enumerate(rows):
    with urllib.request.urlopen(base+'case?i='+str(i),timeout=40) as r:
        assert 'no-store' in r.headers['Cache-Control']
        assert json.load(r)==row
for q in ('i=-1','i=196','i=no',''):
    try:
        urllib.request.urlopen(base+'case?'+q,timeout=10)
        raise AssertionError("Expected selection rejection")
    except urllib.error.HTTPError as exc:
        assert exc.code==400
print("PASS 196 live recomputations match the saved cases and explanations, both models and paths. Four invalid selections rejected.")

