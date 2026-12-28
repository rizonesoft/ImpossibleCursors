/* The built website in a real browser: node tools/common/browser/check.mjs <folder> [--all] [--every] [--pictures <folder>]
   Every page kind, on a phone and on a wide screen, by day and by night: nothing fails to load, nothing runs out of the
   page and axe finds nothing. --all: in three browsers; ENGINES=chromium,firefox names them. --every: every page, not one of each kind. Then tools/browser/product.mjs proves what only this website can do.
   Each context in which a browser finds a fault keeps its trace, five at most or TRACES=<n>: build/trace-<browser>-<n>.zip or in the folder of --pictures: npx playwright show-trace <file> */
import {copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync} from 'node:fs';
import {createRequire} from 'node:module';
import {tmpdir} from 'node:os';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {chromium, firefox, webkit} from 'playwright-core';
import {serve} from './serve.mjs';

const here = dirname(fileURLToPath(import.meta.url)), folder = resolve(process.argv[2]);
const shots = process.argv.includes('--pictures') ? resolve(process.argv[process.argv.indexOf('--pictures') + 1]) : null;
const named = process.env.ENGINES?.split(','), engines = Object.fromEntries(Object.entries({chromium, firefox, webkit}).filter(([name]) => named ? named.includes(name) : name === 'chromium' || process.argv.includes('--all')));
if (named && Object.keys(engines).length !== named.length) throw new Error(`ENGINES names a browser that is none: ${named}`);
const every = process.argv.includes('--every');
const axe = readFileSync(createRequire(import.meta.url).resolve('axe-core/axe.min.js'), 'utf8');
const names = Object.keys(JSON.parse(readFileSync(join(folder, 'site.json'))).files).filter(p => p.endsWith('index.html'));
// One page of each kind: the first of every folder depth and name.
const kinds = [...new Map(names.map(p => [p.split('/').slice(0, -2).join('/') || p, p])).values(), ...names.filter(p => p.startsWith('docs/'))];
const pages = [...new Set(['index.html', ...(every ? names : kinds), '404.html'])].map(p => '/' + p.replace(/index\.html$/, ''));
const faults = [], notes = mkdtempSync(join(tmpdir(), 'check-')), traces = shots ?? join(here, '../../../build');
const looks = [[[390, 844, 'light'], [390, 844, 'dark']], [[1280, 800, 'light'], [1280, 800, 'dark']]];     // two pages at a time: other work shares the computer

/* A step of a page can wait without end, as a promise does in Firefox without scripts, and so can the closing after it. */
const LIMIT = Number(process.env.CHECK_LIMIT || 1800) * 1000, TRACES = Number(process.env.TRACES || 5);
const within = (work, time, what) => { let clock; return Promise.race([work, new Promise((_, stop) => { clock = setTimeout(() => stop(new Error(`${what} takes longer than ${time / 1000} seconds`)), time); })]).finally(() => clearTimeout(clock)); };

/* Every context of a browser writes down what happens in it; only those that a fault was found in are kept. */
function watched(browser, engine) {
  const make = browser.newContext.bind(browser), open = new Set(), files = new Map(), places = new Map(), sizes = new Map();
  const place = context => ` on ${context.pages().map(p => p.url()).filter(u => u !== 'about:blank').pop()?.replace(/^https?:[/][/][^/]+/, '') ?? 'no page'} at ${sizes.get(context)}`;
  /* A context keeps its place and its file also when it is closed, or cannot be. */
  const at = context => places.get(context) ?? place(context), kept = new Map();     // the first fault of each trace
  let made = 0, last = null, most = 0;
  browser.newContext = async options => {
    const context = await make(options), close = context.close.bind(context), file = join(notes, `${engine}-${++made}.zip`);
    await context.tracing.start({snapshots: true});
    sizes.set(context, `${options?.viewport?.width ?? 1280} ${options?.colorScheme ?? 'light'}`);
    files.set(context, file); open.add(context); most = Math.max(most, open.size);
    context.close = async (...given) => {
      const first = !places.has(context);
      if (first) { last = context; places.set(context, place(context)); }
      try { if (first) await context.tracing.stop({path: file}); return await close(...given); } catch (error) { error.context ??= context; throw error; } finally { open.delete(context); }
    };
    return context;
  };
  return {
    say(text, context) { faults.push(text); console.error('FAIL ' + text); const file = files.get(files.has(context) ? context : [...open].pop() ?? last); if (file && !kept.has(file)) kept.set(file, text.split('\n')[0]); },
    /* Where a fault of product.mjs is: in the context it names, or in the last one it opened. */
    where: context => { const one = files.has(context) ? context : [...open].pop() ?? last; return one ? at(one) : ''; },
    most: () => most,
    async end() {
      for (const context of [...open]) await within(context.close(), Math.min(LIMIT, 30000), 'closing').catch(() => {});
      await within(browser.close(), Math.min(LIMIT, 30000), 'closing').catch(() => {});     // the end of this process ends a browser that does not answer
      mkdirSync(traces, {recursive: true});
      for (let n = 1; n <= Math.max(5, TRACES); n++) rmSync(join(traces, `trace-${engine}-${n}.zip`), {force: true});     // the names it writes, and no other
      const there = [...kept].filter(([file]) => existsSync(file));     // the one of a page that could not be closed is not there
      for (const [n, [file, text]] of there.slice(0, TRACES).entries()) { const to = join(traces, `trace-${engine}-${n + 1}.zip`); copyFileSync(file, to); console.error(`     ${text}\n       npx playwright show-trace ${to}`); }
      if (there.length > TRACES) console.error(`     ${there.length - TRACES} more pages with a fault keep no trace`);
    },
  };
}

