/* The chosen set is the pointer of the page: every part names the pointer it wants, and this file gives it the picture. */
const choose = (name, value) => { const r = [...document.getElementsByName(name)].find(i => i.value === value); if (r) r.checked = true; return !!r; };
const $ = id => document.getElementById(id), facts = JSON.parse($('facts').textContent), stage = $('stage');
const state = {set: facts.sets[0], size: 32, colour: '', bold: false}, still = matchMedia('(prefers-reduced-motion: reduce)');
const ghost = Object.assign(new Image(), {className: 'ghost', alt: '', hidden: true});
let mice = false, dragged = false, turn = 0, due = 0, over = null, held = null, drawn = null, led = null, ratio = devicePixelRatio;
const calm = () => still.matches || $('rest').getAttribute('aria-pressed') === 'true';
/* Which look is worn, from the choices of this page. site/own.js has another answer for /make/. A look: {fill, edge, wide, invert,
   id: for a file, theme: for Linux, long and short: in words}. */
const looks = window.looks ?? {
  choice() {
    const c = facts.colours[state.colour]; if (!c) return null;
    const bold = state.bold ? ' bold' : '', edge = c.edge === '#FFFFFF' ? 'white' : 'black', low = c.title.toLowerCase();
    return {fill: c.fill, edge: c.edge, wide: +state.bold, id: [state.colour, ...bold ? ['bold'] : []].join('-'), title: c.title, short: low + (bold && ',' + bold), long: `${low} with a${bold} ${edge} edge`,
      said: `${c.title} with a${bold} ${edge} edge. Signs in red, green and blue keep their colours.`};
  },
  none: 'With a colour you can have a bold edge too.',
  read(asked) {
    if (choose('colour', asked.get('colour'))) { state.colour = asked.get('colour'); state.bold = $('bold').checked = !!state.colour && asked.get('edge') === 'bold'; } else choose('colour', '');
  },
  write(p) { if (state.colour) { p.set('colour', state.colour); if (state.bold) p.set('edge', 'bold'); } },
  back: () => document.querySelector('[name=colour]:checked').focus(),
};
const choice = () => looks.choice(), turns = () => !!(tinted && choice()?.invert);     // turns: what is behind the pointer, which a browser cannot do with its own
/* Not every set has the pointers for drawing. As in a program, the crosshair is the second choice. */
const own = name => name in facts.spots[state.set] ? name : 'crosshair';
const picture = (name, size, frame, plain) => tinted && !plain ? tinted[size][name].steps[frame ?? 0] : `/png/${state.set}/${size}/${own(name)}${frame === undefined ? '' : '.' + String(frame).padStart(2, '0')}.png`;
const film = (name, size) => tinted ? tinted[size][name].film : `/moving/${state.set}/${size}/${name}.png`;
const has = () => facts.sizes[state.set], spot = (name, size, plain) => tinted && !plain ? tinted[size][name].point : facts.spots[state.set][own(name)][has().indexOf(size)];
/* On a screen with two pixels to one the picture of twice the size is used, or the next larger one, so it is as sharp as the
   system's own. The point that clicks belongs to the picture that shows: the larger one has its own, counted in pixels of the page. */
