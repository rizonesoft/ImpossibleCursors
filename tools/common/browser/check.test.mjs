/* The check finds what it is for: node --test tools/common/browser/check.test.mjs; ENGINES=chromium,firefox,webkit for all. */
import assert from 'node:assert/strict';
import {execFileSync, spawn} from 'node:child_process';
import {copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname, join} from 'node:path';
import {after, test} from 'node:test';
import {fileURLToPath} from 'node:url';
import * as playwright from 'playwright-core';
import {serve} from './serve.mjs';

const here = dirname(fileURLToPath(import.meta.url)), names = (process.env.ENGINES || 'chromium').split(','), places = [];
after(() => places.forEach(p => rmSync(p, {recursive: true, force: true})));
const PICTURE = '<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"/>';
const page = inner => `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>A page</title><link rel="icon" href="/a.svg"><main><h1>A page</h1>${inner}</main>`;

/* A repository with this kit, a website of two pages and a product.mjs. */
function repository(inner, product = 'export default async () => {};') {
  const root = mkdtempSync(join(tmpdir(), 'kit-')), kit = join(root, 'tools/common/browser'), site = join(root, 'build/site');
  places.push(root);
  for (const p of [kit, site, join(root, 'tools/browser')]) mkdirSync(p, {recursive: true});
  for (const f of ['check.mjs', 'serve.mjs', 'package.json']) copyFileSync(join(here, f), join(kit, f));
  symlinkSync(join(here, 'node_modules'), join(kit, 'node_modules'));
  if (product) writeFileSync(join(root, 'tools/browser/product.mjs'), product);
  for (const [name, text] of Object.entries({'index.html': page(inner), '404.html': page(''), 'a.svg': PICTURE, 'site.json': '{"files": {"index.html": "", "404.html": "", "a.svg": ""}}'})) writeFileSync(join(site, name), text);
  return root;
}
/* A check ends with everything it started: at the limit, and when this test ends early. Each browser is a group of its own, so the tree is walked. */
const running = new Set(), stop = top => {
  if (process.platform === 'win32') { try { execFileSync('taskkill', ['/pid', String(top), '/t', '/f'], {stdio: 'ignore'}); } catch {} return; }
  const tree = new Set(), send = (pid, signal) => { try { process.kill(pid, signal); } catch {} };
  for (let fresh = [top]; fresh.length;) {     // each is halted before its children are looked for, so none can start another unseen
    fresh.forEach(pid => { tree.add(pid); send(pid, 'SIGSTOP'); });
    const pairs = execFileSync('ps', ['-Ao', 'pid=,ppid='], {encoding: 'utf8'}).trim().split('\n').map(line => line.trim().split(/ +/).map(Number));
    fresh = pairs.filter(([pid, parent]) => tree.has(parent) && !tree.has(pid)).map(([pid]) => pid);
  }
  tree.forEach(pid => send(pid, 'SIGKILL'));
};
process.on('exit', () => running.forEach(stop));
for (const [signal, code] of [['SIGINT', 130], ['SIGTERM', 143]]) process.on(signal, () => process.exit(code));
const check = (root, env = {}, over = () => false) => new Promise(done => {
  const said = {out: '', err: ''}, child = spawn(process.execPath, [join(root, 'tools/common/browser/check.mjs'), join(root, 'build/site')], {stdio: ['ignore', 'pipe', 'pipe'], env: {...process.env, ENGINES: names.join(','), ...env}}), end = Date.now() + 240000, late = setInterval(() => { if (Date.now() > end || over()) { clearInterval(late); stop(child.pid); } }, 200);
  running.add(child.pid);
  child.stdout.setEncoding('utf8').on('data', text => said.out += text); child.stderr.setEncoding('utf8').on('data', text => said.err += text);
  child.on('close', status => { clearInterval(late); running.delete(child.pid); done({status, ...said}); });
});
const trace = (root, name, n = 1) => join(root, `build/trace-${name}-${n}.zip`);
/* The trace is whole, and holds the step that went wrong. */
const holds = (file, step) => execFileSync('python3', ['-I', '-c', 'import sys, zipfile; z = zipfile.ZipFile(sys.argv[1]); assert z.testzip() is None; sys.stdout.buffer.write(b"".join(z.read(n) for n in z.namelist() if n.endswith((".trace", ".network"))))', file], {maxBuffer: 1 << 28}).includes(step);

