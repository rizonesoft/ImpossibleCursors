/* /make/: a look of one's own by mouse, finger and keyboard. What is worn is compared with what site/make.js makes in Node, and
   that is compared with the drawings by tests/test_colours.py. Then the address, the way there and back, and what is taken. */
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {join} from 'node:path';
import {gunzipSync, inflateRawSync, inflateSync} from 'node:zlib';
const makeSet = createRequire(import.meta.url)('../../site/make.js');
const WAYS = [['mouse', 1280, 'light', 1], ['finger', 390, 'dark', 2], ['keyboard', 1280, 'dark', 2], ['keyboard', 390, 'light', 1]];
const LOOK = {fill: '#7A2BE2', edge: '#FFFFFF', wide: 2};
const pixels = async source => { const i = new Image(); i.src = source; await i.decode(); const c = Object.assign(document.createElement('canvas'), {width: i.naturalWidth, height: i.naturalHeight}).getContext('2d'); c.drawImage(i, 0, 0); return [...c.getImageData(0, 0, c.canvas.width, c.canvas.height).data]; };

/* The pixels of the lines of a PNG. site/make.js takes the filter that packs best, and every browser packs in its own way. */
function unfiltered(lines, size) {
  const row = size * 4, out = Buffer.alloc(row * size);
  for (let y = 0; y < size; y++) for (let x = 0, kind = lines[y * (row + 1)]; x < row; x++) {
    const left = x > 3 ? out[y * row + x - 4] : 0, up = y ? out[(y - 1) * row + x] : 0; if (kind > 2) throw new Error(`a filter ${kind}`);
    out[y * row + x] = lines[y * (row + 1) + 1 + x] + [0, left, up][kind];
  }
  return out;
}
const hash = data => createHash('sha256').update(data).digest('hex');
const PNG = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
/* What a picture shows, whoever packed it. */
function shows(data) {
  if (!data.subarray(0, 8).equals(PNG)) return hash(data);
  const parts = []; for (let at = 8; at < data.length; at += 12 + data.readUInt32BE(at)) if (data.toString('latin1', at + 4, at + 8) === 'IDAT') parts.push(data.subarray(at + 8, at + 8 + data.readUInt32BE(at)));
  return hash(unfiltered(inflateSync(Buffer.concat(parts)), data.readUInt32BE(16)));
}
/* {size: what it shows and its point} of a CUR. */
const cur = file => Object.fromEntries(Array.from({length: file.readUInt16LE(4)}, (_, i) => { const at = 6 + 16 * i, from = file.readUInt32LE(at + 12); return [file[at] || 256, [shows(file.subarray(from, from + file.readUInt32LE(at + 8))), file.readUInt16LE(at + 4), file.readUInt16LE(at + 6)].join()]; }));
/* The head, the times and the order of an ANI as they are, and each of its steps as a CUR. */
function ani(file) {
  const made = {steps: []};
  const walk = (at, end) => { while (at < end) { const tag = file.toString('latin1', at, at + 4), long = file.readUInt32LE(at + 4), body = at + 8; if (tag === 'LIST') walk(body + 4, body + long); else if (tag === 'icon') made.steps.push(cur(file.subarray(body, body + long))); else made[tag] = file.toString('hex', body, body + long); at = body + long + long % 2; } };
  walk(12, file.length); return made;
}
/* Whether two files of an archive say the same. How many of the largest sizes a moving pointer has depends on how well the browser
   packs them (ani() in site/make.js), so of those the sizes that both have are compared, and there have to be ten of them. */
