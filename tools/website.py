#!/usr/bin/env python3
"""cursors.impossibleos.co, built whole from cursors/, catalogue.json, docs/ and site/: python3 tools/website.py --out build/site"""
import gzip
import io
import json
import sys
import tarfile
from html import escape

from PIL import Image

import xcursor
from common.shell import Refused, archive, embed, main, slug

SIZES = (24, 32, 48, 64, 96)
START, PROOF = "windows-11", 32
FOLDERS = {"windows-11": "cursors/windows-11/xcursor", "mac": "cursors/mac/xcursor", "linux": "cursors"}


def png(image):
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
    return out.getvalue()


def moving(frames, delays):
    out = io.BytesIO()
    frames[0].save(out, "PNG", save_all=True, append_images=frames[1:], duration=delays, loop=0, disposal=1, blend=0)
    return out.getvalue()


def drawings(root, theme, listed):
    """{pointer: {size: [(picture, hot spot, delay)]}}, read from the file that a system reads."""
    names, made = json.loads((root / "cursors/names.json").read_bytes()), {}
    for name, row in listed.items():
        if names.get(row["css"]) != name:
            raise Refused(f"catalogue.json: {row['css']} is not a name of {name}")
        path, made[name] = root / FOLDERS[theme] / row["css"], {}
        for image in xcursor.decode(path.read_bytes(), path):
            b, g, r, a = Image.frombytes("RGBA", (image.width, image.height), image.pixels).split()
            made[name].setdefault(image.nominal, []).append((Image.merge("RGBa", (r, g, b, a)).convert("RGBA"), (image.x, image.y), image.delay))
        if set(made[name]) != set(SIZES) or any(i.size != (s, s) for s, frames in made[name].items() for i, _, _ in frames):
            raise Refused(f"{theme}/{name}: its sizes are {sorted(made[name])}")
    return made


def linux(title, licence, files, about):
    """A theme as Linux takes it: a folder with index.theme and cursors/, packed the same way each time."""
    folder = f"Impossible-{title.replace(' ', '-')}"
    held = {"index.theme": f"[Icon Theme]\nName=Impossible {title}\nComment={about}\n".encode(), **{f"cursors/{n}": d for n, d in files.items()}, **licence}
    plain = io.BytesIO()
    with tarfile.open(fileobj=plain, mode="w", format=tarfile.USTAR_FORMAT) as pack:
        for name, data in sorted(held.items()):
            entry = tarfile.TarInfo(f"{folder}/{name}")
            entry.size, entry.mode = len(data), 0o644
            pack.addfile(entry, io.BytesIO(data))
    return gzip.compress(plain.getvalue(), 9, mtime=0)


