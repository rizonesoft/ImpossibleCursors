/* The chosen set is the pointer of the page: every part names the pointer it wants, and this file gives it the picture. */
const $ = id => document.getElementById(id), facts = JSON.parse($('facts').textContent), stage = $('stage');
const state = {set: facts.sets[0], size: 32}, still = matchMedia('(prefers-reduced-motion: reduce)');
const ghost = Object.assign(new Image(), {className: 'ghost', alt: '', hidden: true});
let dragged = false, turn = 0, due = 0, over = null, held = null;
const calm = () => still.matches || $('rest').getAttribute('aria-pressed') === 'true';
const picture = (name, size, frame) => `/png/${state.set}/${size}/${name}${frame === undefined ? '' : '.' + String(frame).padStart(2, '0')}.png`;
const spot = (name, size) => facts.spots[state.set][name][facts.sizes.indexOf(size)];
/* On a screen with two pixels to one the picture of twice the size is used, so it is as sharp as the system's own. */
function css(name, frame) {
  const s = state.size, [x, y] = spot(name, s), moves = name in facts.frames[state.set] ? frame ?? 0 : undefined;
  const twice = facts.sizes.includes(s * 2) && devicePixelRatio > 1.4 ? `image-set(url(${picture(name, s, moves)}) 1x, url(${picture(name, s * 2, moves)}) 2x)` : `url(${picture(name, s, moves)})`;
  return `${twice} ${x} ${y}, ${facts.css[name]}`;
}
function dress() {
  const sheet = $('worn');
  sheet.textContent = `:root{cursor:${css('arrow')}}:root:root :is(a,button,label,summary){cursor:${css('hand')}}:root:root :is(p,h1,h2,h3,li,pre){cursor:${css('text')}}`
    + Object.keys(facts.css).map(n => `:root:root:root :is([data-cursor="${n}"],[data-cursor="${n}"] :not([data-cursor],[data-cursor] *)){cursor:${css(n)}}`).join('') + `.holding,.holding *{cursor:${css('grabbing')}!important}`;
}
/* A pointer that moves is drawn picture by picture, only while the pointer is on it. */
function move(time) {
  requestAnimationFrame(move);
  const now = over?.dataset.cursor, delays = now && facts.frames[state.set][now];
  if (!delays || calm() || time < due) return;
  turn = (turn + 1) % delays.length; due = Math.max(due + delays[turn], time);   // each picture stays as long as its file says
  over.style.cursor = css(now, turn);
  if (!ghost.hidden) ghost.src = picture(now, state.size, turn);
}
requestAnimationFrame(move);
function say(name) {
  const c = facts.said[name];
  if (!c || $('now').dataset.name === name) return;
  $('now').dataset.name = name; $('now').innerHTML = ''; const b = document.createElement('b'), s = document.createElement('span');
  b.textContent = c[0]; s.textContent = c[1]; $('now').append(b, s);
}
function wear() {
  dress();
  document.querySelectorAll('[data-shown]').forEach(i => { i.src = i.dataset.shown in facts.frames[state.set] && !calm() ? `/moving/${state.set}/${state.size}/${i.dataset.shown}.png` : picture(i.dataset.shown, state.size); });
  $('all').style.setProperty('--s', state.size + 'px');
  $('line').textContent = facts.lines[state.set];
  const p = new URLSearchParams(), g = document.querySelector('[name=ground]:checked').value;
  if (state.set !== facts.sets[0]) p.set('set', state.set);
  if (state.size !== 32) p.set('size', state.size);
  if (g !== 'page') p.set('on', g);
  g === 'page' ? delete $('all').dataset.ground : $('all').dataset.ground = g;
  history.replaceState(null, '', (p.size ? '?' + p : location.pathname) + location.hash);
  document.querySelectorAll('.grid a, .own').forEach(a => { a.search = state.set === facts.sets[0] ? '' : 'set=' + state.set; });
}
still.addEventListener('change', wear);
$('rest').addEventListener('click', e => { e.currentTarget.setAttribute('aria-pressed', e.currentTarget.getAttribute('aria-pressed') !== 'true'); wear(); });
document.addEventListener('change', e => {
  if (e.target.name === 'set') state.set = e.target.value;
  if (e.target.name === 'size') state.size = +e.target.value;
  if (['set', 'size', 'ground'].includes(e.target.name)) wear();
});
stage.addEventListener('pointerover', e => { const t = e.target.closest('[data-cursor]'); if (over && over !== t) over.style.cursor = ''; over = t; if (!held) say(t?.dataset.cursor ?? 'arrow'); });
stage.addEventListener('pointerleave', () => { if (over) over.style.cursor = ''; over = null; });
document.querySelector('.all').addEventListener('pointerover', e => { const t = e.target.closest('[data-cursor]'); if (over && over !== t) over.style.cursor = ''; over = t; });

