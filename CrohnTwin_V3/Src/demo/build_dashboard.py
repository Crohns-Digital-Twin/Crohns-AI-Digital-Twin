"""
Build the single-file demo dashboard.

Everything is inlined: CSS, JavaScript, the data, and the charts (drawn as SVG at
run time). No network, no server, no external library, so it opens from a USB
stick in any browser.

Run: python -m Src.demo.build_dashboard
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Outputs" / "demo"
DATA = OUT / "demo_data.json"
HTML = OUT / "Crohn_Twin_Demo.html"

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Crohn Digital Twin - demo</title>
<style>
  :root{
    --ink:#12212e; --muted:#5b6b7a; --line:#d8e0e7; --bg:#f6f8fa; --card:#ffffff;
    --obs:#1f4e79; --sim:#c4621b; --raise:#b3261e; --lower:#1f6f8b; --ok:#1f7a45;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);
       font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;}
  header{background:#fff;border-bottom:1px solid var(--line);padding:18px 26px 0}
  .brand{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}
  h1{font-size:20px;margin:0;font-weight:650;letter-spacing:-.2px}
  .sub{color:var(--muted);font-size:13px}
  nav{display:flex;gap:6px;margin-top:14px;flex-wrap:wrap}
  nav button{border:1px solid var(--line);background:#fff;color:var(--ink);
       padding:9px 15px;border-radius:8px 8px 0 0;border-bottom:none;cursor:pointer;
       font-size:14px;font-weight:550}
  nav button[aria-selected="true"]{background:var(--bg);border-bottom:1px solid var(--bg);
       box-shadow:inset 0 2px 0 var(--obs)}
  main{padding:22px 26px 60px;max-width:1180px;margin:0 auto}
  section[hidden]{display:none}
  .grid{display:grid;gap:16px}
  .cols-2{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
  .cols-3{grid-template-columns:repeat(3,minmax(0,1fr))}
  @media (max-width:900px){.cols-2,.cols-3{grid-template-columns:minmax(0,1fr)}}
  .card{background:var(--card);border:1px solid var(--line);border-radius:12px;
        padding:16px 18px;box-shadow:0 1px 2px rgba(16,32,48,.04);min-width:0}
  .card h2{font-size:15px;margin:0 0 4px;font-weight:650}
  .card h3{font-size:13px;margin:14px 0 6px;font-weight:650;color:var(--muted);
           text-transform:uppercase;letter-spacing:.04em}
  .card p{margin:6px 0}
  .kpi{display:flex;gap:22px;flex-wrap:wrap;margin:6px 0 2px}
  .kpi div{min-width:120px}
  .kpi .v{font-size:26px;font-weight:680;letter-spacing:-.5px;line-height:1.1}
  .kpi .k{font-size:12px;color:var(--muted)}
  .muted{color:var(--muted)}
  .small{font-size:12.5px}
  .tag{display:inline-block;font-size:11.5px;padding:2px 8px;border-radius:999px;
       border:1px solid var(--line);background:#fbfcfd;color:var(--muted);margin-right:6px}
  .tag.obs{color:var(--obs);border-color:#bcd0e2;background:#eef4fa}
  .tag.sim{color:var(--sim);border-color:#eed3b8;background:#fdf3e9}
  .tag.good{color:var(--ok);border-color:#bfe0cb;background:#eef8f1}
  .tag.warn{color:var(--raise);border-color:#efc9c4;background:#fdeeec}
  table{border-collapse:collapse;width:100%;font-size:13.5px}
  th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--line);
        vertical-align:top}
  th{color:var(--muted);font-weight:600;font-size:12px;text-transform:uppercase;
     letter-spacing:.03em}
  td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
  .toolbar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:14px}
  select,input[type=search]{font:inherit;padding:7px 10px;border:1px solid var(--line);
       border-radius:8px;background:#fff;min-width:190px}
  button.ghost{font:inherit;padding:7px 12px;border:1px solid var(--line);background:#fff;
       border-radius:8px;cursor:pointer}
  button.ghost:hover{background:#f2f5f8}
  svg{display:block;width:100%;height:auto;overflow:visible}
  .legend{display:flex;gap:14px;flex-wrap:wrap;font-size:12.5px;color:var(--muted);margin-top:8px}
  .legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:5px;
            vertical-align:-1px}
  .statement{background:#fbfcfd;border:1px solid var(--line);border-left:3px solid var(--obs);
             border-radius:8px;padding:12px 14px;font-size:14px;line-height:1.62}
  .cite{border-top:1px dashed var(--line);padding:9px 0;font-size:13px}
  .cite:first-child{border-top:none}
  .pmid{font-weight:650}
  .quote{color:#33454f;font-style:italic}
  .banner{border:1px solid #efc9c4;background:#fdeeec;color:#7a1d16;border-radius:10px;
          padding:12px 14px;font-size:13.5px}
  .banner.info{border-color:#bcd0e2;background:#eef4fa;color:#1b3b57}
  .foot{margin-top:22px;color:var(--muted);font-size:12px}
  .scroll{overflow-x:auto}
  #selftest{white-space:pre-wrap;font:12px/1.4 ui-monospace,Menlo,monospace}
</style>
</head>
<body>
<header>
  <div class="brand">
    <h1>Crohn Digital Twin</h1>
    <span class="sub">Stored research scores · 156 training and 40 test cases · separate IBDMDB cohort</span>
  </div>
  <nav id="tabs" role="tablist">
    <button role="tab" data-tab="overview" aria-selected="true">1 · Cohort</button>
    <button role="tab" data-tab="patient" aria-selected="false">2 · Patient</button>
    <button role="tab" data-tab="ibdmdb" aria-selected="false">3 · IBDMDB visits</button>
    <button role="tab" data-tab="performance" aria-selected="false">4 · What works</button>
  </nav>
</header>

<main>
  <!-- ------------------------------------------------ 1. COHORT -->
  <section id="tab-overview">
    <div class="grid cols-2">
      <div class="card">
        <h2>The cohort</h2>
        <p class="small muted">GEO GSE186582, ileal mucosa at surgery, Rutgeerts score at the
          six-month endoscopy. Recurrence = Rutgeerts i2 or worse.</p>
        <div class="kpi" id="cohort-kpis"></div>
      </div>
      <div class="card">
        <h2>Risk at surgery</h2>
        <p class="small muted">Each bar counts patients in a score interval of 0.05. The dashed line marks
          the cohort median. Colours reflect the midpoint of each interval.</p>
        <div id="cohort-hist"></div>
        <div class="legend">
          <span><i style="background:#9fb3c4"></i>interval midpoint below median</span>
          <span><i style="background:#c4621b"></i>interval midpoint at or above median</span>
        </div>
      </div>
    </div>
    <div class="grid cols-2" style="margin-top:16px">
      <div class="card">
        <h2>Predicted risk against the observed outcome</h2>
        <p class="small muted">Each dot is a patient. The model separates the groups only
          weakly, which is what the last tab is about.</p>
        <div id="cohort-scatter"></div>
      </div>
      <div class="card">
        <h2>How to read this demo</h2>
        <p>Tab 2 walks one patient: risk at surgery, the twin across visits, why the model
          weighted that patient the way it did, and the cited statement.</p>
        <p>Tab 3 is the second cohort (IBDMDB/HMP2) where patients have up to 23 real visits,
          which is what the surgical cohort lacks.</p>
        <p>Tab 4 compares model performance on the held-out group and in cross-validation.</p>
        <p class="small muted">This retrospective display includes known outcomes. Simulated visits are model outputs.</p>
      </div>
    </div>
  </section>

  <!-- ------------------------------------------------ 2. PATIENT -->
  <section id="tab-patient" hidden>
    <div class="toolbar">
      <label class="small muted" for="patient-select">Patient</label>
      <select id="patient-select"></select>
      <button class="ghost" id="prev-patient">&larr; previous</button>
      <button class="ghost" id="next-patient">next &rarr;</button>
      <span class="small muted" id="patient-position"></span>
    </div>
    <div class="grid cols-2">
      <div class="card">
        <h2 id="patient-title">Patient</h2>
        <div id="patient-tags" style="margin:6px 0 10px"></div>
        <div class="kpi" id="patient-kpis"></div>
        <h3>Visits on the updated path</h3>
        <div class="scroll"><table id="patient-visits"></table></div>
        <p class="small muted">Both views calculate change from the four-decimal scores before rounding for display.</p>
      </div>
      <div class="card">
        <h2>The twin across visits</h2>
        <p class="small muted">The solid line uses a month 6 sample when available. That score reads the outcome visit. The dashed line forecasts from surgery. All later visits are simulated.</p>
        <div id="patient-trajectory"></div>
        <div class="legend">
          <span><i style="background:var(--obs)"></i>updated path</span>
          <span><i style="background:var(--sim)"></i>model-only follow-up</span>
        </div>
      </div>
    </div>
    <div class="grid cols-2" style="margin-top:16px">
      <div class="card">
        <h2>Why this risk</h2>
        <p class="small muted">Exact Shapley values for the linear model, in log-odds.
          Outlined bars are the clinical inputs.</p>
        <div id="patient-contributions"></div>
        <div class="legend">
          <span><i style="background:var(--raise)"></i>raises risk</span>
          <span><i style="background:var(--lower)"></i>lowers risk</span>
        </div>
        <p class="small muted" style="margin-top:10px">Contributions are in log-odds and add up to
          the model's decision for this patient. They are not a causal statement, and the model's
          discrimination is modest (tab 4).</p>
      </div>
      <div class="card">
        <h2>Cited clinical statement</h2>
        <div class="statement" id="patient-statement"></div>
        <h3>References</h3>
        <div id="patient-citations"></div>
      </div>
    </div>
  </section>

  <!-- ------------------------------------------------ 3. IBDMDB -->
  <section id="tab-ibdmdb" hidden>
    <div class="grid cols-2">
      <div class="card">
        <h2>The longitudinal cohort</h2>
        <p class="small muted">IBDMDB / HMP2, Crohn's patients with a metagenome, Harvey-Bradshaw
          index recorded when available.</p>
        <div class="kpi" id="micro-kpis"></div>
      </div>
      <div class="card">
        <h2>What the microbiome channel adds</h2>
        <p class="small muted">Next-visit comparison in 52 people. Patient groups were separated in validation, but preprocessing used all groups. Treat this comparison as exploratory.</p>
        <div id="micro-channels"></div>
      </div>
    </div>
    <div class="card" style="margin-top:16px">
      <div class="toolbar">
        <label class="small muted" for="micro-select">Patient</label>
        <select id="micro-select"></select>
        <span class="small muted" id="micro-note"></span>
      </div>
      <h2 id="micro-title">Visit trajectory</h2>
      <p class="small muted">Dots show measured HBI. The dashed line illustrates next-visit estimates. When available, the two forecast points repeat one estimate.</p>
      <div id="micro-trajectory"></div>
      <div class="legend">
        <span><i style="background:var(--obs)"></i>observed HBI</span>
        <span><i style="background:var(--sim)"></i>predicted from the previous visit</span>
        <span><i style="background:#b3261e"></i>active threshold (HBI 5)</span>
      </div>
    </div>
  </section>

  <!-- ------------------------------------------------ 4. PERFORMANCE -->
  <section id="tab-performance" hidden>
    <div class="banner" id="honest-banner"></div>
    <div class="grid cols-2" style="margin-top:16px">
      <div class="card">
        <h2>Recurrence risk engine</h2>
        <div class="scroll"><table id="risk-table"></table></div>
        <p class="small muted" style="margin-top:10px">Three rounds of five-fold cross-validation used all 196 eligible participants. A separate fit used 156 for training and 40 for testing. The mixed model used C = 1 in cross-validation and C = 0.01 in the hold-out fit.</p>
      </div>
      <div class="card">
        <h2>Time-stepping</h2>
        <div class="scroll"><table id="transition-table"></table></div>
        <p class="small muted" style="margin-top:10px">The archived mean uses the test set. The training-mean reference scored 0.3059, lower than the transition error. Month 6 measurements are concurrent with the outcome. Only the simulated follow-up is a forecast.</p>
      </div>
    </div>
    <div class="grid cols-2" style="margin-top:16px">
      <div class="card">
        <h2>Microbiome layer</h2>
        <div class="scroll"><table id="micro-table"></table></div>
      </div>
      <div class="card">
        <h2>Evidence layer</h2>
        <div class="scroll"><table id="cite-table"></table></div>
        <p class="small muted" style="margin-top:10px">Every identifier is checked against NCBI at
          build time and against Europe PMC before the page is published. A driver with no
          qualifying sentence is printed as ungrounded.</p>
      </div>
    </div>
  </section>

  <div class="foot" id="foot"></div>
  <pre id="selftest" hidden></pre>
</main>

<script id="payload" type="application/json">__DATA__</script>
<script>
const DATA = JSON.parse(document.getElementById('payload').textContent);
const SVGNS = 'http://www.w3.org/2000/svg';
const fmt = (v, d=2) => (v===null||v===undefined||Number.isNaN(v)) ? '-' : Number(v).toFixed(d);

function el(tag, attrs={}, parent=null){
  const n = document.createElementNS(SVGNS, tag);
  for(const [k,v] of Object.entries(attrs)) n.setAttribute(k, v);
  if(parent) parent.appendChild(n);
  return n;
}
function hostWidth(host, fallback=560){
  const rect = host.getBoundingClientRect();
  const w = Math.floor(rect.width || host.clientWidth || fallback);
  return Math.max(320, w);
}
function svgBox(host, w, h){
  host.innerHTML = '';
  const s = el('svg', {width:w, height:h, viewBox:`0 0 ${w} ${h}`,
                       style:'display:block;width:100%;height:auto',
                       role:'img'}, host);
  return s;
}
function text(parent, x, y, str, attrs={}){
  const t = el('text', Object.assign({x, y, fill:'#5b6b7a', 'font-size':11,
                                      'font-family':'inherit'}, attrs), parent);
  t.textContent = str;
  return t;
}
function yAxisTitle(s, h, str){
  const t = el('text', {x:0, y:0, fill:'#5b6b7a', 'font-size':11,
                        transform:`translate(12 ${h/2}) rotate(-90)`,
                        'text-anchor':'middle'}, s);
  t.textContent = str;
}
function niceTicks(min, max, n=5){
  const span = max - min || 1;
  const step0 = span / n;
  const mag = Math.pow(10, Math.floor(Math.log10(step0)));
  const step = [1,2,2.5,5,10].map(m=>m*mag).find(s=>s>=step0) || step0;
  const lo = Math.floor(min/step)*step, hi = Math.ceil(max/step)*step;
  const out = [];
  for(let v=lo; v<=hi+1e-9; v+=step) out.push(Number(v.toFixed(6)));
  return out;
}
function pickTicks(values, maxTicks=8){
  const uniq = [...new Set(values)].sort((a,b)=>a-b);
  if(uniq.length<=maxTicks) return uniq;
  const out = [];
  for(let i=0;i<maxTicks;i++){
    const idx = Math.round(i*(uniq.length-1)/(maxTicks-1));
    out.push(uniq[idx]);
  }
  return [...new Set(out)];
}

/* ---------------------------------------------------------------- charts */
function histogram(host, values, median){
  const w = hostWidth(host), h = 205, pad = {l:36, r:14, t:16, b:40};
  const s = svgBox(host, w, h);
  const bins = 20;
  const counts = new Array(bins).fill(0);
  values.forEach(v=>{
    const i = Math.min(bins-1, Math.max(0, Math.floor(v*bins)));
    counts[i]++;
  });
  const cmax = Math.max(...counts, 1);
  const bw = (w-pad.l-pad.r)/bins;
  const Y = v => h-pad.b - (v/cmax)*(h-pad.t-pad.b);
  counts.forEach((c,i)=>{
    const center = (i+0.5)/bins;
    const x0 = pad.l + i*bw;
    el('rect', {x:x0+1, y:Y(c), width:Math.max(1,bw-2), height:Math.max(0,(h-pad.b)-Y(c)),
                fill: center>=median ? '#c4621b' : '#9fb3c4', rx:2}, s);
  });
  const mx = pad.l + median*(w-pad.l-pad.r);
  el('line', {x1:mx, x2:mx, y1:pad.t, y2:h-pad.b, stroke:'#12212e',
              'stroke-width':1, 'stroke-dasharray':'4 3'}, s);
  text(s, w-pad.r, pad.t+9, 'dashed = cohort median '+fmt(median),
       {'font-size':10.5, fill:'#12212e', 'text-anchor':'end'});
  niceTicks(0,1,5).forEach(t=>{
    const x = pad.l + t*(w-pad.l-pad.r);
    el('line',{x1:x,x2:x,y1:h-pad.b,y2:h-pad.b+4,stroke:'#c8d2db'},s);
    text(s, x, h-pad.b+16, fmt(t,1), {'text-anchor':'middle','font-size':10.5});
  });
  text(s, (w)/2, h-6, 'predicted risk at surgery', {'text-anchor':'middle','font-size':11.5});
  text(s, pad.l-6, pad.t+2, String(cmax), {'text-anchor':'end','font-size':10});
  text(s, pad.l-6, pad.t+14, 'patients', {'text-anchor':'end','font-size':9.5});
}

function scatterRisk(host, patients){
  const w = hostWidth(host), h = 215, pad = {l:44, r:16, t:16, b:46};
  const s = svgBox(host, w, h);
  const Y = v => h-pad.b - v*(h-pad.t-pad.b);
  const x0 = pad.l, x1 = w-pad.r, per = (x1-x0)/2;
  niceTicks(0,1,5).forEach(t=>{
    el('line',{x1:x0,x2:x1,y1:Y(t),y2:Y(t),stroke:'#eef1f4'},s);
    text(s, x0-7, Y(t)+4, fmt(t,1), {'text-anchor':'end','font-size':10.5});
  });
  yAxisTitle(s, h, 'predicted risk');
  const groups = [[0,'#1f6f8b','no recurrence'],[1,'#b3261e','recurrence']];
  groups.forEach(([lab,col,name])=>{
    const arr = patients.filter(p=>p.label===lab);
    const cx = x0 + per*(lab+0.5);
    const spread = Math.min(per*0.40, 110);
    arr.forEach((p,i)=>{
      const j = (Math.sin(i*12.9898 + p.risk*78.233)*0.5)*spread;
      el('circle',{cx:cx+j, cy:Y(p.risk), r:2.5, fill:col, opacity:.5},s);
    });
    const mean = arr.reduce((a,b)=>a+b.risk,0)/arr.length;
    el('line',{x1:cx-spread-8, x2:cx+spread+8, y1:Y(mean), y2:Y(mean),
               stroke:col,'stroke-width':2.5},s);
    text(s, cx, h-pad.b+16, name, {'text-anchor':'middle','font-size':11.5, fill:'#12212e'});
    text(s, cx, h-pad.b+30, 'n='+arr.length+'  mean '+fmt(mean),
         {'text-anchor':'middle','font-size':10.5});
  });
}

function lineChart(host, series, opts){
  const w = hostWidth(host), h = opts.height || 260;
  const pad = {l:52, r:18, t:18, b:42};
  const s = svgBox(host, w, h);
  const xs = series.flatMap(se=>se.points.map(p=>p.x));
  const ys = series.flatMap(se=>se.points.filter(p=>p.y!==null).map(p=>p.y));
  const xmin = Math.min(...xs, 0), xmax = Math.max(...xs, 1);
  const ymax = Math.max(opts.ymax || 0, ...ys, 0.1);
  const X = v => pad.l + (v-xmin)/((xmax-xmin)||1)*(w-pad.l-pad.r);
  const Y = v => h-pad.b - (v/ymax)*(h-pad.t-pad.b);
  niceTicks(0, ymax, 5).forEach(t=>{
    el('line',{x1:pad.l,x2:w-pad.r,y1:Y(t),y2:Y(t),stroke:'#eef1f4'},s);
    text(s, pad.l-7, Y(t)+4, fmt(t, opts.yDigits===undefined?1:opts.yDigits),
         {'text-anchor':'end','font-size':10.5});
  });
  pickTicks(xs, 8).forEach(v=>{
    el('line',{x1:X(v),x2:X(v),y1:h-pad.b,y2:h-pad.b+4,stroke:'#c8d2db'},s);
    text(s, X(v), h-pad.b+17, String(v), {'text-anchor':'middle','font-size':10.5});
  });
  if(opts.threshold!==undefined){
    el('line',{x1:pad.l,x2:w-pad.r,y1:Y(opts.threshold),y2:Y(opts.threshold),
               stroke:'#b3261e','stroke-width':1,'stroke-dasharray':'3 3',opacity:.85},s);
    text(s, w-pad.r-2, Y(opts.threshold)-5, opts.thresholdLabel||'',
         {'text-anchor':'end','font-size':10.5,fill:'#b3261e'});
  }
  series.forEach(se=>{
    const pts = se.points.filter(p=>p.y!==null);
    if(!pts.length) return;
    if(pts.length>1){
      const d = pts.map((p,i)=>(i?'L':'M')+X(p.x).toFixed(1)+' '+Y(p.y).toFixed(1)).join(' ');
      el('path',{d, fill:'none', stroke:se.color, 'stroke-width':se.width||2,
                 'stroke-dasharray':se.dash||'', 'stroke-linejoin':'round'},s);
    }
    if(se.markers!==false) pts.forEach(p=>{
      el('circle',{cx:X(p.x),cy:Y(p.y),r:se.radius||3.4,fill:se.color},s);
    });
  });
  text(s, pad.l+(w-pad.l-pad.r)/2, h-6, opts.xlabel||'',
       {'text-anchor':'middle','font-size':11.5});
  if(opts.ylabel) yAxisTitle(s, h, opts.ylabel);
  return {svg:s, X, Y, w, h, pad};
}

function hbars(host, rows, opts={}){
  const w = hostWidth(host), rowH = 26, pad = {l:118, r:64, t:10, b:30};
  const h = pad.t + rows.length*rowH + pad.b;
  const s = svgBox(host, w, h);
  const vmax = Math.max(...rows.map(r=>Math.abs(r.value)), 0.001);
  const zero = pad.l + (w-pad.l-pad.r)/2;
  const scale = (w-pad.l-pad.r)/2/vmax;
  el('line',{x1:zero,x2:zero,y1:pad.t-4,y2:h-pad.b+4,stroke:'#12212e','stroke-width':1},s);
  rows.forEach((r,i)=>{
    const y = pad.t + i*rowH;
    const len = Math.abs(r.value)*scale;
    const x = r.value>=0 ? zero : zero-len;
    const rect = el('rect',{x, y:y+5, width:Math.max(len,1), height:rowH-12,
                            fill: r.value>=0 ? '#b3261e' : '#1f6f8b', rx:3}, s);
    if(r.clinical){
      rect.setAttribute('stroke','#12212e'); rect.setAttribute('stroke-width','1.6');
    }
    text(s, pad.l-8, y+rowH/2+4, r.label, {'text-anchor':'end','font-size':12, fill:'#12212e'});
    text(s, r.value>=0 ? zero+len+6 : zero-len-6, y+rowH/2+4,
         (r.value>=0?'+':'')+fmt(r.value,3),
         {'text-anchor': r.value>=0?'start':'end','font-size':10.5});
  });
  text(s, w/2, h-8, opts.xlabel||'', {'text-anchor':'middle','font-size':11.5});
  return s;
}

function vbars(host, rows, opts={}){
  const w = hostWidth(host), h = 215, pad = {l:48, r:14, t:16, b:58};
  const s = svgBox(host, w, h);
  const vmax = opts.max || Math.max(...rows.map(r=>r.value))*1.15;
  const bw = (w-pad.l-pad.r)/rows.length;
  const Y = v => h-pad.b - (v/vmax)*(h-pad.t-pad.b);
  niceTicks(0, vmax, 4).forEach(t=>{
    el('line',{x1:pad.l,x2:w-pad.r,y1:Y(t),y2:Y(t),stroke:'#eef1f4'},s);
    text(s, pad.l-7, Y(t)+4, fmt(t,2), {'text-anchor':'end','font-size':10.5});
  });
  rows.forEach((r,i)=>{
    const x = pad.l + i*bw + bw*0.18;
    el('rect',{x, y:Y(r.value), width:bw*0.64, height:Math.max(1,(h-pad.b)-Y(r.value)),
               fill:r.color||'#1f4e79', rx:3}, s);
    text(s, x+bw*0.32, Y(r.value)-6, fmt(r.value,3),
         {'text-anchor':'middle','font-size':10.5});
    r.label.split('\n').forEach((wd,k)=>text(s, x+bw*0.32, h-pad.b+16+k*12, wd,
        {'text-anchor':'middle','font-size':10.5}));
  });
  text(s, w/2, h-6, opts.xlabel||'', {'text-anchor':'middle','font-size':11.5});
}

/* ---------------------------------------------------------------- helpers */
function table(host, head, rows){
  host.innerHTML = '';
  const thead = document.createElement('thead');
  const tr = document.createElement('tr');
  head.forEach(h=>{
    const th = document.createElement('th');
    th.textContent = h.label; if(h.num) th.className='num';
    tr.appendChild(th);
  });
  thead.appendChild(tr); host.appendChild(thead);
  const tb = document.createElement('tbody');
  rows.forEach(r=>{
    const row = document.createElement('tr');
    r.forEach((cell,i)=>{
      const td = document.createElement('td');
      td.innerHTML = cell;
      if(head[i] && head[i].num) td.className='num';
      row.appendChild(td);
    });
    tb.appendChild(row);
  });
  host.appendChild(tb);
}

/* ---------------------------------------------------------------- tabs */
const tabs = [...document.querySelectorAll('#tabs button')];
function showTab(name){
  tabs.forEach(b=>b.setAttribute('aria-selected', String(b.dataset.tab===name)));
  ['overview','patient','ibdmdb','performance'].forEach(t=>{
    document.getElementById('tab-'+t).hidden = (t!==name);
  });
  if(name==='patient') renderPatient(currentPatient());
  if(name==='ibdmdb') renderMicro(currentMicro());
}
tabs.forEach(b=>b.addEventListener('click', ()=>showTab(b.dataset.tab)));

/* ---------------------------------------------------------------- cohort */
function renderCohort(){
  const c = DATA.cohort;
  document.getElementById('cohort-kpis').innerHTML = `
    <div><div class="v">${c.n_patients}</div><div class="k">patients with a surgery sample</div></div>
    <div><div class="v">${c.n_recurrence}<span class="muted" style="font-size:15px"> / ${c.n_no_recurrence}</span></div>
      <div class="k">recurrence / no recurrence</div></div>
    <div><div class="v">${fmt(c.median_risk)}</div><div class="k">median predicted risk</div></div>
    <div><div class="v">${DATA.patients.filter(p=>p.has_m6).length}</div><div class="k">with a six-month sample</div></div>`;
  histogram(document.getElementById('cohort-hist'), c.risks, c.median_risk);
  scatterRisk(document.getElementById('cohort-scatter'), c.patients);
}

/* ---------------------------------------------------------------- patient */
let patientIndex = 0;
function preferredStart(){
  const list = patientList();
  const i = list.findIndex(p=>p.id==='P_10');
  return i>=0 ? i : 0;
}
function patientList(){ return DATA.patients; }
function currentPatient(){ return patientList()[patientIndex]; }

function fillPatientSelect(){
  const sel = document.getElementById('patient-select');
  sel.innerHTML = patientList().map((p,i)=>
    `<option value="${i}">${p.id} · risk ${fmt(p.risk)} · ${p.label? 'recurrence':'no recurrence'} · Rutgeerts ${p.rutgeerts}</option>`
  ).join('');
  sel.value = String(patientIndex);
  sel.addEventListener('change', e=>{ patientIndex = Number(e.target.value); renderPatient(currentPatient()); });
  document.getElementById('prev-patient').addEventListener('click', ()=>{
    patientIndex = (patientIndex-1+patientList().length)%patientList().length;
    document.getElementById('patient-select').value = String(patientIndex);
    renderPatient(currentPatient());
  });
  document.getElementById('next-patient').addEventListener('click', ()=>{
    patientIndex = (patientIndex+1)%patientList().length;
    document.getElementById('patient-select').value = String(patientIndex);
    renderPatient(currentPatient());
  });
}

// Both views subtract the exported four-decimal scores before display rounding.
function visitChange(now, previous) {
  if (previous == null) return '-';
  const units = Math.round(now * 10000) - Math.round(previous * 10000);
  const cents = Math.round(Math.abs(units) / 100);
  if (!cents) return '0.00';
  return (units > 0 ? '+' : '-') + (cents / 100).toFixed(2);
}

function renderPatient(p){
  document.getElementById('patient-position').textContent =
    `patient ${patientIndex+1} of ${patientList().length}`;
  document.getElementById('patient-title').textContent =
    `${p.id} — risk ${fmt(p.risk)} at surgery`;
  document.getElementById('patient-tags').innerHTML = `
    <span class="tag">${p.gender}</span>
    <span class="tag">${p.smoking==='Yes' ? 'smoker':'non-smoker'}</span>
    <span class="tag">anti-TNF: ${p.anti_tnf}</span>
    <span class="tag ${p.label? 'warn':'good'}">observed: ${p.label? 'recurrence':'no recurrence'} (Rutgeerts ${p.rutgeerts})</span>
    <span class="tag ${p.has_m6? 'obs':'sim'}">${p.has_m6? 'six-month sample available':'no six-month sample'}</span>`;
  const median = DATA.cohort.median_risk;
  document.getElementById('patient-kpis').innerHTML = `
    <div><div class="v">${fmt(p.risk)}</div><div class="k">risk at surgery</div></div>
    <div><div class="v">${fmt(median)}</div><div class="k">cohort median</div></div>
    <div><div class="v">${fmt(p.assimilated[p.assimilated.length-1].risk)}</div><div class="k">simulated month 24 · updated path</div></div>
    <div><div class="v">${fmt(p.simulated[p.simulated.length-1].risk)}</div><div class="k">simulated month 24 · model-only path</div></div>`;

  table(document.getElementById('patient-visits'),
    [{label:'month',num:true},{label:'visit'},{label:'state'},{label:'risk',num:true},
     {label:'score change',num:true}],
    p.assimilated.map((pt,i)=>[
      String(pt.month),
      pt.visit,
      `<span class="tag ${pt.source==='observed'?'obs':'sim'}">${pt.source}</span>`,
      fmt(pt.risk),
      visitChange(pt.risk, i ? p.assimilated[i-1].risk : null)
    ]));

  const obs = {color:'#1f4e79', width:2.4, points:p.assimilated.map(pt=>({x:pt.month, y:pt.risk}))};
  const sim = {color:'#c4621b', width:2, dash:'6 4', markers:false,
               points:p.simulated.map(pt=>({x:pt.month, y:pt.risk}))};
  lineChart(document.getElementById('patient-trajectory'), [obs, sim],
            {ymax:1, ylabel:'recurrence risk', xlabel:'months after surgery'});

  const rows = [];
  p.clinical_contributions.forEach(c=>rows.push({label:c.feature, value:c.phi, clinical:true}));
  p.gene_contributions.slice(0,9).forEach(c=>rows.push({label:c.feature, value:c.phi}));
  rows.sort((a,b)=>Math.abs(b.value)-Math.abs(a.value));
  hbars(document.getElementById('patient-contributions'), rows,
        {xlabel:'contribution to the log-odds (exact Shapley value)'});

  const laneNote = p.has_m6 ? '' :
    'This patient has no six-month sample, so both lanes are simulated from surgery onwards and coincide.';
  if(laneNote){
    const n = document.createElement('p');
    n.className = 'small muted';
    n.textContent = laneNote;
    document.getElementById('patient-trajectory').appendChild(n);
  }

  document.getElementById('patient-statement').textContent = p.statement.statement;
  const cites = p.statement.citations;
  document.getElementById('patient-citations').innerHTML = cites.length
    ? cites.map(c=>`<div class="cite"><span class="pmid">PMID ${c.pmid}</span>
        <span class="muted">· ${c.journal} ${c.year}${c.feature? ' · driver: '+c.feature:''}</span>
        <div class="quote">"${c.quote}"</div>
        <div class="small muted">${c.title}</div></div>`).join('')
    : '<div class="small muted">No reference was printed for this patient.</div>';
}

/* ---------------------------------------------------------------- microbiome */
let microIndex = 0;
function microList(){ return DATA.microbiome.patients; }
function currentMicro(){ return microList()[microIndex]; }

function fillMicroSelect(){
  const sel = document.getElementById('micro-select');
  sel.innerHTML = microList().map((p,i)=>
    `<option value="${i}">${p.id} · ${p.n_visits} visits</option>`).join('');
  sel.value = String(microIndex);
  sel.addEventListener('change', e=>{ microIndex = Number(e.target.value); renderMicro(currentMicro()); });
}

function renderMicro(p){
  const m = DATA.microbiome;
  document.getElementById('micro-kpis').innerHTML = `
    <div><div class="v">${m.n_patients}</div><div class="k">patients</div></div>
    <div><div class="v">${m.n_visits}</div><div class="k">visits with a metagenome</div></div>
    <div><div class="v">${m.n_hbi}</div><div class="k">visits with an HBI score</div></div>
    <div><div class="v">${m.n_calprotectin}</div><div class="k">visits with calprotectin</div></div>
    <div><div class="v">${m.median_visits}<span class="muted" style="font-size:15px"> / ${m.max_visits}</span></div>
      <div class="k">median / max visits per patient</div></div>`;

  const ch = m.channels || {};
  const order = ['hbi','hbi+diversity','hbi+microbiome','hbi+diversity+microbiome'];
  const rows = order.filter(k=>ch[k]).map(k=>({
    label: k.replace('hbi','HBI').replace('+diversity','+div').replace('+microbiome','+microbiome'),
    value: ch[k].next_visit_active.auc,
    color: k==='hbi' ? '#1f4e79' : '#8fa9bd'
  }));
  if(rows.length) vbars(document.getElementById('micro-channels'), rows,
                        {max:0.9, xlabel:'cross-validated AUC, active at the next visit'});

  const measured = p.points.filter(pt=>Number.isFinite(pt.observed_hbi));
  document.getElementById('micro-title').textContent =
    `${p.id} — ${p.n_visits} visits, HBI and prediction`;
  if (!measured.length) {
    document.getElementById('micro-note').textContent = 'No measured HBI available.';
    document.getElementById('micro-trajectory').textContent = 'A next-visit estimate needs a measured HBI.';
    return;
  }
  const lastObs = Math.max(...measured.map(pt=>pt.week));
  document.getElementById('micro-note').textContent =
    `last measured HBI at week ${lastObs}`;
  const obs = {color:'#1f4e79', width:2.2, markers:true,
               points:measured
                       .map(pt=>({x:pt.week, y:pt.observed_hbi}))};
  const pred = {color:'#c4621b', width:1.8, dash:'5 4', markers:true,
                points:p.points.filter(pt=>pt.predicted_hbi!==null)
                        .map(pt=>({x:pt.week, y:pt.predicted_hbi}))};
  const chart = lineChart(document.getElementById('micro-trajectory'), [obs, pred],
            {ymax:14, threshold:5, thresholdLabel:'active (HBI 5)',
             ylabel:'Harvey-Bradshaw index', xlabel:'week of the study', yDigits:0});
  if (!p.points.some(pt=>pt.source==='forecast')) {
    document.getElementById('micro-note').textContent += ' · No forecast extension.';
    return;
  }
  const band = el('rect',{x:chart.X(lastObs), y:chart.pad.t,
                          width:Math.max(0, chart.w-chart.pad.r-chart.X(lastObs)),
                          height:chart.h-chart.pad.t-chart.pad.b,
                          fill:'#c4621b', opacity:.06}, chart.svg);
  chart.svg.insertBefore(band, chart.svg.firstChild.nextSibling);
  text(chart.svg, chart.X(lastObs)+6, chart.pad.t+12, 'forecast',
       {'font-size':10.5, fill:'#c4621b'});
}

/* ---------------------------------------------------------------- performance */
function renderPerformance(){
  const t = DATA.metrics.train;
  const rg = t.risk_engine_clinical_and_genes;
  const co = t.risk_engine_clinical_only;
  const tr = t.transition_model;
  const sv = t.simulation_value_on_heldout_pairs || {};

  document.getElementById('honest-banner').innerHTML =
    `<strong>Model comparison.</strong> Cross-validated AUC was ${fmt(rg.repeated_cv_auc_all_patients.mean_auc,3)} for the mixed model and ${fmt(co.repeated_cv_auc_all_patients.mean_auc,3)} for the two clinical inputs. The mixed hold-out fit retained smoking and 99 genes. The scores are exploratory.`;

  table(document.getElementById('risk-table'),
    [{label:'model'},{label:'repeated-CV AUC',num:true},{label:'hold-out AUC',num:true},
     {label:'hold-out 95% CI',num:true}],
    [['mixed (hold-out fit: smoking + 99 genes)', fmt(rg.repeated_cv_auc_all_patients.mean_auc,3),
      fmt(rg.holdout_auc,3), `${fmt(rg.holdout_auc_95ci[0],2)}–${fmt(rg.holdout_auc_95ci[1],2)}`],
     ['clinical only (sex and smoking)', fmt(co.repeated_cv_auc_all_patients.mean_auc,3),
      fmt(co.holdout_auc,3), '–'],
     ['<span class="muted">training + test</span>', rg.n_train+'+'+rg.n_test, '', '']]);

  table(document.getElementById('transition-table'),
    [{label:'quantity'},{label:'value',num:true}],
    [['training pairs / held-out pairs', `${tr.n_train_pairs} / ${tr.n_test_pairs}`],
     ['forecast error (mean abs, profile)', fmt(tr.heldout.mean_abs_error,3)],
     ['test-mean error (historical only)', fmt(tr.heldout.baseline_mean_abs_error,3)],
     ['carry surgery profile forward', fmt(tr.heldout.persistence_mean_abs_error,3)],
     ['patient-specific correlation', fmt(tr.heldout.centred_r_forecast,3)],
     ['same, carrying profile forward', fmt(tr.heldout.centred_r_persistence,3)],
     ['AUC at surgery / at simulated follow-up', `${fmt(sv.auc_risk_at_surgery,2)} / ${fmt(sv.auc_risk_at_simulated_followup,2)}`]]);

  const mi = DATA.metrics.microbiome;
  table(document.getElementById('micro-table'),
    [{label:'check'},{label:'result',num:true}],
    [['patients / visits', `${mi.cohort.patients} / ${mi.cohort.visits_with_metagenome}`],
     ['active visits (HBI ≥ 5)', (mi.cohort.active_share_of_visits_with_hbi*100).toFixed(1)+'%'],
     ['PERMANOVA activity vs composition', `R² ${fmt(mi.permanova.R2,4)}, p ${fmt(mi.permanova.p_value,3)}`],
     ['microbiome change leads activity', fmt(mi.lead_lag.microbiome_leads_activity,3)],
     ['activity change leads microbiome', fmt(mi.lead_lag.activity_leads_microbiome,3)],
     ['next-visit AUC: HBI only', fmt(mi.predict.all_pairs.hbi_only.auc,3)],
     ['next-visit AUC: + microbiome', fmt(mi.predict.all_pairs.hbi_plus_microbiome.auc,3)]]);

  const cit = DATA.metrics.citations;
  const corpus = cit.corpus || {};
  const cited = cit.cited || {};
  table(document.getElementById('cite-table'),
    [{label:'check'},{label:'result',num:true}],
    [['records in the corpus', corpus.checked || '–'],
     ['verified against Europe PMC', `${corpus.verified||'–'} / ${corpus.checked||'–'}`],
     ['PMIDs cited on this page', `${cited.verified||0} / ${cited.checked||0} verified`],
     ['grounding rule', 'feature + context + claim + recurrence']]);
}

/* ---------------------------------------------------------------- boot */
function boot(){
  renderCohort();
  fillPatientSelect();
  fillMicroSelect();
  renderPerformance();
  document.getElementById('foot').textContent =
    `Generated ${DATA.generated} · all numbers computed from GEO GSE186582 and IBDMDB/HMP2 · ` +
    `no network, no server, no installation`;

  const params = new URLSearchParams(location.search);
  patientIndex = preferredStart();
  if(params.get('patient')){
    const i = patientList().findIndex(p=>p.id===params.get('patient'));
    if(i>=0){ patientIndex=i; }
  }
  document.getElementById('patient-select').value = String(patientIndex);
  if(params.get('participant')){
    const i = microList().findIndex(p=>p.id===params.get('participant'));
    if(i>=0){ microIndex=i; document.getElementById('micro-select').value=String(i); }
  }
  showTab(params.get('tab') || 'overview');

  if(params.get('selftest')){
    runSelfTest();
  }

  let resizeTimer = null;
  window.addEventListener('resize', ()=>{
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(()=>{
      const active = document.querySelector('#tabs button[aria-selected="true"]').dataset.tab;
      if(active==='overview') renderCohort();
      if(active==='patient') renderPatient(currentPatient());
      if(active==='ibdmdb') renderMicro(currentMicro());
    }, 150);
  });
}

function runSelfTest(){
  const out = [];
  const push = (k,v)=>{ out.push(k+': '+v); };
  push('patients', patientList().length);
  push('microbiome patients', microList().length);
  ['overview','patient','ibdmdb','performance'].forEach(t=>{
    showTab(t);
    const sec = document.getElementById('tab-'+t);
    const overflow = sec.scrollWidth - sec.clientWidth;
    push('tab '+t+' overflow px', overflow);
    const svgs = sec.querySelectorAll('svg');
    let zero = 0;
    svgs.forEach(s=>{ const b=s.getBoundingClientRect();
      if(b.width<50 || b.height<30) zero++; });
    push('tab '+t+' svgs', svgs.length+' (degenerate '+zero+')');
  });
  showTab('patient');
  const before = document.getElementById('patient-title').textContent;
  patientIndex = (patientIndex+1) % patientList().length;
  renderPatient(currentPatient());
  const after = document.getElementById('patient-title').textContent;
  push('patient switch', before+' -> '+after);
  push('patient switch works', before!==after);
  showTab('ibdmdb');
  const mb = document.getElementById('micro-title').textContent;
  microIndex = (microIndex+1) % microList().length;
  renderMicro(currentMicro());
  push('micro switch', mb+' -> '+document.getElementById('micro-title').textContent);
  push('document scrollWidth-clientWidth',
       document.documentElement.scrollWidth - document.documentElement.clientWidth);
  push('rendered svg width (micro)', document.querySelector('#micro-trajectory svg').getAttribute('width'));
  push('rendered svg width (patient)', document.querySelector('#patient-trajectory svg').getAttribute('width'));
  const st = document.getElementById('selftest');
  st.hidden = false;
  st.textContent = out.join('\n');
}
boot();
</script>
</body>
</html>
"""


def main() -> None:
    payload = json.loads(DATA.read_text())
    payload["generated"] = datetime.now().strftime("%d %B %Y, %H:%M")
    data = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")
    html = TEMPLATE.replace("__DATA__", data)
    HTML.write_text(html)
    size = HTML.stat().st_size / 1e6
    print(f"written: {HTML} ({size:.2f} MB)")


if __name__ == "__main__":
    main()