test('a right website passes, two pages at a time, and leaves no trace', async () => {
  const root = repository('<div style="height:9000px"></div><img src="/a.svg" alt="" loading="lazy">', 'export default async ({browser, most, say}) => { if (most !== 2) say(`${most} at once`); const page = await browser.newPage(); await page.close(); };');
  const {status, err} = await check(root);
  assert.equal(err, ''); assert.equal(status, 0);
  for (const name of names) assert.ok(!existsSync(trace(root, name)));
});

test('a lost lazy picture out of sight is found in each browser, and its trace opens', async () => {
  const root = repository('<div style="height:90000px"></div><img src="/gone.svg" alt="" loading="lazy">'), {status, err} = await check(root);
  assert.equal(status, 1);
  for (const name of names) { assert.match(err, new RegExp(`FAIL ${name} / at 390 light: no picture .*/gone[.]svg`)); assert.ok(holds(trace(root, name), '/gone.svg')); }
});

test('one fault of the product keeps one trace of each browser', async () => {
  const root = repository('', "export default async ({browser, engine, address, say}) => { const page = await browser.newPage(); await page.goto(address); await page.evaluate(() => 'the planted step'); await page.close(); say(`${engine}: a planted fault`); };"), {status, out, err} = await check(root);
  assert.equal(status, 1); assert.equal(out.trim(), `${names.length} faults`);
  for (const name of names) { assert.match(err, new RegExp(`FAIL ${name}: a planted fault on / at 1280 light`)); assert.ok(holds(trace(root, name), 'the planted step')); }
});

test('a fault is told of the context it is found in, not of the last one', async () => {
  const root = repository('', "export default async ({browser, engine, address, say}) => { const [one, two] = [await browser.newContext({viewport: {width: 500, height: 500}, colorScheme: 'dark'}), await browser.newContext()]; for (const [c, w] of [[one, 'the first step'], [two, 'the second step']]) { const page = await c.newPage(); await page.goto(address); await page.evaluate(w => w, w); } say(`${engine}: of the first`, one); };"), {err} = await check(root);
  for (const name of names) { assert.match(err, new RegExp(`${name}: of the first on / at 500 dark`)); assert.ok(holds(trace(root, name), 'the first step')); assert.ok(!holds(trace(root, name), 'the second step')); }
});

test('each context with a fault keeps its own trace, five at most, and only those of the run before are gone', async () => {
  const root = repository('', "export default async ({browser, address, engine, say}) => { for (let n = 1; n < 8; n++) { const c = await browser.newContext(), page = await c.newPage(); await page.goto(address); await page.evaluate(w => w, `step number ${n}`); if (n !== 2) { say(`${engine}: fault ${n}`, c); say(`${engine}: again ${n}`, c); } await c.close(); } };");
  mkdirSync(join(root, 'build'), {recursive: true}); for (const name of names) for (const n of [5, 9, 'baseline']) writeFileSync(trace(root, name, n), 'old');
  const {err} = await check(root);
  for (const name of names) {
    for (const n of [9, 'baseline']) assert.equal(readFileSync(trace(root, name, n), 'utf8'), 'old', 'a file that is not of the check stays');
    for (const [n, step] of [[1, 1], [2, 3], [3, 4], [4, 5], [5, 6]]) { assert.ok(holds(trace(root, name, n), `step number ${step}`)); assert.match(err, new RegExp(` ${name}: fault ${step} on .*\\n +npx playwright show-trace .*trace-${name}-${n}[.]zip`)); }
    assert.ok(!existsSync(trace(root, name, 6))); assert.match(err, /1 more pages with a fault keep no trace/);
  }
  await check(root, {TRACES: '6'});
  for (const name of names) { assert.ok(holds(trace(root, name, 6), 'step number 7')); assert.equal(readFileSync(trace(root, name, 'baseline'), 'utf8'), 'old'); }
});