/* Things that can be taken: the letter, the window, and its edges. */
const box = $('window'), file = $('file');
const HOME = 'A copy is in the folder.', SAID = {copy: HOME, alias: 'A shortcut is in the folder.', 'no-drop': 'The bin is locked. The letter went back.'};
/* What a drag does, a key does too, and what happened is said to a screen reader. */
function tell(text) { $('now').lastChild.textContent = text; $('now').dataset.name = ''; $('done').textContent = text; }
function land(kind) { file.style.left = file.style.top = ''; say(kind); tell(SAID[kind]); }
function under(e) { const all = document.elementsFromPoint(e.clientX, e.clientY); return all.find(n => n.dataset?.drop); }
/* Safari would otherwise start its own drag of a picture or a selection, and the page would hear nothing more of the pointer. */
stage.addEventListener('dragstart', e => e.preventDefault());
stage.addEventListener('mousedown', e => { if (e.target.closest('[data-side], #file')) e.preventDefault(); });
stage.addEventListener('pointerdown', e => {
  const side = e.target.closest('[data-side]')?.dataset.side, letter = e.target.closest('#file');
  if (e.button || !(side || letter)) return;
  dragged = false;
  const b = box.getBoundingClientRect(), s = stage.getBoundingClientRect(), f = file.getBoundingClientRect();
  held = {side, letter, x: e.clientX, y: e.clientY, left: b.left - s.left, top: b.top - s.top, width: b.width, height: b.height, fx: f.left - s.left, fy: f.top - s.top, s};
  e.target.setPointerCapture(e.pointerId);
  if (letter) { stage.classList.add('holding'); file.classList.add('held'); say('grabbing'); }
});
stage.addEventListener('pointermove', e => {
  if (!held) return;
  const dx = e.clientX - held.x, dy = e.clientY - held.y, {side, s} = held;
  if (Math.hypot(dx, dy) > 4) dragged = true;
  if (held.letter) {
    file.style.left = held.fx + dx + 'px'; file.style.top = held.fy + dy + 'px';
    const target = under(e), kind = target?.dataset.drop ?? 'grabbing';
    stage.querySelectorAll('.over').forEach(n => n.classList.remove('over')); target?.classList.add('over');
    stage.classList.toggle('holding', kind === 'grabbing'); file.dataset.cursor = kind; say(kind); return;
  }
  let {left, top, width, height} = held;
  if (side === 'move') { left += dx; top += dy; }
  else {
    if (side.includes('e')) width += dx;
    if (side.includes('s')) height += dy;
    if (side.includes('w')) { const w = Math.max(250, width - dx); left += width - w; width = w; }
    if (side.includes('n')) { const h = Math.max(120, height - dy); top += height - h; height = h; }
  }
  Object.assign(box.style, {left: Math.min(Math.max(left, 60 - width), s.width - 60) + 'px', top: Math.min(Math.max(top, 0), s.height - 40) + 'px', width: Math.max(250, width) + 'px', height: Math.max(120, height) + 'px', right: 'auto'});
});
function let_go(e) {
  if (!held) return;
  if (held.letter) {
    const target = under(e);
    stage.classList.remove('holding'); file.classList.remove('held'); file.dataset.cursor = 'grab'; stage.querySelectorAll('.over').forEach(n => n.classList.remove('over'));
    if (target && e.type === 'pointerup') land(target.dataset.drop); else file.style.left = file.style.top = '';     // outside a folder it goes back
  }
  held = null;
}
stage.addEventListener('pointerup', let_go); stage.addEventListener('pointercancel', let_go);
let next = 0;
file.addEventListener('click', e => { if (!e.detail || !dragged) land(Object.keys(SAID)[next++ % 3]); });     // a click, Enter or Space: each folder in its turn
$('title').addEventListener('keydown', e => {
  const step = {ArrowLeft: [-16, 0], ArrowRight: [16, 0], ArrowUp: [0, -16], ArrowDown: [0, 16]}[e.key];
  if (!step) return;
  e.preventDefault();
  const b = box.getBoundingClientRect(), s = stage.getBoundingClientRect(), fit = (v, low, high) => Math.min(Math.max(v, low), high) + 'px';
  if (e.shiftKey) Object.assign(box.style, {left: b.left - s.left + 'px', width: Math.max(250, b.width + step[0]) + 'px', height: Math.max(120, b.height + step[1]) + 'px', right: 'auto'});
  else Object.assign(box.style, {left: fit(b.left - s.left + step[0], 60 - b.width, s.width - 60), top: fit(b.top - s.top + step[1], 0, s.height - 40), width: b.width + 'px', height: b.height + 'px', right: 'auto'});
  say(e.shiftKey ? step[0] ? 'ew-resize' : 'ns-resize' : 'move');
});
$('zoom').addEventListener('click', e => { const big = e.currentTarget.classList.toggle('big'); e.currentTarget.setAttribute('aria-pressed', big); e.currentTarget.dataset.cursor = big ? 'zoom-out' : 'zoom-in'; say(e.currentTarget.dataset.cursor); });
/* A finger hides what is under it: the pointer is drawn a little ahead of it. */
stage.addEventListener('pointermove', e => {
  if (e.pointerType !== 'touch') { ghost.hidden = true; return; }
  if (!ghost.isConnected) stage.prepend(ghost);
  const s = stage.getBoundingClientRect(), x = e.clientX, y = e.clientY - 54, at = document.elementsFromPoint(x, y).find(n => n.dataset?.cursor && stage.contains(n)), name = held?.letter ? (stage.classList.contains('holding') ? 'grabbing' : file.dataset.cursor) : held ? held.side === 'move' ? 'move' : e.target.closest('[data-cursor]')?.dataset.cursor ?? 'arrow' : at?.dataset.cursor ?? 'arrow';
  const [hx, hy] = spot(name, state.size);
  ghost.hidden = false; ghost.width = ghost.height = state.size; ghost.src = picture(name, state.size, name in facts.frames[state.set] ? turn : undefined);
  ghost.style.left = x - s.left - hx + 'px'; ghost.style.top = y - s.top - hy + 'px'; say(name);
});

const asked = new URLSearchParams(location.search), choose = (name, value) => { const r = [...document.getElementsByName(name)].find(i => i.value === value); if (r) r.checked = true; return !!r; };
if (choose('set', asked.get('set'))) state.set = asked.get('set');
if (choose('size', asked.get('size'))) state.size = +asked.get('size');
choose('ground', asked.get('on')); wear();
