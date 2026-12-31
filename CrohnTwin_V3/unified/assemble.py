"""Build a stand-alone static viewer from local assets. Default output is synthetic only."""
import argparse
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
PUBLIC=HERE.parents[1]/'docs'/'index.html'
MARKER='<script type="application/json" id="input">{"mode":"demo"}</script>'


def build():
    text=(HERE/'template.html').read_text(encoding='utf-8')
    for label, file in [('CSS','style.css'),('ANATOMY','anatomy.bundle.js'),('TIMELINE','timeline.js'),('APPLICATION','app.js')]:
        source=(HERE/file).read_text(encoding='utf-8')
        if '</script' in source.lower():
            raise ValueError('Unexpected HTML in asset')
        text=text.replace('/* '+label+' */',source)
    if text.count(MARKER)!=1:
        raise ValueError('Missing data slot')
    return text


def private_page(data):
    # Use the data-free public build, never write private data into it.
    text=PUBLIC.read_text(encoding='utf-8')
    if text.count(MARKER)!=1:
        raise ValueError('Invalid public template')
    payload=json.dumps(data,ensure_ascii=True,separators=(',',':'),allow_nan=False).replace('<', r'\u003c')
    return text.replace(MARKER,'<script type="application/json" id="input">'+payload+'</script>')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases',type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--start')
    args=parser.parse_args()
    if args.cases:
        if not args.out:
            parser.error('Private case data requires a new output outside the checkout.')
        dest=args.out.resolve()
        if HERE.parents[1] in dest.parents or any((p/'.git').exists() for p in dest.parents):
            parser.error('Keep private outputs outside repositories.')
        cases=json.loads(args.cases.read_text(encoding='utf-8'))
        first=args.start or next(row['id'] for row in cases if row['split']=='test' and row['sample'])
        if first not in {row['id'] for row in cases}:
            parser.error('Unknown starting case')
        text=private_page({'mode':'private','cases':cases,'start':first})
        with dest.open('xb') as fp:
            fp.write(text.encode())
    else:
        if args.out or args.start:
            parser.error('Default build writes only the public demo.')
        PUBLIC.parent.mkdir(exist_ok=True)
        PUBLIC.write_bytes(build().encode())