test('a context that cannot be closed keeps its place, and no other page is named for it', async () => {
  const root = repository('', "export default async ({browser, engine, address, say}) => { const [one, two] = [await browser.newContext({viewport: {width: 500, height: 500}, colorScheme: 'dark'}), await browser.newContext()]; for (const c of [one, two]) await (await c.newPage()).goto(address); await two.pages()[0].evaluate(() => 'the second step'); one.tracing.stop = async () => { throw new Error('the disk is full'); }; await one.close(); };"), {status, err} = await check(root);
  assert.equal(status, 1);
  for (const name of names) { assert.match(err, new RegExp(`${name} on / at 500 dark: Error: the disk is full`)); assert.ok(!existsSync(trace(root, name)), 'the trace of the other page'); }
});

test('ENGINES names the browsers that run, and one that does not start leaves nothing open', async () => {
  const root = repository('', "export default async ({engine, say}) => say('only ' + engine);");
  for (const name of names) assert.deepEqual((await check(root, {ENGINES: name})).err.match(/FAIL only \w+/g), ['FAIL only ' + name]);
  const none = await check(root, {ENGINES: 'opera'}); assert.equal(none.status, 1); assert.match(none.err, /names a browser that is none: opera/);
  const lost = await check(root, {ENGINES: 'chromium', CHROMIUM: '/nowhere', BROWSER_CHANNEL: ''}); assert.equal(lost.status, 1, 'it ends by itself'); assert.match(lost.err, /chromium does not start/);
});

test('a page that breaks off is closed before the next two are looked at', async () => {
  const root = repository(`<script>Object.defineProperty(document, 'images', {get() { throw new Error('no pictures here'); }});</script>`, 'export default async ({browser, most, say}) => { if (most !== 2) say(`${most} at once`); await (await browser.newPage()).close(); };'), {status, out, err} = await check(root);
  assert.equal(status, 1); assert.equal(out.trim(), `${names.length * 4} faults`, err);
  for (const name of names) for (const at of ['390 light', '390 dark', '1280 light', '1280 dark']) assert.match(err, new RegExp(`${name} / at ${at}: .*no pictures here`));
});

test('a test that breaks off is a fault, and everything is closed', async () => {
  const root = repository('', "export default async ({browser}) => { await browser.newPage(); throw new Error('broke off here'); };"), {status, out, err} = await check(root);
  assert.equal(status, 1); assert.match(err, /broke off here/); assert.equal(out.trim(), `${names.length} faults`);
  for (const name of names) assert.ok(existsSync(trace(root, name)));
});

test('a step that never ends is a fault after the limit, and so the run ends', async () => {
  const root = repository('', "export default async ({browser, address}) => { const context = await browser.newContext(), page = await context.newPage(); context.close = () => new Promise(() => {}); await page.goto(address); await page.evaluate(() => new Promise(() => {})); };"), {status, err} = await check(root, {CHECK_LIMIT: '3'});
  assert.equal(status, 1);
  for (const name of names) assert.match(err, new RegExp(`FAIL ${name} on / at 1280 light: Error: tools/browser/product.mjs takes longer than 3 seconds`));
});

test('a check that is stopped at its limit leaves nothing running, not even what starts more in groups of its own', async () => {
  const more = "let n = 0; const {spawn} = require('node:child_process'); setInterval(() => { if (n++ < 300) spawn(process.execPath, ['-e', 'setTimeout(() => {}, 60000)', process.argv[1]], {detached: true, stdio: 'ignore'}); }, 5); setTimeout(() => process.exit(), 60000);";
  const root = repository('', `import {spawn} from 'node:child_process'; import {writeFileSync} from 'node:fs'; export default async ({browser}) => { await browser.newPage(); const mark = process.argv[1]; spawn(process.execPath, ['-e', ${JSON.stringify(more)}, mark], {detached: true, stdio: 'ignore'}); await new Promise(go => setTimeout(go, 400)); writeFileSync(new URL('../../build/started', import.meta.url), ''); await new Promise(() => setInterval(() => {}, 1000)); };`);
  const left = () => execFileSync('ps', ['-Ao', 'pid=,args='], {encoding: 'utf8'}).split('\n').filter(line => line.includes(root)).map(line => parseInt(line, 10));
  const {status} = await check(root, {ENGINES: names[0]}, () => existsSync(join(root, 'build/started')) && (assert.ok(left().length > 2, 'there is something to stop'), true));
  assert.equal(status, null, 'it was stopped');
  for (let n = 0; n < 50; n++) { if (!left().length) return; await new Promise(go => setTimeout(go, 100)); }
  const stay = left(); stay.forEach(pid => process.kill(pid, 'SIGKILL')); assert.fail(`${stay.length} processes it started are still there`);
});

