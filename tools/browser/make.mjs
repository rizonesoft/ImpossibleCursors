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
/* The files of an archive for Windows, each PNG in them as its pixels. */
function opened(bytes) {
  const files = {}, wrong = [];
  for (let at = 0; bytes.readUInt32LE(at) === 0x04034b50;) {
    const how = bytes.readUInt16LE(at + 8), long = bytes.readUInt32LE(at + 18), name = bytes.readUInt16LE(at + 26), body = at + 30 + name, data = bytes.subarray(body, body + long);
    files[bytes.toString('latin1', at + 30, body)] = how ? inflateRawSync(data) : data; at = body + long;
  }
  const sums = files['files.sha256'].toString().trim().split(/\r?\n/).map(l => l.split('  '));
  for (const [sum, name] of sums) if (createHash('sha256').update(files[name] ?? '').digest('hex') !== sum) wrong.push(name);
  delete files['files.sha256'];
  const plain = file => { const all = []; for (let at = file.indexOf('IHDR'); at > 0; at = file.indexOf('IHDR', at + 4)) { const size = file.readUInt32BE(at + 4), data = at + 21; all.push([size, createHash('sha256').update(unfiltered(inflateSync(file.subarray(data + 8, data + 8 + file.readUInt32BE(data))), size)).digest('hex')].join()); } return all; };
  const points = file => { const all = [], from = file.toString('latin1', 0, 4) === 'RIFF' ? file.indexOf('icon') + 8 : 0; for (let i = 0; i < file.readUInt16LE(from + 4); i++) all.push(file.readUInt32LE(from + 6 + 16 * i + 4)); return all; };
  return {wrong, files: Object.fromEntries(Object.entries(files).map(([n, f]) => { if (!/\.(cur|ani)$/.test(n)) return [n, [f.toString('latin1')]]; const at = points(f); return [n, plain(f).map((p, i) => [p, at[i % at.length]].join())]; }))};
}

/* How many of the largest sizes a moving pointer has depends on how well the browser packs them (ani() in site/make.js), so only
   the sizes that both have are compared, and there have to be ten of them. */
function alike(some, others) {
  const sizes = list => new Set((list ?? []).map(l => l.split(',')[0])), both = [...sizes(some)].filter(s => sizes(others).has(s));
  return both.length > 9 || some?.length === others?.length ? (some ?? []).filter(l => both.includes(l.split(',')[0])) : [some?.length, 'pictures'];
}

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
      if (Math.abs(at[0] - x) > .51 || Math.abs(at[1] - y) > .51) wrong(`${why}: it clicks at ${at}, not at ${[x, y]}`);
      const tiles = await page.evaluate(() => [...document.querySelectorAll('.grid [data-shown]')].map(i => i.currentSrc.slice(0, 5))); const grounds = await page.evaluate(() => [...document.querySelectorAll('.grounds img')].filter(i => i.currentSrc.startsWith('data:') && i.width === +document.querySelector('[name=size]:checked').value || !i.offsetWidth).length); if (grounds !== 8) wrong(`${why}: ${grounds} of 8 pointers on the four grounds have the look`);
      const blent = await page.evaluate(() => [...document.querySelectorAll('.grid img,.grounds img,.ghost')].filter(i => getComputedStyle(i).mixBlendMode !== 'normal').length); if (blent) wrong(`${why}: ${blent} pictures are inverted, and nobody asked for it`);
      if (tiles.length !== 32 || tiles.some(t => t !== 'data:')) wrong(`${why}: ${tiles.filter(t => t === 'data:').length} of 32 tiles have the look`);
    };

    await page.goto(started, {waitUntil: 'load'}); await told('the look of the set itself');
    if (!(await worn()).includes('/png/windows-11/32/arrow.png') || await asked()) wrong(`it begins with ${(await worn()).slice(0, 90)} and ${await asked()}`);
    const over = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth); if (over > 0) wrong(`it is ${over} px too wide`);
    await pick('set', 'mac'); await pick('size', 64);
    await write('fill', '#7a2be2'); await told('on some greys', '#advice span');
    const best = makeSet.nearest('#7A2BE2', '#FFFFFF'); if (!(await page.textContent('#better')).includes(`Use ${best.fill} with ${best.edge}`)) wrong(`it offers ${await page.textContent('#better')}, not ${JSON.stringify(best)}`);
    await press('#better'); await told('Easy to see', '#advice span'); await told(`Fill ${best.fill}`); await wears({...best, wide: 0}, 64, 'the nearest pair');
    await press('#undo'); await told('Fill #7A2BE2');
    await pick('width', 2); await told('extra bold edge #FFFFFF'); await wears(LOOK, 64, 'extra bold');
    await page.waitForTimeout(600); const mine = await asked(); if (mine !== `?set=mac&size=64${/&on=\w+/.exec(mine)?.[0] ?? ''}&fill=7a2be2&width=2`) wrong(`the address is ${mine}`);
    // Something that is no colour changes nothing, and says so.
    await write('rim', 'FFE5'); await told('six digits', '#advice span'); if (await page.locator('#rim [type=text]').getAttribute('aria-invalid') !== 'true' || await asked() !== mine) wrong('four digits are taken for a colour');
    await write('rim', 'FFFFFF');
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
      const [, zip] = await get(0, 'windows.zip'), here = opened(zip), there = opened(Buffer.from(await mac.archive('windows.zip', LOOK, names)));
      const others = [...new Set([...Object.keys(here.files), ...Object.keys(there.files)])].filter(n => String(alike(here.files[n], there.files[n])) !== String(alike(there.files[n], here.files[n])) || !n.endsWith('.ani') && here.files[n]?.length !== there.files[n]?.length); if (here.wrong.length || others.length || Object.keys(here.files).length < 28) wrong(`in the archive for Windows these are others: ${[...here.wrong, ...others]}`);
      if (came !== 2) wrong(`two archives were asked for, and ${came} came`);
      // Another choice drops what is being made.
      await card.locator(':scope > button').nth(2).click(); await pick('width', 1); await page.waitForTimeout(300); if (await card.locator('.got').nth(2).textContent()) wrong('another width does not drop the archive that is being made');
      await press('#undo');
    }
  }
  // An address that anybody may have written: what is not a choice is not there, and no word of it is on the page.
  const context = await browser.newContext({viewport: {width: 1280, height: 1000}}), page = await context.newPage(); page.on('pageerror', e => say(`${engine}: /make/ with an odd address: ${e.message}`));
  for (const odd of ['fill=zzzzzz', 'fill=12345', 'fill=%23ffffff00', 'width=9', 'width=-1', 'width=2.0', 'set=linux', 'set=../mac', 'size=33', 'colour=constructor&edge=bold', 'look=turned', 'fill=<img src=x onerror=alert(1)>', `rim=${'9'.repeat(10000)}`, 'fill=__proto__&rim=__proto__']) {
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
