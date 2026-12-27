/* The sheet of paper: each of the seven tools by mouse, pen, finger and keyboard, each at both widths and in light and dark, with
   one and with two pixels to one. What counts is the pixels of the sheet at known points, and the pointer that is worn there. */
import {readFile} from 'node:fs/promises';

const DARK = [27, 27, 27], BLUE = [0, 136, 255], PINK = [255, 92, 138], YELLOW = [255, 200, 0], WHITE = [255, 255, 255];
const WAYS = ['mouse', 'touch', 'keyboard', 'pen'], WIDTHS = [1280, 390], SCHEMES = ['light', 'dark'];

const REPO = new URL('../../', import.meta.url), spots = async set => JSON.parse(await readFile(new URL(`cursors/${set}/src/hotspots.json`, REPO))).hotspots;

const DOORS = [['IDBFactory', 'open'], ['CacheStorage', 'open'], ['StorageManager', 'getDirectory'], ['StorageBucketManager', 'open'], ['ServiceWorkerContainer', 'register'], ['CookieStore', 'set'], ['CookieStore', 'delete']];
/* While the visitor leaves, each way to send something counts as well, and what is counted then is a word in the storage of the browser, which the next page still has. */
const SENDS = [['Navigator', 'sendBeacon'], ['XMLHttpRequest', 'send'], ['Window', 'fetch']];

