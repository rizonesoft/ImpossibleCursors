/* What only this website does: the page wears the chosen set, the desktop reacts, and each hot spot is the one of the file. */
import {join} from 'node:path';
import {draw} from './draw.mjs';
import {colours, large} from './colours.mjs';
import {make} from './make.mjs';
/* In the page: what it really wears for each pointer, against the header of the file for Windows. On a screen
   with two pixels to one the file's picture of twice the size counts, or the next larger one, where there is one, in pixels of the page. Of one
   that moves the first picture of its ANI counts: that all have the same point is proven by the build. Chromium cuts half a pixel off a point: what a browser
   does with one is asked first, and where it keeps the half the point has to be exact. */
async function hotspots([density, size]) {
  const facts = JSON.parse(document.getElementById('facts').textContent), wrong = [];
  const probe = document.createElement('i'); document.getElementById('stage').append(probe);
  probe.style.cursor = 'url(/png/windows-11/32/arrow.png) 1.5 1.5, auto';
  const halves = /\) 1\.5 1\.5,/.test(getComputedStyle(probe).cursor); probe.style.cursor = '';
  const kept = window.heads ??= {}, head = async (set, name) => {
    const moves = name in facts.frames[set], bytes = await (await fetch(`/windows/${set}/${name}.${moves ? 'ani' : 'cur'}`)).arrayBuffer(), file = {};
    const v = new DataView(bytes, moves ? new TextDecoder('latin1').decode(bytes.slice(0, 4096)).indexOf('icon') + 8 : 0);
    for (let i = 0; i < v.getUint16(4, true); i++) { const at = 6 + 16 * i; file[v.getUint8(at) || 256] = [v.getUint16(at + 4, true), v.getUint16(at + 6, true)]; }
    return file;
  };
  for (const set of facts.sets.filter(s => facts.sizes[s].includes(size))) {
    document.querySelector(`[name=set][value="${set}"]`).click();
    document.querySelector(`[name=size][value="${size}"]`).click();
    for (const name of Object.keys(facts.css).filter(n => n in facts.spots[set])) {
      const file = kept[`${set}/${name}`] ??= await head(set, name);
      if (facts.sizes[set].some((s, n) => String(file[s]) !== String(facts.spots[set][name][n]))) wrong.push(`${set}/${name}: the page and the file differ`);
      probe.dataset.cursor = name;
      const larger = density === 2 && facts.sizes[set].find(s => s >= size * 2), want = larger ? file[larger].map(n => n * size / larger) : file[size];
      const said = getComputedStyle(probe).cursor, worn = said.match(/\)\s+([\d.]+)\s+([\d.]+),/)?.slice(1).map(Number);
      if (larger && !said.includes(`/${larger}/${name}`)) wrong.push(`${set}/${name}: the picture of ${larger} is not worn`);
      if (!worn || worn.some((n, i) => Math.abs(n - want[i]) > .01 && (halves || n !== Math.floor(want[i])))) wrong.push(`${set}/${name} wears ${worn}, not ${want}`);
    }
  }
  probe.remove(); document.querySelector(`[name=set][value="${facts.sets[0]}"]`).click();
  return wrong;
}

