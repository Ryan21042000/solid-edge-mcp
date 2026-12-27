// 3D viewer without a library: turns a piece, names the body you point at. Models: dev/scripts/viewer_models.py, gallery_models.py
const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
// g turns the body's long side to x: the grain of the wood runs along it. The picture is laid on from three sides and mixed by the face's direction
const VERT = `attribute vec3 p; attribute vec3 n; uniform mat4 m; uniform mat3 r; uniform mat3 g; uniform float per; varying vec3 v; varying vec3 q; varying vec3 w;
void main(){ v = r * n; q = g * p * per; w = g * n; gl_Position = m * vec4(p, 1.0); }`;
const FRAG = `#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
varying vec3 v; varying vec3 q; varying vec3 w; uniform vec4 c; uniform float flat_; uniform float tex; uniform sampler2D cloth;
void main(){ if (flat_ > .5) { gl_FragColor = c; return; }
  vec3 n = normalize(v); if (n.z < 0.0) n = -n;
  float l = .6 + .3 * max(dot(n, normalize(vec3(-.25, .85, .4))), 0.0) + .24 * max(dot(n, normalize(vec3(-.75, .1, .65))), 0.0);
  vec3 k = c.rgb;
  if (tex > .5) { vec3 a = pow(abs(normalize(w)), vec3(5.0)); a /= a.x + a.y + a.z;
    k *= 1.275 * (texture2D(cloth, q.yz).rgb * a.x + texture2D(cloth, q.xz).rgb * a.y + texture2D(cloth, q.xy).rgb * a.z); }
  gl_FragColor = vec4(k * l + vec3(.16) * pow(max(dot(n, normalize(vec3(-.2, .5, .85))), 0.0), 24.0), 1.0); }`;

// Materials: pictures from Poly Haven (public domain), one color each; how many mm one picture covers
const CLOTH = {walnut: 900, oak: 1100, ash: 700, linen: 300, velvet: 420, herringbone: 380, corduroy: 420, woven: 330, leather: 380, suede: 420, tweed: 300};

// Every corner belongs to one face, so the average over its triangles is the face's own direction there
function normals(v, f) {
  const n = new Float32Array(v.length);
  for (let i = 0; i < f.length; i += 3) {
    const [a, b, c] = [f[i] * 3, f[i + 1] * 3, f[i + 2] * 3], p = [0, 1, 2].map(k => v[b + k] - v[a + k]), q = [0, 1, 2].map(k => v[c + k] - v[a + k]);
    const x = [p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0]];
    for (const at of [a, b, c]) for (let k = 0; k < 3; k++) n[at + k] += x[k];
  }
  return n;
}

