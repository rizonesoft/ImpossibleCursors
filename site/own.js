/* The look of /make/: two colours, the width of the edge, or what is behind the pointer turned round. site/cursors.js asks it. */
'use strict';
window.looks = (() => {
  const by = id => document.getElementById(id), facts = JSON.parse(by('facts').textContent), KINDS = ['fill', 'rim'], WIDTHS = ['', 'bold ', 'extra bold '];
  const START = {fill: '', rim: '', width: 0, invert: false};      // an empty colour is the one of the set itself
  let now = {...START}, before = null; const steps = [];
  const base = () => { const [fill, rim] = facts.base[document.querySelector('[name=set]:checked').value]; return {fill, rim}; };
  const colour = kind => now[kind] || base()[kind], pair = () => KINDS.map(colour);
  /* Six digits and nothing else. In a field the sign before them may stand, in an address that anybody may have written it may not. */
  const read = text => /^#?[0-9a-f]{6}$/i.test(text ?? '') ? '#' + text.slice(-6).toUpperCase() : '';
  function choice() {
    const [fill, edge] = pair(), wide = now.width, width = WIDTHS[wide].trim();
    if (now.invert) return {invert: true, wide, id: `inverted-${wide}`, theme: `inverted ${wide}`, title: 'Inverted', short: 'inverted' + (width && ', ' + width), long: `inverted, with ${wide ? 'a ' + width : 'the'} gap around each part`,
      said: 'The pointer inverts what is behind it. It is for Windows, and its edges are hard. A browser cannot do it with its own pointer, so the desktop and the tiles show it.'};
    if (!now.fill && !now.rim && !wide) return null;     // black that somebody chose is not the look of a set that is mostly black: there a hand may be white
    const title = `${fill} with ${edge}`;
    return {fill, edge, wide, id: [fill.slice(1), edge.slice(1), wide].join('-').toLowerCase(), theme: [fill.slice(1), edge.slice(1), wide].join(' '), title, short: `${fill}${width && ', ' + width}`, long: `${fill} with ${width ? (wide > 1 ? 'an ' : 'a ') + width : 'an'} edge in ${edge}`,
      said: `Fill ${fill}, ${WIDTHS[wide]}edge ${edge}. Signs in red, green and blue keep their colours.`};
  }
  /* The fields show what is worn, and the words below say whether it is easy to see. */
  function show(typing) {
    for (const kind of KINDS) {
      const [field, digits] = by(kind).querySelectorAll('input'); field.value = colour(kind).toLowerCase(); field.disabled = digits.disabled = now.invert;
      if (digits !== typing) { digits.value = colour(kind); digits.removeAttribute('aria-invalid'); }
    }
    document.querySelector(`[name=width][value="${now.width}"]`).checked = true; by('invert').checked = now.invert;
    by('swap').disabled = now.invert; by('undo').setAttribute('aria-disabled', String(!steps.length));
    document.querySelectorAll('.from button').forEach(b => b.setAttribute('aria-pressed', String(!now.invert && (choice() ? b.value === pair().join() : !b.value))));
    const [fill, edge] = pair(), why = now.invert ? '' : makeSet.weak(fill, edge), better = by('better'), said = by('advice').firstElementChild, best = why && makeSet.nearest(fill, edge);
    const grey = now.invert ? 128 : makeSet.hardest(fill, edge); document.querySelector('.grounds .hard').style.background = `rgb(${grey}, ${grey}, ${grey})`;
    const text = now.invert ? 'It is seen on every ground but a middle grey, which stays nearly the same when it is inverted.' : why === 'edge' ? 'Hard to see: the fill and the edge are too much alike.' : why ? 'Hard to see: on some greys neither the fill nor the edge stands out.' : 'Easy to see on every ground from black to white.';
    if (said.textContent !== text) said.textContent = text;
    better.hidden = !why; by('advice').classList.toggle('weak', !!why);
    if (why) { better.value = [best.fill, best.edge].join(); better.style.setProperty('--f', best.fill); better.style.setProperty('--e', best.edge); better.innerHTML = '<i></i>'; better.append(`Use ${best.fill} with ${best.edge}`); }
  }
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  function wearing() { offer(); failed = false; wear(); }
  /* One step for Undo from the first touch of a field to its end, however many colours a hand passes on the way. */
  function change(to, {typing, going} = {}) {
    const old = now; now = {...now, ...to};
    if (going) before ??= old; else { const from = before ?? old; before = null; if (!same(from, now)) { steps.push(from); if (steps.length > 50) steps.shift(); } }
    show(typing); if (!same(old, now)) wearing();
  }
  const both = value => { const [fill = '', rim = ''] = value.split(','); return {fill, rim}; };
  for (const kind of KINDS) {
    const [field, digits] = by(kind).querySelectorAll('input');
    field.addEventListener('input', () => change({[kind]: read(field.value)}, {going: true})); field.addEventListener('change', () => change({[kind]: read(field.value)}));
    digits.addEventListener('input', () => { const c = read(digits.value); digits.toggleAttribute('aria-invalid', false); if (c) change({[kind]: c}, {typing: digits, going: true}); });
    digits.addEventListener('change', () => { const c = read(digits.value); if (c) change({[kind]: c}); else { if (before) { now = before; before = null; show(digits); wearing(); } digits.setAttribute('aria-invalid', 'true'); by('advice').firstElementChild.textContent = 'A colour has six digits from 0 to 9 and A to F, as FFE500.'; } });
  }
  by('own').addEventListener('click', e => { const b = e.target.closest('.from button, #better'); if (b) { change({...both(b.value), invert: false, ...b.value ? {} : {width: 0}}); if (b.id) by('undo').focus(); } });
  by('swap').addEventListener('click', () => { const [fill, rim] = pair(); change({fill: rim, rim: fill}); });
  by('undo').addEventListener('click', () => { if (!steps.length) return; before = null; now = steps.pop(); show(); wearing(); });
  by('invert').addEventListener('change', e => change({invert: e.target.checked}));
  document.addEventListener('change', e => { if (e.target.name === 'width') change({width: +e.target.value}); if (e.target.name === 'set') { show(); offer(); } });
  return {
    choice, page: 'make', none: 'This is the look of the set itself.', back: () => (now.invert ? by('invert') : by('fill').querySelector('input')).focus(),     // the fields are off while the pointer inverts
    read(asked) {
      const ready = Object.hasOwn(facts.colours, asked.get('colour') ?? '') ? facts.colours[asked.get('colour')] : null, width = asked.get('width');      // from the start page
      const six = name => /^[0-9a-f]{6}$/i.test(asked.get(name) ?? '') ? '#' + asked.get(name).toUpperCase() : '';
      now = {fill: six('fill') || ready?.fill || '', rim: six('rim') || ready?.edge || '', width: /^[012]$/.test(width ?? '') ? +width : +(asked.get('edge') === 'bold' && !!ready), invert: asked.get('look') === 'invert'};
      show();
    },
    write(p) {
      for (const kind of KINDS) if (now[kind]) p.set(kind, now[kind].slice(1).toLowerCase());
      if (now.width) p.set('width', now.width);
      if (now.invert) p.set('look', 'invert');
    },
  };
})();
