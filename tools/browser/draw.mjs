/* The sheet of paper: each of the seven tools by mouse, pen, finger and keyboard, at both widths, in light and dark, with one and
   with two pixels to one. What counts is the pixels of the sheet at known points, and the pointer that is worn there. */
const DARK = [27, 27, 27], BLUE = [0, 136, 255], PINK = [255, 92, 138], YELLOW = [255, 200, 0], WHITE = [255, 255, 255];
const WAYS = {mouse: [1280, 'light', 1], keyboard: [1280, 'dark', 2], touch: [390, 'dark', 2], pen: [390, 'light', 1]};

export async function draw({browser, engine, address, say}) {
  const looks = Object.entries(WAYS).flatMap(([way, [width, scheme, density]]) => [[way, width, scheme, density], [way, width === 390 ? 1280 : 390, scheme === 'dark' ? 'light' : 'dark', 3 - density]]);
  for (const [way, width, colorScheme, deviceScaleFactor] of looks) {
    const context = await browser.newContext({viewport: {width, height: 1000}, colorScheme, deviceScaleFactor, hasTouch: way === 'touch'}), page = await context.newPage();
    const wrong = text => say(`${engine}: the sheet by ${way} at ${width} ${colorScheme}: ${text}`);
    page.on('pageerror', e => wrong(e.message));
    await page.goto(address, {waitUntil: 'load'});
    const sheet = page.locator('#sheet'), side = await sheet.evaluate(s => s.width), told = () => page.locator('#told').textContent();
    const kept = () => page.evaluate(() => JSON.stringify([location.href, {...localStorage}, {...sessionStorage}])), first = await kept(), asked = [];
    page.on('request', r => { if (r.method() !== 'GET' || r.postData() || !/^\/(png|draw|cursors|parts)/.test(new URL(r.url()).pathname) || new URL(r.url()).search) asked.push(`${r.method()} ${r.url()}`); });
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
      } else await sheet.evaluate((s, [points, kind]) => {
        s.setPointerCapture = () => {}; const b = s.getBoundingClientRect(), send = (type, [x, y], id = 5) => s.dispatchEvent(new PointerEvent(type, {pointerType: kind, pointerId: id, isPrimary: id === 5, button: 0, bubbles: true, cancelable: true, clientX: b.left + x + .5, clientY: b.top + y + .5 + (kind === 'touch' ? 54 : 0)}));
        send('pointerdown', points[0]); send('pointerdown', [5, 5], 6); send('pointermove', [30, 30], 6); send('pointerup', [30, 30], 6);     // a second finger changes nothing
        for (const p of points.slice(1)) send('pointermove', p);
        send('pointerup', points.at(-1));
      }, [points, way]);
    };
    const wears = async (name, set = 'windows-11') => { const got = await sheet.evaluate(s => getComputedStyle(s).cursor); if (!got.includes(`/png/${set}/32/${name}.png`)) wrong(`it wears ${got.slice(0, 90)}, not ${name}`); };
    const off = async (undo, anew) => { const got = await page.evaluate(() => ['undo', 'anew'].map(i => document.getElementById(i).getAttribute('aria-disabled')).join()); if (got !== `${undo},${anew}`) wrong(`Undo and Start again are off: ${got}, not ${undo},${anew}`); };
    const press = id => way === 'keyboard' ? page.locator(id).press('Enter') : page.locator(id).click({force: true});
    const tool = async name => { await choose('tool', name); await wears(name); };

    await off(true, true); await wears('pencil');
    await go([[40, 40], [120, 40], [120, 120], [40, 120], [40, 40]]);
    // By mouse and pen the tip is in the middle of a pixel, which counts to the corner after it: the line is that corner's two pixels.
    const line = way === 'keyboard' ? 40 : 41;
    await sees('the pencil', [80, line - 2, WHITE], [80, line - 1, DARK], [80, line, DARK], [80, line + 1, WHITE], [80, 80, WHITE]);
    await off(false, false);
    await tool('fill'); await choose('ink', '#0088FF'); await go([[80, 80]]);
    await sees('the bucket', [80, 80, BLUE], [44, 44, BLUE], [116, 116, BLUE], [80, line, DARK], [20, 20, WHITE], [side - 1, side - 1, WHITE]);
    if (!/^\d+ pixels are filled\.$/.test(await told())) wrong(`after the bucket it says ${await told()}`);
    await choose('ink', '#FF5C8A'); await tool('color-picker'); await go([[80, 80]]);
    if (await told() !== 'The ink is now #0088FF.' || !await page.locator('#draw [value="#0088FF"]').isChecked()) wrong(`after the picker it says ${await told()}`);
    await choose('ink', '#FF5C8A'); await tool('brush'); await go([[60, 160], [140, 160]]);
    const soft = await at(100, 165);
    await sees('the brush', [100, 160, PINK], [100, 157, PINK], [100, 168, WHITE], [100, 151, WHITE]);
    if (soft.join() === PINK.join() || soft.join() === WHITE.join()) wrong(`the edge of the brush is hard: ${soft}`);
    await tool('color-picker'); await go([[100, 165]]);
    if (!await page.locator('#picked').isChecked() || !(await page.locator('label:has(#picked)').isVisible())) wrong('a colour that was mixed is not shown as the ink');
    await tool('eraser'); await go([[80, 60], [80, 100]]);
    await sees('the eraser', [80, 80, WHITE], [87, 80, WHITE], [73, 80, WHITE], [89, 80, BLUE], [70, 80, BLUE]);
    await tool('dot'); await choose('ink', '#FFC800'); await go([[150, 60]]);
    await sees('the dot', [150, 60, YELLOW], [149, 60, WHITE], [151, 60, WHITE], [150, 59, WHITE], [150, 61, WHITE]);
    await tool('rotate'); await go([[100, 100]]);
    await sees('the turned sheet', [side - 61, 150, YELLOW], [side - 1 - 80, 116, BLUE], [side - 161, 100, PINK]);
    await tool('dot'); await go([[20, 30]]); await sees('a dot on the turned sheet', [20, 30, YELLOW], [side - 61, 150, YELLOW]);
    await press('#undo'); await press('#undo'); await sees('after two steps back', [150, 60, YELLOW], [80, 116, BLUE]);
    if (way === 'keyboard') { await sheet.focus(); await page.keyboard.press('Control+z'); } else await press('#undo');
    await sees('after a third', [150, 60, WHITE]);
    await press('#anew'); await off(true, true); await sees('an empty sheet', [80, 116, WHITE], [100, 160, WHITE]);
    if (way !== 'keyboard') {     // twenty steps go back, and not one more
      for (let i = 0; i < 21; i++) await go([[10 + 5 * i, 200]]);
      for (let i = 0; i < 22; i++) await press('#undo');
      await sees('after 21 dots and all steps back', [10, 200, YELLOW], [15, 200, WHITE]); await off(true, false);
    }
    if (way === 'touch' || way === 'pen') {     // a line that the browser takes away is ended, and the next one does not begin at it
      await tool('pencil'); await sheet.evaluate(s => { const b = s.getBoundingClientRect(), send = (type, x, y) => s.dispatchEvent(new PointerEvent(type, {pointerType: 'pen', pointerId: 5, isPrimary: true, bubbles: true, clientX: b.left + x, clientY: b.top + y})); send('pointerdown', 20, 100); send('pointermove', 60, 100); send('pointercancel', 60, 100); send('pointermove', 60, 180); });
      await sees('a line that was taken away', [40, 100, YELLOW], [60, 150, WHITE]); await off(false, false);
    }
    if (way === 'touch') {     // the tip stands above the finger, where it draws
      const gap = await sheet.evaluate(s => {
        const b = s.getBoundingClientRect(), facts = JSON.parse(document.getElementById('facts').textContent), send = (type, x, y) => s.dispatchEvent(new PointerEvent(type, {pointerType: 'touch', pointerId: 5, isPrimary: true, bubbles: true, clientX: b.left + x, clientY: b.top + y + 54}));
        send('pointerdown', 100, 100); send('pointermove', 130, 110); const g = s.parentElement.querySelector('.ghost').getBoundingClientRect(), [hx, hy] = facts.spots['windows-11'].pencil[facts.sizes['windows-11'].indexOf(32)]; send('pointerup', 130, 110);
        return [g.left + hx - b.left - 130, g.top + hy - b.top - 110, +!s.parentElement.querySelector('.ghost').hidden];
      });
      if (Math.hypot(...gap) > 1.5) wrong(`the pencil above the finger is off by ${gap}`);
    }
    if (asked.length || await kept() !== first) wrong(`something of a drawing left the page: ${asked[0] ?? await kept()}`);
    await page.reload({waitUntil: 'load'}); await sees('a new visit', [10, 200, WHITE], [40, 100, WHITE]); await off(true, true);
    // The Linux set has none of the seven: it says so, and its crosshair draws.
    await page.goto(address + '/?set=linux', {waitUntil: 'load'}); await wears('crosshair', 'linux');
    if (!await page.locator('#draw [data-lacks=linux]').isVisible() || !await page.locator('#all [data-lacks=linux]').isVisible() || await page.locator('.grid [data-cursor=pencil]').isVisible()) wrong('with the Linux set it does not say why the group is not there');
    await go([[40, 40], [120, 40]]); await sees('the crosshair of Linux', [80, line, DARK]);
    await context.close();
  }
}
