// V3 WebGL visit rings. The active path drives the solid rings.
// Its alternative goes on the dotted outline. Never fit a second score here.
window.mountTimeline = function mountTimeline(onLoss){
let series;

/* ------------------------------------------------------------------ maths */
function mul(a,b){ // a*b, column-major
  const o = new Float32Array(16);
  for(let i=0;i<4;i++)for(let j=0;j<4;j++){
    o[i*4+j] = a[0*4+j]*b[i*4+0] + a[1*4+j]*b[i*4+1] + a[2*4+j]*b[i*4+2] + a[3*4+j]*b[i*4+3];
  }
  return o;
}
function perspective(fovy, aspect, near, far){
  const f = 1/Math.tan(fovy/2), nf = 1/(near-far);
  return new Float32Array([ f/aspect,0,0,0, 0,f,0,0, 0,0,(far+near)*nf,-1, 0,0,2*far*near*nf,0 ]);
}
function lookAt(eye, target, up){
  let zx=eye[0]-target[0], zy=eye[1]-target[1], zz=eye[2]-target[2];
  let l=Math.hypot(zx,zy,zz); zx/=l; zy/=l; zz/=l;
  let xx=up[1]*zz-up[2]*zy, xy=up[2]*zx-up[0]*zz, xz=up[0]*zy-up[1]*zx;
  l=Math.hypot(xx,xy,xz); xx/=l; xy/=l; xz/=l;
  const yx=zy*xz-zz*xy, yy=zz*xx-zx*xz, yz=zx*xy-zy*xx;
  return new Float32Array([
    xx,yx,zx,0, xy,yy,zy,0, xz,yz,zz,0,
    -(xx*eye[0]+xy*eye[1]+xz*eye[2]),
    -(yx*eye[0]+yy*eye[1]+yz*eye[2]),
    -(zx*eye[0]+zy*eye[1]+zz*eye[2]), 1
  ]);
}
function translation(x,y,z){ const m=new Float32Array(16); m[0]=m[5]=m[10]=m[15]=1;
  m[12]=x; m[13]=y; m[14]=z; return m; }
function scaling(x,y,z){ const m=new Float32Array(16); m[0]=x; m[5]=y; m[10]=z; m[15]=1; return m; }
function rotZ(a){ const m=new Float32Array(16); m[0]=Math.cos(a); m[1]=Math.sin(a);
  m[4]=-Math.sin(a); m[5]=Math.cos(a); m[10]=m[15]=1; return m; }
function transform(m,v){ return [
  m[0]*v[0]+m[4]*v[1]+m[8]*v[2]+m[12],
  m[1]*v[0]+m[5]*v[1]+m[9]*v[2]+m[13],
  m[2]*v[0]+m[6]*v[1]+m[10]*v[2]+m[14] ]; }

/* ------------------------------------------------------------------ colour */
function riskColour(r){
  const stops = [[0.0,[0.20,0.44,0.68]],[0.45,[0.35,0.62,0.72]],
                 [0.62,[0.86,0.62,0.22]],[1.0,[0.86,0.28,0.24]]];
  r = Math.max(0, Math.min(1, r));
  for(let i=0;i<stops.length-1;i++){
    const [a,ca]=stops[i], [b,cb]=stops[i+1];
    if(r>=a && r<=b){
      const t=(r-a)/(b-a||1);
      return [ca[0]+(cb[0]-ca[0])*t, ca[1]+(cb[1]-ca[1])*t, ca[2]+(cb[2]-ca[2])*t];
    }
  }
  return stops[stops.length-1][1];
}

/* ---------------------------------------------------------------- geometry */
function cylinder(segments, halfLen){
  const pos=[], nor=[], idx=[];
  for(let i=0;i<=segments;i++){
    const a = i/segments*Math.PI*2, c=Math.cos(a), s=Math.sin(a);
    pos.push(-halfLen, c, s,  halfLen, c, s);
    nor.push(0, c, s,  0, c, s);
  }
  for(let i=0;i<segments;i++){
    const a=i*2, b=i*2+1, c=i*2+2, d=i*2+3;
    idx.push(a,c,b, b,c,d);
  }
  [-halfLen, halfLen].forEach((x,side)=>{
    const base = pos.length/3;
    pos.push(x,0,0); nor.push(side? 1:-1, 0, 0);
    for(let i=0;i<=segments;i++){
      const a = i/segments*Math.PI*2, c=Math.cos(a), s=Math.sin(a);
      pos.push(x, c, s); nor.push(side? 1:-1, 0, 0);
    }
    for(let i=0;i<segments;i++){
      const a=base+1+i, b=base+1+i+1;
      if(side) idx.push(base, a, b); else idx.push(base, b, a);
    }
  });
  return {pos:new Float32Array(pos), nor:new Float32Array(nor), idx:new Uint16Array(idx)};
}
function torus(majorR, minorR, segMajor, segMinor){
  const pos=[], nor=[], idx=[];
  for(let i=0;i<=segMajor;i++){
    const u = i/segMajor*Math.PI*2, cu=Math.cos(u), su=Math.sin(u);
    for(let j=0;j<=segMinor;j++){
      const v = j/segMinor*Math.PI*2, cv=Math.cos(v), sv=Math.sin(v);
      // ring lies in the YZ plane, axis along X
      const x = minorR*sv;
      const rad = majorR + minorR*cv;
      pos.push(x, rad*cu, rad*su);
      nor.push(sv, cv*cu, cv*su);
    }
  }
  for(let i=0;i<segMajor;i++){
    for(let j=0;j<segMinor;j++){
      const a = i*(segMinor+1)+j, b = a+segMinor+1;
      idx.push(a,b,a+1, a+1,b,b+1);
    }
  }
  return {pos:new Float32Array(pos), nor:new Float32Array(nor), idx:new Uint16Array(idx)};
}
function sphere(seg, rings){
  const pos=[], nor=[], idx=[];
  for(let i=0;i<=rings;i++){
    const phi = i/rings*Math.PI, sp=Math.sin(phi), cp=Math.cos(phi);
    for(let j=0;j<=seg;j++){
      const th = j/seg*Math.PI*2, st=Math.sin(th), ct=Math.cos(th);
      pos.push(sp*ct, cp, sp*st);
      nor.push(sp*ct, cp, sp*st);
    }
  }
  for(let i=0;i<rings;i++)for(let j=0;j<seg;j++){
    const a=i*(seg+1)+j, b=a+seg+1;
    idx.push(a,b,a+1, a+1,b,b+1);
  }
  return {pos:new Float32Array(pos), nor:new Float32Array(nor), idx:new Uint16Array(idx)};
}
function lineBuffer(points, colours){
  return {pos:new Float32Array(points.flat()), col:new Float32Array(colours.flat())};
}

/* --------------------------------------------------------------------- gl */
const canvas = document.getElementById('gl');
const gl = canvas.getContext('webgl', {antialias:true, alpha:false, preserveDrawingBuffer:true});
if(!gl) throw Error('WebGL unavailable');

const VS = `
attribute vec3 aPos; attribute vec3 aNor; attribute vec3 aCol;
uniform mat4 uMVP; uniform mat4 uModel;
varying vec3 vNor; varying vec3 vCol; varying vec3 vWorld;
void main(){
  vec4 w = uModel * vec4(aPos,1.0);
  vWorld = w.xyz; vNor = mat3(uModel) * aNor; vCol = aCol;
  gl_Position = uMVP * vec4(aPos,1.0);
}`;
const FS = `
precision mediump float;
varying vec3 vNor; varying vec3 vCol; varying vec3 vWorld;
uniform vec3 uEye; uniform float uAlpha; uniform float uEmissive; uniform float uRim;
void main(){
  vec3 n = normalize(vNor);
  vec3 v = normalize(uEye - vWorld);
  float diff = max(dot(n, normalize(vec3(0.45,0.85,0.35))), 0.0);
  float rim = pow(1.0 - max(dot(n,v),0.0), 2.2) * uRim;
  vec3 col = vCol*(0.22 + 0.78*diff) + vCol*rim + vCol*uEmissive;
  gl_FragColor = vec4(col, uAlpha);
}`;
const LVS = `
attribute vec3 aPos; attribute vec3 aCol; uniform mat4 uMVP; uniform float uAlpha;
varying vec3 vCol;
void main(){ vCol = aCol; gl_Position = uMVP * vec4(aPos,1.0); gl_PointSize = 4.0; }`;
const LFS = `
precision mediump float; varying vec3 vCol; uniform float uAlpha;
void main(){ gl_FragColor = vec4(vCol, uAlpha); }`;

function compile(type, src){
  const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
  if(!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
  return s;
}
function program(vs, fs){
  const p = gl.createProgram();
  gl.attachShader(p, compile(gl.VERTEX_SHADER, vs));
  gl.attachShader(p, compile(gl.FRAGMENT_SHADER, fs));
  gl.linkProgram(p);
  if(!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  return p;
}
const progSolid = program(VS, FS);
const progLine = program(LVS, LFS);

function bufferFor(data, target){
  const b = gl.createBuffer(); gl.bindBuffer(target, b);
  gl.bufferData(target, data, gl.STATIC_DRAW); return b;
}
function meshFrom(geo){
  return {
    pos: bufferFor(geo.pos, gl.ARRAY_BUFFER),
    nor: bufferFor(geo.nor, gl.ARRAY_BUFFER),
    idx: bufferFor(geo.idx, gl.ELEMENT_ARRAY_BUFFER),
    count: geo.idx.length
  };
}
function solidAttribs(){
  const aPos = gl.getAttribLocation(progSolid, 'aPos');
  const aNor = gl.getAttribLocation(progSolid, 'aNor');
  const aCol = gl.getAttribLocation(progSolid, 'aCol');
  return {aPos, aNor, aCol};
}
const A = solidAttribs();
const L = {pos: gl.getAttribLocation(progLine, 'aPos'),
           col: gl.getAttribLocation(progLine, 'aCol')};

const meshTube = meshFrom(cylinder(72, 1));
const meshRing = meshFrom(torus(1, 0.055, 56, 10));
const meshBall = meshFrom(sphere(28, 18));

/* ------------------------------------------------------------------ scene */
const state = {
  visit: 0,
  playing: false,
  yaw: 0.62, pitch: 0.24, dist: 9.7,
  target: [0, 0.85, 0]
};
let lineBuffers = null;

function patient(){ return series; }
function lane(){ return patient().assimilated; }
function monthToX(m){ return (m - 12) * 0.5; }
function ringRadius(r){ return 0.42 + r * 0.72; }

function buildSceneBuffers(){
  const p = patient();
  const pts = [], cols = [];
  // floating risk trajectory for the assimilated lane
  p.assimilated.forEach(pt=>{
    const c = riskColour(pt[1]);
    pts.push([monthToX(pt[0]), 0.95 + pt[1]*1.15, 0]);
    cols.push(c);
  });
  lineBuffers = lineBuffer(pts, cols);

  const spts = [], scols = [];
  p.simulated.forEach(pt=>{
    spts.push([monthToX(pt[0]), 0.95 + pt[1]*1.15, 0.001]);
    scols.push(riskColour(pt[1]));
  });
  lineBuffers.sim = lineBuffer(spts, scols);

  // floor grid
  const g=[], gc=[];
  for(let i=-6;i<=6;i+=1){
    g.push([i,-1.55,-4],[i,-1.55,4]); gc.push([0.13,0.18,0.24],[0.13,0.18,0.24]);
  }
  for(let j=-4;j<=4;j+=1){
    g.push([-6,-1.55,j],[6,-1.55,j]); gc.push([0.13,0.18,0.24],[0.13,0.18,0.24]);
  }
  lineBuffers.grid = lineBuffer(g, gc);

  // thin drop lines tying each ring to the floating risk line
  const d2=[], dc2=[];
  p.assimilated.forEach(pt=>{
    const x = monthToX(pt[0]), yTop = 0.95 + pt[1]*1.15;
    const c = riskColour(pt[1]);
    d2.push([x, ringRadius(pt[1]), 0], [x, yTop, 0]);
    dc2.push([c[0]*0.55,c[1]*0.55,c[2]*0.55], c);
  });
  lineBuffers.drops = lineBuffer(d2, dc2);

  // dotted circle for the simulated lane rings, one buffer per visit
  lineBuffers.dots = p.simulated.map(pt=>{
    const R = ringRadius(pt[1]) * 1.07, x = monthToX(pt[0]);
    const segs = 44, pts2=[], cols2=[], c = riskColour(pt[1]);
    for(let i=0;i<segs;i+=2){
      const a0 = i/segs*Math.PI*2, a1 = (i+0.9)/segs*Math.PI*2;
      pts2.push([x, R*Math.cos(a0), R*Math.sin(a0)]);
      pts2.push([x, R*Math.cos(a1), R*Math.sin(a1)]);
      cols2.push(c, c);
    }
    return lineBuffer(pts2, cols2);
  });
}

/* ------------------------------------------------------------------- draw */
function resize(){
  const dpr = Math.min(window.devicePixelRatio||1, 2);
  const w = Math.floor(canvas.clientWidth*dpr), h = Math.floor(canvas.clientHeight*dpr);
  if(canvas.width!==w || canvas.height!==h){ canvas.width=w; canvas.height=h; }
}

function drawSolid(mesh, model, colour, alpha, emissive, rim, mvp, eye){
  gl.useProgram(progSolid);
  gl.bindBuffer(gl.ARRAY_BUFFER, mesh.pos);
  gl.enableVertexAttribArray(A.aPos);
  gl.vertexAttribPointer(A.aPos, 3, gl.FLOAT, false, 0, 0);
  gl.bindBuffer(gl.ARRAY_BUFFER, mesh.nor);
  gl.enableVertexAttribArray(A.aNor);
  gl.vertexAttribPointer(A.aNor, 3, gl.FLOAT, false, 0, 0);
  gl.disableVertexAttribArray(A.aCol);
  gl.vertexAttrib3f(A.aCol, colour[0], colour[1], colour[2]);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, mesh.idx);
  gl.uniformMatrix4fv(gl.getUniformLocation(progSolid,'uMVP'), false, mvp);
  gl.uniformMatrix4fv(gl.getUniformLocation(progSolid,'uModel'), false, model);
  gl.uniform3fv(gl.getUniformLocation(progSolid,'uEye'), eye);
  gl.uniform1f(gl.getUniformLocation(progSolid,'uAlpha'), alpha);
  gl.uniform1f(gl.getUniformLocation(progSolid,'uEmissive'), emissive);
  gl.uniform1f(gl.getUniformLocation(progSolid,'uRim'), rim);
  gl.drawElements(gl.TRIANGLES, mesh.count, gl.UNSIGNED_SHORT, 0);
}

function drawLines(buf, mvp, alpha, mode, count){
  gl.useProgram(progLine);
  gl.bindBuffer(gl.ARRAY_BUFFER, buf.posB);
  gl.enableVertexAttribArray(L.pos);
  gl.vertexAttribPointer(L.pos, 3, gl.FLOAT, false, 0, 0);
  gl.bindBuffer(gl.ARRAY_BUFFER, buf.colB);
  gl.enableVertexAttribArray(L.col);
  gl.vertexAttribPointer(L.col, 3, gl.FLOAT, false, 0, 0);
  gl.uniformMatrix4fv(gl.getUniformLocation(progLine,'uMVP'), false, mvp);
  gl.uniform1f(gl.getUniformLocation(progLine,'uAlpha'), alpha);
  gl.drawArrays(mode, 0, count);
}
function prepareLine(buf){
  if(!buf.posB){ buf.posB = bufferFor(buf.pos, gl.ARRAY_BUFFER);
                 buf.colB = bufferFor(buf.col, gl.ARRAY_BUFFER); }
  return buf;
}

let camera = null;
function render(){
  resize();
  gl.viewport(0,0,canvas.width,canvas.height);
  gl.clearColor(0.047,0.118,0.176,1);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  gl.enable(gl.DEPTH_TEST);
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

  const aspect = canvas.width/canvas.height;
  const eye = [
    state.target[0] + state.dist*Math.cos(state.pitch)*Math.sin(state.yaw),
    state.target[1] + state.dist*Math.sin(state.pitch),
    state.target[2] + state.dist*Math.cos(state.pitch)*Math.cos(state.yaw)
  ];
  const proj = perspective(0.85, aspect, 0.1, 200);
  const view = lookAt(eye, state.target, [0,1,0]);
  const vp = mul(proj, view);
  camera = {eye, proj, view, vp};

  const p = patient();
  const idx = state.visit;

  // tube along the time axis
  // the cylinder is already built along X, so no rotation is needed
  const tubeModel = scaling(6.2, 0.62, 0.62);
  drawSolid(meshTube, tubeModel, [0.42,0.50,0.58], 0.96, 0.05, 0.55, mul(vp, tubeModel), eye);

  // rings: assimilated (solid)
  p.assimilated.forEach((pt,i)=>{
    const R = ringRadius(pt[1]), x = monthToX(pt[0]);
    const m = mul(translation(x,0,0), scaling(R, R, R));
    const active = i===idx;
    const c = riskColour(pt[1]);
    drawSolid(meshRing, m, c, active?1.0:0.72, active?0.55:0.12,
              active?1.0:0.5, mul(vp,m), eye);
  });

  // rings: simulated (dotted circles)
  p.simulated.forEach((pt,i)=>{
    const buf = prepareLine(lineBuffers.dots[i]);
    drawLines(buf, vp, (i===idx)?0.95:0.55, gl.LINES, buf.pos.length/3);
  });

  // risk trajectory in the air
  const bufA = prepareLine(lineBuffers);
  drawLines(bufA, vp, 0.95, gl.LINE_STRIP, bufA.pos.length/3);
  const bufS = prepareLine(lineBuffers.sim);
  drawLines(bufS, vp, 0.55, gl.LINE_STRIP, bufS.pos.length/3);

  // drop lines, then the floor
  const drops = prepareLine(lineBuffers.drops);
  drawLines(drops, vp, 0.8, gl.LINES, drops.pos.length/3);
  const grid = prepareLine(lineBuffers.grid);
  drawLines(grid, vp, 0.9, gl.LINES, grid.pos.length/3);

  // glow at the current visit
  const cur = p.assimilated[idx];
  const gx = monthToX(cur[0]);
  const gr = 0.35 + cur[1]*0.85;
  gl.disable(gl.DEPTH_TEST);
  gl.blendFunc(gl.SRC_ALPHA, gl.ONE);
  const haloR = ringRadius(cur[1]) * 1.22;
  const gm = mul(translation(gx,0,0), scaling(haloR, haloR, haloR));
  drawSolid(meshRing, gm, riskColour(cur[1]), 0.22, 1.0, 0.3, mul(vp,gm), eye);
  gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
  gl.enable(gl.DEPTH_TEST);

  // time labels projected from 3D
  updateTicks(vp);
}

function project(vp, v){
  const x = vp[0]*v[0]+vp[4]*v[1]+vp[8]*v[2]+vp[12];
  const y = vp[1]*v[0]+vp[5]*v[1]+vp[9]*v[2]+vp[13];
  const w = vp[3]*v[0]+vp[7]*v[1]+vp[11]*v[2]+vp[15];
  const dpr = canvas.width/canvas.clientWidth;
  return [ (x/w*0.5+0.5)*canvas.clientWidth, (1-(y/w*0.5+0.5))*canvas.clientHeight, w ];
}

let tickNodes = null;
function updateTicks(vp){
  const host = document.getElementById('ticks');
  const months = [...new Set(patient().assimilated.map(pt=>pt[0]))];
  if(!tickNodes || tickNodes.length!==months.length){
    host.innerHTML=''; tickNodes = months.map(()=>{ const d=document.createElement('div');
      host.appendChild(d); return d; });
  }
  months.forEach((m,i)=>{
    const [sx,sy,w] = project(vp, [monthToX(m), -1.45, 1.3]);
    const d = tickNodes[i];
    if(w<=0){ d.style.display='none'; return; }
    d.style.display='block';
    const pad = canvas.clientWidth < 420 ? 22 : 34;
    d.style.left = Math.max(pad,Math.min(canvas.clientWidth-pad,sx))+'px';
    d.style.top = Math.max(8, Math.min(canvas.clientHeight-12, sy))+'px';
    d.textContent = canvas.clientWidth<420 ? (m===0 ? 'Surgery' : 'M'+m) : (m===0 ? 'surgery' : 'month '+m);
  });
}


 let dragging=false,px=0,py=0;
 const dist=()=>Math.max(7.5,17.9/(canvas.clientWidth/canvas.clientHeight));
 function repaint(){render();document.querySelectorAll('#ticks div').forEach((e,i)=>e.classList.toggle('current',i===state.visit))}
 function home(){state.dist=dist();state.pitch=.15;state.yaw=.28;state.target=[1,.08,0];repaint()}
 function show(i){state.visit=i;repaint()}
 canvas.addEventListener('pointerdown',e=>{canvas.setPointerCapture(e.pointerId);dragging=true;px=e.clientX;py=e.clientY});
 canvas.addEventListener('pointermove',e=>{
  if(!dragging)return;
  state.yaw-=(e.clientX-px)*.006;state.pitch=Math.max(-.25,Math.min(1.15,state.pitch+(e.clientY-py)*.006));
  px=e.clientX;py=e.clientY;repaint()
 });
 canvas.addEventListener('pointerup',()=>dragging=false);
 canvas.addEventListener('pointercancel',()=>dragging=false);
 canvas.addEventListener('wheel',e=>{e.preventDefault();state.dist=Math.max(7,Math.min(40,state.dist+e.deltaY*.012));repaint()},{passive:false});
 canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();onLoss()});
 function update(scores, comparison, i) {
    if (!series || scores!==series.active) {
      if(lineBuffers){
        for(const buf of [lineBuffers, lineBuffers.sim, lineBuffers.grid, lineBuffers.drops,...lineBuffers.dots]){
          if(buf.posB)gl.deleteBuffer(buf.posB);
          if(buf.colB)gl.deleteBuffer(buf.colB);
        }
      }
      const pack = values => values.map((v,j)=>[j*6,v]);
      const first=!series;
      series={active:scores,assimilated:pack(scores),simulated:pack(comparison)};
      buildSceneBuffers();
      if(first)home();
    }
    show(i);
    const point=series.assimilated[i];
    canvas.dataset.score=point[1].toFixed(4);
    canvas.dataset.month=String(point[0]);
    canvas.dataset.y=String(lineBuffers.pos[3*i+1]);
 }
 return {update,home};
}