test('the small screen is one to touch, with two pixels to one', async () => {
  const root = repository('<script>if (innerWidth < 800 ? devicePixelRatio === 2 && "ontouchstart" in window : devicePixelRatio === 1) throw new Error("as on the desk");</script>'), {status, err} = await check(root);
  assert.equal(status, 1);
  for (const name of names) for (const width of [390, 1280]) assert.match(err, new RegExp(`${name} / at ${width} light: as on the desk`));
});

test('a website without its own test is a fault', async () => {
  const {status, err} = await check(repository('', null));
  assert.equal(status, 1); assert.match(err, /product[.]mjs is not there/);
});

test('an address that is none is refused, a folder leads on, and the server goes on', async () => {
  const root = repository(''), site = await serve(join(root, 'build/site'));
  mkdirSync(join(root, 'build/site/docs/a b'), {recursive: true}); writeFileSync(join(root, 'build/site/docs/a b/index.html'), 'the guide');
  try {
    const led = await fetch(site.address + '/docs/a%20b?q=1', {redirect: 'manual'});
    assert.deepEqual([led.status, led.headers.get('location')], [301, '/docs/a%20b/?q=1']);
    assert.equal(await (await fetch(site.address + '/docs/a%20b')).text(), 'the guide');
    assert.equal((await fetch(site.address + '/docs')).status, 404);     // a folder without a page
    assert.equal((await fetch(site.address + '/%')).status, 400);
    assert.equal((await fetch(site.address + '/')).status, 200);
    assert.equal((await fetch(site.address + '/nowhere')).status, 404);
  } finally { site.close(); }
});

for (const name of names) test(`Escape closes the menu of a phone and gives the focus back: ${name}`, async () => {
  const root = repository('');
  copyFileSync(join(here, '../site/frame.js'), join(root, 'build/site/frame.js')); copyFileSync(join(here, '../site/style.css'), join(root, 'build/site/style.css'));
  writeFileSync(join(root, 'build/site/index.html'), page('').replace('<main>', '<link rel="stylesheet" href="/style.css"><header class="top"><div class="in"><button id="menu" aria-expanded="false" aria-controls="tools">Menu</button><div class="tools" id="tools"><nav class="links"><a href="/">One</a></nav><button id="theme">Light</button></div></div></header><main><input id="other" aria-label="Other">') + '<script>const root = 1, menu = 2, tools = 3, night = 4; function show() {}</script><script src="/frame.js"></script>');     // names a website may use too
  const site = await serve(join(root, 'build/site'));
  let browser;
  try {
    browser = await playwright[name].launch(name === 'chromium' ? {channel: process.env.BROWSER_CHANNEL, executablePath: process.env.CHROMIUM} : {});
    const at = await browser.newPage({viewport: {width: 390, height: 844}}), focus = () => at.evaluate(() => document.activeElement.id);
    await at.goto(site.address);
    for (const _ of [1, 2]) {
      await at.click('#menu'); assert.ok(await at.isVisible('#tools')); assert.equal(await at.getAttribute('#menu', 'aria-expanded'), 'true');
      await at.focus('#theme'); await at.keyboard.press('Escape');
      assert.ok(!await at.isVisible('#tools')); assert.equal(await at.getAttribute('#menu', 'aria-expanded'), 'false'); assert.equal(await focus(), 'menu');
    }
    await at.focus('#other'); await at.keyboard.press('Escape'); assert.equal(await focus(), 'other');
  } finally { await browser?.close(); site.close(); }
});