export async function draw({browser, engine, address, say}) {
  const looks = WAYS.map((way, i) => WIDTHS.flatMap((width, k) => SCHEMES.map((scheme, n) => [way, width, scheme, (i + k + n) % 2 + 1])));
  const one = async ([way, width, colorScheme, deviceScaleFactor]) => {
    const context = await browser.newContext({viewport: {width, height: 1000}, colorScheme, deviceScaleFactor, hasTouch: way === 'touch'}), page = await context.newPage();
    /* Nothing can be written into a store that was never opened, whatever does the writing later. So each door to one is counted from the start of
       the page: a database, a cache, files, a bucket, a cookie, and a worker, which could open them unseen. To reach the storage of words at all is such a door too, so something that is written
       and taken away again is seen as well. The header reads the theme there once while the page loads, and that is all that is allowed. */
    await page.addInitScript(([doors, sends]) => {
      window.opened = []; const store = Object.getOwnPropertyDescriptor(window, 'localStorage').get, note = what => { window.opened.push(what); if (!window.leaves) return; const words = store.call(window); words.setItem('left', (words.getItem('left') ?? '') + what + ' '); };
      window.did = () => { const words = store.call(window), all = words.getItem('left') ?? ''; words.removeItem('left'); return all; };
      for (const [one, name] of sends) { const on = one === 'Window' ? window : window[one].prototype, does = on[name]; on[name] = function (...given) { if (window.leaves) note(name); return does.apply(this, given); }; }
      for (const [one, name] of [['Image', 'src'], ['Script', 'src'], ['IFrame', 'src'], ['Media', 'src'], ['Link', 'href']]) {     // a picture is a way to send too, and so is all else that is fetched by its address
        const on = window[`HTML${one}Element`].prototype, own = Object.getOwnPropertyDescriptor(on, name); Object.defineProperty(on, name, {...own, set(to) { if (window.leaves) note(one); own.set.call(this, to); }});
      }
      for (const [one, name] of doors) if (window[one]?.prototype[name]) {
        const does = window[one].prototype[name]; window[one].prototype[name] = function (...given) { note(`${one}.${name}`); return does.apply(this, given); };
      }
      for (const one of ['localStorage', 'sessionStorage']) { const own = Object.getOwnPropertyDescriptor(window, one); Object.defineProperty(window, one, {...own, get() { note(one); return own.get.call(window); }}); }
      const cookie = Object.getOwnPropertyDescriptor(Document.prototype, 'cookie'); Object.defineProperty(Document.prototype, 'cookie', {...cookie, set(text) { note('cookie'); cookie.set.call(this, text); }});
      for (const one of ['Worker', 'SharedWorker', 'WebSocket', 'EventSource', 'RTCPeerConnection']) if (window[one]) window[one] = new Proxy(window[one], {construct(does, given) { note(one); return new does(...given); }});
    }, [DOORS, SENDS]);
    const wrong = text => say(`${engine}: the sheet by ${way} at ${width} ${colorScheme}: ${text}`, context);
    page.on('pageerror', e => wrong(e.message));
    await page.goto(address, {waitUntil: 'load'});
    // The pictures of the seven at the size that is worn are all that the sheet may ask for, each by its own name.
    const pictures = new Set(['windows-11', 'linux'].flatMap(set => [32, 64].flatMap(size => ['pencil', 'brush', 'eraser', 'fill', 'color-picker', 'rotate', 'dot', 'crosshair', 'arrow', 'hand'].map(name => `/png/${set}/${size}/${name}.png`))));
    const real = engine === 'chromium' && (way === 'touch' || way === 'pen') && await context.newCDPSession(page);     // a finger and a pen of the browser itself
    const sheet = page.locator('#sheet'), side = await sheet.evaluate(s => s.width), told = () => page.locator('#told').textContent();
    const kept = () => page.evaluate(async () => { const before = window.opened.length, all = JSON.stringify([location.href, name, history.state, document.cookie, {...localStorage}, {...sessionStorage}, (await indexedDB.databases()).map(d => d.name), await caches.keys()]); window.opened.length = before; return all; }), first = await kept(), asked = []; let leaves = ''; const late = [];
    page.on('request', r => {     // while the visitor leaves, the one page that is asked for and what belongs to it, and never a word behind it
      const u = new URL(r.url()), meant = leaves && r.isNavigationRequest() ? r.url() === leaves : !u.search && (leaves || pictures.has(u.pathname));
      if (leaves && u.search && !r.isNavigationRequest() && r.method() === 'GET' && u.origin === new URL(address).origin) { late.push(u); return; }     // the files of a page are asked for with their version: that page has to name each of them
      if (r.method() !== 'GET' || r.postData() || u.origin !== new URL(address).origin || !meant) asked.push(`${r.method()} ${r.url()}`);
    });
    page.on('response', r => { if (leaves && r.status() >= 400) asked.push(`${r.status()} ${r.url()}`); });
    /* A made up pointer cannot be held, so for as long as WORK sends some the sheet holds none. A real one after it is held again. */
    const madeUp = async work => { await sheet.evaluate(s => { s.setPointerCapture = () => {}; }); try { return await work(); } finally { await sheet.evaluate(s => { delete s.setPointerCapture; }); } };
    const at = (x, y) => sheet.evaluate((s, [x, y]) => [...s.getContext('2d').getImageData(x, y, 1, 1).data.slice(0, 3)], [x, y]);
    const sees = async (what, ...points) => { for (const [x, y, want] of points) { const got = await at(x, y); if (got.join() !== want.join()) wrong(`${what}: at ${x}, ${y} is ${got}, not ${want}`); } };
    const choose = async (name, value) => { const input = page.locator(`#draw [name=${name}][value="${value}"]`); if (way === 'keyboard') await input.focus(), await page.keyboard.press('Space'); else await page.locator(`#draw label:has([name=${name}][value="${value}"])`).click(); };
    /* Presses at the first point, goes through the others and lets go. A finger lies 54 pixels below what it does. */
    const go = async points => {
      await sheet.scrollIntoViewIfNeeded();
      if (way === 'mouse') {
        const b = await sheet.boundingBox(), to = ([x, y], o) => page.mouse.move(b.x + x + .5, b.y + y + .5, o);
        await to(points[0]); await page.mouse.down(); for (const p of points.slice(1)) await to(p, {steps: 5}); await page.mouse.up();
      } else if (way === 'keyboard') {
        await sheet.focus(); await page.keyboard.press('Shift+ArrowLeft'); await page.keyboard.press('Shift+ArrowRight');
        const here = (await told()).split(', ').map(Number), to = async want => {
          for (const [i, less, more] of [[0, 'ArrowLeft', 'ArrowRight'], [1, 'ArrowUp', 'ArrowDown']]) {
            const gap = want[i] - here[i], key = gap < 0 ? less : more; here[i] = want[i];
            for (let n = Math.abs(gap) >> 3; n; n--) await page.keyboard.press(key);
            for (let n = Math.abs(gap) & 7; n; n--) await page.keyboard.press('Shift+' + key);
          }
          if (want.join() !== here.join() || (await told()) !== want.join(', ') && points[0] !== want) wrong(`the keys lead to ${await told()}, not ${want}`);
        };
        await to(points[0]); await page.keyboard.press('Enter'); for (const p of points.slice(1)) await to(p); if (points.length > 1) await page.keyboard.press('Enter');
      } else if (real) {
        const b = await sheet.boundingBox(), to = ([x, y]) => ({x: b.x + x + .5, y: b.y + y + .5 + (way === 'touch' ? 54 : 0)});
        const all = [points[0], ...points.slice(1).flatMap((p, i) => [.5, 1].map(t => [points[i][0] + (p[0] - points[i][0]) * t, points[i][1] + (p[1] - points[i][1]) * t]))];
        const send = (type, p) => way === 'touch' ? real.send('Input.dispatchTouchEvent', {type: {down: 'touchStart', move: 'touchMove', up: 'touchEnd'}[type], touchPoints: type === 'up' ? [] : [to(p)]})
          : real.send('Input.dispatchMouseEvent', {type: {down: 'mousePressed', move: 'mouseMoved', up: 'mouseReleased'}[type], ...to(p), button: 'left', buttons: type === 'up' ? 0 : 1, clickCount: 1, pointerType: 'pen'});
        await send('down', points[0]); for (const p of all.slice(1)) await send('move', p); await send('up', points.at(-1));
      } else if (way === 'touch' && points.length === 1) {     // a real finger, which these two can put down and lift, and not move
        if (await sheet.evaluate(s => Object.hasOwn(s, 'setPointerCapture'))) wrong('a real finger meets the made up way to hold a pointer');
        await sheet.evaluate(s => { s.dataset.held = 0; s.addEventListener('gotpointercapture', () => { s.dataset.held = 1; }, {once: true}); });
        const b = await sheet.boundingBox(); await page.touchscreen.tap(b.x + points[0][0] + .5, b.y + points[0][1] + 54.5);
        if (await sheet.getAttribute('data-held') !== '1') wrong('the sheet does not hold the finger');
      } else await madeUp(() => sheet.evaluate((s, [points, kind]) => {     // LIMIT: Playwright has no finger that moves and no pen for Firefox and WebKit. There the mouse proves the capture.
        const b = s.getBoundingClientRect(), send = (type, [x, y], id = 5) => s.dispatchEvent(new PointerEvent(type, {pointerType: kind, pointerId: id, isPrimary: id === 5, button: 0, bubbles: true, cancelable: true, clientX: b.left + x + .5, clientY: b.top + y + .5 + (kind === 'touch' ? 54 : 0)}));
        send('pointerdown', points[0]); send('pointerdown', [5, 5], 6); send('pointermove', [30, 30], 6); send('pointerup', [30, 30], 6);     // a second finger changes nothing
        for (const p of points.slice(1)) send('pointermove', p);
        send('pointerup', points.at(-1));
      }, [points, way]));
    };
    const wears = async (name, set = 'windows-11') => { const got = await sheet.evaluate(s => getComputedStyle(s).cursor); if (!got.includes(`/png/${set}/32/${name}.png`)) wrong(`it wears ${got.slice(0, 90)}, not ${name}`); };
    const off = async (undo, anew) => { const got = await page.evaluate(() => ['undo', 'anew'].map(i => document.getElementById(i).getAttribute('aria-disabled')).join()); if (got !== `${undo},${anew}`) wrong(`Undo and Start again are off: ${got}, not ${undo},${anew}`); };
    const press = id => way === 'keyboard' ? page.locator(id).press('Enter') : page.locator(id).click({force: true});
    const forth = async want => { if (await page.locator('#redo').getAttribute('aria-disabled') !== String(want)) wrong(`Redo is ${want ? 'on' : 'off'} and should not be`); };
    const tool = async name => { await choose('tool', name); await wears(name); };

    if (!await page.waitForFunction(() => { const b = document.getElementById('sheet').getBoundingClientRect(); return [b.left + scrollX, b.top + scrollY].every(v => Math.abs(v - Math.round(v)) < .02); }, null, {timeout: 5000}).catch(() => null)) wrong('the sheet stands between two pixels');
    await off(true, true); await wears('pencil');
    await go([[40, 40], [120, 40], [120, 120], [40, 120], [40, 40]]);
    const line = 41;     // the pixel under the tip and the one after it
    await sees('the pencil', [80, line - 2, WHITE], [80, line - 1, DARK], [80, line, DARK], [80, line + 1, WHITE], [80, 80, WHITE]);
    await off(false, false);
    await tool('fill'); await choose('ink', '#0088FF'); await go([[80, 80]]);
    await sees('the bucket', [80, 80, BLUE], [44, 44, BLUE], [116, 116, BLUE], [80, line, DARK], [20, 20, WHITE], [side - 1, side - 1, WHITE]);
    if (!/^\d+ pixels are filled\.$/.test(await told())) wrong(`after the bucket it says ${await told()}`);
    await choose('ink', '#FF5C8A'); await tool('color-picker'); await go([[80, 80]]);
    if (await told() !== 'The ink is now #0088FF.' || !await page.locator('#draw [value="#0088FF"]').isChecked()) wrong(`after the picker it says ${await told()}`);
    await choose('ink', '#FF5C8A'); await tool('brush'); await go([[60, 160], [140, 160]]);
    const soft = await at(100, 165);
    await sees('the brush', [100, 160, PINK], [100, 158, PINK], [100, 168, WHITE], [100, 151, WHITE]);
    if (soft.join() === PINK.join() || soft.join() === WHITE.join()) wrong(`the edge of the brush is hard: ${soft}`);
    await tool('color-picker'); await page.evaluate(() => { const c = document.getElementById('sheet').getContext('2d'), put = c.putImageData; window.puts = 0; c.putImageData = function (...a) { window.puts++; return put.apply(this, a); }; });
    await go([[100, 165]]); if (await page.evaluate(() => window.puts)) wrong('the picker paints the sheet again');
    if (!await page.locator('#picked').isChecked() || !(await page.locator('label:has(#picked)').isVisible())) wrong('a colour that was mixed is not shown as the ink');
    await choose('ink', '#FF5C8A'); await choose('ink', await page.locator('#picked').inputValue()); await tool('dot'); await go([[180, 20]]); await sees('the picked ink, taken again', [180, 20, soft]); await press('#undo');
    await tool('eraser'); await go([[80, 60], [80, 100]]);
    await sees('the eraser, 16 pixels wide', [line + 32, 80, WHITE], [line + 47, 80, WHITE], [line + 31, 80, BLUE], [line + 48, 80, BLUE]);
    await tool('dot'); await choose('ink', '#FFC800'); await go([[150, 60]]);
    await sees('the dot', [150, 60, YELLOW], [149, 60, WHITE], [151, 60, WHITE], [150, 59, WHITE], [150, 61, WHITE]);
    await tool('rotate'); await go([[100, 100]]);
    await sees('the turned sheet', [side - 61, 150, YELLOW], [side - 1 - 80, 116, BLUE], [side - 161, 100, PINK]);
    await tool('dot'); await go([[20, 30]]); await sees('a dot on the turned sheet', [20, 30, YELLOW], [side - 61, 150, YELLOW]);
    await press('#undo'); await press('#undo'); await sees('after two steps back', [150, 60, YELLOW], [80, 116, BLUE]);
    if (way === 'keyboard') { await sheet.focus(); await page.keyboard.press('Control+z'); } else await press('#undo');
    await sees('after a third', [150, 60, WHITE]);
    if (way === 'keyboard') { await sheet.focus(); await page.keyboard.press('Control+y'); } else await press('#redo');
    await sees('one step forward', [150, 60, YELLOW], [80, 116, BLUE]); await forth(false); await press('#redo'); await press('#redo'); await forth(true); await press('#undo'); await press('#undo'); await press('#undo'); await sees('and back again', [150, 60, WHITE]);
    await go([[200, 20]]); await forth(true); await press('#redo'); await sees('Redo after something new', [200, 20, YELLOW], [150, 60, WHITE]);
    await press('#undo'); await forth(false); await tool('color-picker'); await go([[80, 116]]); await forth(false); await choose('ink', '#FFC800');     // to pick an ink is nothing new on the sheet
    // Each letter takes its tool while the sheet has the focus, and the ring is as wide as what the tool covers.
    await sheet.focus(); const letters = await page.locator('#tools label').evaluateAll(l => l.map(n => [n.querySelector('kbd').textContent, n.querySelector('input').value]));
    if (letters.length !== 7 || new Set(letters.map(l => l[0])).size !== 7) wrong(`the letters of the tools are ${letters}`);
    if (await page.locator('#tools label').evaluateAll(l => l.some(n => n.querySelector('input').getAttribute('aria-keyshortcuts') !== n.querySelector('kbd').textContent))) wrong('a screen reader does not hear the letter of a tool');
    const frame = await sheet.evaluate(s => { const c = getComputedStyle(s); return [c.borderRadius, c.boxShadow.includes('inset'), parseFloat(c.outlineOffset) < 0]; });
    if (frame.join() !== '0px,false,false') wrong(`the frame lies over the paper: ${frame}`);
    for (const [letter, name] of letters) { await page.keyboard.press(letter.toLowerCase()); await wears(name); }
    if (way === 'mouse' || way === 'keyboard') for (const [letter, wide] of [['b', 12], ['e', 16], ['p', 0]]) {
      await sheet.focus(); await page.keyboard.press(letter); let x = 100, y = 180;
      if (way === 'mouse') { const b = await sheet.boundingBox(); await page.mouse.move(b.x + x + .5, b.y + y + .5); } else { await page.keyboard.press('ArrowLeft'); [x, y] = (await told()).split(', ').map(Number); }
      const ring = await sheet.evaluate(s => { const r = s.parentElement.querySelector('.rim'), b = s.getBoundingClientRect(), c = r?.getBoundingClientRect(); return !r || r.hidden ? [0] : [c.width, c.left + c.width / 2 - b.left, c.top + c.height / 2 - b.top]; });
      if (Math.abs(ring[0] - wide) > .1 || wide && (Math.abs(ring[1] - x - 1) > .6 || Math.abs(ring[2] - y - 1) > .6)) wrong(`the ring of ${letter} is ${ring}, not ${wide} around ${x}, ${y}`);
    }
    const ring = await sheet.evaluate(s => { const c = getComputedStyle(s.parentElement.querySelector('.rim') ?? s); return [c.borderTopColor, c.boxShadow]; });
    if (way === 'mouse' && (ring[0] !== 'rgb(255, 255, 255)' || !ring[1].startsWith('rgb(27, 27, 27)'))) wrong(`the ring is ${ring}, which does not show on every colour`);
    // A letter works on the sheet alone, and one that is held while its tool works only lends it.
    await choose('tool', 'dot'); await page.locator('#undo').focus(); await page.keyboard.press('b'); await wears('dot');
    if (way === 'mouse' || way === 'keyboard') {
      await sheet.focus(); await page.keyboard.down('i'); await wears('color-picker');
      if (way === 'mouse') await go([[80, 116]]); else await page.keyboard.press('Enter');
      await page.keyboard.up('i'); await wears('dot'); if (await told() !== 'The ink is now #0088FF. Dot again.') wrong(`after a lent picker it says ${await told()}`);
      // The focus goes away while the letter is still down: what was lent comes back all the same, and the next press is one of the dot.
      await sheet.focus(); await page.keyboard.down('i'); if (way === 'mouse') await go([[80, 116]]); else await page.keyboard.press('Enter');
      await page.locator('#undo').focus(); await wears('dot'); await page.keyboard.up('i'); await wears('dot'); await go([[210, 40]]); if (!(await told()).startsWith('One pixel is set')) wrong(`after a lent tool that lost the focus it says ${await told()}`); await press('#undo');
      await sheet.focus(); await page.keyboard.press('i'); await wears('color-picker');
    }
    if (way === 'keyboard') {     // with Tab alone: from the tools to the sheet, a line, and out again on both sides
      await page.locator('#tools input:checked').focus(); const here = () => page.evaluate(() => { const a = document.activeElement; return a.id && a.type !== 'radio' ? a.id : a.name ?? a.tagName; }), path = [];
      await page.keyboard.press('Tab'); path.push(await here()); const inked = await page.locator('#inks input:checked').inputValue(); await page.keyboard.press('ArrowLeft'); if (await page.locator('#inks input:checked').inputValue() === inked) wrong('an arrow key takes no other ink');
      for (let i = 0; i < 4; i++) { await page.keyboard.press('Tab'); path.push(await here()); }
      if (path.join() !== 'ink,undo,redo,anew,sheet') wrong(`Tab goes through ${path}`);
      const ring = await sheet.evaluate(s => { const c = getComputedStyle(s); return s.matches(':focus-visible') && c.outlineStyle !== 'none' && parseFloat(c.outlineWidth) >= 2 && parseFloat(c.outlineOffset) >= 0; }); if (!ring) wrong('the focus on the sheet is not seen');
      await page.keyboard.press('p'); await page.keyboard.press('Enter'); await page.keyboard.press('ArrowRight'); await page.keyboard.press('Enter'); if (await told() !== 'A line is drawn.' || await page.locator('#told').getAttribute('role') !== 'status') wrong(`a line by keyboard is told as ${await told()}`);
      await page.keyboard.press('Shift+Tab'); path.push(await here()); await page.keyboard.press('Tab'); path.push(await here()); await page.keyboard.press('Tab'); path.push(await here());
      if (path.slice(5, 7).join() !== 'anew,sheet' || path[7] === 'sheet') wrong(`from the sheet Tab goes to ${path.slice(5)}`);
      await press('#undo'); await choose('tool', 'color-picker');
    }
    if (way === 'mouse') {     // a letter under a mouse that stands still shows the ring at once
      await sheet.focus(); const b = await sheet.boundingBox(), wide = () => sheet.evaluate(s => s.parentElement.querySelector('.rim').getBoundingClientRect().width); await page.mouse.move(b.x + 150, b.y + 150);
      for (const [letter, want] of [['b', 12], ['e', 16], ['p', 0], ['b', 12]]) { await page.keyboard.press(letter); if (Math.abs(await wide() - want) > .1) wrong(`under a mouse that stands still the ring of ${letter} is ${await wide()} wide`); }
    }
    await choose('ink', '#FFC800'); await choose('tool', 'dot');
    const forget = async () => { await press('#anew'); await press('#anew'); await off(true, true); await forth(true); };     // once empties the sheet, and on an empty one it forgets the steps
    await forget(); await go([[30, 30]]); await press('#undo'); await off(true, false); await press('#anew'); await off(true, true); await forth(true); await go([[30, 30]]);
    await press('#anew'); await sees('an empty sheet', [30, 30, WHITE], [80, 116, WHITE], [100, 160, WHITE]); await off(false, false); await press('#undo'); await sees('Start again, taken back', [30, 30, YELLOW]); await press('#redo'); await sees('and done again', [30, 30, WHITE]);
    await forget();
    if (way !== 'keyboard') {     // twenty steps go back, and not one more
      for (let i = 0; i < 21; i++) await go([[10 + 5 * i, 200]]);
      for (let i = 0; i < 22; i++) await press('#undo');
      await sees('after 21 dots and all steps back', [10, 200, YELLOW], [15, 200, WHITE]); await off(true, false);
    }
    if (way === 'mouse' || way === 'pen' && real) {     // let go beside the sheet: the line ends there, and what comes back over the sheet draws nothing
      await tool('pencil'); await go([[40, 100], [-10, 100]]);
      const b = await sheet.boundingBox(), over = {x: b.x + 60, y: b.y + 180};
      if (real) await real.send('Input.dispatchMouseEvent', {type: 'mouseMoved', ...over, buttons: 0, pointerType: 'pen'}); else await page.mouse.move(over.x, over.y, {steps: 4});
      await sees('a line that ends beside the sheet', [3, line + 60, YELLOW], [60, 150, WHITE], [60, 180, WHITE]); await press('#undo');
    }
    if (way === 'mouse') {     // the browser takes the hold away: the line ends, what is let go outside is not missed, and the next line is a new one
      await tool('pencil'); await sheet.scrollIntoViewIfNeeded(); const b = await sheet.boundingBox(), to = (x, y) => page.mouse.move(b.x + x + .5, b.y + y + .5, {steps: 3});
      await sheet.evaluate(s => s.addEventListener('gotpointercapture', e => { s.dataset.id = e.pointerId; }, {once: true})); await to(40, 100); await page.mouse.down(); await to(80, 100);
      await sheet.evaluate(s => s.releasePointerCapture(+s.dataset.id)); await to(80, 120); await to(80, 180); await to(-20, 180); await page.mouse.up(); await to(60, 220);
      await sees('a line whose hold was taken away', [60, 100, YELLOW], [80, 160, WHITE], [60, 200, WHITE]); await go([[120, 100], [160, 100]]); await sees('the line after it', [140, 100, YELLOW], [100, 100, WHITE]);
      // Undo and Redo that are off leave a line alone that is being drawn.
      await forget(); await to(40, 100); await page.mouse.down(); await to(80, 100); await page.evaluate(() => { for (const id of ['undo', 'redo']) document.getElementById(id).click(); }); await to(120, 100); await page.mouse.up();
      await sees('a line while Undo and Redo are off', [60, 100, YELLOW], [110, 100, YELLOW]); await press('#undo'); await sees('that line in one step', [60, 100, WHITE], [110, 100, WHITE]);
    }
    if (way === 'keyboard') {     // a mouse that is pushed while the keyboard draws a line leaves its pointer where it draws
      await tool('brush'); await sheet.focus(); await page.keyboard.press('Enter'); await page.keyboard.press('ArrowRight'); const [x, y] = (await told()).split(', ').map(Number), b = await sheet.boundingBox();
      await page.mouse.move(b.x + (x < 100 ? 200 : 20), b.y + 40, {steps: 3}); const ring = await sheet.evaluate(s => { const b = s.getBoundingClientRect(), r = s.parentElement.querySelector('.rim').getBoundingClientRect(); return [(r.left + r.right) / 2 - b.left, (r.top + r.bottom) / 2 - b.top, +s.parentElement.querySelector('.ghost').hidden]; });
      if (Math.hypot(ring[0] - x - 1, ring[1] - y - 1) > 1 || ring[2]) wrong(`a mouse takes the pointer of the keyboard from ${x}, ${y} to ${ring}`); await page.keyboard.press('Enter'); await press('#undo'); await page.mouse.move(0, 0);
    }
    if (way !== 'keyboard') {
      const kind = way, by = way === 'touch' ? 54 : 0, hand = moves => madeUp(() => sheet.evaluate((s, [moves, kind, by]) => {
        const b = s.getBoundingClientRect();
        for (const [type, x, y] of moves) if (type === 'press') document.querySelector(x).click(); else s.dispatchEvent(new PointerEvent(type, {pointerType: kind, pointerId: 5, isPrimary: true, bubbles: true, clientX: b.left + x + .5, clientY: b.top + y + .5 + by}));
      }, [moves, kind, by]));
      // A line that the browser takes away is ended, and the next one does not begin at it.
      await tool('pencil'); await hand([['pointerdown', 20, 100], ['pointermove', 60, 100], ['pointercancel', 60, 100], ['pointermove', 60, 180]]);
      await sees('a line that was taken away', [40, 100, YELLOW], [60, 150, WHITE]); await off(false, false);
      // Undo and another tool, pressed while a line is held: what is held then does nothing more, also when it is let go.
      await hand([['pointerdown', 20, 130], ['pointermove', 60, 130], ['press', '#undo'], ['pointermove', 60, 180], ['pointerup', 60, 180]]);
      await sees('Undo while a line is held', [40, 100, YELLOW], [40, 130, WHITE], [60, 160, WHITE]);
      await hand([['pointerdown', 20, 130], ['pointermove', 60, 130], ['press', '#draw [name=tool][value=fill]'], ['pointerup', 60, 180]]);
      await sees('another tool while a line is held', [40, 130, YELLOW], [60, 180, WHITE], [side - 5, side - 5, WHITE]); await wears('fill');
    }
    if (way === 'touch') {     // the tip stands above the finger, where it draws
      await tool('pencil');
      const gap = await madeUp(() => sheet.evaluate(s => {
        const b = s.getBoundingClientRect(), facts = JSON.parse(document.getElementById('facts').textContent), send = (type, x, y) => s.dispatchEvent(new PointerEvent(type, {pointerType: 'touch', pointerId: 5, isPrimary: true, bubbles: true, clientX: b.left + x, clientY: b.top + y + 54}));
        send('pointerdown', 100, 100); send('pointermove', 130, 110); const g = s.parentElement.querySelector('.ghost').getBoundingClientRect(), [hx, hy] = facts.spots['windows-11'].pencil[facts.sizes['windows-11'].indexOf(32)]; send('pointerup', 130, 110);
        return [g.left + hx - b.left - 130, g.top + hy - b.top - 110, +!s.parentElement.querySelector('.ghost').hidden];
      }));
      if (Math.hypot(...gap) > .02) wrong(`the pencil above the finger is off by ${gap}`);
    }
    if (way === 'touch') {     // the lowest line and the corners are within reach of a finger
      await tool('dot'); await sheet.scrollIntoViewIfNeeded(); await page.locator('#lip').scrollIntoViewIfNeeded();
      for (const [x, y] of [[2, side - 1], [side - 1, side - 1], [side - 1, 0], [0, 0]]) {
        const b = await sheet.boundingBox();     // Chromium rounds a touch on the last column to beside the sheet, so there the finger starts further in and slides, as a person aims
        if (real) await go([[Math.max(8, Math.min(side - 9, x)), y], [x, y]]); else await page.touchscreen.tap(b.x + x + .5, b.y + y + 54.5);
        await sees('a finger at the end of the sheet', [x, y, YELLOW]);
      }
    }
    if (way === 'touch') {     // new pictures while a finger draws leave the pointer where the finger has it, and moving it asks for none
      await tool('pencil');
      const moved = await madeUp(() => sheet.evaluate(async s => {
        const b = s.getBoundingClientRect(), ghost = s.parentElement.querySelector('.ghost'), send = (type, x, y) => s.dispatchEvent(new PointerEvent(type, {pointerType: 'touch', pointerId: 5, isPrimary: true, bubbles: true, clientX: b.left + x, clientY: b.top + y + 54}));
        send('pointerdown', 100, 100); const from = ghost.getBoundingClientRect().left; document.dispatchEvent(new Event('worn')); const jump = ghost.getBoundingClientRect().left - from;
        let sets = 0; const o = new MutationObserver(l => { sets += l.length; }); o.observe(ghost, {attributeFilter: ['src', 'srcset']}); for (const x of [110, 120, 130]) send('pointermove', x, 100); await new Promise(r => setTimeout(r)); o.disconnect(); send('pointerup', 130, 100);
        return [jump, sets];
      }));
      if (moved.join() !== '0,0') wrong(`new pictures move the pointer of a finger by ${moved[0]}, and three moves ask for ${moved[1]} pictures`);
    }
    if (way === 'keyboard' && width === 1280) {     // a narrower window takes the pointer of the keyboard along
      await sheet.focus(); for (let i = 0; i < 24; i++) await page.keyboard.press('ArrowRight');
      const [x] = (await told()).split(', ').map(Number), stands = () => sheet.evaluate((s, x) => { const b = s.getBoundingClientRect(), r = s.parentElement.querySelector('.rim').getBoundingClientRect(); return (r.left + r.right) / 2 - b.left - (x + 1) * b.width / s.width; }, x);
      await page.keyboard.press('b'); const wide = await stands(); await page.setViewportSize({width: 390, height: 1000});
      if (!await page.waitForFunction(() => document.getElementById('sheet').getBoundingClientRect().width < 380, null, {timeout: 5000}).catch(() => null)) wrong('the sheet does not get narrower');
      await page.waitForTimeout(200); const slim = await stands(); if (Math.abs(wide) > .6 || Math.abs(slim) > .6) wrong(`the pointer of the keyboard is off by ${wide}, and in a narrower window by ${slim}`);
      await page.setViewportSize({width, height: 1000});
    }
    const opened = await page.evaluate(() => window.opened); if (opened.join() !== 'localStorage') wrong(`the page opens more than the one word of the theme: ${opened}`);
    if (asked.length || await kept() !== first) wrong(`something of a drawing left the page: ${asked[0] ?? await kept()}`);
    if (way === 'mouse' && width === 1280 && colorScheme === 'light') {     // PLANTED: a drawing goes into a record that is there already, and each other door is opened once
      const [seen, there] = await page.evaluate(async doors => {
        window.opened.length = 0; const drawing = document.getElementById('sheet').toDataURL(), done = r => new Promise((yes, no) => { r.onsuccess = () => yes(r.result); r.onerror = () => no(r.error); }), open = indexedDB.open('there');
        open.onupgradeneeded = () => open.result.createObjectStore('all').put('old', 1); const base = await done(open), all = base.transaction('all', 'readwrite').objectStore('all');
        await done((await done(all.openCursor())).update(drawing)); const held = await done(all.get(1)); base.close(); await done(indexedDB.deleteDatabase('there'));
        await caches.open('there'); await caches.delete('there');
        for (const one of ['localStorage', 'sessionStorage']) { window[one].setItem('there', drawing); window[one].removeItem('there'); }     // written and gone again
        document.cookie = 'there=1;max-age=0';
        for (const [one, name] of doors.slice(2)) if (window[one]?.prototype[name]) await Promise.resolve().then(() => ({StorageManager: navigator.storage, StorageBucketManager: navigator.storageBuckets, ServiceWorkerContainer: navigator.serviceWorker, CookieStore: window.cookieStore})[one][name]('none', 'none')).catch(() => {});
        for (const one of ['Worker', 'SharedWorker']) if (window[one]) try { const made = new window[one]('data:text/javascript,'); made.terminate?.(); } catch {}
        const has = doors.filter(([one, name]) => window[one]?.prototype[name]).map(d => d.join('.'));
        return [window.opened.splice(0), [...has.slice(0, 2), 'localStorage', 'localStorage', 'sessionStorage', 'sessionStorage', 'cookie', ...has.slice(2), ...['Worker', 'SharedWorker'].filter(one => window[one]), held === drawing]];
      }, DOORS);
      if (!there.pop() || seen.join() !== there.join() || seen.length < 10) wrong(`of the doors ${there} these were counted: ${seen}`);
    }
    // The visitor goes to the page of a pointer, comes back and loads the page again: nothing of the drawing goes with it, or is left.
    const does = () => page.evaluate(() => window.did()), leave = async (to, work) => {
      await tool('dot'); await choose('ink', '#FFC800'); await go([[10, 200]]); await sees('before the visitor leaves', [10, 200, YELLOW]);
      await page.evaluate(() => { window.leaves = true; }); leaves = to; await work(); await page.waitForLoadState('load'); const read = async url => (await context.request.get(url)).text(), html = await read(page.url().split('#')[0]), sheets = await Promise.all([...html.matchAll(/href="(\/[^"]+\.css[^"]*)"/g)].map(m => read(address + m[1])));
      for (const u of late.splice(0)) if (![html, ...sheets].some(text => text.includes(u.pathname.split('/').at(-1) + u.search))) asked.push(`GET ${u.href}`);
      const did = await does(); if (did) wrong(`while the visitor leaves the page does ${did}`);
    };
    const home = page.url(); await leave(await page.locator('.grid a[data-cursor=hand]').evaluate(a => a.href), async () => { await page.locator('.grid a[data-cursor=hand]').click(); await page.waitForURL(u => u.pathname.includes('/cursors/')); });
    leaves = home; await page.goBack({waitUntil: 'load'}); await page.waitForFunction(() => document.getElementById('sheet'));
    // A browser may keep the page itself for the way back, and then the drawing is still on it. Else the page is new, and so is the sheet.
    const same = await page.evaluate(() => { const was = window.leaves; window.leaves = false; return !!was; }); await sees('back again', [10, 200, same ? YELLOW : WHITE]); if (!same) await off(true, true);
    await leave(page.url(), () => page.reload({waitUntil: 'load'})); await sees('a new visit', [10, 200, WHITE], [40, 100, WHITE]); await off(true, true); await forth(true);
    if (asked.length || await kept() !== first) wrong(`something of a drawing left with the visitor: ${asked[0] ?? await kept()}`);
    if (way === 'mouse' && width === 1280 && colorScheme === 'light') {     // PLANTED: a page that sends and stores while the visitor leaves
      await page.evaluate(() => { window.leaves = true; addEventListener('pagehide', () => { navigator.sendBeacon('/none', 'x'); new Image().src = '/favicon.ico?10,200'; localStorage.setItem('there', 'x'); localStorage.removeItem('there'); fetch('/none', {method: 'POST', body: 'x', keepalive: true}).catch(() => {}); }); });
      await page.reload({waitUntil: 'load'}); const seen = await does(); if (seen !== 'sendBeacon Image localStorage localStorage fetch ') wrong(`of what a page does while it is left this was counted: ${seen}`);
    }
    leaves = '';
    const heading = () => page.locator('#all h2').textContent();
    if (await heading() !== 'All 32 pointers') wrong(`the heading says ${await heading()}`);
    // The Linux set has none of the seven: it says so, and its crosshair draws.
    await page.goto(address + '/?set=linux', {waitUntil: 'load'}); await wears('crosshair', 'linux');
    if (await heading() !== 'All 25 pointers') wrong(`with the Linux set the heading says ${await heading()}`);
    if (!await page.locator('#draw [data-lacks=linux]').isVisible() || !await page.locator('#all [data-lacks=linux]').isVisible() || await page.locator('.grid [data-cursor=pencil]').isVisible()) wrong('with the Linux set it does not say why the group is not there');
    await go([[40, 40], [120, 40]]); await sees('the crosshair of Linux', [80, line, DARK]);
    const linux = async (name, ...points) => { await choose('tool', name); await wears('crosshair', 'linux'); await go(points); };
    await choose('ink', '#0088FF'); await linux('fill', [10, 10]); await sees('the bucket with Linux', [200, 200, BLUE], [80, line, DARK]);
    await linux('eraser', [80, 60], [80, 100]); await sees('the eraser with Linux', [80, 80, WHITE], [100, 80, BLUE]);
    await choose('ink', '#FF5C8A'); await linux('brush', [60, 160], [140, 160]); await sees('the brush with Linux', [100, 160, PINK]);
    await linux('color-picker', [200, 200]); if (await told() !== 'The ink is now #0088FF.') wrong(`with Linux the picker says ${await told()}`);
    await linux('rotate', [100, 100]); await sees('the turned sheet with Linux', [side - 161, 100, PINK]);
    await choose('ink', '#FFC800'); await linux('dot', [20, 30]); await sees('the dot with Linux', [20, 30, YELLOW]);
    // Another set keeps what is on the sheet, and its tool is there again.
    await page.locator('label:has([name=set][value=mac])').click(); await wears('dot', 'mac'); await sees('the sheet after another set', [20, 30, YELLOW], [side - 161, 100, PINK]);
    if (way === 'touch') for (const set of ['windows-11', 'mac', 'desktop']) for (const [size, more] of [[24, ''], [48, ''], [128, ''], [32, '&colour=yellow&edge=bold'], [64, '&colour=yellow&edge=bold']]) {
      await page.goto(`${address}/?set=${set}&size=${size}${more}`, {waitUntil: 'load'}); await page.waitForFunction(own => { const c = getComputedStyle(document.getElementById('sheet')).cursor; return c.includes('url') && c.includes('/png/') !== own; }, !!more);
      // Where the tip of each is comes from its drawing, and not from the page. With the bold edge a drawing has one more unit on each side.
      const drawn = await spots(set), wide = await page.evaluate(() => fine() || state.size);     // the picture that shows, which is larger on a screen with two pixels to one
      const edge = more && wide >= 48 ? 1 : 0, tipOf = name => [name, drawn[name].map(v => (v + edge + .5) * wide / (32 + 2 * edge)), size / wide];
      const stands = tip => madeUp(() => sheet.evaluate((s, [name, tip, one]) => {
        const b = s.getBoundingClientRect(), send = (type, x, y) => s.dispatchEvent(new PointerEvent(type, {pointerType: 'touch', pointerId: 5, isPrimary: true, bubbles: true, clientX: b.left + x, clientY: b.top + y + 54}));
        send('pointerdown', 100.7, 100.3); const g = s.parentElement.querySelector('.ghost').getBoundingClientRect(); send('pointercancel', 100.7, 100.3);
        const own = document.getElementById('worn').textContent.split(`:is([data-cursor="${name}"]`)[1].match(/\) ([\d.]+) ([\d.]+),/).slice(1).map(Number);     // as the page asks for it: Chromium itself tells it without the half
        return [100 - g.left + b.left, 100 - g.top + b.top].flatMap((hot, i) => [hot - own[i], tip[i] - own[i] / one - .5]);
      }, tip)), beside = ([x, far, y, low]) => !([x, y].every(v => Math.abs(v) < .02) && [far, low].every(v => Math.abs(v) < .53));
      for (const name of ['pencil', 'brush', 'eraser', 'fill', 'color-picker', 'rotate', 'dot']) {
        await choose('tool', name);
        // The pixel that clicks is the one that a mouse would have, it lies on the pixel 100, 100 that is touched, and the tip of the drawing lies in it.
        const off = await stands(tipOf(name)); if (beside(off)) wrong(`the ${name} of ${set} at ${size}${more} is off by ${off} above the finger`);
      }
      // PLANTED: a picture that stands one pixel beside its place has to be found.
      const bent = await page.addStyleTag({content: '.ghost{margin-left:1px}'}), moved = await stands(tipOf('dot')); await bent.evaluate(n => n.remove()); if (!beside(moved)) wrong(`a pointer that stands one pixel beside its place is not found: ${moved}`);
      await choose('ink', '#FF5C8A'); await go([[90, 90]]); await sees(`the dot of ${set} at ${size}${more}`, [90, 90, PINK], [91, 90, WHITE], [89, 90, WHITE]);
    }
    await context.close();
  };
  /* The windows of Firefox share one mouse, so there one look comes after the other. In the other two there are two side by side, and never two with a mouse. */
  await Promise.all((engine === 'firefox' ? [looks.flat()] : [looks.slice(0, 2).flat(), looks.slice(2).flat()]).map(async lane => { for (const look of lane) await one(look); }));
}