export default async function ({browser, engine, address, say, folder, shots}) {
  const context = await browser.newContext({viewport: {width: 1280, height: 1000}}), page = await context.newPage();
  page.on('pageerror', e => say(`${engine}: ${e.message}`));
  await page.goto(address, {waitUntil: 'load'});
  const worn = selector => page.evaluate(s => getComputedStyle(document.querySelector(s)).cursor, selector);
  const wants = async (selector, part, why) => { const got = await worn(selector); if (!got.includes(part)) say(`${engine}: ${why}: ${selector} has ${got.slice(0, 120)}`); };
  await wants('body', '/png/windows-11/32/arrow.png', 'the page does not wear the set');
  await wants('.grid a[data-cursor=text]', '/png/windows-11/32/text.png', 'a tile does not wear its pointer');
  await wants('a.btn', '/png/windows-11/32/hand.png', 'a link has no hand');
  await wants('.title', '/png/windows-11/32/move.png', 'the title of the window');
  await wants('.window th i', '/png/windows-11/32/col-resize.png', 'the line of a column');
  await page.click('#set label:has([value=mac])'); await page.click('#size label:has([value="64"])');
  await wants('body', '/png/mac/64/arrow.png', 'the set or size does not change');
  await page.waitForTimeout(400);     // the address is written once the choice rests
  if (!/set=mac/.test(page.url()) || !/size=64/.test(page.url())) say(`${engine}: the address does not keep the choice`);
  const loaded = await page.evaluate(async () => { const img = new Image(); img.src = '/png/mac/64/arrow.png'; await img.decode(); return img.naturalWidth; });
  if (loaded !== 64) say(`${engine}: the picture of 64 is ${loaded}`);
  // The window: its edge and its title.
  await page.locator('#stage').scrollIntoViewIfNeeded();
  const box = () => page.evaluate(() => { const b = document.getElementById('window').getBoundingClientRect(); return [b.left, b.top, b.width, b.height].map(Math.round); });
  const drag = async (from, dx, dy) => { await page.mouse.move(...from); await page.mouse.down(); await page.mouse.move(from[0] + dx / 2, from[1] + dy / 2); await page.mouse.move(from[0] + dx, from[1] + dy); await page.mouse.up(); };
  const a = await box(); await drag([a[0] + a[2], a[1] + 200], 60, 0);
  const b = await box(); if (Math.abs(b[2] - a[2] - 60) > 2) say(`${engine}: the edge moves the width from ${a[2]} to ${b[2]}`);
  await drag([b[0] + 100, b[1] + 20], 40, 30);
  const c = await box(); if (Math.abs(c[0] - b[0] - 40) > 2 || c[2] !== b[2]) say(`${engine}: the title does not move the window`);
  // The letter over a folder says copy, over the locked bin no-drop, and goes back.
  const middle = async s => { const r = await page.locator(s).boundingBox(); return [r.x + r.width / 2, r.y + r.height / 2]; };
  const start = await middle('#file');
  for (const [drop, title] of [['copy', 'Copy'], ['alias', 'Shortcut'], ['no-drop', 'Not here']]) {
    const to = await middle(`[data-drop=${drop}]`);
    await page.mouse.move(...start); await page.mouse.down(); await page.mouse.move(start[0] + 8, start[1] + 12);
    if (await page.locator('#stage.holding').count() !== 1) say(`${engine}: no closed hand while it is held`);
    await page.mouse.move(...to);
    if (await page.textContent('#now b') !== title) say(`${engine}: over ${drop} it says ${await page.textContent('#now b')}`);
    if (shots && engine === 'chromium' && drop === 'copy') await page.screenshot({path: join(shots, 'drag.png')});
    await page.mouse.up();
  }
  const back = await middle('#file'); if (Math.hypot(back[0] - start[0], back[1] - start[1]) > 2) say(`${engine}: the letter does not go back`);
  // Let go outside a folder, also outside the desktop, it goes back too.
  for (const to of [[start[0] + 420, start[1] + 330], [start[0], 2]]) {
    await page.mouse.move(...start); await page.mouse.down(); await page.mouse.move(start[0] + 8, start[1] + 12); await page.mouse.move(...to); await page.mouse.up();
    const now = await middle('#file'); if (Math.hypot(now[0] - start[0], now[1] - start[1]) > 2) say(`${engine}: let go at ${to}, the letter stays there`);
  }
  // A folder behind the window takes nothing.
  await page.evaluate(() => { document.getElementById('window').style.left = '100px'; });
  const behind = await middle('[data-drop=copy]'); await page.mouse.move(...start); await page.mouse.down(); await page.mouse.move(start[0] + 8, start[1] + 12); await page.mouse.move(behind[0] + 30, behind[1] + 30);
  if (await page.locator('.drop.over').count()) say(`${engine}: a folder behind the window takes the letter`);
  await page.mouse.up(); if (await page.textContent('#done') === 'A copy is in the folder.') say(`${engine}: a letter let go over the window lands in the folder behind it`);
  await page.evaluate(() => { document.getElementById('window').removeAttribute('style'); });
  // The same without a mouse, and it is said aloud.
  await page.focus('#file'); await page.keyboard.press('Enter');
  if (await page.textContent('#done') !== 'A copy is in the folder.') say(`${engine}: Enter on the letter says ${await page.textContent('#done')}`);
  await page.click('#file');
  if (await page.textContent('#done') !== 'A shortcut is in the folder.') say(`${engine}: a click on the letter says ${await page.textContent('#done')}`);
  const shown = () => page.evaluate(() => document.querySelector('[data-shown=wait]').getAttribute('src'));
  const runs = await shown(); await page.click('#rest');
  if (!runs.startsWith('/moving/') || (await shown()).startsWith('/moving/')) say(`${engine}: the busy pointers do not hold still: ${runs}, ${await shown()}`);
  await page.click('#rest'); await page.emulateMedia({reducedMotion: 'reduce'});
  if (!await page.waitForFunction(() => !document.querySelector('[data-shown=wait]').getAttribute('src').startsWith('/moving/'), null, {timeout: 5000}).catch(() => null)) say(`${engine}: less motion asked for on the open page changes nothing`);
  await page.emulateMedia({reducedMotion: 'no-preference'}); await page.waitForTimeout(60);
  const still = await box(); await page.focus('#title'); await page.keyboard.press('ArrowRight'); await page.keyboard.press('Shift+ArrowDown');
  const moved = await box(); if (Math.abs(moved[0] - still[0] - 16) > 2 || Math.abs(moved[3] - still[3] - 16) > 2) say(`${engine}: the arrow keys change the window from ${still} to ${moved}`);
  await page.focus('#zoom'); await page.keyboard.press('Enter');
  if (await page.getAttribute('#zoom', 'aria-pressed') !== 'true') say(`${engine}: Enter does not zoom`);
  // A busy pointer turns.
  await page.locator('.fields [data-cursor=wait]').hover();
  const seen = new Set(); for (let i = 0; i < 12; i++) { seen.add(await page.evaluate(() => document.querySelector('.fields [data-cursor=wait]').style.cursor)); await page.waitForTimeout(70); }
  if (seen.size < 4) say(`${engine}: the busy pointer stands still`);
  // Who asks for less motion sees none, here and on the page of a pointer.
  await page.emulateMedia({reducedMotion: 'reduce'}); await page.waitForTimeout(120);
  const held = await worn('.fields [data-cursor=wait]'); await page.waitForTimeout(400);
  if (await worn('.fields [data-cursor=wait]') !== held) say(`${engine}: the busy pointer turns although less motion is asked for`);
  const calm = await context.newPage(); await calm.emulateMedia({reducedMotion: 'reduce'}); await calm.goto(address + '/cursors/wait/', {waitUntil: 'load'});
  const turning = await calm.evaluate(() => [...document.images].map(i => i.currentSrc).filter(s => s.includes('/moving/')));
  if (turning.length) say(`${engine}: ${turning[0]} moves although less motion is asked for`);
  await calm.close(); await page.emulateMedia({reducedMotion: 'no-preference'});
  // The hot spot in the CUR file is the one the page uses.
  for (const size of [24, 32, 40, 48, 64, 96, 128]) {
    const spots = await page.evaluate(hotspots, [1, size]);
    if (spots.length) say(`${engine}: other hot spots at ${size} in ${spots.slice(0, 4).join(', ')}`);
  }
  const counts = await page.evaluate(() => { const f = JSON.parse(document.getElementById('facts').textContent); return [...f.sets.map(s => f.sizes[s].length), Object.keys(f.css).length].join(); });
  if (counts !== '9,9,9,5,32') say(`${engine}: the sizes of each set and the pointers are ${counts}, not 9,9,9,5,32`);
  // Every set is worn at every size, and an address that somebody sends on shows what the sender saw.
  const {sets, sizes, worn: most} = await page.evaluate(() => JSON.parse(document.getElementById('facts').textContent));
  for (const set of sets) for (const size of sizes[set].filter(s => s <= most)) {
    await page.click(`#set label:has([value="${set}"])`); await page.click(`#size label:has([value="${size}"])`);
    await wants('body', `/png/${set}/${size}/arrow.png`, 'this set is not worn at this size');
    const tiles = await page.evaluate(s => [...document.querySelectorAll('.grid:not([hidden]) [data-shown]')].filter(i => { const b = i.getBoundingClientRect(), t = i.closest('a').getBoundingClientRect(); return b.width !== s || b.height !== s || b.left < t.left || b.right > t.right; }).map(i => i.dataset.shown), size);
    if (tiles.length) say(`${engine}: the tiles of ${set} do not show ${size} pixels as ${size}: ${tiles.slice(0, 4)}`);
  }
  // An arrow key that is held: no browser is asked for more new addresses than it takes, and the last one is right.
  const many = await page.evaluate(async () => {
    const real = history.replaceState, sizes = [...document.querySelectorAll('[name=size]')].filter(i => i.checkVisibility() || i.closest('label').checkVisibility()); let n = 0;
    history.replaceState = function (...all) { n++; return real.apply(this, all); };
    for (let i = 0; i < 130; i++) { sizes[i % 2].click(); await new Promise(go => setTimeout(go, 15)); }
    await new Promise(go => setTimeout(go, 600)); history.replaceState = real;
    return [n, document.querySelector('[name=size]:checked').value, new URLSearchParams(location.search).get('size') ?? '32'];
  });
  if (many[0] > 40 || many[0] < 1 || many[1] !== many[2]) say(`${engine}: 130 quick choices of a size write ${many[0]} addresses and end at ${many[1]}, and the address says ${many[2]}`);
  // The keyboard takes the next size and no other than those of the set. A set without it takes the nearest one, everywhere alike.
  // The address is written once the choice rests: what is read is the state after that, and a wrong address is read after 3 seconds.
  const rests = () => page.waitForFunction(() => { const p = new URLSearchParams(location.search), on = n => document.querySelector(`[name=${n}]:checked`).value; return (p.get('size') ?? '32') === on('size') && (p.get('set') ?? 'windows-11') === on('set'); }, null, {timeout: 3000}).catch(() => {});
  const shows = async () => (await rests(), page.evaluate(() => [document.querySelector('[name=set]:checked').value, document.querySelector('[name=size]:checked').value, new URLSearchParams(location.search).get('size'), document.querySelector('[data-shown=arrow]').getAttribute('src'), [...document.querySelectorAll('#size label')].filter(l => l.checkVisibility()).length].join(' ')));
  for (const set of sets) {
    const every = sizes[set].filter(s => s <= most);
    await page.click(`#set label:has([value="${set}"])`); await page.click(`#size label:has([value="${every[0]}"])`); await page.focus('[name=size]:checked');
    // To the last one and back. What the key does beyond the ends is the browser's: Safari stays, the others go round.
    for (const [key, size] of [...every.slice(1).map(s => ['ArrowRight', s]), ...every.slice(0, -1).reverse().map(s => ['ArrowLeft', s])]) {
      await page.keyboard.press(key);
      const now = await shows(), want = `${set} ${size} ${size === 32 ? '' : size} /png/${set}/${size}/arrow.png ${every.length}`;
      if (now !== want) say(`${engine}: ${key} ends at ${now}, not at ${want}`);
    }
  }
  // The set too is chosen with the keyboard, and it comes whole: its tiles, the page's own pointer and the address.
  await page.click('#set label:has([value="mac"])'); await page.click('#size label:has([value="32"])'); await page.focus('[name=set]:checked'); await page.keyboard.press('ArrowRight');
  if (await shows() !== 'desktop 32  /png/desktop/32/arrow.png 7' || new URL(page.url()).searchParams.get('set') !== 'desktop') say(`${engine}: from Mac the next set with the keyboard is ${await shows()} at ${page.url()}`);
  await page.reload({waitUntil: 'load'});
  for (const [where, name] of [['body', 'arrow'], ['a.btn', 'hand'], ['.grid a[data-cursor=text]', 'text'], ['.title', 'move']]) await wants(where, `/png/desktop/32/${name}.png`, 'the Desktop set after the page was loaded again');
  // Busy and working of each set stand still for who asks for less motion.
  await page.emulateMedia({reducedMotion: 'reduce'});
  for (const set of sets) for (const name of ['wait', 'progress']) {
    await page.click(`#set label:has([value="${set}"])`);
    const field = `.fields [data-cursor=${name}]`, picture = `/png/${set}/32/${name}.png`, first = picture.replace(".png", ".00.png"), seen = () => page.evaluate(([f, n]) => [getComputedStyle(document.querySelector(f)).cursor, document.querySelector(`[data-shown=${n}]`).currentSrc], [field, name]);
    await page.hover(field);     // only the pointer under the mouse ever moves
    if (!await page.waitForFunction(([n, end]) => document.querySelector(`[data-shown=${n}]`).currentSrc.endsWith(end), [name, picture], {timeout: 5000}).catch(() => null)) say(`${engine}: with less motion the tile of ${name} shows ${(await seen())[1]}, not ${picture}`);
    for (let i = 0; i < 3; i++) {
      const [cursor, tile] = await seen(); await page.waitForTimeout(70);
      if (!cursor.includes(first) || !tile.endsWith(picture)) { say(`${engine}: ${name} of ${set} moves although less motion is asked for, or is another set's: ${cursor.slice(0, 90)}, ${tile}`); break; }
    }
  }
  await page.emulateMedia({reducedMotion: 'no-preference'});
  for (const [had, near] of [[128, 96], [40, 48]]) {
    await page.click('#set label:has([value="mac"])'); await page.click(`#size label:has([value="${had}"])`); await page.click('#set label:has([value="linux"])');
    if (await shows() !== `linux ${near} ${near} /png/linux/${near}/arrow.png 5`) say(`${engine}: ${had} of the Mac set becomes ${await shows()} in the Linux set`);
    await wants('body', `/png/linux/${near}/arrow.png`, `the size nearest to ${had} is not worn`);
  }
  // A window that hangs over the edge comes back when the page gets narrow, and a small one still shows what has the focus.
  await page.evaluate(() => { document.getElementById('window').style.left = '700px'; });
  await page.setViewportSize({width: 390, height: 844});
  await page.waitForFunction(() => { const [s, w] = ['stage', 'window'].map(i => document.getElementById(i).getBoundingClientRect()); return w.width && w.left >= s.left && w.right <= s.right; }, null, {timeout: 5000}).catch(() => {});
  const [stage, small] = await page.evaluate(() => ['stage', 'window'].map(i => { const b = document.getElementById(i).getBoundingClientRect(); return [b.left, b.right]; }));
  if (small[0] < stage[0] || small[1] > stage[1]) say(`${engine}: on a narrow page the window stands at ${small}, the desktop at ${stage}`);
  await page.setViewportSize({width: 1280, height: 1000}); await page.waitForTimeout(150);
  await page.evaluate(() => { document.getElementById('window').style.height = '120px'; });
  await page.focus('#zoom');
  if (!await page.evaluate(() => { const z = document.getElementById('zoom').getBoundingClientRect(), b = document.getElementById('window').getBoundingClientRect(); return z.top < b.bottom - 8 && z.bottom > b.top + 8; })) say(`${engine}: the focus is on something that the small window hides`);
  // The keyboard hears what a mouse shows.
  await page.focus('.fields [data-cursor=crosshair]');
  if (await page.textContent('#now b') !== 'Crosshair') say(`${engine}: with the focus on Aim it says ${await page.textContent('#now b')}`);
  await page.keyboard.press('Enter');
  if (!(await page.textContent('#done')).startsWith('Crosshair. ')) say(`${engine}: Enter on Aim says ${await page.textContent('#done')}`);
  await page.focus('#title'); await page.keyboard.press('ArrowLeft');
  if (!/^The window is \d+ wide/.test(await page.textContent('#done'))) say(`${engine}: after a key the window says ${await page.textContent('#done')}`);
  await page.evaluate(() => { const b = document.getElementById('window'); b.style.left = '-400px'; b.style.width = '460px'; });
  await page.focus('#title'); for (let i = 0; i < 6; i++) await page.keyboard.press('Shift+ArrowLeft');
  const left = await page.evaluate(() => document.getElementById('window').getBoundingClientRect().right - document.getElementById('stage').getBoundingClientRect().left);
  if (left < 59) say(`${engine}: a window made small with the keyboard has ${left} pixels on the desktop`);
  // Pulled as wide as it goes, one of its edges can still be taken.
  for (const way of ['mouse', 'keyboard']) {
    await page.evaluate(() => { const s = document.getElementById('stage').clientWidth; Object.assign(document.getElementById('window').style, {left: '-40px', top: '44px', width: s - 60 + 'px', height: '300px', right: 'auto'}); });
    await page.locator('#stage').scrollIntoViewIfNeeded();
    if (way === 'mouse') { const w = await box(); await drag([w[0] + w[2] - 1, w[1] + 200], 140, 0); }     // not out of the page: there Firefox under test says 0
    else { await page.focus('#title'); for (let i = 0; i < 12; i++) await page.keyboard.press('Shift+ArrowRight'); }
    const [w, s] = await page.evaluate(() => ['window', 'stage'].map(i => { const b = document.getElementById(i).getBoundingClientRect(); return [b.left, b.right]; }));
    if (w[0] < s[0] && w[1] > s[1]) say(`${engine}: made wide with the ${way}, the window stands at ${w}, and the desktop at ${s}`);
    if (w[1] - w[0] < s[1] - s[0] - 20) say(`${engine}: the ${way} does not make the window as wide as the desktop: ${w}`);
  }
  await page.evaluate(() => { document.getElementById('window').removeAttribute('style'); });
  // On the smallest phones the letter and every folder stand whole on the desktop, and none on another.
  for (const width of [390, 360, 320]) {
    await page.setViewportSize({width, height: 844}); await page.waitForTimeout(100);
    const cut = await page.evaluate(() => { const s = document.getElementById('stage').getBoundingClientRect(), all = [...document.querySelectorAll('.thing')].map(n => n.getBoundingClientRect()).sort((a, b) => a.left - b.left); return all.length !== 4 || all.some((b, i) => b.left < s.left || b.right > s.right || i && b.left < all[i - 1].right); });
    if (cut) say(`${engine}: at ${width} pixels the letter and the folders do not fit on the desktop`);
    // Each set and each size that it has can be read and reached: the row of the sizes hides what is wider than it.
    for (const set of await page.evaluate(() => JSON.parse(document.getElementById('facts').textContent).sets)) {
      await page.check(`#set input[value=${set}]`, {force: true});
      const lost = await page.evaluate(() => [...document.querySelectorAll('.tool label:not([hidden])')].filter(l => { const box = l.closest('fieldset, .bold').getBoundingClientRect(), r = document.createRange(); r.selectNodeContents(l); const w = r.getBoundingClientRect(); return w.left < Math.max(0, box.left) || w.right > Math.min(innerWidth, box.right) || w.bottom > box.bottom; }).map(l => l.textContent.trim()));
      if (lost.length) say(`${engine}: at ${width} pixels these choices of ${set} are cut off: ${lost}`);
    }
  }
  await page.setViewportSize({width: 1280, height: 1000}); await page.waitForTimeout(150);
  // A pointer that moves stops when the mouse leaves its tile, also for the part below.
  await page.hover('.grid a[data-cursor=wait]'); await page.waitForTimeout(250); await page.hover('.takes h3');
  if (await page.evaluate(() => document.querySelector('.grid a[data-cursor=wait]').style.cursor)) say(`${engine}: a tile goes on moving after the mouse has left`);
  await page.goto(address + '/?set=desktop&size=96&on=dark', {waitUntil: 'load'});
  await wants('body', '/png/desktop/96/arrow.png', 'an address opened again');
  const chosen = await page.evaluate(() => [...document.querySelectorAll('.cursors input:checked')].filter(i => !i.closest('#draw')).map(i => i.value).concat(document.getElementById('all').dataset.ground).join());
  if (chosen !== 'desktop,96,,dark,dark') say(`${engine}: an address opened again shows ${chosen}`);
  // On the page of every pointer nothing is cut off at the side of its card, and every picture is there.
  const inner = await context.newPage();
  for (const name of await page.evaluate(() => Object.keys(JSON.parse(document.getElementById('facts').textContent).css))) {
    await inner.goto(`${address}/cursors/${name}/`, {waitUntil: 'load'});
    for (const width of [1280, 390]) {
      await inner.setViewportSize({width, height: 1000});
      const bad = await inner.evaluate(() => [...[...document.querySelectorAll('.three article')].filter(n => n.scrollWidth > n.clientWidth).map(n => n.querySelector('h2').textContent + ' is cut off'), ...[...document.images].filter(n => n.loading !== 'lazy' && !n.naturalWidth).map(n => n.src + ' is not there')]);
      if (bad.length) say(`${engine}: ${name} at ${width}: ${bad.slice(0, 3).join(', ')}`);
    }
  }
  await inner.close();
  // The window goes to a screen with two pixels to one: the picture and the point change with it, and back.
  if (engine === 'chromium') {
    await page.goto(address + '/?set=linux', {waitUntil: 'load'});
    const cdp = await context.newCDPSession(page), hand = [];
    for (const deviceScaleFactor of [2, 1]) { await cdp.send('Emulation.setDeviceMetricsOverride', {width: 1280, height: 1000, deviceScaleFactor, mobile: false}); await page.waitForTimeout(150); hand.push((await worn('a.btn')).replace(/^.*\) (\d+) (\d+),.*$/, '$1 $2')); }
    if (hand.join() !== '10 6,10 7') say(`${engine}: on a finer screen and back the Linux hand points at ${hand}`);
    await cdp.send('Emulation.clearDeviceMetricsOverride'); await page.goto(address + '/?set=desktop&size=96&on=dark', {waitUntil: 'load'});
  }
  // The way to install: the command is that of the set that is worn, and the keyboard reaches its button and copies it.
  for (const [width, height, light] of [[1280, 900, 'light'], [1280, 900, 'dark'], [390, 844, 'light'], [390, 844, 'dark']]) {
    const own = await browser.newContext({viewport: {width, height}, colorScheme: light}), at = await own.newPage();
    await at.goto(address + '/?set=mac', {waitUntil: 'load'}); await at.evaluate(() => Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {writeText: async t => { window.taken = t; }}}));
    const way = at.locator('#install'), line = `sh -c 's=\$(curl -fL https://cursors.impossibleos.co/install.sh) && sh -c "\$s\$(printf "\\nexit 1")" - \$0 || exit 1' `;
    if (await at.textContent('#way') !== line + 'mac' || await at.textContent('#way-set') !== 'Mac') say(`${engine}: at ${width} the command for Mac is ${await at.textContent('#way')}`);
    await at.locator('#set label:has([value=desktop])').click(); await way.locator('pre').focus(); await at.keyboard.press('Tab'); await at.keyboard.press('Enter');
    const said = await at.waitForFunction(() => document.querySelector('#install [data-said]')?.dataset.said, null, {timeout: 5000}).then(h => h.jsonValue(), () => 'nothing');
    if (said !== 'Copied' || await at.evaluate(() => window.taken) !== line + 'desktop' || !await at.locator('.sr[role=status]', {hasText: 'Copied'}).count()) say(`${engine}: at ${width} Enter on the button says ${said} and copies ${await at.evaluate(() => window.taken)}`);
    if (!await way.getByText('Double-click Install').isVisible() || await at.evaluate(() => document.documentElement.scrollWidth) > width) say(`${engine}: at ${width} the way to install is not there or is too wide`);
    // The way with the mouse names the set as Plasma does, also in a colour, and its link leads to the place that helps.
    const mouse = way.locator('#plasma'), named = () => at.textContent('#plasma-set');
    if (await named() !== 'Impossible Desktop' || !await mouse.getByText('Install from File…').isVisible() || /terminal|sh |\.sh/.test(await mouse.innerText())) say(`${engine}: at ${width} the way with the mouse says ${await mouse.innerText()}`);
    await at.goto(address + '/?set=mac&colour=yellow', {waitUntil: 'load'}); if (await named() !== 'Impossible Mac Yellow') say(`${engine}: in yellow the set for Plasma is called ${await named()}`);
    // Whoever takes another set than the one that is worn is told the name of what was taken, ready or made here.
    const other = at.locator('button:visible[aria-label*="For Linux"]', {has: at.locator('small')}).and(at.locator('[aria-label$=": Desktop"]')); await other.click(); if (await named() !== 'Impossible Desktop Yellow') say(`${engine}: after Desktop in yellow Plasma calls it ${await named()}`);
    await at.goto(address + '/?set=mac', {waitUntil: 'load'}); await at.evaluate(() => document.addEventListener('click', e => { if (e.target.closest('[data-take]')) e.preventDefault(); }));
    for (const [set, title] of [['desktop', 'Desktop'], ['linux', 'Linux']]) { await at.locator(`[data-take="${set}/linux.tar.gz"]`).click(); if (await named() !== `Impossible ${title}`) say(`${engine}: after the download of ${title} Plasma calls it ${await named()}`); }
    await at.goto(address + '/make/?set=mac&fill=7A2BE2&rim=FFFFFF&width=2', {waitUntil: 'load'}); if (await named() !== 'Impossible Mac 7A2BE2 FFFFFF 2') say(`${engine}: a set in an own colour is called ${await named()} for Plasma`);
    await at.goto(address + '/?set=mac&colour=yellow', {waitUntil: 'load'});
    if (shots && engine === 'chromium') await way.screenshot({path: join(shots, `install-${width}-${light}.png`)});
    await mouse.locator('a').click(); await at.waitForURL('**/docs/use/#**'); if (!await at.evaluate(() => document.querySelector(':target')?.textContent.includes('Plasma'))) say(`${engine}: at ${width} the help for Plasma leads to ${at.url()}`);
    await own.close();
  }
  for (const width of [1280, 390]) for (const colorScheme of ['light', 'dark']) {
  const without = await browser.newContext({javaScriptEnabled: false, viewport: {width, height: 844}, colorScheme}), dry = await without.newPage(); await dry.goto(address, {waitUntil: 'load'});
  if (!await dry.locator('#way').isVisible() || !(await dry.textContent('#way')).endsWith(' windows-11') || await dry.locator('#install button').isVisible()) say(`${engine}: at ${width} without the script the command is ${await dry.textContent('#way')}`);
  if ((await dry.locator('#install').boundingBox()).width > width || !await dry.getByText('Double-click Install').isVisible()) say(`${engine}: at ${width} without the script the way to install is too wide or not there`);
  // The way for Plasma is whole on both pages that have it, and nothing of it is cut off or drawn in the colour of its ground.
  for (const page of ['/', '/make/']) {
    await dry.goto(address + page, {waitUntil: 'load'});
    const way = dry.locator('#plasma'), all = await way.locator('h3,li,p,b,a,span').all(), seen = await Promise.all(all.map(async part => { const b = await part.boundingBox(); return await part.isVisible() && b && b.x >= 0 && b.x + b.width <= width; }));
    const words = await way.locator('b').allTextContents(), paint = await way.locator('li').first().evaluate(e => { let g = e; while (g && getComputedStyle(g).backgroundColor === 'rgba(0, 0, 0, 0)') g = g.parentElement; return [getComputedStyle(e).color, g && getComputedStyle(g).backgroundColor]; });
    if (all.length < 12 || seen.includes(false) || words.join() !== 'Colors & Themes,Pointers,Install from File…,Open,Apply,Apply,Remove pointer theme,Apply' || await dry.textContent('#plasma-set') !== 'Impossible Windows 11' || paint[0] === paint[1]) say(`${engine}: ${page} at ${width} ${colorScheme} without a script: of the way for Plasma ${seen.filter(Boolean).length} of ${all.length} parts are seen, its words are ${words}, in ${paint}`);
  }
  await without.close(); }
  // To the page of a pointer and back, and nothing that was chosen is lost. What a copy button did is seen.
  await page.click('.grid a[data-cursor=hand]'); await page.waitForURL('**/cursors/hand/**');
  for (const refused of [false, true]) {
    await page.evaluate(no => { Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {writeText: async t => { if (no) throw new Error('no'); window.taken = t; }}}); window.taken = window.said = null;
      new MutationObserver(l => l.forEach(m => { window.said = m.target.dataset.said ?? window.said; })).observe(document.querySelector('.snip'), {attributes: true, subtree: true, attributeFilter: ['data-said']}); }, refused);
    await page.locator('.snip button').first().click();
    const said = await page.waitForFunction(() => window.said, null, {timeout: 5000}).then(h => h.jsonValue(), () => 'nothing');
    const same = await page.evaluate(no => window.taken === (no ? null : document.querySelector('.snip pre').textContent), refused);
    if (said !== (refused ? 'Not copied: the browser refuses it' : 'Copied') || !same) say(`${engine}: a copy that is ${refused ? 'refused' : 'taken'} says ${said}, and the line is ${same ? 'right' : 'wrong'}`);
    await page.waitForFunction(() => !document.querySelector('.snip [data-said]'));
  }
  await page.click('.trail a'); await page.waitForURL(/#all$/);
  await wants('body', '/png/desktop/96/arrow.png', 'back from the page of a pointer');
  if (!await page.isChecked('[name=ground][value=dark]')) say(`${engine}: the ground is lost on the way to a pointer and back`);
  for (const way of ['.top .mark', '.top .links a:first-child']) {
    await page.click('.grid a[data-cursor=hand]'); await page.waitForURL('**/cursors/hand/**'); await page.click(way); await page.waitForSelector('#stage');
    await wants('body', '/png/desktop/96/arrow.png', `back from the page of a pointer through ${way}`);
  }
  await page.goto(address + '/?set=linux&size=128', {waitUntil: 'load'});
  await wants('body', '/png/linux/96/arrow.png', 'an address with a size that the set has not');
  await page.goto(address + '/?set=none&size=7&on=nothing', {waitUntil: 'load'});
  await wants('body', '/png/windows-11/32/arrow.png', 'an address with a choice that does not exist');
  await context.close();
  // On a screen with two pixels to one the picture of twice the size is worn.
  const fine = await browser.newContext({viewport: {width: 390, height: 844}, deviceScaleFactor: 2, hasTouch: true}), phone = await fine.newPage();
  await phone.goto(address, {waitUntil: 'load'});
  const twice = await phone.evaluate(() => getComputedStyle(document.body).cursor);
  if (!twice.includes('/64/arrow.png')) say(`${engine}: at two pixels to one the page wears ${twice.slice(0, 160)}`);
  for (const size of [24, 40, 48, 64, 96, 128, 32]) {
    const fineSpots = await phone.evaluate(hotspots, [2, size]);
    if (fineSpots.length) say(`${engine}: at two pixels to one, at ${size}, ${fineSpots.slice(0, 4).join(', ')}`);
  }
  // The tiles take the next drawn size at or above twice the chosen one, and the 256 for the 128.
  for (const [size, drawn] of [[24, 48], [40, 96], [48, 96], [64, 128], [96, 192], [128, 256], [32, 64]]) {
    await phone.locator(`#size label:has([value="${size}"])`).click(); await phone.waitForTimeout(60);
    const tile = await phone.evaluate(() => { const i = document.querySelector('[data-shown=arrow]'); return `${i.currentSrc} ${i.getBoundingClientRect().width}`; });
    if (!tile.endsWith(`/${drawn}/arrow.png ${size}`)) say(`${engine}: at two pixels to one a tile of ${size} shows ${tile}`);
  }
  // A finger has the pointer ahead of it, with its hot spot 54 pixels above the finger.
  const ahead = await phone.evaluate(() => {
    const stage = document.getElementById('stage'), s = stage.getBoundingClientRect(), [x, y] = [s.left + 60, s.bottom - 200];
    stage.dispatchEvent(new PointerEvent('pointermove', {pointerType: 'touch', isPrimary: true, clientX: x, clientY: y, bubbles: true}));
    const g = document.querySelector('.ghost'), at = g?.getBoundingClientRect(), facts = JSON.parse(document.getElementById('facts').textContent);
    const name = g?.src.match(/([a-z-]+)(\.\d+)?\.png$/)?.[1], [hx, hy] = name ? facts.spots['windows-11'][name][facts.sizes['windows-11'].indexOf(32)] : [0, 0];
    return g && !g.hidden ? [at.left + hx - x, at.top + hy - (y - 54)] : null;
  });
  if (!ahead || Math.hypot(...ahead) > 1.5) say(`${engine}: the pointer ahead of a finger is off by ${ahead}`);
  // Its point is what counts: over a folder it says so and drops there, a busy one turns, and with the finger it is gone.
  const finger = await phone.evaluate(async () => {
    const stage = document.getElementById('stage'), file = document.getElementById('file'), middle = n => { const b = n.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; };
    file.setPointerCapture = () => {}; stage.scrollIntoView();
    const send = (target, type, [clientX, clientY], pointerId = 7) => target.dispatchEvent(new PointerEvent(type, {pointerType: 'touch', pointerId, isPrimary: pointerId === 7, clientX, clientY, button: 0, bubbles: true}));
    const said = [], [x, y] = middle(document.querySelector('[data-drop=copy]')), ghost = () => document.querySelector('.ghost');
    send(file, 'pointerdown', middle(file)); send(file, 'pointermove', [x, y + 54]); said.push(document.querySelector('#now b').textContent);
    send(stage, 'pointerdown', [x + 90, y], 8); send(stage, 'pointermove', [x + 90, y], 8); send(stage, 'pointerup', [x + 90, y], 8);     // a second finger changes nothing, and a mouse neither
    stage.dispatchEvent(new PointerEvent('pointermove', {pointerType: 'mouse', pointerId: 1, isPrimary: true, clientX: x + 90, clientY: y, bubbles: true}));
    said.push(String(!ghost().hidden && file.classList.contains('held')));
    send(file, 'pointerup', [x, y + 54]); said.push(document.getElementById('done').textContent, String(ghost().hidden));
    const busy = document.querySelector('.fields [data-cursor=wait]'); busy.scrollIntoView({block: 'center'}); const [bx, by] = middle(busy);
    send(stage, 'pointermove', [bx, by + 54]); const seen = new Set();
    for (let i = 0; i < 12; i++) { seen.add(ghost().src); await new Promise(r => setTimeout(r, 70)); }
    said.push(String(seen.size > 3 && [...seen].every(s => s.includes('/wait.')))); send(stage, 'pointercancel', [bx, by + 54]); said.push(String(ghost().hidden));
    return said.join('|');
  });
  if (finger !== 'Copy|true|A copy is in the folder.|true|true|true') say(`${engine}: a finger gets ${finger}`);
  // A tap chooses the set while a finger stays on a link: the tip of the hand is where that finger points, before it moves again and after.
  await phone.locator('#set label:has([value=mac])').tap();
  const point = () => phone.evaluate(() => {
    const link = document.querySelector('.window .link'); link.scrollIntoView({block: 'center'}); const b = link.getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2;
    document.getElementById('stage').dispatchEvent(new PointerEvent('pointermove', {pointerType: 'touch', pointerId: 9, isPrimary: true, clientX: x, clientY: y + 54, bubbles: true}));
  });
  await point();
  for (const set of ['linux', 'desktop']) for (const moved of [false, true]) {
    if (moved) await point(); else await phone.locator(`#set label:has([value=${set}])`).tap();
    const tipped = await phone.evaluate(async set => {
      const g = document.querySelector('.ghost'), facts = JSON.parse(document.getElementById('facts').textContent), [hx, hy] = facts.spots[set].hand[facts.sizes[set].indexOf(64)];
      for (let i = 0; i < 100 && !(g.complete && g.currentSrc.endsWith(`/${set}/64/hand.png`)); i++) await new Promise(r => setTimeout(r, 20));
      const b = document.querySelector('.window .link').getBoundingClientRect(), at = g.getBoundingClientRect();
      return g.currentSrc.endsWith(`/${set}/64/hand.png`) ? [at.left + hx / 2 - b.left - b.width / 2, at.top + hy / 2 - b.top - b.height / 2] : g.currentSrc;
    }, set);
    if (typeof tipped === 'string' || Math.hypot(...tipped) > .3) say(`${engine}: at two pixels to one the fingertip of the hand of ${set} is off by ${tipped} ${moved ? 'after' : 'before'} the finger moves`);
  }
  // A real finger, where the browser lets a test have one: the letter goes to the locked bin and comes back.
  if (engine === 'chromium') {
    const at = await phone.evaluate(() => { document.getElementById('stage').scrollIntoView(); return ['file', 'bin'].map(k => { const b = (k === 'file' ? document.getElementById('file') : document.querySelector('[data-drop=no-drop]')).getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; }); });
    const cdp = await fine.newCDPSession(phone), touch = (type, p) => cdp.send('Input.dispatchTouchEvent', {type, touchPoints: p ? [{x: p[0], y: p[1]}] : []});
    await touch('touchStart', at[0]); for (let i = 1; i <= 6; i++) await touch('touchMove', [at[0][0] + (at[1][0] - at[0][0]) * i / 6, at[0][1] + (at[1][1] + 54 - at[0][1]) * i / 6]);
    await phone.waitForTimeout(150);     // the browser gives the page one move for each picture it draws
    const seen = await phone.evaluate(() => [document.querySelector('#now b').textContent, document.querySelector('.ghost').hidden].join());
    await touch('touchEnd'); const after = await phone.evaluate(() => [document.getElementById('done').textContent, document.querySelector('.ghost').hidden, document.getElementById('file').style.left].join());
    if (seen !== 'Not here,false' || after !== 'The bin is locked. The letter went back.,true,') say(`${engine}: a real finger over the bin sees ${seen}, and then ${after}`);
  }
  await fine.close();
  // Without scripts every set can still be taken.
  const plain = await browser.newContext({javaScriptEnabled: false}), bare = await plain.newPage();
  await bare.goto(address, {waitUntil: 'load'});
  if (await bare.locator('#rest').isVisible()) say(`${engine}: without scripts there is a button that does nothing`);
  const given = await bare.locator('.takes a[download]').all();
  if (given.length !== 3 * sets.length) say(`${engine}: without scripts there are ${given.length} downloads`);
  for (const a of given) if (!(await a.isVisible()) || !(await bare.request.head(address + await a.getAttribute('href'))).ok()) say(`${engine}: without scripts ${await a.getAttribute('href')} cannot be taken`);
  // The page of a pointer too: its files, its way back, and no button that needs a script.
  const all = [...new Set(await bare.locator('.grid a').evaluateAll(l => l.map(a => a.pathname)))];
  if (all.length !== 32) say(`${engine}: without scripts the front page leads to ${all.length} pointers`);
  for (const at of all) {
    await bare.goto(address + at, {waitUntil: 'load'});
    if (await bare.locator('main button:visible').count()) say(`${engine}: without scripts ${at} has a button that does nothing`);
    // Three times CUR or ANI and five sizes, and two drawings: Adwaita gives none. The seven for drawing are not in Adwaita.
    const drawn = /\/(pencil|brush|eraser|fill|color-picker|rotate|dot)\/$/.test(at);
    const files = await bare.locator('.get a[download]:visible').evaluateAll(l => l.map(a => a.getAttribute('href'))), gone = [];
    await Promise.all(files.map(async f => { if (!(await bare.request.head(address + f)).ok()) gone.push(f); }));
    if (files.length !== (drawn ? 33 : 39) || gone.length) say(`${engine}: without scripts ${at} has ${files.length} downloads, and these cannot be taken: ${gone}`);
  }
  await bare.click('.trail a'); if (new URL(bare.url()).pathname !== '/') say(`${engine}: without scripts the way back goes to ${bare.url()}`);
  await plain.close();
  await draw({browser, engine, address, say}); await make({browser, engine, address, say, folder}); await colours({browser, engine, address, say}); await large({browser, engine, address, say});
}
