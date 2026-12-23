/* What only this website does: the page wears the chosen set, the desktop reacts, and each hot spot is the one of the file. */
import {join} from 'node:path';
export default async function ({browser, engine, address, say, shots}) {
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
  // The same without a mouse, and it is said aloud.
  await page.focus('#file'); await page.keyboard.press('Enter');
  if (await page.textContent('#done') !== 'A copy is in the folder.') say(`${engine}: Enter on the letter says ${await page.textContent('#done')}`);
  await page.click('#file');
  if (await page.textContent('#done') !== 'A shortcut is in the folder.') say(`${engine}: a click on the letter says ${await page.textContent('#done')}`);
  const shown = () => page.evaluate(() => document.querySelector('[data-shown=wait]').getAttribute('src'));
  const runs = await shown(); await page.click('#rest');
  if (!runs.startsWith('/moving/') || (await shown()).startsWith('/moving/')) say(`${engine}: the busy pointers do not hold still: ${runs}, ${await shown()}`);
  await page.click('#rest'); await page.emulateMedia({reducedMotion: 'reduce'}); await page.waitForTimeout(60);
  if ((await shown()).startsWith('/moving/')) say(`${engine}: less motion asked for on the open page changes nothing`);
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
  const spots = await page.evaluate(async () => {
    const facts = JSON.parse(document.getElementById('facts').textContent), wrong = [];
    for (const set of facts.sets) for (const name of Object.keys(facts.css)) {
      if (name in facts.frames[set]) continue;
      const v = new DataView(await (await fetch(`/windows/${set}/${name}.cur`)).arrayBuffer());
      for (let i = 0; i < v.getUint16(4, true); i++) {
        const at = 6 + 16 * i, size = v.getUint8(at), n = facts.sizes.indexOf(size), want = facts.spots[set][name][n];
        if (n >= 0 && (v.getUint16(at + 4, true) !== want[0] || v.getUint16(at + 6, true) !== want[1])) wrong.push(`${set}/${name} ${size}`);
      }
    }
    return wrong;
  });
  if (spots.length) say(`${engine}: other hot spots in ${spots.slice(0, 4).join(', ')}`);
  await context.close();
}
