// Shared by every page. Each block runs only where its element exists; without JavaScript all text and pictures still show.
document.documentElement.classList.add('js');
const one = (s, r = document) => r.querySelector(s), all = (s, r = document) => [...r.querySelectorAll(s)];
const el = (tag, set) => Object.assign(document.createElement(tag), set);

// Links from before 27 Dec 2026, when everything was on one page
const moved = {'#can': 'features.html', '#ways': 'features.html#ways', '#products': 'gallery.html', '#how': 'how-it-works.html',
  '#safe': 'how-it-works.html#files', '#questions': 'help.html', '#next': 'whats-new.html', '#obj': 'whats-new-1.2.0.html'};
if (one('body.home') && moved[location.hash]) location.replace(moved[location.hash]);

const menu = one('.top button'), nav = one('.top nav');
const setMenu = on => { nav.classList.toggle('open-menu', on); menu.setAttribute('aria-expanded', on); menu.textContent = on ? 'Close' : 'Menu'; };
menu.addEventListener('click', () => setMenu(!nav.classList.contains('open-menu')));
addEventListener('keydown', e => { if (e.key === 'Escape' && nav.classList.contains('open-menu')) { setMenu(false); menu.focus(); } });

// Opening: the dresser is built once on load, then follows the slider
const at = one('#at');
if (at) {
  const pics = all('#stage img'), say = one('#step');
  const show = () => { const n = +at.value; pics.forEach((p, i) => p.classList.toggle('on', i === n)); say.textContent = pics[n].alt; at.setAttribute('aria-valuetext', pics[n].alt); };
  let run;
  at.addEventListener('input', () => { clearInterval(run); show(); });
  show();
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches && !location.hash) addEventListener('load', () => {
    at.value = 0; show();
    run = setInterval(() => { at.value = +at.value + 1; show(); if (+at.value >= pics.length - 1) clearInterval(run); }, 600);
  });
}

// Requests: click a sentence, see the result beside it
const asks = one('.asks');
if (asks) {
  const rows = all('li', asks);
  const choose = li => rows.forEach(r => { r.classList.toggle('on', r === li); one('button', r).setAttribute('aria-pressed', r === li); });
  rows.forEach(li => { const h = one('h3', li), b = el('button', {type: 'button', textContent: h.textContent}); h.replaceChildren(b); b.addEventListener('click', () => choose(li)); });
  asks.classList.add('live'); choose(rows[0]);
}

// Drag across a picture to uncover the second one
all('.cmp').forEach(box => {
  const i = el('input', {type: 'range', min: 0, max: 100, value: 50}), line = el('span', {className: 'split'});
  i.setAttribute('aria-label', box.dataset.label);
  i.addEventListener('input', () => box.style.setProperty('--cut', i.value / 100));
  box.append(line, i);
});
const sofa = one('.sofa');
if (sofa) all('.pick button', sofa).forEach(b => b.addEventListener('click', () => {
  all('.pick button', sofa).forEach(x => x.setAttribute('aria-pressed', x === b));
  const n = b.dataset.way, [smooth, net] = all('.cmp img', sofa);
  smooth.src = `img/way-${n}-smooth.webp`; net.src = `img/way-${n}-lines.webp`;
  all('[data-for]', sofa).forEach(d => d.hidden = d.dataset.for !== n);
}));

