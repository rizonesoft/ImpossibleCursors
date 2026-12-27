/* Makes a set in another colour, with or without the bold edge, from the parts that tools/colours.py cut its pictures into.
   The same file runs on the page and in Node, where the tests compare what it makes with the drawings.
     const maker = makeSet(facts, read)       facts: /parts/<set>.json; read(path) gives the bytes of a file below /parts/
     await maker.pictures(look, size)         look: {fill, edge, wide}, wide: 0, 1 or 2 units, or {invert: true, wide}; {name: [RGBA pixels of each picture]}
     await maker.png(pixels, size), maker.apng([PNGs], delays, size)
     await maker.archive('windows.zip', look, names)   the bytes of an archive
     makeSet.weak(fill, edge), makeSet.nearest(fill, edge)     why a pair of colours is hard to see, and the nearest one that is not */
'use strict';
const makeSet = (() => {
  const text = new TextEncoder(), BOLD = 48, FAR = 0xffff, WIDTHS = ['plain', 'bold', 'extra'];
  const join = parts => { const all = new Uint8Array(parts.reduce((n, p) => n + p.length, 0)); let at = 0; for (const p of parts) { all.set(p, at); at += p.length; } return all; };
  /* The bytes go in by hand and not as the stream of a Blob: WebKit fetches that by an address, and calls it an error when somebody leaves the page meanwhile. */
  async function through(bytes, stream) {
    const all = new Response(stream.readable).arrayBuffer(), into = stream.writable.getWriter(), told = () => {};     // what goes wrong is told by ALL
    into.write(bytes).catch(told); into.close().catch(told);
    return new Uint8Array(await all);
  }
  const sum = async bytes => [...new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))].map(b => b.toString(16).padStart(2, '0')).join('');
  const pack = (bytes, format) => through(bytes, new CompressionStream(format)), unpack = bytes => through(bytes, new DecompressionStream('gzip'));
  /* Numbers as a file has them: little('HI', 1, 2) is a short and a long one, the low byte first. */
  function little(kinds, ...values) {
    const out = new DataView(new ArrayBuffer([...kinds].reduce((n, k) => n + {B: 1, H: 2, I: 4}[k], 0))); let at = 0;
    [...kinds].forEach((k, i) => { if (k === 'B') out.setUint8(at++, values[i]); else if (k === 'H') { out.setUint16(at, values[i], true); at += 2; } else { out.setUint32(at, values[i], true); at += 4; } });
    return new Uint8Array(out.buffer);
  }
  const longs = values => little('I'.repeat(values.length), ...values);
  const big = value => { const b = new Uint8Array(4); new DataView(b.buffer).setUint32(0, value); return b; };
  const TABLE = Uint32Array.from({length: 256}, (_, n) => { for (let i = 0; i < 8; i++) n = n & 1 ? 0xedb88320 ^ n >>> 1 : n >>> 1; return n >>> 0; });
  const crc = bytes => { let c = ~0; for (let i = 0; i < bytes.length; i++) c = TABLE[(c ^ bytes[i]) & 255] ^ c >>> 8; return ~c >>> 0; };

  const SIGN = Uint8Array.of(137, 80, 78, 71, 13, 10, 26, 10);
  const chunk = (tag, body) => { const named = join([text.encode(tag), body]); return join([big(body.length), named, big(crc(named))]); };
  async function png(pixels, size) {
    // Each line plain, and each as its difference from the line above: the shorter of the two files is taken.
    const line = size * 4, plain = new Uint8Array((line + 1) * size), up = new Uint8Array((line + 1) * size);
    for (let y = 0; y < size; y++) {
      plain.set(pixels.subarray(y * line, (y + 1) * line), y * (line + 1) + 1);
      up[y * (line + 1)] = 2;
      for (let x = 0; x < line; x++) up[y * (line + 1) + 1 + x] = pixels[y * line + x] - (y ? pixels[(y - 1) * line + x] : 0);
    }
    const [a, b] = await Promise.all([pack(plain, 'deflate'), pack(up, 'deflate')]);
    return join([SIGN, chunk('IHDR', join([big(size), big(size), Uint8Array.of(8, 6, 0, 0, 0)])), chunk('IDAT', a.length <= b.length ? a : b), chunk('IEND', new Uint8Array())]);
  }
  /* The pictures of a pointer that moves, each a PNG from above, as one PNG that moves. */
  function apng(files, delays, size) {
    const body = file => file.subarray(41, file.length - 16), out = [files[0].subarray(0, 33), chunk('acTL', join([big(files.length), big(0)]))]; let n = 0;     // 41: SIGN, IHDR and the head of IDAT
    files.forEach((file, i) => {
      out.push(chunk('fcTL', join([big(n++), big(size), big(size), big(0), big(0), Uint8Array.of(delays[i] >> 8, delays[i] & 255, 1000 >> 8, 1000 & 255, 0, 0)])));
      out.push(i ? chunk('fdAT', join([big(n++), body(file)])) : chunk('IDAT', body(file)));
    });
    return join([...out, chunk('IEND', new Uint8Array())]);
  }

  /* A CUR: [{size, point, file}], the smallest first. */
  function cur(pictures) {
    let at = 6 + 16 * pictures.length;
    const table = pictures.map(({size, point, file}) => { const row = little('BBBBHHII', size % 256, size % 256, 0, 0, ...point, file.length, at); at += file.length; return row; });
    return join([little('HHH', 0, 2, pictures.length), ...table, ...pictures.map(p => p.file)]);
  }
  /* A picture of one bit, as Windows has it from its first days: where the first plane is 1 the second one turns the colour of the
     screen round, and where the second one is 0 the screen stays as it is. Both stand on their heads, in rows of whole longs. */
  function mono(pixels, size) {
    const row = Math.ceil(size / 32) * 4, turned = new Uint8Array(row * size), kept = new Uint8Array(row * size).fill(255);
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) if (pixels[(y * size + x) * 4 + 3]) turned[(size - 1 - y) * row + (x >> 3)] |= 128 >> (x & 7);
    return join([little('IIIHHIIIIII', 40, size, size * 2, 1, 1, 0, row * size * 2, 0, 0, 2, 0), longs([0, 0xffffff]), turned, kept]);
  }
  /* Windows loads no animation in which a picture of a step begins behind byte 65535 of the step (docs/cursors.md), so the
     largest steps of its slider are left out until every one does. */
  function ani(steps, ticks, slider) {
    const all = steps[0].map(p => p.size), kept = new Set(all.filter(s => !slider.includes(s)));
    const far = sizes => { const before = all.filter(s => sizes.has(s)).slice(0, -1); return Math.max(...steps.map(step => 6 + 16 * sizes.size + step.reduce((n, p) => n + (before.includes(p.size) ? p.file.length : 0), 0))); };
    for (const size of slider) { if (far(new Set([...kept, size])) > FAR) break; kept.add(size); }
    if (far(kept) > FAR) throw new Error('Windows would not load the pointer that moves');
    const part = (tag, body) => join([text.encode(tag), little('I', body.length), body, new Uint8Array(body.length % 2)]);
    const n = steps.length, frames = steps.map(step => part('icon', cur(step.filter(p => kept.has(p.size)))));
    return part('RIFF', join([text.encode('ACON'), part('anih', longs([36, n, n, 0, 0, 0, 0, ticks[0], 3])), part('rate', longs(ticks)), part('seq ', longs(steps.map((_, i) => i))), part('LIST', join([text.encode('fram'), ...frames]))]));
  }
  /* A pointer of Linux: [{size, point, delay, pixels}], each colour already times its alpha, blue first. */
  function xcursor(images) {
    let at = 16 + 12 * images.length;
    const rows = images.map(i => { const row = longs([0xfffd0002, i.size, at]); at += 36 + i.pixels.length; return row; });
    return join([text.encode('Xcur'), longs([16, 65536, images.length]), ...rows, ...images.flatMap(i => [longs([36, 0xfffd0002, i.size, 1, i.size, i.size, ...i.point, i.delay]), i.pixels])]);
  }

  async function zip(files) {
    const parts = [], list = []; let at = 0;
    for (const [name, bytes] of Object.entries(files).sort(([a], [b]) => a < b ? -1 : 1)) {
      const small = name.endsWith('.png') ? bytes : await pack(bytes, 'deflate-raw'), title = text.encode(name);
      const facts = [20, 0, small === bytes ? 0 : 8, 0, 33, crc(bytes), small.length, bytes.length, title.length, 0];     // 33: 1 January 1980
      const row = little('HHHHHIIIHH', ...facts);
      parts.push(little('I', 0x04034b50), row, title, small);
      list.push(little('IH', 0x02014b50, 0x0314), row, little('HHHII', 0, 0, 0, 0o644 * 65536, at), title);
      at += 4 + row.length + title.length + small.length;
    }
    const listed = join(list), count = list.length / 4;
    return join([...parts, listed, little('IHHHHIIH', 0x06054b50, 0, 0, count, count, listed.length, at, 0)]);
  }
  function tar(files, links) {
    const row = (name, size, mode, kind, target = '') => {
      const h = new Uint8Array(512), put = (at, value) => h.set(text.encode(value), at), octal = (n, width) => n.toString(8).padStart(width - 1, '0') + '\0';
      if (name.length > 100 || target.length > 100) throw new Error(`${name} is too long a name`);
      put(0, name); put(100, octal(mode, 8)); put(108, octal(0, 8)); put(116, octal(0, 8)); put(124, octal(size, 12)); put(136, octal(0, 12)); put(148, ' '.repeat(8)); put(156, kind); put(157, target); put(257, 'ustar\x0000');
      put(148, h.reduce((a, b) => a + b, 0).toString(8).padStart(6, '0') + '\0 ');
      return h;
    };
    const sorted = o => Object.entries(o).sort(([a], [b]) => a < b ? -1 : 1);
    return join([...sorted(files).flatMap(([name, bytes]) => [row(name, bytes.length, 0o644, '0'), bytes, new Uint8Array(-bytes.length & 511)]), ...sorted(links).map(([name, target]) => row(name, 0, 0o777, '2', target)), new Uint8Array(1024)]);
  }

  const rgb = colour => [1, 3, 5].map(i => parseInt(colour.slice(i, i + 2), 16));
  /* The fill and the edge in their colours, and the rest: every value already times its alpha. */
  function mix(planes, at, size, [fill, edge]) {
    const n = size * size, out = new Uint8Array(n * 4), part = i => planes.subarray(at + i * n, at + (i + 1) * n);
    const f = part(0), g = part(1), a = part(2), rest = [part(3), part(4), part(5)];
    for (let i = 0; i < n; i++) if (a[i]) {
      for (let c = 0; c < 3; c++) out[i * 4 + c] = Math.min(a[i], Math.round(rest[c][i] + (f[i] * fill[c] + g[i] * edge[c]) / 255));
      out[i * 4 + 3] = a[i];
    }
    return out;
  }
  /* What turns round: more fill, sign or paint than edge and shadow. The light parts of a sign, as the bar in a red disc, stay
     see-through with the edge, so it still says what it means. White where it turns, and nothing elsewhere. */
  function mask(planes, at, size) {
    const n = size * size, out = new Uint8Array(n * 4), [f, g, , ...rest] = [0, 1, 2, 3, 4, 5].map(i => planes.subarray(at + i * n, at + (i + 1) * n));
    for (let i = 0; i < n; i++) {
      const own = rest.map(c => c[i]), sign = Math.max(...own), pale = .3 * own[0] + .59 * own[1] + .11 * own[2] > .78 * sign && sign > f[i];
      if (Math.max(f[i], sign) > g[i] && Math.max(f[i], sign) >= 96 && !pale) out.fill(255, i * 4, i * 4 + 4);
    }
    return out;
  }
  function straight(pixels) {
    const out = new Uint8Array(pixels.length);
    for (let i = 0; i < pixels.length; i += 4) { const a = pixels[i + 3]; if (a) { for (let c = 0; c < 3; c++) out[i + c] = Math.round(pixels[i + c] * 255 / a); out[i + 3] = a; } }
    return out;
  }
  function swapped(pixels) { const out = pixels.slice(); for (let i = 0; i < out.length; i += 4) { out[i] = pixels[i + 2]; out[i + 2] = pixels[i]; } return out; }

  /* The rule for the colours, the same as named() in tools/colours.py: 3 to 1 beside each other, and on every grey one of the two. */
  const LEAST = 3, light = c => { const [r, g, b] = c.map(v => v / 255 <= .04045 ? v / 255 / 12.92 : ((v / 255 + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b + .05; };
  const GREYS = Array.from({length: 256}, (_, i) => light([i, i, i])), ratio = (a, b) => a > b ? a / b : b / a;
  const fails = (a, b) => ratio(a, b) < LEAST ? 'edge' : GREYS.some(g => ratio(a, g) < LEAST && ratio(b, g) < LEAST) ? 'ground' : '';
  /* The grey from 0 to 255 on which a pair is hardest to see. */
  const hardest = (fill, edge) => { const f = light(rgb(fill)), e = light(rgb(edge)), seen = GREYS.map(g => Math.max(ratio(f, g), ratio(e, g))); return seen.indexOf(Math.min(...seen)); };
  const weak = (fill, edge) => fails(light(rgb(fill)), light(rgb(edge)));
  /* Both colours may go toward black or white in 64 steps. The smallest change of the two together wins, and in a tie the one that keeps the fill. */
  function nearest(fill, edge) {
    const ways = colour => { const from = rgb(colour); return [0, 255].flatMap(end => Array.from({length: 65}, (_, i) => { const to = from.map(v => Math.round(v + (end - v) * i / 64)); return {to, light: light(to), far: to.reduce((n, v, c) => n + (v - from[c]) ** 2, 0)}; })); };
    const edges = ways(edge).sort((a, b) => a.far - b.far); let best = null;
    for (const f of ways(fill).sort((a, b) => a.far - b.far)) for (const e of edges) {
      if (best && f.far + e.far >= best.far) break;
      if (!fails(f.light, e.light)) best = {far: f.far + e.far, fill: f.to, edge: e.to};
    }
    const hex = c => '#' + c.map(v => v.toString(16).padStart(2, '0')).join('').toUpperCase();
    return {fill: hex(best.fill), edge: hex(best.edge)};
  }

  return Object.assign((facts, read) => {
    const names = Object.keys(facts.drawings);
    /* The planes of a size, and nothing of them is kept: a set has 156 MB of them. */
    async function planes(wide, size) {
      const path = `${facts.set}/${WIDTHS[size >= BOLD ? +wide : 0]}-${size}.bin`, bytes = await read(path);
      if (await sum(bytes) !== facts.sums[path]) throw new Error(`${path} did not come whole`);
      return unpack(bytes);
    }
    const wanted = stop => { if (stop?.()) throw new Error('not wanted any more'); };
    const point = (name, size, wide) => facts.drawings[name][WIDTHS[size >= BOLD ? +wide : 0]][facts.every.indexOf(size)];
    /* The page answers while a set is made: whoever works for longer lets it have a turn. */
    let turn = 0;
    const rest = async stop => { if (Date.now() - turn > 40) { await new Promise(go => setTimeout(go)); turn = Date.now(); } wanted(stop); };
    /* Only the pictures of the names in ONLY, when it is given. STEP(size, share) hears of each drawing. */
    async function mixed(look, size, only = names, stop, step) {
      const all = await planes(look.wide, size), colours = look.invert ? null : [rgb(look.fill), rgb(look.edge)], made = {}; let at = 0;
      for (const name of names) {
        const count = facts.drawings[name].delays.length;
        if (only.includes(name)) made[name] = Array.from({length: count}, (_, i) => colours ? mix(all, at + i * 6 * size * size, size, colours) : mask(all, at + i * 6 * size * size, size));
        at += count * 6 * size * size;
        step?.(size, 1 / names.length); await rest(stop);
      }
      if (at !== all.length) throw new Error(`the parts of ${size} pixels are not those of this set`);
      return made;
    }
    async function pictures(look, size, only, stop, step) {
      const made = await mixed(look, size, only, stop, step);
      for (const list of Object.values(made)) for (const i of list.keys()) { list[i] = straight(list[i]); await rest(stop); }
      return made;
    }
    /* {drawing: [{size: its PNG} of each step]} */
    /* TELL gets how much is done, from 0 to 1: a picture of twice the size is four times the work, and each size goes through ROUNDS. */
    const meter = (tell, sizes, rounds) => { const all = rounds * sizes.reduce((a, n) => a + n * n, 0); let done = 0; return (size, share) => { done += size * size * share; tell?.(Math.min(1, done / all)); }; };
    async function files(look, sizes, only, stop, tell) {
      const made = {}, step = meter(tell, sizes, 2);
      for (const size of sizes) {
        wanted(stop);
        const all = Object.entries(await pictures(look, size, only, stop, step)).flatMap(([name, list]) => list.map((pixels, i) => [name, i, pixels]));
        const under = [];     // the names stand in the order of the drawings, whichever picture is packed first
        for (const [name, i, pixels] of all) { const steps = made[name] ??= []; under.push(Promise.resolve(look.invert ? mono(pixels, size) : png(pixels, size)).then(file => { (steps[i] ??= {})[size] = file; step(size, 1 / all.length); })); await rest(stop); }
        await Promise.all(under);
      }
      return made;
    }
    /* With the list of their sums, which the installer compares; each link has the sum of its file. */
    async function listed(files, links = {}, folder = '') {
      const sums = {};
      await Promise.all(Object.entries(files).map(async ([name, bytes]) => { sums[name] = await sum(bytes); }));
      for (const [name, file] of Object.entries(links)) sums[name] = sums[`${folder}cursors/${file}`];
      const lines = Object.keys(sums).sort().map(name => `${sums[name]}  ${name.slice(folder.length)}\n`);
      return {...files, [`${folder}files.sha256`]: text.encode(lines.join(''))};
    }
    /* NAMES: {title: 'Mac, yellow with a bold edge', id: 'mac-yellow-bold', theme: 'Mac Yellow Bold', line}. STOP() is true when nobody waits for it any more, and TELL(share) hears how much is done. */
    async function archive(kind, look, names, stop, tell) {
      if (look.invert && kind !== 'windows.zip') throw new Error('only Windows turns round what is behind a pointer');
      const papers = {};
      for (const [name, words] of Object.entries(facts.papers)) papers[name] = text.encode(words.replace(`Set: ${facts.title}\n`, `Set: ${names.title}\n`));
      for (const [name, words] of Object.entries(facts.tools[kind] || {})) papers[name] = text.encode(words);
      if (kind === 'windows.zip') {
        const used = [...new Set(facts.roles.map(([, drawing]) => drawing))], made = await files(look, facts.every, used, stop, tell), out = {}, done = {};
        for (const [file, name] of facts.roles) {
          const steps = done[name] ??= made[name].map(step => facts.every.map(size => ({size, point: point(name, size, look.wide), file: step[size]})));
          out[file] = steps.length > 1 ? ani(steps, facts.drawings[name].ticks, facts.slider) : cur(steps[0]);
        }
        const words = facts.installer.replaceAll(`Impossible-${facts.set}`, `Impossible-${names.id}`).replaceAll(`"Impossible ${facts.set}"`, `"Impossible ${names.id.replaceAll('-', ' ')}"`);
        return zip(await listed({...out, 'install.inf': text.encode(words), ...papers}));
      }
      if (kind === 'linux.tar.gz') {
        const folder = `Impossible-${names.theme.replaceAll(' ', '-')}`, images = {}, out = {}, links = {}, step = meter(tell, facts.sizes, 1);
        for (const size of facts.sizes) {
          wanted(stop);
          for (const [name, list] of Object.entries(await mixed(look, size, undefined, stop, step)))
            list.forEach((pixels, i) => (images[name] ??= []).push({size, point: point(name, size, look.wide), delay: facts.drawings[name].delays[i], pixels: swapped(pixels)}));
        }
        for (const [name, list] of Object.entries(images)) out[`${folder}/cursors/${facts.drawings[name].css}`] = xcursor(list);
        for (const [name, target] of Object.entries(facts.links)) links[`${folder}/cursors/${name}`] = target;
        out[`${folder}/index.theme`] = text.encode(`[Icon Theme]\nName=Impossible ${names.theme}\nComment=${names.line}\n`);
        for (const [name, bytes] of Object.entries(papers)) out[`${folder}/${name}`] = bytes;
        return pack(tar(await listed(out, links, `${folder}/`), links), 'gzip');
      }
      const out = {...papers}, points = {};
      for (const [name, steps] of Object.entries(await files(look, facts.sizes, undefined, stop, tell))) {
        steps.forEach((step, i) => { for (const size of facts.sizes) out[`${size}/${name}${steps.length > 1 ? '.' + String(i).padStart(2, '0') : ''}.png`] = step[size]; });
        points[name] = Object.fromEntries(facts.sizes.map(size => [size, point(name, size, look.wide)]));
      }
      return zip({...out, 'hotspots.json': text.encode(JSON.stringify(points, null, 1))});
    }
    return {pictures, png, apng, point, archive};
  }, {weak, nearest, hardest});
})();
if (typeof module !== 'undefined') module.exports = makeSet;