// Returns true when the piece is on screen. box.dataset.free: the finger turns it both ways and the wheel zooms (nothing to scroll there)
export async function start(box) {
  const free = 'free' in box.dataset, wanted = box.dataset.model;
  const canvas = document.createElement('canvas'), gl = canvas.getContext('webgl', {antialias: true, alpha: true, preserveDrawingBuffer: true});
  if (!gl || !wanted) return;
  const answer = await fetch(box.dataset.model);
  if (!answer.ok) return;
  const model = await answer.json();
  if (box.dataset.model !== wanted) return;                                         // the next piece was chosen meanwhile
  const prog = gl.createProgram();
  for (const [kind, src] of [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, FRAG]]) {
    const s = gl.createShader(kind); gl.shaderSource(s, src); gl.compileShader(s); gl.attachShader(prog, s);
  }
  gl.linkProgram(prog); gl.useProgram(prog);
  const at = {p: gl.getAttribLocation(prog, 'p'), n: gl.getAttribLocation(prog, 'n')};
  const un = Object.fromEntries(['m', 'r', 'g', 'c', 'flat_', 'per', 'tex', 'cloth'].map(k => [k, gl.getUniformLocation(prog, k)]));
  const buffer = (kind, data) => { const b = gl.createBuffer(); gl.bindBuffer(kind, b); gl.bufferData(kind, data, gl.STATIC_DRAW); return b; };

  const pictures = {};
  const picture = kind => {
    if (!pictures[kind]) {
      const t = pictures[kind] = {ready: false, id: gl.createTexture()}, im = new Image();
      im.onload = () => {
        gl.bindTexture(gl.TEXTURE_2D, t.id); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, im); gl.generateMipmap(gl.TEXTURE_2D);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
        const sharp = gl.getExtension('EXT_texture_filter_anisotropic'); if (sharp) gl.texParameterf(gl.TEXTURE_2D, sharp.TEXTURE_MAX_ANISOTROPY_EXT, 4);
        t.ready = true; draw();
      };
      im.src = `tex/${kind}.webp`;
    }
    return pictures[kind];
  };
  const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
  const bodies = model.bodies.map(b => {
    const v = new Int16Array(bytes(b.v).buffer), f = new Uint16Array(bytes(b.f).buffer), e = new Int16Array(bytes(b.e).buffer);
    const a = [1e9, 1e9, 1e9], z = [-1e9, -1e9, -1e9];
    v.forEach((x, i) => { a[i % 3] = Math.min(a[i % 3], x); z[i % 3] = Math.max(z[i % 3], x); });
    a.forEach((x, i) => { lo[i] = Math.min(lo[i], x); hi[i] = Math.max(hi[i], z[i]); });
    const n = b.n ? new Int8Array(bytes(b.n).buffer) : normals(v, f), c = b.c ? b.c.map(x => .1 + .84 * x) : [.76, .79, .83], dark = Math.max(...c) < .4;
    const long = [0, 1, 2].sort((i, k) => (z[k] - a[k]) - (z[i] - a[i])), g = [0, 0, 0, 0, 0, 0, 0, 0, 0]; long.forEach((axis, row) => g[axis * 3 + row] = 1);
    return {cloth: CLOTH[b.t] ? picture(b.t) : null, per: CLOTH[b.t] ? .1 / CLOTH[b.t] : 0, g, name: b.name.toLowerCase().replace(/^./, c => c.toUpperCase()), faces: f.length, lines: e.length / 3, color: [...c, 1], line: dark ? [...c.map(x => x + .22), 1] : b.c ? [...c.map(x => x * .5), 1] : [.12, .17, .2, 1],
      v: buffer(gl.ARRAY_BUFFER, new Float32Array(v)), n: buffer(gl.ARRAY_BUFFER, new Float32Array(n)), f: buffer(gl.ELEMENT_ARRAY_BUFFER, f), e: buffer(gl.ARRAY_BUFFER, new Float32Array(e))};
  });
  const mid = lo.map((x, i) => (x + hi[i]) / 2), size = Math.hypot(...lo.map((x, i) => hi[i] - x));

  const HOME = {turn: box.dataset.turn ? box.dataset.turn * Math.PI / 180 : -.785, tilt: .5, zoom: 1};      // data-turn: degrees, 0 = from the front
  let {turn, tilt, zoom} = HOME, hot = -1, due = false;
  function matrices() {
    const [s, c, u, w] = [Math.sin(turn), Math.cos(turn), Math.sin(tilt), Math.cos(tilt)];
    const R = [c, s, 0, -s * u, c * u, w, s * w, -c * w, u].map(x => x);           // rows: right, up, toward the viewer (model z is up)
    R[1] = -s; R[3] = s * u; R[6] = -s * w;                                         // turn about the model's own z
    R[4] = c * u; R[7] = -c * w;
    const k = 2 * zoom / size, wide = canvas.width / canvas.height, sx = k / Math.max(wide, 1), sy = k * Math.min(wide, 1), sz = -.4 / size;
    const t = r => -(R[r] * mid[0] + R[r + 1] * mid[1] + R[r + 2] * mid[2]);
    return {m: [R[0] * sx, R[3] * sy, R[6] * sz, 0, R[1] * sx, R[4] * sy, R[7] * sz, 0, R[2] * sx, R[5] * sy, R[8] * sz, 0, t(0) * sx, t(3) * sy, t(6) * sz, 1],
      r: [R[0], R[3], R[6], R[1], R[4], R[7], R[2], R[5], R[8]]};
  }
  function paint(ids) {
    const {m, r} = matrices();
    gl.viewport(0, 0, canvas.width, canvas.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST); gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1, 2);
    gl.uniformMatrix4fv(un.m, false, m); gl.uniformMatrix3fv(un.r, false, r);
    bodies.forEach((b, i) => {
      gl.uniform1f(un.flat_, ids ? 1 : 0);
      gl.uniform4fv(un.c, ids ? [(i + 1) % 256 / 255, (i + 1 >> 8) / 255, 0, 1] : i === hot ? [.93, .58, .34, 1] : b.color);
      const on = !ids && b.cloth && b.cloth.ready; gl.uniform1f(un.tex, on ? 1 : 0); gl.uniform1f(un.per, b.per); gl.uniformMatrix3fv(un.g, false, b.g);
      if (on) gl.bindTexture(gl.TEXTURE_2D, b.cloth.id);
      gl.bindBuffer(gl.ARRAY_BUFFER, b.v); gl.enableVertexAttribArray(at.p); gl.vertexAttribPointer(at.p, 3, gl.FLOAT, false, 0, 0);
      if (at.n >= 0) { gl.bindBuffer(gl.ARRAY_BUFFER, b.n); gl.enableVertexAttribArray(at.n); gl.vertexAttribPointer(at.n, 3, gl.FLOAT, false, 0, 0); }
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, b.f); gl.drawElements(gl.TRIANGLES, b.faces, gl.UNSIGNED_SHORT, 0);
      if (ids) return;
      gl.uniform1f(un.flat_, 1); gl.uniform4fv(un.c, b.line);
      if (at.n >= 0) gl.disableVertexAttribArray(at.n);
      gl.bindBuffer(gl.ARRAY_BUFFER, b.e); gl.vertexAttribPointer(at.p, 3, gl.FLOAT, false, 0, 0); gl.drawArrays(gl.LINES, 0, b.lines);
    });
  }
  const draw = () => { if (!due) { due = true; requestAnimationFrame(() => { due = false; paint(false); }); } };
  function bodyAt(x, y) {
    const q = canvas.width / canvas.clientWidth, pixel = new Uint8Array(4);
    paint(true); gl.readPixels(x * q, canvas.height - y * q, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel); paint(false);
    return pixel[0] + pixel[1] * 256 - 1;
  }

  const said = document.createElement('p'), tools = document.createElement('div');
  const idle = `${new Set(bodies.map(b => b.name)).size === 1 ? '' : new Set(bodies.map(b => b.name)).size + ' bodies. '}Drag to turn it, point at a body to see its name.`;
  said.className = 'said'; said.setAttribute('aria-live', 'polite'); said.textContent = idle; tools.className = 'tools';
  tools.innerHTML = '<button type="button" data-z="1.25">Zoom in</button><button type="button" data-z="0.8">Zoom out</button><button type="button">Reset</button>';
  tools.addEventListener('click', e => {
    if (e.target.tagName !== 'BUTTON') return;
    if (e.target.dataset.z) zoom = Math.min(6, Math.max(.6, zoom * e.target.dataset.z)); else ({turn, tilt, zoom} = HOME);
    draw();
  });
  const name = i => { if (i === hot) return; hot = i; said.textContent = i < 0 ? idle : bodies[i].name; draw(); };
  const spin = (dx, dy) => { turn += dx; tilt = Math.min(1.5, Math.max(-1.5, tilt + dy)); draw(); };
  let held = null, moved = 0;
  canvas.addEventListener('pointerdown', e => { held = [e.clientX, e.clientY]; moved = 0; canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener('pointermove', e => {
    if (!held) { if (e.pointerType === 'mouse') name(bodyAt(e.offsetX, e.offsetY)); return; }
    const dx = e.clientX - held[0], dy = e.clientY - held[1]; held = [e.clientX, e.clientY]; moved += Math.abs(dx) + Math.abs(dy);
    spin(dx * .008, e.pointerType === 'touch' && !free ? 0 : dy * .008);                     // up and down on a phone scrolls the page
  });
  canvas.addEventListener('pointerup', e => { held = null; if (moved < 5) name(bodyAt(e.offsetX, e.offsetY)); });
  canvas.addEventListener('pointercancel', () => held = null);
  canvas.addEventListener('pointerleave', () => { if (!held) name(-1); });
  canvas.addEventListener('keydown', e => {
    const way = {ArrowLeft: [-.12, 0], ArrowRight: [.12, 0], ArrowUp: [0, -.12], ArrowDown: [0, .12]}[e.key];
    if (way) { e.preventDefault(); e.stopPropagation(); spin(...way); }
  });
  if (free) {
    canvas.style.touchAction = 'none';
    canvas.addEventListener('wheel', e => { e.preventDefault(); zoom = Math.min(6, Math.max(.6, zoom * Math.exp(-e.deltaY * .001))); draw(); }, {passive: false});
  }
  canvas.tabIndex = 0; canvas.setAttribute('role', 'img'); canvas.setAttribute('aria-label', box.dataset.label + ' in 3D. Turn it with the arrow keys.');
  if (box.dataset.model !== wanted) return;
  box.replaceChildren(canvas, said, tools);
  box.stop = () => { eye.disconnect(); gl.getExtension('WEBGL_lose_context')?.loseContext(); };   // a browser keeps only a few 3D pictures alive
  const eye = new ResizeObserver(() => { const q = Math.min(devicePixelRatio, 2); canvas.width = canvas.clientWidth * q; canvas.height = canvas.clientHeight * q; paint(false); });
  eye.observe(canvas);
  return true;
}

const near = new IntersectionObserver(l => l.forEach(e => { if (e.isIntersecting) { near.unobserve(e.target); start(e.target); } }), {rootMargin: '300px'});
document.querySelectorAll('.viewer:not([data-free])').forEach(b => near.observe(b));
