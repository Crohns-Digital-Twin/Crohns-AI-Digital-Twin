"""Build anatomy.bundle.js with Python 3, using Three.js r160 from either source.

For an independent rebuild, run
    npm install --no-save --package-lock=false three@0.160.0
    python build_anatomy.py
or pass the original demo's src/lib directory as the sole argument.
Only the core library and the two named Three.js addons enter this bundle.
"""
from pathlib import Path
import re
import sys

root = Path(__file__).resolve().parent
lib = Path(sys.argv[1]) if len(sys.argv) > 1 else root / 'node_modules/three'
core = lib / 'build/three.module.min.js'
addons = lib / 'examples/jsm'
if not core.exists():
    core = lib / 'three.module.min.js'
    addons = lib / 'jsm'
code = core.read_text(encoding='utf-8')
if not re.search(r'const \w+="160"', code[:250]):
    raise ValueError("Use Three.js r160")
body, exports = code.rsplit('export{', 1)
mapping = []
for pair in exports.split('}')[0].split(','):
    names = pair.strip().split(' as ')
    mapping.append(names[-1] + ':' + names[0])

def scope(source):
    return '(()=>{\n' + source + '\n})();\n'

def addon(module):
    text = (addons / module).with_suffix('.js').read_text(encoding='utf-8')
    text = re.sub(r"import\s*(\{[^}]+\})\s*from 'three';", r'const \1 = THREE;', text)
    text = re.sub(r'export\s*\{\s*(\w+)\s*\};',r'return \1;',text)
    return 'const '+Path(module).name+' = '+scope(text)

source = (root / 'anatomy.js').read_text(encoding='utf-8')
code = 'const THREE = '+scope(body+'return {'+','.join(mapping)+'};')
code += addon('controls/OrbitControls') + addon('environments/RoomEnvironment')
code += re.sub(r'^import [^\n]+\n', '', source, flags=re.M)
notice = (root/'THREE-LICENSE.txt').read_text(encoding='utf-8')
text = '/*!\n'+notice+'*/\n'+scope('"use strict";\n'+code)
if '</script' in text.lower():
    raise ValueError("Bundle cannot be embedded as a script element.")
(root / 'anatomy.bundle.js').write_bytes(text.encode('utf-8'))
