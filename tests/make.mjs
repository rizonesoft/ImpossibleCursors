/* Runs site/make.js as the page does: node tests/make.mjs <folder of /parts/> <set> <where to> '<[{kind, look, names, file, stop}]>'
   STOP: after so many looks at it, nobody waits for the archive any more. What was read is written in its place then.
   The kind "lengths" gives how long the pictures of a pointer are in a size: {of: [[name, size]]}. */
import {createRequire} from 'node:module';
import {readFile, writeFile} from 'node:fs/promises';
import {join} from 'node:path';
const [parts, set, out, asked] = process.argv.slice(2), makeSet = createRequire(import.meta.url)('../site/make.js');
let read = 0;
const maker = makeSet(JSON.parse(await readFile(join(parts, `${set}.json`), 'utf8')), async path => { read++; return new Uint8Array(await readFile(join(parts, path))); });
for (const {kind, look, names, file, stop, of} of JSON.parse(asked)) {
  if (kind === 'lengths') {
    const made = [];
    for (const [name, size] of of) made.push(await Promise.all((await maker.pictures(look, size, [name]))[name].map(async p => (await maker.png(p, size)).length)));
    await writeFile(join(out, file), JSON.stringify(made)); continue;
  }
  let looks = 0; read = 0;
  await writeFile(join(out, file), await maker.archive(kind, look, names, stop === undefined ? undefined : () => looks++ >= stop).catch(e => { if (stop === undefined) throw e; return JSON.stringify([e.message, read]); }));
}