function alike(name, one, other) {
  if (!one || !other) return false;
  if (name.endsWith('.png')) return shows(one) === shows(other);
  if (name.endsWith('.cur')) return JSON.stringify(cur(one)) === JSON.stringify(cur(other));
  if (!name.endsWith('.ani')) return one.equals(other);
  const {steps: a, ...head} = ani(one), {steps: b, ...top} = ani(other);
  return head.rate && head['seq '] && JSON.stringify(head) === JSON.stringify(top) && a.length === b.length && a.every((step, i) => { const both = Object.keys(step).filter(s => s in b[i]); return both.length > 9 && both.every(s => step[s] === b[i][s]); });
}
/* The files of a ZIP, and which of them have another sum than its list says, where it has one. */
function opened(bytes) {
  const files = {}, wrong = [];
  for (let at = 0; bytes.readUInt32LE(at) === 0x04034b50;) {
    const how = bytes.readUInt16LE(at + 8), long = bytes.readUInt32LE(at + 18), name = bytes.readUInt16LE(at + 26), body = at + 30 + name, data = bytes.subarray(body, body + long);
    files[bytes.toString('latin1', at + 30, body)] = how ? inflateRawSync(data) : data; at = body + long;
  }
  for (const [sum, name] of (files['files.sha256'] ?? '').toString().trim().split(/\r?\n/).filter(Boolean).map(l => l.split('  '))) if (hash(files[name] ?? '') !== sum) wrong.push(name);
  delete files['files.sha256'];     // it follows from the others, and an animation may differ in how it is packed
  return {wrong, files};
}
const others = (here, there) => [...new Set([...Object.keys(here), ...Object.keys(there)])].filter(n => !alike(n, here[n], there[n]));