def build(site):
    root = site.root
    listed = json.loads((root / "catalogue.json").read_bytes())
    sets, cursors, names = listed["sets"], listed["cursors"], json.loads((root / "cursors/names.json").read_bytes())
    for name in [*sets, *cursors, *(g for g, _ in listed["groups"]), *(c["css"] for c in cursors.values())]:
        slug(name)
    if set(names.values()) != cursors.keys():
        raise Refused(f"catalogue.json and cursors/names.json differ: {', '.join(sorted(set(names.values()) ^ cursors.keys()))}")
    order = [n for g, _ in listed["groups"] for n, c in cursors.items() if c["group"] == g]
    copying = {"COPYING": (root / "cursors/COPYING").read_bytes(), "AUTHORS.txt": (root / "cursors/linux/windows/AUTHORS.txt").read_bytes()}
    mit = {"LICENSE.txt": (root / "LICENSE").read_bytes()}
    spots, frames, sizes = {}, {}, {}
    for theme, about in sets.items():
        made = drawings(root, theme, cursors)
        licence, pictures = copying if theme == "linux" else mit, {}
        spots[theme] = {n: [made[n][s][0][1] for s in SIZES] for n in cursors}
        frames[theme] = {n: [d for _, _, d in made[n][32]] for n in cursors if len(made[n][32]) > 1}
        for name in cursors:
            for size in SIZES:
                here = made[name][size]
                for i, (image, _, _) in enumerate(here):
                    pictures[f"{size}/{name}{f'.{i:02}' if len(here) > 1 else ''}.png"] = data = png(image)
                    if len(here) > 1:
                        site.add(f"png/{theme}/{size}/{name}.{i:02}.png", data)
                site.add(f"png/{theme}/{size}/{name}.png", png(here[0][0]))
                if len(here) > 1:
                    site.add(f"moving/{theme}/{size}/{name}.png", moving([i for i, _, _ in here], [d for _, _, d in here]))
            suffix = "ani" if name in frames[theme] else "cur"
            site.add(f"windows/{theme}/{name}.{suffix}", (root / f"cursors/{theme}/windows/{cursors[name]['css']}.{suffix}").read_bytes())
            if theme != "linux":
                drawing = root / f"cursors/{theme}/src/{name}{'/00' if name in frames[theme] else ''}.svg"
                site.add(f"svg/{theme}/{name}.svg", drawing.read_bytes())
        folder = root / f"cursors/{theme}/windows"
        # The scheme needs the files that install.inf names; the other names are for programs and stand in the repository.
        scheme = {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.name == "install.inf" or f"\n{p.name}=1" in (folder / "install.inf").read_text(encoding="utf-8-sig").replace("\r", "")}
        given = {"windows.zip": archive(scheme | licence),
                 "linux.tar.gz": linux(about["title"], licence, {n: (root / FOLDERS[theme] / n).read_bytes() for n in names}, about["line"]),
                 "png.zip": archive(pictures | {"hotspots.json": json.dumps({n: {s: at for s, at in zip(SIZES, spots[theme][n])} for n in cursors}, indent=1).encode()} | licence)}
        for name, data in given.items():
            site.add(f"download/{theme}-{name}", data)
            sizes[theme, name] = f"{len(data) / 1e6:.1f} MB"
    for name in ("cursors.css", "cursors.js", "copy.js", "silk-light.jpg", "silk-dark.jpg"):
        site.add(name, (root / "site" / name).read_bytes())
    for picture in sorted((root / "site/icons").glob("*.png")):
        site.add(f"icons/{picture.name}", picture.read_bytes())
    site.add("catalogue.json", (root / "catalogue.json").read_bytes())
    head = f'<link rel="stylesheet" href="{site.stamp("cursors.css")}">\n'

    first = lambda name, value, text, on: f'<label><input type="radio" name="{name}" value="{value}"{" checked" if on else ""}>{escape(text)}</label>'
    shown = lambda n, more="": f'<img src="/png/{START}/32/{n}.png" alt="" width="32" height="32"{more}>'
    tile = lambda n: f'<a href="/cursors/{n}/" data-cursor="{n}"><span class="at">{shown(n, f""" data-shown="{n}" """)}</span><span>{escape(cursors[n]["title"])}</span></a>'
    take = lambda t, f, text: f'<a class="btn" href="/download/{t}-{f}" download>{text}<small>{sizes[t, f]}</small></a>'
    values = dict(sets="".join(first("set", t, s["title"], t == START) for t, s in sets.items()), sizes="".join(first("size", s, f"{s} px", s == 32) for s in SIZES), line=escape(sets[START]["line"]), count=len(cursors),
                  groups="".join(f'<section><h3>{escape(t)}</h3><div class="grid">{"".join(tile(n) for n in order if cursors[n]["group"] == g)}</div></section>' for g, t in listed["groups"]),
                  takes="".join(f'<article><h3>{escape(s["title"])}</h3><p>{escape(s["line"])} {escape(s["licence"])}.</p>{take(t, "windows.zip", "For Windows")}{take(t, "linux.tar.gz", "For Linux")}{take(t, "png.zip", "Pictures, all sizes")}</article>' for t, s in sets.items()))
    text = (root / "site/index.html").read_text()
    for name, value in values.items():
        text = text.replace("{{" + name + "}}", str(value))
    if "{{" in text:
        raise Refused("site/index.html asks for something that is not made")
    facts = dict(sets=[START, *(t for t in sets if t != START)], sizes=SIZES, spots=spots, frames=frames, css={n: c["css"] for n, c in cursors.items()}, said={n: [c["title"], c["says"]] for n, c in cursors.items()}, lines={t: s["line"] for t, s in sets.items()})
    site.page("", "Impossible Cursors: pointers for Windows, Mac and Linux to try live", f"Three complete sets of mouse pointers, {len(cursors)} in each, sharp from 24 to 96 pixels. Try them on the page and download them for Windows, Linux and your own programs.",
              f'{text}<script type="application/json" id="facts">{embed(facts)}</script><script src="{site.stamp("cursors.js")}"></script>\n', head=head + '<style id="worn"></style>\n', here="/")

    for i, name in enumerate(order):
        c, parts = cursors[name], []
        for theme, about in sets.items():
            x, y = spots[theme][name][SIZES.index(PROOF)]
            moves = name in frames[theme]
            picture = f"/moving/{theme}/96/{name}.png" if moves else f"/png/{theme}/96/{name}.png"
            # Who asks for less motion gets the first picture of it.
            calm = f'<source media="(prefers-reduced-motion:reduce)" srcset="/png/{theme}/96/{name}.png">' if moves else ""
            show = lambda alt, calm=calm, picture=picture: f'<picture>{calm}<img src="{picture}" width="96" height="96" alt="{alt}"></picture>'
            suffix = "ani" if moves else "cur"
            html = f"cursor: url({name}.png) {x} {y}, {c['css']};"
            parts.append(f'<article><h2>{escape(about["title"])}</h2><div class="pad"><div>{show(f"{escape(c['title'])}, {escape(about['title'])}")}</div><div>{show("")}</div></div>'
                         f'<div class="pixels"><div class="zoom" style="--n:{PROOF};--x:{x};--y:{y}"><img src="/png/{theme}/{PROOF}/{name}.png" width="{PROOF}" height="{PROOF}" alt=""><i></i></div><p>At {PROOF} pixels.<br>The red square is the point that clicks: {x}, {y}.</p></div>'
                         f'<div class="get"><a class="btn" href="/windows/{theme}/{name}.{suffix}" download>{suffix.upper()}</a>{"" if theme == "linux" else f"""<a class="btn" href="/svg/{theme}/{name}.svg" download>SVG</a>"""}'
                         + "".join(f'<a class="btn" href="/png/{theme}/{s}/{name}.png" download>{s} px</a>' for s in SIZES)
                         + f'<div class="snip" style="grid-column:1/-1"><pre tabindex="0"><code>{escape(html)}</code></pre><button class="ib" type="button" aria-label="Copy the code for {escape(about["title"])}" data-copy="{escape(html)}">{site.icons["copy"]}</button></div></div></article>')
        same = sorted(n for n, d in names.items() if d == name)
        near = "".join(f'<a href="/cursors/{n}/">{shown(n)}{escape(cursors[n]["title"])}</a>' for n in order if cursors[n]["group"] == c["group"] and n != name)
        before, after = order[i - 1], order[(i + 1) % len(order)]
        site.page(f"cursors/{name}/", f"{c['title']} pointer for Windows, Mac and Linux, {site.name}", f"The {c['title'].lower()} pointer in three sets, as CUR or ANI, SVG and PNG from 24 to 96 pixels, with the exact point that clicks. {c['says']}",
                  f'<main id="main" tabindex="-1" class="wrap page"><p class="trail"><a href="/#all">All pointers</a> / <a href="/cursors/{before}/">{escape(cursors[before]["title"])}</a> / <a href="/cursors/{after}/">{escape(cursors[after]["title"])}</a></p>'
                  f'<header><h1>{escape(c["title"])}</h1><p>{escape(c["says"])}</p></header><div class="three">{"".join(parts)}</div>'
                  f'<section><h2>Which names does it have?</h2><p>A website asks for it as <code>{c["css"]}</code>. Linux programs use these names:</p><ul class="names">{"".join(f"<li><code>{escape(n)}</code></li>" for n in same)}</ul></section>'
                  f'<section><h2>From the same group</h2><div class="more">{near}</div></section></main>', head=head + f'<script src="{site.stamp("copy.js")}" defer></script>\n', here="/")


if __name__ == "__main__":
    sys.exit(main(build, __doc__))
