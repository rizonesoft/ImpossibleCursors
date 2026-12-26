/* The colours: chosen by mouse, keyboard and finger, seen in every pointer of the page, taken, failed and tried again.
   And the sizes that no browser takes as its pointer, as pictures on the page of each pointer. */
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {gunzipSync} from 'node:zlib';
const KEEPS = {'windows-11': ['wait', 'not-allowed'], mac: ['wait'], desktop: ['not-allowed']};     // signs that have no fill of the pointer
/* In the page: how many pixels of a picture have a colour. */
const count = async ([address, colour]) => {
  const image = new Image(); image.src = address; await image.decode();
  const c = Object.assign(document.createElement('canvas'), {width: image.naturalWidth, height: image.naturalHeight}).getContext('2d', {willReadFrequently: true});
  c.drawImage(image, 0, 0); const p = c.getImageData(0, 0, c.canvas.width, c.canvas.height).data, want = [1, 3, 5].map(i => parseInt(colour.slice(i, i + 2), 16)); let n = 0;
  for (let i = 0; i < p.length; i += 4) if (p[i + 3] > 250 && want.every((v, k) => Math.abs(p[i + k] - v) < 4)) n++;
  return n;
};
/* The pointers of a packed set for Linux: {name: how many of its pixels have the colour}, over all its sizes. */
const inside = (bytes, colour) => {
  const tar = gunzipSync(bytes), want = [5, 3, 1].map(i => parseInt(colour.slice(i, i + 2), 16)), found = {};
  for (let at = 0; tar[at];) {
    const name = tar.toString('latin1', at, at + 100).replace(/\0.*/s, ''), size = parseInt(tar.toString('latin1', at + 124, at + 135), 8), file = tar.subarray(at + 512, at + 512 + size); at += 512 + (size + 511 & ~511);
    if (!name.includes('/cursors/') || !size) continue;
    let n = 0;
    for (let k = 0; k < file.readUInt32LE(12); k++) {
      const head = file.readUInt32LE(16 + 12 * k + 8), end = head + 36 + 4 * file.readUInt32LE(head + 16) * file.readUInt32LE(head + 20);
      for (let i = head + 36; i < end; i += 4) if (file[i + 3] === 255 && want.every((v, c) => Math.abs(file[i + c] - v) < 4)) n++;
    }
    found[name.split('/').pop()] = n;
  }
  return found;
};
export async function colours({browser, engine, address, say}) {
  const context = await browser.newContext({viewport: {width: 1280, height: 1000}, acceptDownloads: true}), page = await context.newPage();
  page.on('pageerror', e => say(`${engine}, colours: ${e.message}`));
  await page.goto(address, {waitUntil: 'load'});
  const facts = await page.evaluate(() => JSON.parse(document.getElementById('facts').textContent)), LOOK = facts.colours;
  const label = (name, value, p = page) => p.locator(`#${name} label:has([name=${name}][value="${value}"])`);
  const told = (words, p = page) => p.waitForFunction(w => document.querySelector('#tint span').textContent.includes(w), words, {timeout: 90000}).then(() => true, async () => say(`${engine}: "${words}" does not come, but "${await p.textContent('#tint span')}"`));
  const cursor = (where, p = page) => p.evaluate(s => getComputedStyle(document.querySelector(s)).cursor, where);
  const picture = said => said.match(/url\("?(data:image\/png;base64,[^")]+)/)?.[1];
  const has = async (address, colour, p = page) => address ? p.evaluate(count, [address, LOOK[colour].fill]) : 0;
  const checked = () => page.evaluate(() => [document.querySelector('[name=colour]:checked').value, document.getElementById('bold').checked].join());
  /* Every pointer of the page is in the colour: its own, and the picture in each tile. */
  const everywhere = async (set, colour, why) => {
    const seen = await page.evaluate(() => [...document.querySelectorAll('.grid a')].map(a => [a.dataset.cursor, getComputedStyle(a).cursor, a.querySelector('img').currentSrc]));
    for (const [name, worn, tile] of seen) {
      const [a, b] = [await has(picture(worn), colour), tile.startsWith('data:') ? await has(tile, colour) : -1];
      if (KEEPS[set].includes(name) ? !picture(worn) || b < 0 : a < 8 || b < 8) say(`${engine}, ${why}: ${name} of ${set} has ${a} and ${b} pixels in ${colour}`);
    }
  };
  // Asked for, cancelled, asked for again with a part that does not come, and once more until it is here, each in one way to press.
  const taken = async (on, set, colour, press, why) => {
    let files = 0; on.on('download', () => files++);
    const kinds = on.locator('.takes article').nth(['windows-11', 'mac', 'desktop'].indexOf(set)), one = kinds.locator('.btn[aria-label^="For Linux"]:visible, .btn[aria-label^="Making it"]:visible'), says = kinds.locator('.got').nth(1);
    await on.waitForTimeout(400); const before = await on.evaluate(() => location.search);     // written once the choice rests
    // One part does not come before Cancel is pressed, so the set is still being made then, however slow this computer is.
    let go; const pressed = new Promise(ok => { go = ok; }); await on.route('**/*-96.bin*', async r => { await pressed; await r.abort().catch(() => {}); });
    await press(one); await says.locator('progress').waitFor();
    await on.evaluate(() => { window.waits = []; let was = performance.now(); new MutationObserver(l => { if (l.some(m => m.target.tagName === 'PROGRESS')) { const now = performance.now(); waits.push(now - was); was = now; } }).observe(document.querySelector('.takes'), {subtree: true, attributes: true, attributeFilter: ['value']}); });
    await on.waitForFunction(p => p.value > 0, await says.locator('progress').elementHandle(), {timeout: 60000}).catch(() => say(`${engine}, ${why}: nothing says how much is made`));
    const [shown, said, wide] = await says.evaluate(p => { const b = p.querySelector('progress'), n = p.querySelector('b'); return [n.textContent, b.getAttribute('aria-valuetext'), Math.abs(b.getBoundingClientRect().bottom - n.getBoundingClientRect().bottom)]; });
    if (!/^\d+ %$/.test(shown) || shown !== said || wide > 12) say(`${engine}, ${why}: beside the bar stands ${shown}, and it is read as ${said}, ${wide} px apart`);
    await press(says.getByRole('button', {name: 'Cancel'})); go(); await on.unroute('**/*-96.bin*');
    if (!(await says.textContent()).startsWith('Cancelled') || await one.getAttribute('aria-disabled') || await on.evaluate(() => location.search) !== before) say(`${engine}, ${why}: cancelled, the page says ${await says.textContent()}`);
    if (!await one.evaluate(b => b === document.activeElement)) say(`${engine}, ${why}: after Cancel the focus is lost`);
    await on.route('**/*-96.bin*', r => r.fulfill({status: 404})); await press(one); await says.filter({hasText: 'could not be made'}).waitFor({timeout: 90000}).catch(() => say(`${engine}, ${why}: a part that is missing is not told`));
    await on.unroute('**/*-96.bin*'); const [file] = await Promise.all([on.waitForEvent('download', {timeout: 240000}), press(one)]);
    await on.waitForTimeout(500);
    if (files !== 1 || file.suggestedFilename() !== facts.file.replace('SET', `${set}-${colour}-bold`).replace('KIND', 'linux.tar.gz')) say(`${engine}, ${why}: ${files} archives came, ${file.suggestedFilename()}`);
    const drawn = await on.evaluate(async s => Object.values((await (await fetch(`/parts/${s}.json`)).json()).drawings).map(d => d.css).sort().join(), set);
    const found = inside(await readFile(await file.path()), LOOK[colour].fill), keeps = KEEPS[set].map(n => facts.css?.[n] ?? n), plain = Object.entries(found).filter(([n, seen]) => seen < 100 && !keeps.includes(n));
    if (Object.keys(found).sort().join() !== drawn || plain.length) say(`${engine}, ${why}: of ${Object.keys(found).length} pointers in the archive these are not ${colour}: ${plain}`);
    const waits = await on.evaluate(() => window.waits); if (waits.length < 60 || Math.max(...waits.slice(1)) > 5000) say(`${engine}, ${why}: the bar moved ${waits.length} times and stood still for ${Math.round(Math.max(...waits.slice(1)))} ms`);
  };
  // By mouse, in each set, and the address keeps it: after a reload, and on the way back from the page of a pointer.
  for (const [set, colour] of [['windows-11', 'yellow'], ['mac', 'pink'], ['desktop', 'white']]) {
    await label('set', set).click(); await label('colour', colour).click(); await told(`${LOOK[colour].title} with a black edge`); await everywhere(set, colour, 'by mouse');
  }
  await page.waitForTimeout(400);
  if (!/set=desktop&colour=white/.test(page.url())) say(`${engine}: the address of a colour is ${page.url()}`);
  await page.reload({waitUntil: 'load'}); await told('White with a black edge'); await everywhere('desktop', 'white', 'after a reload');
  await page.locator('.grid a[data-cursor=arrow]').click(); await page.waitForLoadState('load');
  if (!(await page.textContent('header p:last-child')).includes('original look')) say(`${engine}: the page of a pointer does not say that it has the original look`);
  await page.locator('.trail a').first().click(); await page.waitForLoadState('load'); await told('White with a black edge');
  // One press leads back to the original.
  await label('colour', '').click();
  await page.waitForTimeout(400);
  if (!(await cursor('body')).includes('/png/desktop/32/arrow.png') || /colour/.test(page.url()) || !await page.locator('#bold').isDisabled()) say(`${engine}: one press does not lead back to the original`);
  // By keyboard: the next colour, and the bold edge, which begins at 48.
  await page.focus('[name=colour]:checked'); await page.keyboard.press('ArrowRight'); await told('Yellow with a black edge');
  await page.focus('#bold'); await page.keyboard.press('Space'); await told('begins at 48');
  const thin = await has(picture(await cursor('body')), 'yellow');
  await label('size', 96).click(); await told('Yellow with a bold black edge'); await everywhere('desktop', 'yellow', 'with a bold edge');
  const fat = await has(picture(await cursor('body')), 'yellow'); await page.click('.bold'); await told('Yellow with a black edge');
  if (!thin || !(fat < await has(picture(await cursor('body')), 'yellow'))) say(`${engine}: the bold edge at 96 px leaves no less of the fill`);
  await page.click('.bold'); await told('Yellow with a bold'); await page.waitForTimeout(400); if (!/colour=yellow&edge=bold/.test(page.url())) say(`${engine}: the address of a bold edge is ${page.url()}`);
  // Busy and working turn in their colour, and stand still for who asks for less motion.
  await label('size', 32).click(); await told('begins at 48');
  for (const name of ['wait', 'progress']) {
    const field = `.fields [data-cursor=${name}]`; await page.hover(field); const seen = new Set();
    for (let i = 0; i < 14; i++) { seen.add(picture(await cursor(field))); await page.waitForTimeout(60); }
    const film = await page.evaluate(n => atob(document.querySelector(`[data-shown=${n}]`).currentSrc.split(',')[1]).includes('acTL'), name);
    if (seen.size < 4 || !film) say(`${engine}: ${name} in a colour stands still: ${seen.size} pictures, ${film}`);
    for (const one of seen) if (await has(one, 'yellow') < 8) { say(`${engine}: a picture of ${name} is not in its colour`); break; }
  }
  await page.emulateMedia({reducedMotion: 'reduce'}); await page.waitForTimeout(200);
  const calm = await cursor('.fields [data-cursor=progress]'); await page.waitForTimeout(300);
  if (await cursor('.fields [data-cursor=progress]') !== calm || !picture(calm) || await page.evaluate(() => ['wait', 'progress'].some(n => atob(document.querySelector(`[data-shown=${n}]`).currentSrc.split(',')[1]).includes('acTL')))) say(`${engine}: with less motion a pointer in a colour moves`);
  await page.emulateMedia({reducedMotion: 'no-preference'});
  // The Linux set has none and says so. An unknown colour is the original.
  await label('set', 'linux').click(); await told('The Linux set keeps its own look');
  if (!(await cursor('body')).includes('/png/linux/32/arrow.png')) say(`${engine}: the Linux set is not worn as it is`);
  for (const odd of ['purple', 'toString', '%3Cb%3E']) {
    await page.goto(`${address}/?colour=${odd}&edge=bold`, {waitUntil: 'load'});
    if (await checked() !== ',false' || !(await cursor('body')).includes('/png/windows-11/32/arrow.png')) say(`${engine}: the unknown colour ${odd} is ${await checked()}`);
  }
  // A part that does not come, or comes cut off, is said in words, and the page is whole. Another try brings it.
  for (const [how, answer] of [['is missing', r => r.fulfill({status: 404})], ['is cut off', async r => { const a = await r.fetch(); await r.fulfill({response: a, body: (await a.body()).subarray(0, 900)}); }]]) {
    await page.goto(address, {waitUntil: 'load'}); await page.route('**/plain-32.bin*', answer);
    await label('colour', 'green').click(); await told('did not arrive');
    if (!(await cursor('body')).includes('/png/windows-11/32/arrow.png') || !await page.locator('#again').isVisible()) say(`${engine}: when a part ${how}, the page is not the original with a way to try again`);
    const taken = page.locator('.takes button:visible', {hasText: 'Pictures'}).first(); await taken.click();
    await page.locator('.got', {hasText: 'could not be made'}).waitFor({timeout: 60000}).catch(() => say(`${engine}: when a part ${how}, the archive says nothing`));
    if (await taken.getAttribute('aria-disabled')) say(`${engine}: when a part ${how}, the archive cannot be asked for again`);
    await page.unroute('**/plain-32.bin*'); await page.locator('#again').click(); await told('Green with a black edge'); await everywhere('windows-11', 'green', `after a part ${how}`);
  }
  // Taken: one archive for two presses, with its name, its size and its sum, and its pictures have the colour. Another choice drops one that is being made.
  let came = 0; page.on('download', () => came++);
  const card = page.locator('.takes article').nth(2), take = card.locator(':scope > button').nth(2), got = card.locator('.got').nth(2);
  await page.click('.bold'); await take.click(); await take.click({force: true});
  if (await take.getAttribute('aria-disabled') !== 'true' || !(await take.textContent()).startsWith('Making it')) say(`${engine}: a button does not say that its archive is being made`);
  await label('colour', 'orange').click();
  if (await take.getAttribute('aria-disabled') || await got.textContent()) say(`${engine}: another colour does not drop the archive that is being made`);
  await told('Orange'); const [file] = await Promise.all([page.waitForEvent('download', {timeout: 180000}), take.dblclick()]), bytes = await readFile(await file.path());
  const name = `${facts.file.replace('SET', 'desktop-orange-bold').replace('KIND', 'png.zip')}`, sum = createHash('sha256').update(bytes).digest('hex');
  await got.locator('code').waitFor(); await page.waitForTimeout(1500); const words = await got.textContent();
  if (came !== 1 || file.suggestedFilename() !== name || !words.includes(name) || !words.includes(sum) || !words.includes(`${(bytes.length / 1e6).toFixed(1)} MB`)) say(`${engine}: ${came} archives, ${file.suggestedFilename()}, and the page says ${words}`);
  for (const entry of ['32/arrow.png', '256/hand.png', '96/wait.07.png']) {
    const at = bytes.indexOf(entry), body = at < 0 ? Buffer.alloc(0) : bytes.subarray(at + entry.length, at + entry.length + bytes.readUInt32LE(at - 12));
    const n = body.length ? await has(`data:image/png;base64,${body.toString('base64')}`, 'orange') : 0; if (n < 60) say(`${engine}: ${entry} in the archive has ${n} orange pixels`);
  }
  // Two archives of one set at the same time: each says its own, and what was made before is still there.
  await Promise.all([page.waitForEvent('download', {predicate: d => d.suggestedFilename().endsWith('windows.zip'), timeout: 240000}), page.waitForEvent('download', {predicate: d => d.suggestedFilename().endsWith('linux.tar.gz'), timeout: 240000}), card.locator(':scope > button').nth(0).click().then(() => card.locator(':scope > button').nth(1).click())]);
  await page.waitForTimeout(300); const each = await card.locator('.got a').evaluateAll(l => l.map(a => a.download.replace(/.*-bold-/, '')));
  if (each.join() !== 'windows.zip,linux.tar.gz,png.zip') say(`${engine}: three archives of one set are shown as ${each}`);
  // An archive that nobody waits for is not read to its end.
  const reads = []; page.on('request', r => r.url().includes('/parts/') && reads.push(r.url()));
  await label('colour', 'green').click(); await told('Green'); reads.length = 0;
  for (const n of [0, 1, 2]) { await card.locator(':scope > button').nth(n).click(); await label('colour', n % 2 ? 'green' : 'pink').click(); }
  await page.waitForTimeout(1500); const then = reads.length; await page.waitForTimeout(2500);     // the size that was being read when the choice changed is the last one
  if (reads.length !== then || then > 30) say(`${engine}: archives that nobody waits for have read ${then} parts and go on to ${reads.length}`);
  if (await page.locator('.takes article', {hasText: 'Adwaita'}).locator('a[download]:visible').count() !== 3) say(`${engine}: the Linux set cannot be taken while a colour is chosen`);
  await taken(page, 'desktop', 'pink', async n => { await n.focus(); await page.keyboard.press('Enter'); }, 'by keyboard');
  const all = await page.locator('.takes article .btn:visible').evaluateAll(l => l.map(b => b.getAttribute('aria-label')));
  if (new Set(all).size !== 12 || all.some(n => !n)) say(`${engine}: the names of the buttons to take a set are ${all}`);
  await context.close();

  // A finger on a screen with two pixels to one: the picture of twice the size, bold there, and its point under the finger.
  const fine = await browser.newContext({viewport: {width: 390, height: 844}, deviceScaleFactor: 2, hasTouch: true}), phone = await fine.newPage();
  phone.on('pageerror', e => say(`${engine}, colours on a phone: ${e.message}`));
  await phone.goto(`${address}/?set=mac`, {waitUntil: 'load'}); await label('colour', 'pink', phone).tap(); await told('Pink with a black edge', phone); await phone.locator('.bold').tap(); await told('Pink with a bold', phone);
  const tip = await phone.evaluate(async () => {
    const link = document.querySelector('.window .link'); link.scrollIntoView({block: 'center'}); const b = link.getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2;
    document.getElementById('stage').dispatchEvent(new PointerEvent('pointermove', {pointerType: 'touch', pointerId: 9, isPrimary: true, clientX: x, clientY: y + 54, bubbles: true}));
    const g = document.querySelector('.ghost'); await g.decode(); const at = g.getBoundingClientRect(), facts = await (await fetch('/parts/mac.json')).json(), [hx, hy] = facts.drawings.hand.bold[facts.every.indexOf(64)];
    const image = new Image(); image.src = g.currentSrc; await image.decode();
    return {off: Math.hypot(at.left + hx / 2 - x, at.top + hy / 2 - y), wide: image.naturalWidth, src: g.currentSrc, over: document.documentElement.scrollWidth};
  });
  if (tip.off > .3 || tip.wide !== 64 || tip.over > 390 || await has(tip.src, 'pink', phone) < 60) say(`${engine}: under a finger the hand is off by ${tip.off}, ${tip.wide} px wide, on a page of ${tip.over}`);
  await taken(phone, 'mac', 'pink', (n, p) => n.tap(), 'by touch');
  await fine.close();
}

