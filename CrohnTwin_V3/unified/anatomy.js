// Adapted from CrohnTwin's original anatomical renderer. The caller supplies
// a single V3 score and month. This visualization has no embedded case data.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

const V = (x, y, z = 0) => new THREE.Vector3(x, y, z);

// ---------- heat colour ramp: healthy tissue -> yellow -> orange -> red ----------
const TISSUE = "#f0b8ac";
const HEAT_STOPS = [[0, TISSUE], [0.15, "#f6d36a"], [0.35, "#f5922e"], [0.55, "#e3301f"], [0.8, "#b70d16"], [1, "#7d0610"]];
const STOPS = HEAT_STOPS.map(([s, c]) => [s, new THREE.Color(c)]);
function heatColor(h, out = new THREE.Color()) {
  h = Math.min(1, Math.max(0, h));
  for (let i = 1; i < STOPS.length; i++) if (h <= STOPS[i][0]) {
    const [s0, c0] = STOPS[i - 1], [s1, c1] = STOPS[i];
    return out.copy(c0).lerp(c1, (h - s0) / (s1 - s0));
  }
  return out.copy(STOPS.at(-1)[1]);
}


window.mountGut = function mountGut(stage) {
  const canvas = document.createElement("canvas");
  canvas.style.cssText = "display:block;width:100%;height:100%;cursor:grab";
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", "Schematic bowel after surgery. Drag to rotate and scroll to zoom.");
  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
  const gl = renderer.getContext();
  const details = gl.getExtension("WEBGL_debug_renderer_info");
  const software = !!details && /swiftshader|llvmpipe|software rasterizer/i.test(gl.getParameter(details.UNMASKED_RENDERER_WEBGL));
  renderer.setPixelRatio(software ? 1 : Math.min(devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.85;

  const scene = new THREE.Scene();
  // Software-only WebGL can stall on environment generation and reflective
  // materials. Keep the same curves, weights and score with simpler shading.
  let env;
  if (!software) {
    const pmrem = new THREE.PMREMGenerator(renderer);
    const room = new RoomEnvironment();
    env = pmrem.fromScene(room, 0.04);
    scene.environment = env.texture;
    room.dispose();
    pmrem.dispose();
  }
  const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 100);
  const HOME = { pos: V(0.8, 0.0, 13.25), target: V(-0.1, -0.61, 0) };
  const CLOSE = { pos: V(-3.9, -1.0, 7.4), target: V(-1.9, -1.1, 0.2) };
  camera.position.copy(HOME.pos);
  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = false; controls.enablePan = false; controls.target.copy(HOME.target); controls.minDistance = 3; controls.maxDistance = 20;

  scene.add(new THREE.HemisphereLight(0xfff4ee, 0x2a3442, 0.6));
  if (software) scene.add(new THREE.HemisphereLight(0xfffbfa, 0x696573, 0.74));
  const key = new THREE.DirectionalLight(0xfff1e6, software ? 2.5 : 1.6); key.position.set(-5, 7, 9); scene.add(key);
  const fill = new THREE.DirectionalLight(0xbcd6ff, software ? 0.92 : 0.6); fill.position.set(6, 1, 6); scene.add(fill);
  const rim = new THREE.DirectionalLight(0x9cc4ff, 1.4); rim.position.set(3, 2, -8); scene.add(rim);


  scene.background = new THREE.Color(0xffffff);
  // ---------- materials ----------
  function noiseTex() {
    const c = document.createElement("canvas"); c.width = c.height = 256;
    const g = c.getContext("2d"), img = g.createImageData(256, 256);
    let s = 7; const rnd = () => ((s = (s * 16807) % 2147483647) / 2147483647);
    for (let i = 0; i < img.data.length; i += 4) { const v = 110 + rnd() * 60; img.data[i] = img.data[i + 1] = img.data[i + 2] = v; img.data[i + 3] = 255; }
    g.putImageData(img, 0, 0); g.filter = "blur(1.4px)"; g.drawImage(c, 0, 0);
    const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; return t;
  }
  const glow = { value: 0.28 };
  function tissueMat(repeatX) {
    const bump = software ? null : noiseTex(); bump?.repeat.set(repeatX, 3);
    const m = software ? new THREE.MeshPhongMaterial({ vertexColors:true, shininess:27, specular:0x564438 }) : new THREE.MeshPhysicalMaterial({
      vertexColors: true, roughness: 0.5, metalness: 0, clearcoat: 0.45, clearcoatRoughness: 0.35, envMapIntensity: 0.55,
      sheen: 0.35, sheenRoughness: 0.5, sheenColor: new THREE.Color(0xffc8c0), bumpMap: bump, bumpScale: 0.6,
    });
    m.onBeforeCompile = (sh) => {
      sh.uniforms.uGlow = glow;
      sh.vertexShader = "attribute float heat;\nvarying float vHeat;\n" + sh.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\nvHeat = heat;");
      sh.fragmentShader = "uniform float uGlow;\nvarying float vHeat;\n" + sh.fragmentShader.replace("#include <emissivemap_fragment>",
        "#include <emissivemap_fragment>\ntotalEmissiveRadiance += vColor.rgb * smoothstep(0.35, 1.0, vHeat) * uGlow;");
    };
    return m;
  }
  function ghostMat(hex, power = 2.2, strength = 0.55) {
    return new THREE.ShaderMaterial({
      uniforms: { c: { value: new THREE.Color(hex) }, p: { value: power }, s: { value: strength } },
      vertexShader: "varying vec3 n; varying vec3 v; void main(){ vec4 mv = modelViewMatrix*vec4(position,1.0); n = normalize(normalMatrix*normal); v = normalize(-mv.xyz); gl_Position = projectionMatrix*mv; }",
      fragmentShader: "uniform vec3 c; uniform float p; uniform float s; varying vec3 n; varying vec3 v; void main(){ float f = pow(1.0-abs(dot(normalize(n),normalize(v))), p); gl_FragColor = vec4(c, f*s); }",
      transparent: true, depthWrite: false, side: THREE.DoubleSide,
    });
  }

  // ---------- body shell and context organs (x-ray style) ----------
  const torsoPts = [[0, -4.6], [2.3, -4.5], [3.2, -3.7], [3.4, -2.2], [3.2, -0.6], [3.05, 1.0], [3.3, 2.7], [3.55, 3.8], [3.2, 4.5], [0, 4.6]].map(([x, y]) => new THREE.Vector2(x, y));
  const torsoM = ghostMat(0x6d8aa6, 2.6, 0.09);
  const torso = new THREE.Mesh(new THREE.LatheGeometry(torsoPts, 96), torsoM); torso.scale.set(1, 1, 0.58); scene.add(torso);
  const liver = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 32), ghostMat(0xc0635a, 1.8, 0.12));
  liver.scale.set(1.75, 0.85, 0.95); liver.position.set(-1.35, 3.25, -0.3); liver.rotation.z = -0.28; scene.add(liver);
  const stomach = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([V(0.2, 3.6, -0.3), V(1.3, 3.6, 0), V(1.9, 2.95, 0.1), V(1.3, 2.45, 0.2), V(0.4, 2.55, 0.1)]), 60, 0.45, 24), ghostMat(0xe8a0b0, 1.8, 0.12));
  scene.add(stomach);

  // ---------- anatomy ----------
  const ANAST = V(-2.42, -0.55, 0.15);
  // small intestine: coiled loops packed in the centre, from the duodenojejunal flexure to the anastomosis
  const sbPts = [V(-0.15, 3.2, -0.1), V(-0.05, 2.75, -0.55), V(0.6, 2.05, -0.75), V(1.3, 1.45, -0.45), V(1.55, 1.15, -0.1)];
  const rows = 6, cols = 5, x0 = -1.65, x1 = 1.65, y0 = 1.05, y1 = -1.85;
  for (let r = 0; r < rows; r++) {
    const y = y0 + (y1 - y0) * (r / (rows - 1)), dir = r % 2 ? 1 : -1, layer = r % 2 ? 0.3 : -0.1;
    for (let c = 0; c < cols; c++) {
      const cx = dir < 0 ? x1 - (x1 - x0) * (c + 0.5) / cols : x0 + (x1 - x0) * (c + 0.5) / cols;
      for (let k = 0; k < 7; k++) {
        const tt = k / 7, th = 2 * Math.PI * tt + (r * 1.3 + c * 0.7);
        sbPts.push(V(cx + dir * (tt - 0.5) * 0.5 + 0.27 * Math.cos(th) * dir, y + 0.25 * Math.sin(th) + 0.06 * Math.sin(c * 2.3 + r), layer + 0.45 * Math.sin(th * 0.5 + c * 1.7 + r)));
      }
    }
  }
  sbPts.push(V(-1.5, -2.05, 0.35), V(-1.85, -1.6, 0.4), V(-2.1, -1.2, 0.35), V(-2.32, -0.85, 0.25), ANAST.clone().add(V(0.03, -0.04, 0)));
  const sbCurve = new THREE.CatmullRomCurve3(sbPts, false, "catmullrom", 0.5);
  const SB_SEG = software ? 1400 : 2400, SB_RAD = software ? 10 : 16;
  const sbGeo = new THREE.TubeGeometry(sbCurve, SB_SEG, 0.2, SB_RAD);
  const sbLen = sbCurve.getLength();
  {
    const p = sbGeo.attributes.position, c = new THREE.Vector3(), v = new THREE.Vector3();
    for (let i = 0; i <= SB_SEG; i++) {
      const u = i / SB_SEG; sbCurve.getPointAt(u, c);
      const s = (1 + 0.04 * Math.sin(u * 1300)) * (u > 0.97 ? 1.1 : 1);
      for (let j = 0; j <= SB_RAD; j++) { const k = i * (SB_RAD + 1) + j; v.fromBufferAttribute(p, k).sub(c).multiplyScalar(s).add(c); p.setXYZ(k, v.x, v.y, v.z); }
    }
    sbGeo.computeVertexNormals();
  }
  const smallBowel = new THREE.Mesh(sbGeo, tissueMat(300)); scene.add(smallBowel);

  // colon with haustra
  const colonCurve = new THREE.CatmullRomCurve3([
    ANAST, V(-2.5, 0.4, 0.1), V(-2.45, 1.5, 0), V(-2.15, 2.25, 0.1), V(-1.2, 2.0, 0.55), V(0, 1.75, 0.7),
    V(1.2, 1.95, 0.55), V(2.2, 2.45, 0.1), V(2.55, 1.7, -0.1), V(2.55, 0.2, -0.1), V(2.45, -1.3, 0),
    V(1.9, -2.2, 0.25), V(0.9, -2.55, 0.45), V(0.35, -2.9, 0.2), V(0.05, -3.5, -0.1), V(0, -4.0, -0.1)], false, "catmullrom", 0.4);
  const CO_SEG = software ? 440 : 900, CO_RAD = software ? 18 : 28;
  const coGeo = new THREE.TubeGeometry(colonCurve, CO_SEG, 0.4, CO_RAD);
  const coLen = colonCurve.getLength();
  {
    const p = coGeo.attributes.position, c = new THREE.Vector3(), v = new THREE.Vector3();
    for (let i = 0; i <= CO_SEG; i++) {
      const u = i / CO_SEG; colonCurve.getPointAt(u, c);
      const hb = Math.abs(Math.sin(u * Math.PI * 44)) ** 0.45; const s = (u > 0.88 ? 0.95 : 0.86 + 0.18 * hb) * (u > 0.93 ? 0.8 : 1);
      for (let j = 0; j <= CO_RAD; j++) {
        const k = i * (CO_RAD + 1) + j, taenia = Math.abs(Math.sin((j / CO_RAD) * Math.PI * 3)) < 0.12 && u < 0.88 ? 0.93 : 1;
        v.fromBufferAttribute(p, k).sub(c).multiplyScalar(s * taenia).add(c); p.setXYZ(k, v.x, v.y, v.z);
      }
    }
    coGeo.computeVertexNormals();
  }
  const colon = new THREE.Mesh(coGeo, tissueMat(140)); scene.add(colon);
  // taenia coli (cream band) with small fatty appendages, as in anatomical renders
  {
    const pts = [];
    for (let i = 0; i <= 120; i++) { const u = (i / 120) * 0.88; pts.push(colonCurve.getPointAt(u).add(V(0, 0, 0.415))); }
    const tc = new THREE.CatmullRomCurve3(pts);
    scene.add(new THREE.Mesh(new THREE.TubeGeometry(tc, 400, 0.035, 8), new THREE.MeshPhysicalMaterial({ color: 0xeedcb4, roughness: 0.5, clearcoat: 0.4 })));
    const fat = new THREE.MeshPhysicalMaterial({ color: 0xebd27a, roughness: 0.35, clearcoat: 0.8 });
    const n = 26, inst = new THREE.InstancedMesh(new THREE.SphereGeometry(0.075, 12, 10), fat, n), m = new THREE.Matrix4();
    for (let i = 0; i < n; i++) { const p = tc.getPointAt(0.03 + 0.94 * i / (n - 1)).add(V(0.05 * Math.sin(i * 2.1), 0, 0.02)); m.makeTranslation(p.x, p.y, p.z); inst.setMatrixAt(i, m); }
    scene.add(inst);
  }

  // per-vertex heat attributes
  for (const g of [sbGeo, coGeo]) {
    const n = g.attributes.position.count;
    g.setAttribute("color", new THREE.BufferAttribute(new Float32Array(n * 3), 3));
    g.setAttribute("heat", new THREE.BufferAttribute(new Float32Array(n), 1));
  }
  const COLON_TONE = new THREE.Color("#b88069"), RECTUM_TONE = new THREE.Color("#b34843");


  // The spatial pattern is fixed for every case. The only variable is the V3
  // score. Coefficients use scene units and have no clinical interpretation.
  const factors = [];
  for (const [geo, seg, rad, len, isSB] of [[sbGeo, SB_SEG, SB_RAD, sbLen, true], [coGeo, CO_SEG, CO_RAD, coLen, false]]) {
    const weights = new Float32Array(geo.attributes.position.count);
    for (let i = 0; i <= seg; i++) {
      const u = i / seg, d = isSB ? (1 - u) * len : u * len;
      const prior = isSB ? Math.exp(-d / 1.6) : 0.75 * Math.exp(-d / 0.4);
      for (let j = 0; j <= rad; j++) {
        const k = i * (rad + 1) + j;
        const pattern = 0.85 + 0.15 * Math.sin(u * 310 + Math.sin(j * 0.9) * 1.5) * Math.sin(u * 77 + 1.3);
        weights[k] = prior * pattern;
      }
    }
    factors.push({ geo, weights, seg, rad, isSB });
  }

  function paint(score) {
    const tmp = new THREE.Color(), base = new THREE.Color(TISSUE), tissue = new THREE.Color();
    for (const { geo, weights, seg, rad, isSB } of factors) {
      const col = geo.attributes.color.array, ht = geo.attributes.heat.array;
      for (let i = 0; i <= seg; i++) {
        const u = i / seg;
        if (isSB) tissue.copy(base);
        else tissue.copy(COLON_TONE).lerp(RECTUM_TONE, THREE.MathUtils.clamp((u - 0.9) / 0.04, 0, 1));
        for (let j = 0; j <= rad; j++) {
          const k = i * (rad + 1) + j, h = score * weights[k];
          ht[k] = h;
          if (h < 0.04) tmp.copy(tissue);
          else heatColor(h, tmp).lerp(tissue, Math.max(0, 0.35 - h) * 1.2);
          col[k * 3] = tmp.r; col[k * 3 + 1] = tmp.g; col[k * 3 + 2] = tmp.b;
        }
      }
      geo.attributes.color.needsUpdate = true;
      geo.attributes.heat.needsUpdate = true;
    }
  }
  // suture ring at the anastomosis
  const ring = new THREE.Mesh(new THREE.TorusGeometry(0.42, 0.045, 12, 64), new THREE.MeshPhysicalMaterial({ color: 0xf4f4f6, roughness: 0.25, clearcoat: 1 }));
  ring.position.copy(ANAST); ring.lookAt(ANAST.clone().add(colonCurve.getTangentAt(0))); scene.add(ring);

  // The leader lines follow the organ as the viewer turns it.
  const overlay = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  overlay.style.cssText = "position:absolute;inset:0;width:100%;height:100%;pointer-events:none;overflow:hidden";
  overlay.setAttribute("aria-hidden", "true");
  function element(name, props, parent = overlay) {
    const e = document.createElementNS(overlay.namespaceURI, name);
    for (const k in props) e.setAttribute(k, props[k]);
    parent.append(e);
    return e;
  }
  const labels = [
    ["Ileocolic", "anastomosis", ANAST, -1, 0.41, true],
    ["Neo-terminal", "ileum", sbCurve.getPointAt(1 - 0.75 / sbLen), -1, 0.73, true],
    ["Ascending", "colon", V(-2.48, 1.1, 0.35), -1, 0.18],
    ["Descending", "colon", V(2.55, 0.3, 0.28), 1, 0.3],
    ["Small", "intestine", V(0.68, -0.42, 0.76), 1, 0.58],
    ["Rectum", "", V(0.0,-3.6,0.18), 1, 0.88],
  ].map(([a,b,point,side,fraction,strong]) => {
    const group = element("g", {});
    const line = element("polyline",{fill:"none",stroke:strong?"#aa675a":"#8198a9","stroke-width":1,"stroke-opacity":0.85},group);
    const dot = element("circle",{r:strong?3:2.5,fill:strong?"#b44630":"#4b697d",stroke:"white","stroke-width":1},group);
    const text = element("text",{
      "font-family":"Arial,sans-serif", "font-weight":strong?"600":"500",
      "text-anchor":side===-1?"start":"end", fill:strong?"#702d23":"#344e62",
      stroke:"#fff","paint-order":"stroke","stroke-width":3,"stroke-linejoin":"round"
    },group);
    const t1=element("tspan",{},text), t2=element("tspan",{},text);
    t1.textContent=a; t2.textContent=b;
    return { point, side, fraction, strong, line, dot, group, text, t1, t2, a, b };
  });

  let width=0, height=0;
  function drawLabels() {
    const font=Math.max(9, Math.min(12, Math.round(width/48)));
    const compact=width<425 || width/height<1.12;
    const distant=camera.position.distanceTo(controls.target)>10;
    for (const {point,side,fraction,strong,line,dot,group,text,t1,t2,a,b} of labels) {
      const p=point.clone().project(camera);
      const x=(p.x+1)*width/2, y=(1-p.y)*height/2;
      const visible = x>4 && x<width-4 && y>4 && y<height-4 && p.z<1 &&
        (strong || (distant && (side===1 || !compact) && (!compact || a!=="Descending")));
      group.style.display=visible?"":"none";
      if (!visible) continue;
      const outside=side===-1?8:width-8;
      const row=height*fraction;
      text.setAttribute("font-size",font);
      t1.setAttribute("x",outside); t1.setAttribute("y",row + (b?-1:font*0.3));
      t2.setAttribute("x",outside); t2.setAttribute("y",row + font);
      const stub=outside-side*(Math.max(t1.getComputedTextLength(),t2.getComputedTextLength())+5);
      const elbow=stub-side*Math.min(14, Math.abs(stub-x)/3);
      line.setAttribute("points",[[x,y],[elbow,row+2],[stub,row+2]].join(" "));
      dot.setAttribute("cx",x); dot.setAttribute("cy",y);
    }
  }

  const tooltip=document.createElement("div");
  tooltip.style.cssText="position:absolute;pointer-events:none;color:white;background:#112f42f5;z-index:3;max-width:196px;padding:9px 11px;border-radius:7px;font:12px/1.4 Arial,sans-serif;box-shadow:0 4px 10px #0b26322b;white-space:normal";
  tooltip.hidden=true;
  const ray=new THREE.Raycaster(), pointer=new THREE.Vector2();
  function inspect(event) {
    if (event.buttons || event.pointerType==="touch") return hideTooltip();
    const r=canvas.getBoundingClientRect(), x=event.clientX-r.left, y=event.clientY-r.top;
    pointer.set(x/r.width*2-1,1-y/r.height*2);
    ray.setFromCamera(pointer,camera);
    const hit=ray.intersectObjects([smallBowel,colon,ring],false)[0];
    if (!hit) return hideTooltip();
    const small=hit.object===smallBowel;
    const u=hit.uv.x, d=small?(1-u)*sbLen:u*coLen;
    let name, explanation;
    if (hit.object===ring || d<0.23) {
      name="Ileocolic anastomosis"; explanation="The ring marks the surgical join between the small bowel and the colon.";
    } else if (small && d<1.5) {
      name="Neo-terminal ileum"; explanation="The end of the small bowel next to the surgical join.";
    } else if (small) {
      name="Small intestine"; explanation="The coiled loops inside the colon.";
    } else {
      name=u<0.2?"Ascending colon":u<0.47?"Transverse colon":u<0.72?"Descending colon":u<0.9?"Sigmoid colon":"Rectum";
      explanation="Part of the large intestine.";
    }
    const title=document.createElement("strong"); title.textContent=name;
    tooltip.replaceChildren(title, document.createElement("br"), explanation);
    tooltip.hidden=false;
    const left=x+tooltip.offsetWidth+20<width?x+12:x-tooltip.offsetWidth-12;
    tooltip.style.left=Math.max(4,left)+"px";
    tooltip.style.top=Math.max(4,Math.min(y+12,height-tooltip.offsetHeight-4))+"px";
  }
  function hideTooltip() { tooltip.hidden=true; }
  canvas.addEventListener("pointermove",inspect);
  canvas.addEventListener("pointerleave",hideTooltip);
  canvas.addEventListener("pointerdown",hideTooltip);
  stage.append(canvas,overlay,tooltip);

  // Render only when the selected data, viewport or camera changes.
  let tween=null, frame=0, released=false, dirty=true, previous=null;
  function schedule() {
    if (!released && !frame) frame=requestAnimationFrame(draw);
  }
  function draw() {
    frame=0;
    if (released || !width || !height || previous===null) return;
    if (tween) {
      const t=(reduceMotion||software)?1:Math.min(1,(performance.now()-tween.time)/560);
      const e=t*t*(3-2*t);
      camera.position.lerpVectors(tween.pos, tween.to.pos, e);
      controls.target.lerpVectors(tween.center, tween.to.target, e);
      controls.update();
      if (t===1) tween=null;
      else schedule();
    }
    if (dirty) {
      paint(previous);
      ring.material.emissive=heatColor(previous).multiplyScalar(0.25);
      dirty=false;
    }
    renderer.render(scene,camera);
    drawLabels();
  }
  function move(to) {
    hideTooltip();
    tween={ time:performance.now(), pos:camera.position.clone(), center:controls.target.clone(), to };
    schedule();
  }
  function resize() {
    const w=stage.clientWidth,h=stage.clientHeight;
    if (!w || !h || (w===width && h===height) || released) return;
    width=w; height=h;
    camera.aspect=w/h;
    camera.fov=2*Math.atan(Math.tan(17*Math.PI/180)*Math.max(1,1.2/camera.aspect))*180/Math.PI;
    camera.updateProjectionMatrix();
    renderer.setSize(w,h,false);
    schedule();
  }
  const observer=new ResizeObserver(resize);
  observer.observe(stage);
  controls.addEventListener("change",()=>{ if (!tween) schedule(); });
  controls.addEventListener("start",()=>{ tween=null; hideTooltip(); canvas.style.cursor="grabbing"; });
  controls.addEventListener("end",()=>{ canvas.style.cursor="grab"; });
  controls.update(); resize();

  return {
    update(score,month) {
      if (released) throw new Error("Anatomical viewer disposed");
      if (!Number.isFinite(score) || score<0 || score>1 || !Number.isFinite(month) || month<0) {
        throw new RangeError("Expected a score from 0 to 1 and a nonnegative month");
      }
      stage.dataset.score=score.toFixed(4);
      stage.dataset.month=String(month);
      canvas.setAttribute("aria-label","Schematic bowel after surgery, month "+month+", model score "+stage.dataset.score+". Drag to rotate and scroll to zoom.");
      if (score!==previous) { previous=score; dirty=true; schedule(); }
    },
    reset:()=>move(HOME),
    focus:()=>move(CLOSE),
    resize,
    dispose() {
      if (released) return;
      released=true; observer.disconnect(); cancelAnimationFrame(frame); controls.dispose();
      canvas.removeEventListener("pointermove",inspect);
      canvas.removeEventListener("pointerleave",hideTooltip);
      canvas.removeEventListener("pointerdown",hideTooltip);
      scene.traverse(o=>{
        if (o.isInstancedMesh) o.dispose();
        o.geometry?.dispose();
        o.material?.bumpMap?.dispose();
        o.material?.dispose();
      });
      env?.dispose(); renderer.dispose();
      canvas.remove(); overlay.remove(); tooltip.remove();
      delete stage.dataset.score; delete stage.dataset.month;
    }
  };
};