const larger = () => has().find(s => s >= state.size * 2), fine = () => devicePixelRatio > 1.4 && larger();
const point = (name, plain) => fine() ? spot(name, fine(), plain).map(n => n * state.size / fine()) : spot(name, state.size, plain);
function css(name, frame) {
  const plain = turns(), s = state.size, [x, y] = point(name, plain), moves = name in facts.frames[state.set] ? frame ?? 0 : undefined;
  return `${fine() ? `image-set(url(${picture(name, s, moves, plain)}) 1x, url(${picture(name, fine(), moves, plain)}) ${fine() / s}x)` : `url(${picture(name, s, moves, plain)})`} ${x} ${y}, ${facts.css[name]}`;
}
/* The same for a picture in the page: address(size) gives its place. */
function put(image, address) {
  image.srcset = larger() && (!tinted || fine()) ? `${address(state.size)} 1x, ${address(larger())} ${larger() / state.size}x` : '';
  image.src = address(state.size);
}
let ahead;     // where the point that clicks is, measured from the corner of the desktop
const lead = () => { const [hx, hy] = point(drawn); ghost.width = ghost.height = state.size; ghost.style.left = ahead[0] - hx + 'px'; ghost.style.top = ahead[1] - hy + 'px'; };
const draw = name => { drawn = name; put(ghost, s => picture(name, s, name in facts.frames[state.set] ? turn % facts.frames[state.set][name].length : undefined)); };
function dress() {
  const sheet = $('worn');
  sheet.textContent = `:root{cursor:${css('arrow')}}:root:root :is(a,button,label,summary){cursor:${css('hand')}}:root:root :is(p,h1,h2,h3,li,pre){cursor:${css('text')}}`
    + Object.keys(facts.css).map(n => `:root:root:root :is([data-cursor="${n}"],[data-cursor="${n}"] :not([data-cursor],[data-cursor] *)){cursor:${css(n)}}`).join('') + `.holding,.holding *{cursor:${css('grabbing')}!important}` + (turns() ? '#stage#stage,#stage#stage *{cursor:none!important}' : '');
  document.body.classList.toggle('turns', turns());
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
/* The look that was chosen, in the pictures that site/make.js puts together from the parts of the set. As long as they do not
   have all arrived, and for the Linux set, which has no colours, the page wears the original. */
let tinted = null, coming = '', failed = false, reload = false;
const makers = {}, shades = new Map();
const key = size => { const c = choice(); return [state.set, c.invert ? 'invert' : c.fill + c.edge, size >= 48 ? c.wide : 0, size].join(' '); };
async function bring(address) {
  const answer = await fetch(address, reload ? {cache: 'reload'} : {});
  if (!answer.ok) throw new Error(`${address} answers ${answer.status}`);
  return answer;
}
function maker(set) {
  makers[set] ??= bring(facts.parts[set]).then(a => a.json()).then(given => Object.assign(makeSet(given, async path => new Uint8Array(await (await bring(`/parts/${path}?v=${given.sums[path].slice(0, 10)}`)).arrayBuffer())), {given}));
  makers[set].catch(() => delete makers[set]);
  return makers[set];
}
const data = bytes => { let text = ''; for (let i = 0; i < bytes.length; i += 8192) text += String.fromCharCode(...bytes.subarray(i, i + 8192)); return `data:image/png;base64,${btoa(text)}`; };
async function tint(sizes) {
  const look = choice(), set = state.set, wanted = sizes.map(size => [size, key(size)]), all = String(wanted);
  if (coming === all) return;
  coming = all;
  try {
    const m = await maker(set);
    for (const [size, name] of wanted) {
      if (shades.has(name)) continue;
      const made = {};
      for (const [n, list] of Object.entries(await m.pictures(look, size, undefined, () => coming !== all))) {
        const files = await Promise.all(list.map(p => m.png(p, size)));
        made[n] = {steps: files.map(data), film: files.length > 1 ? data(m.apng(files, m.given.drawings[n].delays, size)) : '', point: m.point(n, size, look.wide)};
        if (coming !== all) return;
      }
      shades.set(name, made);
      if (shades.size > 12) shades.delete(shades.keys().next().value);
    }
    reload = false;
  } catch { if (coming === all) failed = reload = true; }
  if (coming === all) { coming = ''; wear(); }
}
/* What the choice of a colour means here and now, in words. */
function explain(sizes) {
  const c = choice(), said = $('tint').firstElementChild;
  const text = !c ? looks.none
    : !facts.parts[state.set] ? `The Linux set keeps its own look. ${c.title} is for Windows 11, Mac and Desktop.`
    : failed ? 'The colour did not arrive, so these are the original pointers.'
    : !tinted ? 'The pointers are being coloured.'
    : c.invert ? c.said + (c.wide && Math.max(...sizes) < 48 ? ' Its wider gap begins at 48 pixels.' : '')
    : c.wide && Math.max(...sizes) < 48 ? `${c.title}. The ${c.wide > 1 ? 'extra ' : ''}bold edge begins at 48 pixels: below that, the pointer has no room for it.`
    : c.said;
  if (said.textContent !== text) said.textContent = text;
  $('again').hidden = !(c && failed && facts.parts[state.set]);
  if ($('bold')) $('bold').disabled = !c;
}
$('again').addEventListener('click', () => { failed = false; wear(); looks.back(); });
/* The address keeps the choice. Safari refuses more than 100 new addresses in 10 seconds and Chrome more than 200 in 30, and
   an arrow key that is held asks for more, so after a first change the next ones are written once the key rests. */
let asks = null, rest = 0, wrote = 0;
function write() {
  clearTimeout(rest);
  if (asks !== null && asks !== (location.search || location.pathname)) { wrote = Date.now(); history.replaceState(null, '', asks + location.hash); }
  asks = null;
}
function address(to) {
  asks = to; clearTimeout(rest);
  if (Date.now() - wrote > 500) write(); else rest = setTimeout(write, 250);
}
addEventListener('pagehide', write);
/* The name of a set in Linux, without the word that each begins with: Mac, Mac Yellow, Mac 7A2BE2 FFFFFF 2. */
/* The name that Plasma gives a set: the one that is worn, and from a download on the one that was taken. */
const forPlasma = set => { const c = facts.parts[set] ? choice() : null; if ($('plasma-set')) $('plasma-set').textContent = `Impossible ${themed(facts.titles[set], c?.invert ? null : c)}`; };
const themed = (title, c) => c ? `${title} ${c.theme ?? c.id}`.replace(/(^|[ -])[a-z]/g, l => l.toUpperCase()).replaceAll('-', ' ') : title;
function wear() {
  fit();
  const sizes = [state.size, fine()].filter(Boolean), own = !!choice() && !!facts.parts[state.set];
  tinted = own && sizes.every(size => shades.has(key(size))) ? Object.fromEntries(sizes.map(size => [size, shades.get(key(size))])) : null;
  if (tinted || !own) { coming = ''; failed = false; } else if (!failed) tint(sizes);
  explain(sizes);
  if (over) over.style.cursor = '';
  dress();
  if (!turns() && mice) ghost.hidden = true;
  if (!ghost.hidden) { draw(drawn); lead(); }     // one finger on the desktop, another on the choice
  document.querySelectorAll('[data-shown]').forEach(i => put(i, s => i.dataset.shown in facts.frames[state.set] && !calm() ? film(i.dataset.shown, s) : picture(i.dataset.shown, s)));
  document.documentElement.style.setProperty('--s', state.size + 'px');
  if ($('way')) $('way').textContent = document.querySelector('#install [data-copy]').dataset.copy = $('way').textContent.replace(/[\w-]+$/, state.set);
  if ($('way')) { $('way-set').textContent = facts.titles[state.set]; $('way-colour').hidden = !own; }
  forPlasma(state.set);
  if ($('line')) { $('line').textContent = facts.lines[state.set]; $('line').hidden = !!tinted; }     // it tells of the original colours
  const p = new URLSearchParams(), g = document.querySelector('[name=ground]:checked').value;
  if (state.set !== facts.sets[0]) p.set('set', state.set);
  if (state.size !== 32) p.set('size', state.size);
  if (g !== 'page') p.set('on', g);
  document.querySelectorAll('.back').forEach(a => { a.search = p; });     // the ready sets do not have this look
  looks.write(p);
  g === 'page' ? delete $('all').dataset.ground : $('all').dataset.ground = g;
  address(p.size ? '?' + p : location.pathname);
  document.querySelectorAll('[data-lacks]').forEach(n => { n.hidden = n.dataset.lacks !== state.set; });
  document.querySelectorAll('[data-has]').forEach(n => { n.hidden = !n.dataset.has.split(' ').includes(state.set); });
  $('many').textContent = document.querySelectorAll('.grid:not([hidden]) a').length;
  if (looks.page) p.set('at', looks.page);     // so that the page of a pointer leads back here
  document.querySelectorAll('.grid a, .own').forEach(a => { a.search = p; });
  document.dispatchEvent(new Event('worn'));
}
still.addEventListener('change', wear);
$('rest').addEventListener('click', e => { e.currentTarget.setAttribute('aria-pressed', e.currentTarget.getAttribute('aria-pressed') !== 'true'); wear(); });
document.addEventListener('change', e => {
  if (e.target.name === 'set') state.set = e.target.value;
  if (e.target.name === 'size') state.size = +e.target.value;
  if (e.target.name === 'colour') state.colour = e.target.value;
  if (e.target.id === 'bold') state.bold = e.target.checked;
  if (e.target.name === 'colour' || e.target.id === 'bold') offer();
  if (['set', 'size', 'ground', 'colour'].includes(e.target.name) || e.target.id === 'bold') { failed = false; wear(); }
});
stage.addEventListener('pointerover', e => { const t = e.target.closest('[data-cursor]'); if (over && over !== t) over.style.cursor = ''; over = t; if (!held) say(t?.dataset.cursor ?? 'arrow'); });
const all = document.querySelector('.all');
for (const part of [stage, all]) part.addEventListener('pointerleave', e => { if (over) over.style.cursor = ''; over = null; if (mice) { ghost.hidden = true; drawn = null; } });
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
  if (e.pointerType !== 'touch' && !turns() || other(e)) return;     // a mouse has a pointer of its own, as long as a browser can draw it
  mice = e.pointerType !== 'touch'; led = mice ? null : e.pointerId;
  if (!ghost.isConnected) stage.prepend(ghost);
  const s = stage.getBoundingClientRect(), [x, y] = tip(e), top = document.elementFromPoint(x, y), at = stage.contains(top) ? top.closest('[data-cursor]') : null, name = held?.letter ? (stage.classList.contains('holding') ? 'grabbing' : file.dataset.cursor) : held ? held.side === 'move' ? 'move' : e.target.closest('[data-cursor]')?.dataset.cursor ?? 'arrow' : at?.dataset.cursor ?? 'arrow';
  ghost.hidden = false; ahead = [x - s.left, y - s.top]; if (name !== drawn || !ghost.src) draw(name);
  lead(); say(name);
});