/* 192 and 256 on the page of a pointer. */
export async function large({browser, engine, address, say}) {
  for (const [width, height] of [[1280, 1000], [390, 844]]) {
    const context = await browser.newContext({viewport: {width, height}, reducedMotion: 'reduce'}), page = await context.newPage();
    for (const name of width === 390 ? ['wait'] : ['arrow', 'wait', 'crosshair']) {
      await page.goto(`${address}/cursors/${name}/`, {waitUntil: 'load'});
      if (await page.locator('.real').count() !== 6) say(`${engine}: ${name} has ${await page.locator('.real').count()} large pictures, not 6`);
      for (const [i, set] of ['windows-11', 'mac', 'desktop'].entries()) for (const [k, size] of [192, 256].entries()) {
        const one = page.locator('.real').nth(2 * i + k), line = one.locator('summary');
        const press = async () => { if ((k === 1) === (width === 1280)) {     // each size by mouse and by keyboard
           await line.focus(); await page.keyboard.press('Enter'); } else await line.click(); };
        await press(); await one.locator('img').evaluate(async m => { await m.decode(); });
        const seen = await one.evaluate(d => { const m = d.querySelector('img').getBoundingClientRect(), p = d.querySelector('i').getBoundingClientRect(); return [m.width, m.height, p.left - m.left, p.top - m.top, document.documentElement.scrollWidth, d.querySelector('p').textContent].map(v => typeof v === 'number' ? Math.round(v * 100) / 100 : v); });
        const point = await page.evaluate(async ([s, n, z]) => { const v = await (await fetch(`/parts/${s}.json`)).json(); return v.drawings[n].plain[v.every.indexOf(z)]; }, [set, name, size]);
        if (seen.slice(0, 5).join() !== [size, size, ...point, width].join() || !seen[5].includes('not your pointer')) say(`${engine}: ${size} of ${name} in ${set} at ${width}: ${seen}, not ${point}`);
        await one.locator('i').evaluate(n => { n.style.visibility = 'hidden'; });
        await one.locator('.zoom').scrollIntoViewIfNeeded();
        const at = await one.locator('.zoom').boundingBox();     // a browser puts a picture on whole pixels, and so does this look at it
        const shot = (await page.screenshot({clip: {x: Math.round(at.x), y: Math.round(at.y), width: size, height: size}})).toString('base64');
        const off = await page.evaluate(async ([shot, address, size]) => {
          const read = async src => { const m = new Image(); m.src = src; await m.decode(); const c = Object.assign(document.createElement('canvas'), {width: size, height: size}).getContext('2d'); c.fillStyle = '#f3f3f3'; c.fillRect(0, 0, size, size); c.drawImage(m, 0, 0); return [m.naturalWidth, c.getImageData(0, 0, size, size).data]; };
          const [wide, a] = await read(`data:image/png;base64,${shot}`), [, b] = await read(address); let n = 0; for (let i = 0; i < a.length; i++) if (Math.abs(a[i] - b[i]) > 6) n++; return [wide, n].join();
        }, [shot, `/png/${set}/${size}/${name}.png`, size]);
        if (off !== `${size},0`) say(`${engine}: ${size} of ${name} in ${set} is not shown pixel by pixel: ${off}`);
        await press(); if (await one.locator('img').isVisible()) say(`${engine}: ${size} of ${name} in ${set} does not close`);
      }
    }
    await context.close();
  }
}
