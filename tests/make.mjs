/* Runs site/make.js as the page does: node tests/make.mjs <folder of /parts/> <set> <where to> '<[{kind, look, names, file}]>' */
import {createRequire} from 'node:module';
import {readFile, writeFile} from 'node:fs/promises';
import {join} from 'node:path';
const [parts, set, out, asked] = process.argv.slice(2), makeSet = createRequire(import.meta.url)('../site/make.js');
const maker = makeSet(JSON.parse(await readFile(join(parts, `${set}.json`), 'utf8')), async path => new Uint8Array(await readFile(join(parts, path))));
for (const {kind, look, names, file} of JSON.parse(asked)) await writeFile(join(out, file), await maker.archive(kind, look, names));
