/* The sheet of paper, on which each pointer for drawing does its work. What is drawn stands in this page alone: it is never sent,
   never stored and never written into the address. Everything counts in pixels of the sheet, whose corner is 0, 0. */
(() => {
  const sheet = $('sheet'), told = $('told'), undo = $('undo'), redo = $('redo'), anew = $('anew'), lip = $('lip'), lead = Object.assign(new Image(), {className: 'ghost', alt: '', hidden: true}), rim = Object.assign(document.createElement('div'), {className: 'rim', hidden: true});
  const side = sheet.width = sheet.height = Math.max(240, Math.min(480, Math.floor(sheet.parentElement.clientWidth) - 6));     // 3 pixels on each side are for its frame
  const paper = sheet.getContext('2d'), image = paper.createImageData(side, side), bytes = image.data, cells = new Uint32Array(bytes.buffer);
  const cell = rgb => new Uint32Array(Uint8Array.of(...rgb, 255).buffer)[0], WHITE = cell([255, 255, 255]), KEPT = 20;
  const REACH = {pencil: .99, brush: 6, eraser: 8};     // half of how wide each of them draws
  const steps = [], ahead = [], at = {x: side >> 1, y: side >> 1};
  let tool = 'pencil', ink = [27, 27, 27], line = null, finger = null, lent = null, seen = [0, 0], dressed = '', hovers = null;     // where a mouse stands over the sheet
  const tell = text => { told.textContent = text; };
  const show = () => paper.putImageData(image, 0, 0);
  const hex = rgb => '#' + rgb.map(v => v.toString(16).padStart(2, '0')).join('').toUpperCase();
  const inks = () => [...document.getElementsByName('ink')];
  function ready() {
    undo.setAttribute('aria-disabled', !steps.length); redo.setAttribute('aria-disabled', !ahead.length);
    anew.setAttribute('aria-disabled', !steps.length && !ahead.length && cells.every(c => c === WHITE));
  }
  /* What was on the sheet before is kept when something is different now. */
  function step(before) {
    if (cells.every((c, i) => c === before[i])) return false;
    if (steps.push(before) > KEPT) steps.shift();
    ahead.length = 0;
    ready();
    return true;
  }
  /* From one point to the next: each pixel by how far its middle is from the line between them. A soft line is mixed with what was
     there before it began, so where it crosses itself it gets no darker. */
  function mark(to) {
    const {before, much} = line, reach = REACH[tool], [px, py] = line.last ?? to, dx = to[0] - px, dy = to[1] - py, long = dx * dx + dy * dy;
    const from = v => Math.max(0, Math.floor(v - reach)), until = v => Math.min(side, Math.ceil(v + reach)), [r, g, b] = tool === 'eraser' ? [255, 255, 255] : ink;
    for (let y = from(Math.min(py, to[1])), bottom = until(Math.max(py, to[1])); y < bottom; y++) for (let x = from(Math.min(px, to[0])), right = until(Math.max(px, to[0])); x < right; x++) {
      const t = long ? Math.max(0, Math.min(1, ((x + .5 - px) * dx + (y + .5 - py) * dy) / long)) : 0, away = Math.hypot(x + .5 - px - t * dx, y + .5 - py - t * dy);
      const share = away > reach ? 0 : tool === 'brush' ? Math.min(1, (reach - away) / 3) : 1, i = y * side + x;
      if (share <= much[i]) continue;
      much[i] = share;
      [r, g, b].forEach((v, n) => { bytes[i * 4 + n] = Math.round(before[i * 4 + n] * (1 - share) + v * share); });
    }
    line.last = to;
    const [left, top] = [from(Math.min(px, to[0])), from(Math.min(py, to[1]))];
    paper.putImageData(image, 0, 0, left, top, until(Math.max(px, to[0])) - left, until(Math.max(py, to[1])) - top);     // only what can be different
  }
  /* 2, 12 and 16 pixels are even, so they lie around the corner that ends the pixel under the tip. */
  const middle = p => p.map(v => Math.floor(v) + 1);
  function begin(p) { if (lent) lent.used = true; const old = cells.slice(); line = {old, before: new Uint8ClampedArray(old.buffer), much: new Float32Array(side * side)}; mark(middle(p)); }
  function end() {
    if (!line) return;
    const {old} = line; line = null;
    if (step(old)) tell(tool === 'eraser' ? 'Rubbed out.' : 'A line is drawn.');
  }
  /* The hand that holds the sheet has it no more: what it does until it is lifted counts for nothing. */
  function loose() {
    end();
    if (finger === null) return;     // the keyboard goes on where it is
    if (sheet.hasPointerCapture(finger)) sheet.releasePointerCapture(finger);
    finger = null; gone();
  }
  function fill(first) {
    const old = cells[first], now = cell(ink), open = [first];
    if (old === now) return 0;
    let count = 0;
    while (open.length) {
      const i = open.pop();
      if (cells[i] !== old) continue;
      const row = i - i % side; let left = i, right = i;
      while (left > row && cells[left - 1] === old) left--;
      while (right < row + side - 1 && cells[right + 1] === old) right++;
      cells.fill(now, left, right + 1); count += right - left + 1;
      for (const next of [-side, side]) for (let n = left; n <= right; n++) if (cells[n + next] === old && (n === left || cells[n + next - 1] !== old)) open.push(n + next);
    }
    return count;
  }
  const DOES = {
    fill(i) { const count = fill(i); return count ? `${count} pixels are filled.` : 'This area has the ink already.'; },
    'color-picker'(i) { take([...bytes.subarray(i * 4, i * 4 + 3)]); return `The ink is now ${hex(ink)}.`; },
    rotate() { const old = cells.slice(); for (let y = 0; y < side; y++) for (let x = 0; x < side; x++) cells[x * side + side - 1 - y] = old[y * side + x]; return 'The sheet is turned by a quarter.'; },
    dot(i) { cells[i] = cell(ink); return `One pixel is set at ${i % side}, ${Math.floor(i / side)}.`; },
  };
  function press(p) {
    const [x, y] = p.map(Math.floor);
    if (x < 0 || y < 0 || x >= side || y >= side) return;
    if (lent) lent.used = true;
    if (tool === 'color-picker') { tell(DOES[tool](y * side + x)); return; }     // it reads, and changes nothing
    const before = cells.slice(), said = DOES[tool](y * side + x);
    step(before); show(); tell(said);
  }
  function take(rgb) {
    ink = rgb;
    const picked = $('picked'), same = inks().find(i => i !== picked && i.value === hex(rgb)) ?? picked;
    if (same === picked) { picked.value = hex(rgb); picked.closest('label').hidden = false; picked.nextElementSibling.style.setProperty('--f', hex(rgb)); }
    same.checked = true;
  }

  /* How wide the brush and the eraser are, as a thin ring around what they would cover. */
  function around(p) {
    const reach = REACH[tool], scale = sheet.clientWidth / side; rim.hidden = !(reach > 1); if (rim.hidden) return;
    if (!rim.isConnected) sheet.after(rim);
    const [x, y] = middle(p).map((v, i) => (v - reach) * scale + [sheet.offsetLeft, sheet.offsetTop][i] + 'px'); rim.style.width = rim.style.height = reach * 2 * scale + 'px'; rim.style.left = x; rim.style.top = y;
  }
  const gone = () => { lead.hidden = rim.hidden = true; };
  /* The pointer as a picture, for a finger and for the keyboard: [x, y] is the point that clicks. */
  function follow([x, y]) {
    seen = [x, y];
    if (!lead.isConnected) sheet.after(lead);
    const scale = sheet.clientWidth / side, [hx, hy] = point(tool);
    lead.hidden = false;
    if (dressed !== tool) { dressed = tool; lead.width = lead.height = state.size; put(lead, s => picture(tool, s)); }
    lead.style.left = sheet.offsetLeft + Math.floor(x * scale) - hx + 'px'; lead.style.top = sheet.offsetTop + Math.floor(y * scale) - hy + 'px';     // a finger is between two pixels, a pointer never
    around([x, y]);
  }
  /* The sheet stands on a whole pixel of the page wherever the text above it ends: Firefox and Safari give a mouse in whole pixels,
     and between two of them a line would come beside its tip. */
  const holder = sheet.parentElement, straight = () => {
    holder.style.translate = '';
    const b = sheet.getBoundingClientRect(), [x, y] = [b.left + scrollX, b.top + scrollY];
    holder.style.translate = `${Math.round(x) - x}px ${Math.round(y) - y}px`;
    if (!lead.hidden) follow(seen);     // a sheet of another width has the same point elsewhere
  };
  new ResizeObserver(straight).observe(document.body);
  const place = e => { const b = sheet.getBoundingClientRect(), [x, y] = tip(e); return [(x - b.left) * side / b.width, (y - b.top) * side / b.height]; };
  function down(e) {
    if (finger !== null || e.button || !e.isPrimary) return;
    end(); lead.hidden = true; around(place(e));
    finger = e.pointerId; sheet.setPointerCapture(finger);
    if (e.pointerType === 'touch') follow(place(e));
    if (tool in REACH) begin(place(e)); else if (e.pointerType !== 'touch') press(place(e));
  }
  sheet.addEventListener('pointerdown', down);
  /* The tip stands above a finger, so for the lowest lines the finger starts below the sheet. */
  lip.hidden = !('ontouchstart' in window || navigator.maxTouchPoints);
  lip.addEventListener('pointerdown', e => { if (e.pointerType === 'touch') down(e); });
  /* Heard on what holds the sheet and the strip: Safari tells the strip, where the finger began, and not the sheet that holds it. */
  holder.addEventListener('pointermove', e => {
    if (e.pointerId !== finger) { if (finger === null && e.target === sheet) { hovers = place(e); if (!line) { lead.hidden = true; around(hovers); } } return; }     // a line that the keyboard draws keeps its pointer
    if (e.pointerType === 'touch') follow(place(e)); else around(hovers = place(e));
    if (line) for (const one of e.getCoalescedEvents?.().length ? e.getCoalescedEvents() : [e]) mark(middle(place(one)));
  });
  for (const kind of ['pointerup', 'pointercancel']) holder.addEventListener(kind, e => {
    if (e.pointerId !== finger) return;
    finger = null; lead.hidden = true; if (e.pointerType === 'touch') rim.hidden = true;
    if (line) end(); else if (e.pointerType === 'touch' && kind === 'pointerup') press(place(e));     // a finger aims first and presses when it goes
  });
  /* A browser may take the hold away without lifting the pointer. What is let go outside is then never heard here, so the line ends now. */
  sheet.addEventListener('lostpointercapture', e => { if (e.pointerId === finger) { finger = null; end(); gone(); } });
  sheet.addEventListener('pointerleave', () => { hovers = null; if (finger === null && lead.hidden) rim.hidden = true; });

  sheet.addEventListener('keydown', e => {
    const far = e.shiftKey ? 1 : 8, way = {ArrowLeft: [-far, 0], ArrowRight: [far, 0], ArrowUp: [0, -far], ArrowDown: [0, far]}[e.key];
    const key = e.key.toLowerCase(), held = e.ctrlKey || e.metaKey, one = !held && !e.altKey && document.querySelector(`#tools [data-key="${CSS.escape(key)}"]`);
    if (held && (key === 'z' || key === 'y')) { e.preventDefault(); key === 'y' || e.shiftKey ? forth() : back(); return; }
    if (one) { e.preventDefault(); if (!e.repeat) { const from = tool; hold(one); lent = from === tool ? null : {key, from, used: false}; } return; }
    if (e.ctrlKey || e.metaKey || e.altKey || !way && e.key !== 'Enter' && e.key !== ' ') return;
    e.preventDefault();
    if (finger !== null) return;
    if (way) {
      at.x = Math.max(0, Math.min(side - 1, at.x + way[0])); at.y = Math.max(0, Math.min(side - 1, at.y + way[1]));
      if (line) mark(middle([at.x, at.y]));
      tell(`${at.x}, ${at.y}`);
    } else if (!e.repeat) {
      if (line) end(); else if (tool in REACH) { begin([at.x, at.y]); tell(`The ${name()} is down.`); } else press([at.x, at.y]);
    }
    follow([at.x, at.y]);
  });
  /* A letter takes its tool. When the tool did something while the letter was held, the one before comes back with the letter let go. */
  function hold(input) { const shown = !lead.hidden; input.checked = true; input.dispatchEvent(new Event('change', {bubbles: true})); if (shown) follow([at.x, at.y]); }
  sheet.addEventListener('keyup', e => {
    if (!lent || e.key.toLowerCase() !== lent.key) return;
    giveBack();
  });
  function giveBack() {
    const {from, used} = lent; lent = null;
    if (used) { const said = told.textContent; hold(document.querySelector(`#tools [value="${from}"]`)); tell(`${said} ${facts.said[tool][0]} again.`); }
  }
  const name = () => facts.said[tool][0].toLowerCase();
  sheet.addEventListener('focus', () => { if (sheet.matches(':focus-visible') && finger === null) follow([at.x, at.y]); });
  sheet.addEventListener('blur', () => { if (lent) giveBack(); if (finger === null) { end(); gone(); } });

  /* What is off does nothing at all, also not to a line that is being drawn. */
  function back() { if (!steps.length) return; loose(); ahead.push(cells.slice()); cells.set(steps.pop()); show(); ready(); tell('The last step is taken back.'); }
  function forth() { if (!ahead.length) return; loose(); if (!ahead.length) return; steps.push(cells.slice()); cells.set(ahead.pop()); show(); ready(); tell('The step is there again.'); }
  undo.addEventListener('click', back); redo.addEventListener('click', forth);
  anew.addEventListener('click', () => { if (anew.getAttribute('aria-disabled') === 'true') return; loose();
    const before = cells.slice(); cells.fill(WHITE); show();
    if (step(before)) tell('The sheet is empty. Undo brings the drawing back.'); else { steps.length = ahead.length = 0; ready(); tell('The sheet is empty, and nothing of it is kept.'); }
  });
  $('draw').addEventListener('change', e => {
    loose(); rim.hidden = true;
    if (e.target.name === 'tool') { tool = sheet.dataset.cursor = e.target.value; tell(facts.said[tool].join('. ')); }
    if (e.target.name === 'ink') ink = e.target.value.match(/\w\w/g).map(v => parseInt(v, 16));
    if (hovers && lead.hidden) around(hovers);     // a letter changes the tool under a mouse that stands still
  });
  document.addEventListener('worn', () => { dressed = ''; if (!lead.hidden) follow(seen); });
  // A browser that kept the choices of the visit before starts anew too. Chromium brings them back only after this, so they say themselves that they are not to be kept.
  for (const i of $('draw').querySelectorAll('input')) i.checked = i.defaultChecked;
  cells.fill(WHITE); show(); ready();
})();
