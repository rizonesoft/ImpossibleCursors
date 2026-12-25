/* The chosen set is the pointer of the page: every part names the pointer it wants, and this file gives it the picture. */
const choose = (name, value) => { const r = [...document.getElementsByName(name)].find(i => i.value === value); if (r) r.checked = true; return !!r; };
const $ = id => document.getElementById(id), facts = JSON.parse($('facts').textContent), stage = $('stage');
const state = {set: facts.sets[0], size: 32}, still = matchMedia('(prefers-reduced-motion: reduce)');
const ghost = Object.assign(new Image(), {className: 'ghost', alt: '', hidden: true});
let dragged = false, turn = 0, due = 0, over = null, held = null, drawn = null, led = null, ratio = devicePixelRatio;
const calm = () => still.matches || $('rest').getAttribute('aria-pressed') === 'true';
const picture = (name, size, frame) => `/png/${state.set}/${size}/${name}${frame === undefined ? '' : '.' + String(frame).padStart(2, '0')}.png`;
const has = () => facts.sizes[state.set], spot = (name, size) => facts.spots[state.set][name][has().indexOf(size)];
/* On a screen with two pixels to one the picture of twice the size is used, or the next larger one, so it is as sharp as the
   system's own. The point that clicks belongs to the picture that shows: the larger one has its own, counted in pixels of the page. */
const larger = () => has().find(s => s >= state.size * 2), fine = () => devicePixelRatio > 1.4 && larger();
const point = name => fine() ? spot(name, fine()).map(n => n * state.size / fine()) : spot(name, state.size);
function css(name, frame) {
  const s = state.size, [x, y] = point(name), moves = name in facts.frames[state.set] ? frame ?? 0 : undefined;
  return `${fine() ? `image-set(url(${picture(name, s, moves)}) 1x, url(${picture(name, fine(), moves)}) ${fine() / s}x)` : `url(${picture(name, s, moves)})`} ${x} ${y}, ${facts.css[name]}`;
}
/* The same for a picture in the page: address(size) gives its place. */
function put(image, address) {
  image.srcset = larger() ? `${address(state.size)} 1x, ${address(larger())} ${larger() / state.size}x` : '';
  image.src = address(state.size);
}
let ahead;     // where the point that clicks is, measured from the corner of the desktop
const lead = () => { const [hx, hy] = point(drawn); ghost.width = ghost.height = state.size; ghost.style.left = ahead[0] - hx + 'px'; ghost.style.top = ahead[1] - hy + 'px'; };
const draw = name => { drawn = name; put(ghost, s => picture(name, s, name in facts.frames[state.set] ? turn % facts.frames[state.set][name].length : undefined)); };
function dress() {
  const sheet = $('worn');
  sheet.textContent = `:root{cursor:${css('arrow')}}:root:root :is(a,button,label,summary){cursor:${css('hand')}}:root:root :is(p,h1,h2,h3,li,pre){cursor:${css('text')}}`
    + Object.keys(facts.css).map(n => `:root:root:root :is([data-cursor="${n}"],[data-cursor="${n}"] :not([data-cursor],[data-cursor] *)){cursor:${css(n)}}`).join('') + `.holding,.holding *{cursor:${css('grabbing')}!important}`;
}
/* A pointer that moves is drawn picture by picture, only while the pointer is on it. */
function move(time) {
  requestAnimationFrame(move);
  // The window went to a screen with more or fewer pixels to one, or the page was zoomed: other pictures, other points.
  if (ratio !== devicePixelRatio) { ratio = devicePixelRatio; wear(); }
  const now = ghost.hidden ? over?.dataset.cursor : drawn, delays = now && facts.frames[state.set][now];
  if (!delays || calm() || time < due) return;
  turn = (turn + 1) % delays.length; due = Math.max(due + delays[turn], time);   // each picture stays as long as its file says
  if (ghost.hidden) over.style.cursor = css(now, turn); else draw(now);
}
requestAnimationFrame(move);
function say(name) {
  const c = facts.said[name];
  if (!c || $('now').dataset.name === name) return;
  $('now').dataset.name = name; $('now').innerHTML = ''; const b = document.createElement('b'), s = document.createElement('span');
  b.textContent = c[0]; s.textContent = c[1]; $('now').append(b, s);
}
/* A set has only some of the sizes: the others are not offered, and what was chosen before becomes the nearest one it has. */
function fit() {
  const near = has().filter(s => s <= facts.worn).reduce((a, b) => Math.abs(b - state.size) <= Math.abs(a - state.size) ? b : a);
  state.size = near; choose('size', String(near));
  for (const i of document.getElementsByName('size')) i.closest('label').hidden = !has().includes(+i.value);
}
function wear() {
  fit();
  if (over) over.style.cursor = '';
  dress();
  if (!ghost.hidden) { draw(drawn); lead(); }     // one finger on the desktop, another on the choice
  document.querySelectorAll('[data-shown]').forEach(i => put(i, s => i.dataset.shown in facts.frames[state.set] && !calm() ? `/moving/${state.set}/${s}/${i.dataset.shown}.png` : picture(i.dataset.shown, s)));
  $('all').style.setProperty('--s', state.size + 'px');
  $('line').textContent = facts.lines[state.set];
  const p = new URLSearchParams(), g = document.querySelector('[name=ground]:checked').value;
  if (state.set !== facts.sets[0]) p.set('set', state.set);
  if (state.size !== 32) p.set('size', state.size);
  if (g !== 'page') p.set('on', g);
  g === 'page' ? delete $('all').dataset.ground : $('all').dataset.ground = g;
  history.replaceState(null, '', (p.size ? '?' + p : location.pathname) + location.hash);
  document.querySelectorAll('.grid a, .own').forEach(a => { a.search = p; });
}
still.addEventListener('change', wear);
$('rest').addEventListener('click', e => { e.currentTarget.setAttribute('aria-pressed', e.currentTarget.getAttribute('aria-pressed') !== 'true'); wear(); });
document.addEventListener('change', e => {
  if (e.target.name === 'set') state.set = e.target.value;
  if (e.target.name === 'size') state.size = +e.target.value;
  if (['set', 'size', 'ground'].includes(e.target.name)) wear();
});
stage.addEventListener('pointerover', e => { const t = e.target.closest('[data-cursor]'); if (over && over !== t) over.style.cursor = ''; over = t; if (!held) say(t?.dataset.cursor ?? 'arrow'); });
const all = document.querySelector('.all');
for (const part of [stage, all]) part.addEventListener('pointerleave', () => { if (over) over.style.cursor = ''; over = null; });
all.addEventListener('pointerover', e => { const t = e.target.closest('[data-cursor]'); if (over && over !== t) over.style.cursor = ''; over = t; });