/* To take a set in the chosen colour: the ready files stand aside, and a button makes the archive here. */
const makes = [...document.querySelectorAll('[data-take]')].map(link => {
  const [set, kind] = link.dataset.take.split('/'), got = Object.assign(document.createElement('p'), {className: 'got'});
  got.setAttribute('role', 'status'); got.setAttribute('aria-atomic', 'false');     // only what is new is read out
  link.after(got); if (kind === 'linux.tar.gz') link.addEventListener('click', () => forPlasma(set));
  if (!facts.parts[set]) return {link, got, last: kind === 'png.zip'};
  const button = Object.assign(document.createElement('button'), {type: 'button', className: 'btn', hidden: true}), one = {link, got, button, set, kind, words: link.firstChild.textContent};
  link.after(button); button.addEventListener('click', () => make(one));
  return one;
});
// The name of the set stands above the button for the eye, and at the end of its name for a list of all buttons.
const label = (one, text, small) => { one.button.replaceChildren(text, Object.assign(document.createElement('small'), {textContent: small})); one.button.setAttribute('aria-label', `${text} ${small}: ${facts.titles[one.set]}`); };
function offer() {
  const c = choice();
  for (const one of makes) {
    one.run = null;     // a new choice of a colour drops what was asked for before
    if (one.made) URL.revokeObjectURL(one.made);
    one.made = ''; one.got.textContent = c && one.last ? 'This set has no colours. These are its own files.' : '';
    if (!one.button) continue;
    one.link.hidden = !!c; one.button.hidden = !c; one.button.removeAttribute('aria-disabled');
    if (c) label(one, one.words, c.short);
    if (c?.invert && one.kind !== 'windows.zip') { one.button.setAttribute('aria-disabled', 'true'); one.got.textContent = 'Only Windows can invert what is behind a pointer.'; }
  }
}
async function make(one) {
  const c = choice(), run = {}, {set, kind, got, button} = one, title = facts.titles[set], id = `${set}-${c.id}`;
  if (button.getAttribute('aria-disabled') === 'true') return;
  if (kind === 'linux.tar.gz') forPlasma(set);
  const ready = () => { one.run = null; button.removeAttribute('aria-disabled'); label(one, one.words, c.short); };
  const done = Object.assign(document.createElement('progress'), {max: 1, value: 0}), cancel = Object.assign(document.createElement('button'), {type: 'button', className: 'btn', textContent: 'Cancel'}), so = document.createElement('span'), much = document.createElement('b'), row = Object.assign(document.createElement('span'), {className: 'made'});
  // The bar and its number move with each picture, and a screen reader says them as often as its user has set. The page itself speaks at each quarter.
  much.setAttribute('aria-hidden', 'true');
  const tell = share => { done.value = share; const now = `${Math.floor(share * 100)} %`; if (much.textContent !== now) { much.textContent = now; done.setAttribute('aria-valuetext', now); } const words = ['', ' A quarter is made.', ' Half is made.', ' Three quarters are made.', ' It is being packed.'][Math.floor(share * 4 + 1e-6)]; if (so.textContent !== words) so.textContent = words; };
  done.setAttribute('aria-label', `How much of ${title}, ${one.words.toLowerCase()}, is made`); cancel.setAttribute('aria-label', `Cancel ${title}, ${one.words.toLowerCase()}`);
  cancel.addEventListener('click', () => { ready(); got.textContent = 'Cancelled. Your colour is still chosen.'; button.focus(); });
  one.run = run; button.setAttribute('aria-disabled', 'true'); label(one, 'Making it', c.short); got.replaceChildren('This takes some seconds. It is made here, in your browser.', so, row, cancel); row.append(done, much); tell(0);
  try {
    const bytes = await (await maker(set)).archive(kind, c, {title: `${title}, ${c.long}`, id, theme: themed(title, c), line: `The ${title} set in ${c.long}`}, () => one.run !== run, tell);
    const sum = [...new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))].map(b => b.toString(16).padStart(2, '0')).join('');
    if (one.run !== run) return;
    const link = Object.assign(document.createElement('a'), {href: URL.createObjectURL(new Blob([bytes])), download: facts.file.replace('SET', id).replace('KIND', kind)});
    if (one.made) URL.revokeObjectURL(one.made);     // the one before, which nothing leads to any more
    one.made = link.href; link.textContent = link.download;
    got.replaceChildren(link, `, ${(bytes.length / 1e6).toFixed(1)} MB. SHA-256: `, Object.assign(document.createElement('code'), {textContent: sum}));
    reload = false; link.click();
  } catch { if (one.run === run) { reload = true; got.textContent = 'It could not be made, because a part did not arrive whole. Press the button to try again.'; } }
  if (one.run === run) ready();
}

const asked = new URLSearchParams(location.search);
if (choose('set', asked.get('set'))) state.set = asked.get('set');
if (choose('size', asked.get('size'))) state.size = +asked.get('size');
choose('ground', asked.get('on'));
looks.read(asked);
offer(); wear();
