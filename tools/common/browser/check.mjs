/* The built website in a real browser: node tools/common/browser/check.mjs <folder> [--all] [--every] [--pictures <folder>]
   Every page kind, on a phone and on a wide screen, by day and by night: nothing fails to load, nothing runs out of the
   page and axe finds nothing. --all: in three browsers. --every: every page, not one of each kind. Then tools/browser/product.mjs proves what only this website can do. */
import {existsSync, mkdirSync, readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {chromium, firefox, webkit} from 'playwright-core';
import {serve} from './serve.mjs';

const here = dirname(fileURLToPath(import.meta.url)), folder = resolve(process.argv[2]);
const shots = process.argv.includes('--pictures') ? resolve(process.argv[process.argv.indexOf('--pictures') + 1]) : null;
const engines = process.argv.includes('--all') ? {chromium, firefox, webkit} : {chromium};
const every = process.argv.includes('--every');
const axe = readFileSync(createRequire(import.meta.url).resolve('axe-core/axe.min.js'), 'utf8');
const names = Object.keys(JSON.parse(readFileSync(join(folder, 'site.json'))).files).filter(p => p.endsWith('index.html'));
// One page of each kind: the first of every folder depth and name.
const kinds = [...new Map(names.map(p => [p.split('/').slice(0, -2).join('/') || p, p])).values(), ...names.filter(p => p.startsWith('docs/'))];
const pages = [...new Set(['index.html', ...(every ? names : kinds), '404.html'])].map(p => '/' + p.replace(/index\.html$/, ''));
const faults = [], say = text => { faults.push(text); console.error('FAIL ' + text); };
const site = await serve(folder);

for (const [engine, kind] of Object.entries(engines)) {
  const browser = await kind.launch(engine === 'chromium' ? {channel: process.env.BROWSER_CHANNEL, executablePath: process.env.CHROMIUM, args: ['--autoplay-policy=no-user-gesture-required']} : {});
  await Promise.all([[390, 844, 'light'], [390, 844, 'dark'], [1280, 800, 'light'], [1280, 800, 'dark']].map(async ([width, height, colorScheme]) => {
    const context = await browser.newContext({viewport: {width, height}, colorScheme, reducedMotion: 'reduce'});
    const page = await context.newPage();
    let at = '';
    page.on('pageerror', e => say(`${engine} ${at}: ${e.message}`));
    page.on('console', m => m.type() === 'error' && say(`${engine} ${at}: ${m.text()}`));
    page.on('response', r => r.status() >= 400 && say(`${engine} ${at}: ${r.url()} answers ${r.status()}`));
    page.on('request', r => new URL(r.url()).origin !== site.address && /^http/.test(r.url()) && say(`${engine} ${at}: asks ${r.url()}`));
    for (at of pages) {
      await page.goto(site.address + at, {waitUntil: 'load'});
      const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      if (wide > 0) say(`${engine} ${at} at ${width}: ${wide} pixels too wide`);
      const broken = await page.evaluate(() => [...document.images].filter(i => i.complete && !i.naturalWidth).map(i => i.src));
      if (broken.length) say(`${engine} ${at}: no picture ${broken[0]}`);
      if (engine === 'chromium') {
        await page.evaluate(axe);
        const {violations} = await page.evaluate(() => axe.run(document, {runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice']}));
        for (const v of violations) say(`${at} at ${width} ${colorScheme}: ${v.id}: ${v.nodes[0].target} ${v.nodes[0].failureSummary.split('\n')[1] ?? ''}`);
        if (shots && (every || at === '/' || pages.indexOf(at) < 4)) { mkdirSync(shots, {recursive: true}); await page.screenshot({path: join(shots, `${at.replace(/\W+/g, '-') || 'home'}-${width}-${colorScheme}.png`), fullPage: true}); }
      }
    }
    await context.close();
  }));
  const own = join(here, '../../browser/product.mjs');
  if (existsSync(own)) await (await import(pathToFileURL(own))).default({browser, engine, address: site.address, say, folder, shots});
  await browser.close();
}
site.close();
console.log(faults.length ? `${faults.length} faults` : `${pages.length} pages, ${Object.keys(engines).join(', ')}: all right`);
process.exit(faults.length ? 1 : 0);