export async function make({browser, engine, address, say, folder}) {
  const inNode = async set => { const given = JSON.parse(await readFile(join(folder, `parts/${set}.json`), 'utf8')); return makeSet(given, async path => new Uint8Array(await readFile(join(folder, 'parts', path)))); };
  const mac = await inNode('mac'), started = `${address}/make/`;
  for (const [way, width, colorScheme, deviceScaleFactor] of WAYS) {
    const context = await browser.newContext({viewport: {width, height: 1000}, colorScheme, deviceScaleFactor, hasTouch: way === 'finger', acceptDownloads: true}), page = await context.newPage();
    const wrong = text => say(`${engine}: /make/ by ${way} at ${width} ${colorScheme}: ${text}`);
    page.on('pageerror', e => wrong(e.message));
    const press = async what => { const n = page.locator(what); if (way === 'keyboard') { await n.focus(); await page.keyboard.press(await n.evaluate(e => e.type === 'radio' || e.type === 'checkbox') ? 'Space' : 'Enter'); } else if (way === 'finger') await n.tap({force: true}); else await n.click({force: true}); };
    const pick = async (name, value) => press(way === 'keyboard' ? `[name=${name}][value="${value}"]` : `label:has([name=${name}][value="${value}"])`);
    const write = async (kind, text) => { const n = page.locator(`#${kind} [type=text]`); if (way === 'keyboard') await n.focus(); else await press(`#${kind} [type=text]`); await n.press('ControlOrMeta+a'); await n.pressSequentially(text); await n.press('Tab'); };
    const told = (words, where = '#tint span') => page.waitForFunction(([w, s]) => document.querySelector(s).textContent.includes(w), [words, where], {timeout: 90000}).catch(async () => wrong(`"${words}" does not come, but "${await page.textContent(where)}"`));
    const worn = () => page.evaluate(() => getComputedStyle(document.body).cursor);
    const asked = () => page.evaluate(() => location.search);
    /* The pointer of the page is the arrow of the look, pixel by pixel, with its own point, and every tile has the look too. */
    const wears = async (look, size, why) => {
      const cursor = await worn(), pictures = [...cursor.matchAll(/url\("?(data:image\/png;base64,[^")]+)/g)].map(m => m[1]), sizes = deviceScaleFactor > 1 ? [size, size * 2] : [size];
      if (pictures.length !== sizes.length) return wrong(`${why}: it wears ${cursor.slice(0, 120)}`);
      for (const [i, s] of sizes.entries()) {
        const [want] = (await mac.pictures(look, s, ['arrow'])).arrow, got = await page.evaluate(pixels, pictures[i]); let off = got.length === want.length ? 0 : 1e6;
        for (let k = 0; k < want.length; k += 4) if (Math.abs(want[k + 3] - got[k + 3]) > 1 || want[k + 3] > 40 && [0, 1, 2].some(c => Math.abs(want[k + c] - got[k + c]) > 6)) off++;
        if (off) wrong(`${why}: ${off} pixels of the arrow at ${s} are others`);
      }
      const [x, y] = mac.point('arrow', sizes.at(-1), look.wide).map(n => n * size / sizes.at(-1)), at = cursor.match(/\)\s+([\d.]+)\s+([\d.]+),/)?.slice(1).map(Number) ?? [];
      if (at.length !== 2 || Math.abs(at[0] - x) > .51 || Math.abs(at[1] - y) > .51) wrong(`${why}: it clicks at ${at}, not at ${[x, y]}`);
      const tiles = await page.evaluate(() => [...document.querySelectorAll('.grid [data-shown]')].map(i => i.currentSrc.slice(0, 5))); const grounds = await page.evaluate(() => [...document.querySelectorAll('.grounds img')].filter(i => i.currentSrc.startsWith('data:') && i.width === +document.querySelector('[name=size]:checked').value || !i.offsetWidth).length); if (grounds !== 8) wrong(`${why}: ${grounds} of 8 pointers on the four grounds have the look`);
      const blent = await page.evaluate(() => [...document.querySelectorAll('.grid img,.grounds img,.ghost')].filter(i => getComputedStyle(i).mixBlendMode !== 'normal').length); if (blent) wrong(`${why}: ${blent} pictures are inverted, and nobody asked for it`);
      if (tiles.length !== 32 || tiles.some(t => t !== 'data:')) wrong(`${why}: ${tiles.filter(t => t === 'data:').length} of 32 tiles have the look`);
    };

    await page.goto(started, {waitUntil: 'load'}); await told('the look of the set itself');
    if (!(await worn()).includes('/png/windows-11/32/arrow.png') || await asked()) wrong(`it begins with ${(await worn()).slice(0, 90)} and ${await asked()}`);
    const over = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth); if (over > 0) wrong(`it is ${over} px too wide`);
    const starts = () => page.evaluate(() => [...document.querySelectorAll('.from [aria-pressed=true]')].map(b => b.textContent).join()); if (await starts() !== 'Original') wrong(`it starts from ${await starts()}`);
    await pick('set', 'mac'); await pick('size', 64); if (await starts() !== 'Original') wrong(`with Mac it starts from ${await starts()}`);
    // The page of a pointer leads back here, also when nothing was chosen.
    await page.locator('.grid a[data-cursor=hand]').click(); await page.waitForLoadState('load'); await page.locator('.trail a').first().click(); await page.waitForLoadState('load'); await told('the look of the set itself');
    await page.waitForTimeout(600); if (new URL(page.url()).pathname !== '/make/' || !(await asked()).startsWith('?set=mac&size=64') || (await asked()).includes('at=')) wrong(`from the page of a pointer it goes back to ${page.url()}`);
    // Black on Mac is a choice: there the hand itself is white.
    await press('.from button[value="#000000,#FFFFFF"]'); await told('Fill #000000'); if (await starts() !== 'Black') wrong(`black on Mac is shown as ${await starts()}`);
    const hand = await page.evaluate(pixels, await page.evaluate(() => document.querySelector('.grid [data-shown=hand]').src)), [dark] = (await mac.pictures({fill: '#000000', edge: '#FFFFFF', wide: 0}, 64, ['hand'])).hand;
    if (hand.length !== dark.length || dark.some((v, k) => k % 4 !== 3 && dark[k - k % 4 + 3] > 40 && Math.abs(v - hand[k]) > 6)) wrong('black on Mac has not made the hand black');
    if (way === 'mouse') {     // colours that a hand only passes are not made to the end
      const ends = await page.evaluate(async () => { const m = await maker('mac'), real = m.pictures, ends = []; m.pictures = (...a) => { const run = real(...a); run.then(() => ends.push('made'), e => ends.push(e.message)); return run; };
        const field = document.querySelector('#fill [type=color]'); for (const c of ['#101010', '#202020', '#303030']) { field.value = c; field.dispatchEvent(new Event('input')); await new Promise(go => setTimeout(go)); } field.dispatchEvent(new Event('change'));
        while (!ends.includes('made')) await new Promise(go => setTimeout(go, 50)); m.pictures = real; return ends.join(); });
      if (!ends.includes('not wanted any more') || !ends.endsWith('made')) wrong(`of three colours in a row were: ${ends}`);
      await press('#undo');
    }
    await press('.from button[value=""]'); await told('the look of the set itself');
    await write('fill', '#7a2be2'); await told('on some greys', '#advice span');
    const best = makeSet.nearest('#7A2BE2', '#FFFFFF'); if (!(await page.textContent('#better')).includes(`Use ${best.fill} with ${best.edge}`)) wrong(`it offers ${await page.textContent('#better')}, not ${JSON.stringify(best)}`);
    await press('#better'); await told('Easy to see', '#advice span'); await told(`Fill ${best.fill}`); await wears({...best, wide: 0}, 64, 'the nearest pair');
    await press('#undo'); await told('Fill #7A2BE2');
    await pick('width', 2); await told('extra bold edge #FFFFFF'); await wears(LOOK, 64, 'extra bold');
    await page.waitForTimeout(600); const mine = await asked(); if (mine !== `?set=mac&size=64${/&on=\w+/.exec(mine)?.[0] ?? ''}&fill=7a2be2&width=2`) wrong(`the address is ${mine}`);
    // Something that is no colour changes nothing, and says so.
    await write('rim', 'FFE5'); await told('six digits', '#advice span'); if (await page.locator('#rim [type=text]').getAttribute('aria-invalid') !== 'true' || await asked() !== mine) wrong('four digits are taken for a colour');
    await write('fill', '1234567'); await told('six digits', '#advice span'); await page.waitForTimeout(600); if (await asked() !== mine) wrong(`seven digits leave ${await asked()}`); await told('Fill #7A2BE2'); await wears(LOOK, 64, 'after seven digits');
    await write('fill', '7A2BE2'); await write('rim', 'FFFFFF');
    await press('#swap'); await told('Fill #FFFFFF, extra bold edge #7A2BE2'); await press('#undo'); await told('Fill #7A2BE2');
    // The same address in a browser that knows nothing, after a reload, and there and back again.
    const cursor = await worn(), fresh = await browser.newContext({viewport: {width, height: 1000}, deviceScaleFactor}), other = await fresh.newPage();
    await other.goto(started + mine, {waitUntil: 'load'}); if (!await other.waitForFunction(c => getComputedStyle(document.body).cursor === c, cursor, {timeout: 60000}).catch(() => null)) wrong('the same address shows another pointer in a fresh browser'); await fresh.close();
    await page.reload({waitUntil: 'load'}); await told('extra bold edge #FFFFFF'); await wears(LOOK, 64, 'after a reload');
    await page.locator('.grid a[data-cursor=hand]').click(); await page.waitForLoadState('load'); await page.locator('.trail a').first().click(); await page.waitForURL('**/make/?*');
    await told('extra bold edge #FFFFFF'); await wears(LOOK, 64, 'back from the page of a pointer'); await page.goBack({waitUntil: 'load'}); await page.goBack({waitUntil: 'load'}); await told('extra bold edge #FFFFFF');
    // A part that does not come is said and asked for again.
    await page.route('**/mac/extra-96.bin*', r => r.fulfill({status: 404})); await pick('size', 96); await told('did not arrive'); if (!(await worn()).includes('/png/mac/96/')) wrong('without the part it does not wear the original');
    await page.unroute('**/mac/extra-96.bin*'); await press('#again'); await told('extra bold edge #FFFFFF'); await pick('size', 64); await told('extra bold edge');
    // Inverted: the page keeps the pointer that a browser can draw, the desktop and the tiles show the other one, and only Windows gets it.
    await press(way === 'keyboard' ? '#invert' : 'label:has(#invert)'); await told('inverts what is behind it');
    if (!(await worn()).includes('/png/mac/64/arrow.png')) wrong(`inverted, the page wears ${(await worn()).slice(0, 90)}`);
    const blend = await page.evaluate(() => [getComputedStyle(document.querySelector('.grid img')).mixBlendMode, getComputedStyle(document.getElementById('stage')).cursor, ...[...document.querySelectorAll('.takes article:not([hidden]) > button')].map(b => b.getAttribute('aria-disabled'))].join());
    if (blend !== 'difference,none,,true,true') wrong(`inverted, the tiles, the desktop and the three buttons are ${blend}`);
    if (way === 'mouse') {
      await page.locator('#stage').scrollIntoViewIfNeeded(); const s = await page.locator('#stage').boundingBox(); await page.mouse.move(s.x + 60, s.y + 380); await page.mouse.move(s.x + 64, s.y + 384);
      const ghost = await page.evaluate(() => { const g = document.querySelector('.ghost'), b = g.getBoundingClientRect(), t = document.getElementById('stage').getBoundingClientRect(); return [g.hidden, getComputedStyle(g).mixBlendMode, b.left - t.left, b.top - t.top]; }), [x, y] = mac.point('arrow', 64, 2);
      if (ghost[0] || ghost[1] !== 'difference' || Math.abs(ghost[2] - 64 + x) > 1 || Math.abs(ghost[3] - 384 + y) > 1) wrong(`on the desktop the inverted arrow is ${ghost}`);
      await page.mouse.move(5, 5); await page.waitForTimeout(100); if (!await page.evaluate(() => document.querySelector('.ghost').hidden)) wrong('the inverted arrow stays on the desktop when the mouse has left');
    }
    if (deviceScaleFactor === 1) { await pick('size', 32); await told('its edges are hard'); await told('begins at 48'); await pick('size', 64); }
    await press('#undo'); await told('extra bold edge #FFFFFF'); await wears(LOOK, 64, 'after the inverted one');
    if (way === 'mouse') await taken();
    await press('.from button[value=""]'); await told('the look of the set itself'); if (!(await worn()).includes('/png/mac/64/arrow.png')) wrong('Original does not lead back');
    await context.close();

    /* What a visitor gets is what Node makes, file by file, for one press however often it is given. */
    async function taken() {
      let came = 0; page.on('download', () => came++);
      const card = page.locator('.takes article:not([hidden])'), get = async (n, end) => { const [file] = await Promise.all([page.waitForEvent('download', {predicate: d => d.suggestedFilename().endsWith(end), timeout: 240000}), card.locator(':scope > button').nth(n).dblclick()]); return [file.suggestedFilename(), await readFile(await file.path())]; };
      const names = {title: 'Mac, #7A2BE2 with an extra bold edge in #FFFFFF', id: 'mac-7a2be2-ffffff-2', theme: 'Mac 7A2BE2 FFFFFF 2', line: 'The Mac set in #7A2BE2 with an extra bold edge in #FFFFFF'};
      const [title, tar] = await get(1, 'linux.tar.gz'), want = gunzipSync(await mac.archive('linux.tar.gz', LOOK, names)); if (!title.includes('mac-7a2be2-ffffff-2') || !gunzipSync(tar).equals(want)) wrong(`${title} is not the archive that Node makes`);
      for (const [button, kind, least] of [[0, 'windows.zip', 28], [2, 'png.zip', 300]]) {
        const [, zip] = await get(button, kind), here = opened(zip), there = opened(Buffer.from(await mac.archive(kind, LOOK, names))), off = [...here.wrong, ...there.wrong, ...others(here.files, there.files)];
        if (off.length || Object.keys(here.files).length < least) wrong(`${off.length} of the ${Object.keys(here.files).length} files in ${kind} are others: ${off.slice(0, 5)}`);
        if (kind !== 'windows.zip') continue;
        // PLANTED: an installer with another word, a point one pixel off in the second step, another time, another picture. Each has to be found.
        const moves = Object.keys(here.files).find(n => n.endsWith('.ani')), still = Object.keys(here.files).find(n => n.endsWith('.cur')), second = f => f.indexOf('icon', f.indexOf('icon') + 4) + 8;
        for (const [name, change] of [['install.inf', f => { f[40] ^= 1; }], [moves, f => { f[second(f) + 10]++; }], [moves, f => { f[f.indexOf('rate') + 8]++; }], [still, f => { f[10]++; }], [still, f => { f.copy(f, 14, 30, 38); }]]) {
          const bent = Buffer.from(here.files[name]); change(bent); if (alike(name, bent, there.files[name])) wrong(`a changed ${name} is not found`);
        }
      }
      if (came !== 3) wrong(`three archives were asked for, and ${came} came`);
      // Another choice drops what is being made.
      await card.locator(':scope > button').nth(2).click(); await pick('width', 1); await page.waitForTimeout(300); if (await card.locator('.got').nth(2).textContent()) wrong('another width does not drop the archive that is being made');
      await press('#undo');
    }
  }
  // An address that anybody may have written: what is not a choice is not there, and no word of it is on the page.
  const context = await browser.newContext({viewport: {width: 1280, height: 1000}}), page = await context.newPage(); page.on('pageerror', e => say(`${engine}: /make/ with an odd address: ${e.message}`));
  for (const odd of ['fill=zzzzzz', 'fill=12345', 'fill=%23ffffff00', 'fill=%23ff0000', 'width=9', 'width=-1', 'width=2.0', 'set=linux', 'set=../mac', 'size=33', 'colour=constructor&edge=bold', 'look=turned', 'fill=<img src=x onerror=alert(1)>', `rim=${'9'.repeat(10000)}`, 'fill=__proto__&rim=__proto__']) {
    await page.goto(`${started}?${odd}`, {waitUntil: 'load'}); await page.waitForTimeout(100);
    const got = await page.evaluate(() => [getComputedStyle(document.body).cursor.includes('/png/windows-11/32/arrow.png'), document.querySelector('.from button').getAttribute('aria-pressed'), document.querySelectorAll('img[src=x]').length, document.querySelector('.takes article:not([hidden]) a').getAttribute('href')].join());
    if (got !== 'true,true,0,/download/windows-11-windows.zip') say(`${engine}: /make/?${odd.slice(0, 40)} shows ${got}`);
  }
  // From the start page a ready colour goes along, and the way back has the set and the size and no colour.
  await page.goto(`${address}/?set=desktop&size=48&colour=yellow&edge=bold`, {waitUntil: 'load'}); await page.click('#mine'); await page.waitForURL('**/make/?*');
  if (!await page.waitForFunction(() => document.querySelector('#tint span').textContent.startsWith('Fill #FFE500, bold edge #000000'), null, {timeout: 60000}).catch(() => null)) say(`${engine}: from the start page yellow does not go along: ${await page.textContent('#tint span')}`);
  await page.click('.back'); await page.waitForLoadState('load'); if (new URL(page.url()).pathname + new URL(page.url()).search !== '/?set=desktop&size=48') say(`${engine}: the way back from /make/ is ${page.url()}`);
  await context.close();
  const quiet = await browser.newContext({javaScriptEnabled: false}), dry = await quiet.newPage(); await dry.goto(started); if (!await dry.locator('noscript p').isVisible() || await dry.locator('#own').isVisible()) say(`${engine}: without a script /make/ does not say what is missing`); await quiet.close();
}
