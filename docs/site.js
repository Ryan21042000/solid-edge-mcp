// Shared by every page. Each block runs only where its element exists; without JavaScript all text and pictures still show.
document.documentElement.classList.add('js');
const one = (s, r = document) => r.querySelector(s), all = (s, r = document) => [...r.querySelectorAll(s)];
const el = (tag, set) => Object.assign(document.createElement(tag), set);

// Links from before 27 Dec 2026, when everything was on one page
const moved = {'#can': 'features.html', '#ways': 'features.html#ways', '#products': 'gallery.html', '#how': 'how-it-works.html',
  '#safe': 'how-it-works.html#files', '#questions': 'help.html', '#next': 'whats-new.html', '#obj': 'whats-new.html'};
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

// Gallery: filter, enlarge, turn in 3D
const wall = one('#wall');
if (wall) {
  const figs = all('figure', wall), kinds = all('.pick [data-k]'), big = one('#big');
  kinds.forEach(b => b.addEventListener('click', () => { kinds.forEach(x => x.setAttribute('aria-pressed', x === b)); figs.forEach(f => f.hidden = !!b.dataset.k && f.dataset.k !== b.dataset.k); }));
  let cur;
  const view = one('.viewer', big), photo = one('img', view);
  const fill = f => { cur = f; const g = one('img', f), c = one('figcaption', f), t = photo; clear(); t.src = g.src; t.alt = g.alt; if (big.open) load(f); one('b', big).textContent = c.firstChild.textContent; one('p span', big).textContent = c.lastChild.textContent + (f.dataset.k === 'seat' ? '. Seating is still under development.' : ''); };
  // The picture first; the 3D model takes its place as soon as it has arrived
  const clear = () => { view.stop?.(); view.stop = null; delete view.dataset.model; view.replaceChildren(photo); };
  const load = async f => {
    if (!f.dataset.model) return;
    view.dataset.model = f.dataset.model; view.dataset.turn = f.dataset.turn || ""; view.dataset.label = one('b', f).textContent;
    const wait = el('p', {className: 'said', textContent: 'Loading the 3D model'}); view.append(wait);
    try { await (await import('./viewer.js')).start(view); } finally { wait.remove(); }
  };
  const turn = d => { const on = figs.filter(f => !f.hidden); fill(on[(on.indexOf(cur) + d + on.length) % on.length]); };
  figs.forEach(f => { const g = one('img', f), b = el('button', {type: 'button', className: 'open'}); b.setAttribute('aria-label', (f.dataset.model ? 'Turn in 3D: ' : 'Enlarge: ') + one('b', f).textContent); g.replaceWith(b); b.append(g); b.addEventListener('click', () => { fill(f); big.showModal(); load(f); }); });
  big.addEventListener('click', e => { const d = e.target.dataset.by; if (e.target === big || d === '0') big.close(); else if (d) turn(+d); });
  big.addEventListener('keydown', e => { if (e.key === 'ArrowRight') turn(1); if (e.key === 'ArrowLeft') turn(-1); });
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