// Gallery: filter, enlarge, turn in 3D, watch the film of the build
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
all('video[data-auto]').forEach(v => { if (calm) v.controls = true; else new IntersectionObserver(l => l.forEach(e => e.isIntersecting ? v.play().catch(() => v.controls = true) : v.pause())).observe(v); });
const wall = one('#wall');
if (wall) {
  const figs = all('figure', wall), kinds = all('.pick [data-k]'), big = one('#big');
  const fits = (f, k) => !k || f.dataset.k === k;
  kinds.forEach(b => b.addEventListener('click', () => { kinds.forEach(x => x.setAttribute('aria-pressed', x === b)); figs.forEach(f => f.hidden = !fits(f, b.dataset.k)); all('.group, .part', wall).forEach(g => g.hidden = !one('figure:not([hidden])', g)); }));
  let cur, mode = '3d';
  const view = one('.viewer', big), photo = one('img', view);
  const modes = el('div', {className: 'pick modes'}), film = el('button', {type: 'button', textContent: 'Watch it being built'}), solid = el('button', {type: 'button', textContent: 'Turn it in 3D'});
  film.dataset.mode = 'film'; solid.dataset.mode = '3d'; modes.append(solid, film); view.before(modes);
  const has = f => f.dataset.film ? mode : '3d';
  const fill = f => {
    cur = f; const g = one('img', f), c = one('figcaption', f); clear(); photo.src = g.src; photo.alt = g.alt;
    modes.hidden = !f.dataset.film; [solid, film].forEach(b => b.setAttribute('aria-pressed', b.dataset.mode === has(f)));
    one('b', big).textContent = one('b', c).textContent; one('p span', big).textContent = [...c.childNodes].slice(1).map(x => x.textContent).filter(Boolean).join('. ');
    if (big.open) load(f);
  };
  // The picture first; the 3D model or the film takes its place as soon as it has arrived
  const clear = () => { view.stop?.(); view.stop = null; delete view.dataset.model; view.replaceChildren(photo); };
  const play = f => {
    const v = el('video', {src: f.dataset.film, controls: true, muted: true, playsInline: true, autoplay: !calm}), step = el('p', {className: 'said', textContent: 'Built step by step in Solid Edge'});
    v.poster = f.dataset.film.replace('.mp4', '.webp'); v.setAttribute('aria-label', one('b', f).textContent + ', recorded while Solid Edge builds it');
    const t = el('track', {kind: 'metadata', src: f.dataset.film.replace('.mp4', '.vtt')}); t.default = true; v.append(t); t.track.mode = 'hidden';
    t.track.addEventListener('cuechange', () => { const c = t.track.activeCues?.[0]; if (c) step.textContent = c.text; });
    view.replaceChildren(v, step); view.stop = () => { v.pause(); v.removeAttribute('src'); v.load(); };
  };
  const load = async f => {
    if (has(f) === 'film') return play(f);
    if (!f.dataset.model) return;
    view.dataset.model = f.dataset.model; view.dataset.turn = f.dataset.turn || ""; view.dataset.label = one('b', f).textContent;
    const wait = el('p', {className: 'said', textContent: 'Loading the 3D model'}); view.append(wait);
    try { await (await import('./viewer.js')).start(view); } finally { wait.remove(); }
  };
  const turn = d => { const on = figs.filter(f => !f.hidden); fill(on[(on.indexOf(cur) + d + on.length) % on.length]); };
  const open = (f, m) => { mode = m; fill(f); big.showModal(); (modes.hidden ? one('[data-by="1"]', big) : m === 'film' ? film : solid).focus(); load(f); };
  figs.forEach(f => {
    const g = one('img', f), b = el('button', {type: 'button', className: 'open'}), name = one('b', f).textContent;
    b.setAttribute('aria-label', 'Turn in 3D: ' + name); g.replaceWith(b); b.append(g); b.addEventListener('click', () => open(f, '3d'));
    if (f.dataset.film) { const w = el('button', {type: 'button', className: 'watch', textContent: 'Watch'}); w.append(el('i', {textContent: ' the build'})); w.setAttribute('aria-label', 'Watch the build: ' + name); if (f.dataset.len) w.append(el('span', {textContent: f.dataset.len})); w.addEventListener('click', () => open(f, 'film')); f.append(w); }
  });
  modes.addEventListener('click', e => { if (e.target.dataset.mode) { mode = e.target.dataset.mode; fill(cur); } });
  big.addEventListener('click', e => { const d = e.target.dataset.by; if (e.target === big || d === '0') big.close(); else if (d) turn(+d); });
  big.addEventListener('keydown', e => { if (e.target.tagName === 'VIDEO') return; if (e.key === 'ArrowRight') turn(1); if (e.key === 'ArrowLeft') turn(-1); });
  big.addEventListener('close', () => { clear(); one('button', cur).focus(); });
}

// Long pages: mark the section being read
const side = all('.doc>nav a');
if (side.length) {
  const eye = new IntersectionObserver(l => l.forEach(e => { if (e.isIntersecting) side.forEach(a => a.hash === '#' + e.target.id ? a.setAttribute('aria-current', 'true') : a.removeAttribute('aria-current')); }), {rootMargin: '-25% 0px -70% 0px'});
  side.forEach(a => eye.observe(one(a.hash)));
}

const copy = one('#copy');
if (copy) copy.addEventListener('click', async () => {
  const text = one('#ask');
  try { await navigator.clipboard.writeText(text.textContent); copy.textContent = 'Copied'; }
  catch { const r = document.createRange(); r.selectNodeContents(text); const s = getSelection(); s.removeAllRanges(); s.addRange(r); copy.textContent = 'Selected: press Ctrl+C'; }
  setTimeout(() => copy.textContent = 'Copy the prompt', 2500);
});

// List of tools: type to filter
const find = one('#find');
if (find) {
  const rows = all('.tool'), groups = all('#tools section');
  find.parentNode.hidden = false;
  find.addEventListener('input', () => {
    const words = find.value.toLowerCase().split(/\s+/).filter(Boolean);
    rows.forEach(r => r.hidden = !words.every(w => ` ${one('b', r).textContent} ${one('code', r).textContent} ${one('h2', r.parentNode).textContent}`.toLowerCase().replace(/[_(.]/g, ' ').includes(' ' + w.replace(/_/g, ' '))));
    groups.forEach(g => g.hidden = !one('.tool:not([hidden])', g));
    const n = rows.filter(r => !r.hidden).length;
    one('#found').textContent = !words.length ? '' : n ? `${n} of ${rows.length} tools` : 'No tool found. Try another word, or just ask Claude for it.';
  });
}