/* Things that can be taken: the letter, the window, and its edges. */
const box = $('window'), file = $('file');
const HOME = 'A copy is in the folder.', SAID = {copy: HOME, alias: 'A shortcut is in the folder.', 'no-drop': 'The bin is locked. The letter went back.'};
/* What a drag does, a key does too, and what happened is said to a screen reader. */
function tell(text) { $('now').lastChild.textContent = text; $('now').dataset.name = ''; $('done').textContent = text; }
function land(kind) { file.style.left = file.style.top = ''; say(kind); tell(SAID[kind]); }
/* A finger hides what is under it, so the pointer is drawn a little ahead of it, and its point is what counts. */
const tip = e => [e.clientX, e.clientY - (e.pointerType === 'touch' ? 54 : 0)];
/* What lies behind the window cannot be hit: only the first thing behind the letter counts. */
const under = e => document.elementsFromPoint(...tip(e)).find(n => !file.contains(n))?.closest('[data-drop]');
/* What one finger holds, a second one neither moves nor drops. */
const other = e => held ? e.pointerId !== held.id : !e.isPrimary;
/* The words for whoever does not see the desktop. */
const aloud = text => { $('done').textContent = text; };
const where = () => { const b = box.getBoundingClientRect(), s = stage.getBoundingClientRect(); return `The window is ${Math.round(b.width)} wide and ${Math.round(b.height)} high, ${Math.round(b.left - s.left)} from the left and ${Math.round(b.top - s.top)} from the top.`; };
/* Safari would otherwise start its own drag of a picture or a selection, and the page would hear nothing more of the pointer. */
stage.addEventListener('dragstart', e => e.preventDefault());
stage.addEventListener('mousedown', e => { if (e.target.closest('[data-side], #file')) e.preventDefault(); });
stage.addEventListener('pointerdown', e => {
  const side = e.target.closest('[data-side]')?.dataset.side, letter = e.target.closest('#file');
  if (held || e.button || !(side || letter)) return;
  dragged = false;
  const b = box.getBoundingClientRect(), s = stage.getBoundingClientRect(), f = file.getBoundingClientRect();
  held = {id: e.pointerId, side, letter, x: e.clientX, y: e.clientY, left: b.left - s.left, top: b.top - s.top, width: b.width, height: b.height, fx: f.left - s.left, fy: f.top - s.top, s};
  e.target.setPointerCapture(e.pointerId);
  if (letter) { stage.classList.add('holding'); file.classList.add('held'); say('grabbing'); }
});
stage.addEventListener('pointermove', e => {
  if (!held || other(e)) return;
  const dx = e.clientX - held.x, dy = e.clientY - held.y, {side, s} = held;
  if (Math.hypot(dx, dy) > 4) dragged = true;
  if (held.letter) {
    file.style.left = held.fx + dx + 'px'; file.style.top = held.fy + dy + 'px';
    const target = under(e), kind = target?.dataset.drop ?? 'grabbing';
    stage.querySelectorAll('.over').forEach(n => n.classList.remove('over')); target?.classList.add('over');
    stage.classList.toggle('holding', kind === 'grabbing'); file.dataset.cursor = kind; say(kind); return;
  }
  let {left, top, width, height} = held;     // never wider than the desktop, so one of its edges can always be taken
  if (side === 'move') { left += dx; top += dy; }
  else {
    if (side.includes('e')) width = Math.min(width + dx, s.width);
    if (side.includes('s')) height += dy;
    if (side.includes('w')) { const w = Math.max(250, Math.min(width - dx, s.width)); left += width - w; width = w; }
    if (side.includes('n')) { const h = Math.max(120, height - dy); top += height - h; height = h; }
  }
  Object.assign(box.style, {left: Math.min(Math.max(left, 60 - width), s.width - 60) + 'px', top: Math.min(Math.max(top, 0), s.height - 40) + 'px', width: Math.max(250, width) + 'px', height: Math.max(120, height) + 'px', right: 'auto'});
});
function let_go(e) {
  if (!held || other(e)) return;
  if (held.letter) {
    const target = under(e);
    stage.classList.remove('holding'); file.classList.remove('held'); file.dataset.cursor = 'grab'; stage.querySelectorAll('.over').forEach(n => n.classList.remove('over'));
    if (target && e.type === 'pointerup') land(target.dataset.drop); else file.style.left = file.style.top = '';     // outside a folder it goes back
  }
  held = null;
}
stage.addEventListener('pointerup', let_go); stage.addEventListener('pointercancel', let_go);
/* The finger is gone, and so is the pointer ahead of it. */
for (const end of ['pointerup', 'pointercancel']) stage.addEventListener(end, e => { if (e.pointerType === 'touch' && e.pointerId === led) { ghost.hidden = true; drawn = null; } });
/* Whoever comes with the keyboard is told what a mouse shows. */
stage.addEventListener('focusin', e => { const t = e.target.closest('[data-cursor]'); if (t) say(t.dataset.cursor); });
stage.addEventListener('click', e => { const t = e.target.closest('button[data-cursor]'); if (t && !t.id) { say(t.dataset.cursor); aloud(facts.said[t.dataset.cursor].join('. ')); } });
/* A window that was moved or pulled goes back to its place when the page gets too narrow for it. */
new ResizeObserver(() => { const b = box.getBoundingClientRect(), s = stage.getBoundingClientRect(); if (b.left < s.left - 1 && b.right > s.right + 1 || b.left > s.right - 60 || b.right < s.left + 60 || innerWidth <= 800 && (b.left < s.left - 1 || b.right > s.right + 1)) box.removeAttribute('style'); }).observe(stage);
let next = 0;
file.addEventListener('click', e => { if (!e.detail || !dragged) land(Object.keys(SAID)[next++ % 3]); });     // a click, Enter or Space: each folder in its turn
$('title').addEventListener('keydown', e => {
  const step = {ArrowLeft: [-16, 0], ArrowRight: [16, 0], ArrowUp: [0, -16], ArrowDown: [0, 16]}[e.key];
  if (!step) return;
  e.preventDefault();
  const b = box.getBoundingClientRect(), s = stage.getBoundingClientRect(), fit = (v, low, high) => Math.min(Math.max(v, low), high) + 'px';
  const width = Math.max(250, Math.min(b.width + step[0], s.width));
  if (e.shiftKey) Object.assign(box.style, {left: fit(b.left - s.left, 60 - width, s.width - 60), width: width + 'px', height: Math.max(120, b.height + step[1]) + 'px', right: 'auto'});
  else Object.assign(box.style, {left: fit(b.left - s.left + step[0], 60 - b.width, s.width - 60), top: fit(b.top - s.top + step[1], 0, s.height - 40), width: b.width + 'px', height: b.height + 'px', right: 'auto'});
  say(e.shiftKey ? step[0] ? 'ew-resize' : 'ns-resize' : 'move'); aloud(where());
});
$('zoom').addEventListener('click', e => { const big = e.currentTarget.classList.toggle('big'); e.currentTarget.setAttribute('aria-pressed', big); e.currentTarget.dataset.cursor = big ? 'zoom-out' : 'zoom-in'; say(e.currentTarget.dataset.cursor); });
stage.addEventListener('pointermove', e => {
  if (e.pointerType !== 'touch' || other(e)) return;
  led = e.pointerId;
  if (!ghost.isConnected) stage.prepend(ghost);
  const s = stage.getBoundingClientRect(), [x, y] = tip(e), top = document.elementFromPoint(x, y), at = stage.contains(top) ? top.closest('[data-cursor]') : null, name = held?.letter ? (stage.classList.contains('holding') ? 'grabbing' : file.dataset.cursor) : held ? held.side === 'move' ? 'move' : e.target.closest('[data-cursor]')?.dataset.cursor ?? 'arrow' : at?.dataset.cursor ?? 'arrow';
  ghost.hidden = false; ahead = [x - s.left, y - s.top]; if (name !== drawn || !ghost.src) draw(name);
  lead(); say(name);
});

const asked = new URLSearchParams(location.search);
if (choose('set', asked.get('set'))) state.set = asked.get('set');
if (choose('size', asked.get('size'))) state.size = +asked.get('size');
choose('ground', asked.get('on')); wear();