async function look(browser, engine, say, [width, height, colorScheme]) {
  const context = await browser.newContext({viewport: {width, height}, colorScheme, reducedMotion: 'reduce', ...width < 800 && {hasTouch: true, deviceScaleFactor: 2}}), page = await context.newPage();
  let at = '';
  const tell = text => say(`${engine} ${at} at ${width} ${colorScheme}: ${text}`, context);
  page.on('pageerror', e => tell(e.message));
  page.on('console', m => m.type() === 'error' && tell(m.text()));
  page.on('response', r => r.status() >= 400 && tell(`${r.url()} answers ${r.status()}`));
  page.on('request', r => new URL(r.url()).origin !== site.address && /^http/.test(r.url()) && tell(`asks ${r.url()}`));
  try { for (at of pages) {
    await page.goto(site.address + at, {waitUntil: 'load'});
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    if (wide > 0) tell(`${wide} pixels too wide`);
    // A lazy picture out of sight is not loaded, and then nobody knows whether it is there.
    const broken = await page.evaluate(async () => {
      const all = [...document.images], done = i => i.complete || new Promise(ready => { i.onload = i.onerror = ready; setTimeout(ready, 15000); });
      for (const i of all) i.loading = 'eager';
      await Promise.all(all.map(done));
      return all.filter(i => !i.complete || !i.naturalWidth).map(i => i.currentSrc || i.src);
    });
    if (broken.length) tell(`no picture ${broken[0]}`);
    if (engine === 'chromium') {
      await page.evaluate(axe);
      const {violations} = await page.evaluate(() => axe.run(document, {runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice']}));
      for (const v of violations) tell(`${v.id}: ${v.nodes[0].target} ${v.nodes[0].failureSummary.split('\n')[1] ?? ''}`);
      if (shots && (every || at === '/' || pages.indexOf(at) < 4)) { mkdirSync(shots, {recursive: true}); await page.screenshot({path: join(shots, `${at.replace(/\W+/g, '-') || 'home'}-${width}-${colorScheme}.png`), fullPage: true}); }
    }
  } } catch (error) { tell(error.message); } finally { await context.close(); }
}

const site = await serve(folder), own = join(here, '../../browser/product.mjs');
try {
  for (const [engine, kind] of Object.entries(engines)) {
    let watch = null;
    try {
      const browser = await kind.launch(engine === 'chromium' ? {channel: process.env.BROWSER_CHANNEL, executablePath: process.env.CHROMIUM, args: ['--autoplay-policy=no-user-gesture-required']} : {});
      watch = watched(browser, engine);
      for (const pair of looks) {
        await Promise.all(pair.map(one => look(browser, engine, watch.say, one)));
      }
      const most = watch.most();
      if (!existsSync(own)) throw new Error('tools/browser/product.mjs is not there: nothing proves what only this website does');
      const {default: product} = await import(pathToFileURL(own));
      await within(product({browser, engine, address: site.address, say: (text, context) => watch.say(text + watch.where(context), context), folder, shots, most}), LIMIT, 'tools/browser/product.mjs');
    } catch (error) {
      if (watch) watch.say(`${engine}${watch.where(error.context)}: ${error.stack}`, error.context);
      else { faults.push(engine); console.error(`FAIL ${engine} does not start: ${error.message}\n     tools/common/browser/all.sh runs the check in a container that has all three`); }
    } finally {
      await watch?.end();
    }
  }
} finally {
  site.close();
  rmSync(notes, {recursive: true, force: true});
}
console.log(faults.length ? `${faults.length} faults` : `${pages.length} pages, ${Object.keys(engines).join(', ')}: all right`);
process.exit(faults.length ? 1 : 0);
