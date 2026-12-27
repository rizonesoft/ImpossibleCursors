#!/usr/bin/env python3
"""cursors.impossibleos.co, built whole from cursors/, catalogue.json, docs/ and site/: python3 tools/website.py --out build/site"""
import gzip
import hashlib
import io
import json
import sys
import tarfile
from html import escape

from PIL import Image

import changes
import colours
import contract
import cursors as exports
import pack
import pack_inputs
import wincursor
import xcursor
from common.shell import Refused, archive, embed, main, slug

START, PROOF, WORN = "windows-11", 32, 128     # a browser takes no pointer that is larger than 128
KEYS = {"pencil": "p", "brush": "b", "eraser": "e", "fill": "f", "color-picker": "i", "rotate": "r", "dot": "d"}     # the letter that takes a tool on the sheet
INKS = [("Dark", "#1B1B1B"), ("Blue", "#0088FF"), ("Pink", "#FF5C8A"), ("Green", "#2DB84D"), ("Yellow", "#FFC800")]
FOLDERS = {**{theme: f"cursors/{theme}/xcursor" for theme in pack_inputs.REVIEWS}, "linux": "cursors"}


def png(image):
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
    return out.getvalue()


def moving(frames, delays):
    out = io.BytesIO()
    frames[0].save(out, "PNG", save_all=True, append_images=frames[1:], duration=delays, loop=0, disposal=1, blend=0)
    return out.getvalue()


def drawings(root, theme, listed, sizes):
    """{pointer: {size: [(picture, hot spot, delay)]}}, read from the files that a system reads: those for Windows of a set
    that is drawn here, because they have every size, and those for Linux of the one that is not."""
    names, made = pack_inputs.own_names(root, theme, json.loads((root / "cursors/names.json").read_bytes())), {}
    for name, row in listed.items():
        if names.get(row["css"]) != name:
            raise Refused(f"catalogue.json: {row['css']} is not a name of {name}")
        path = root / FOLDERS[theme] / row["css"]
        images = xcursor.decode(path.read_bytes(), path)
        if theme == "linux":
            steps, delays = wincursor.from_xcursor(images)
        else:       # an ANI counts in sixtieths of a second, so how long each picture stays is taken from the file for Linux
            delays = [image.delay for image in images if image.nominal == PROOF]
            file = root / f"cursors/{theme}/windows/{row['css']}{'.cur' if len(delays) == 1 else '.ani'}"
            data = file.read_bytes()
            held = wincursor.held(data)     # its sizes, and more steps of the slider of Windows than the pictures here show
            steps = [wincursor.read_cur(data, held)] if len(delays) == 1 else wincursor.read_ani(data, held)[0]
            steps = [[frame for size, frame in zip(held, step, strict=True) if size in sizes] for step in steps]
        made[name] = {size: [(step[i].image, (step[i].x, step[i].y), delay) for step, delay in zip(steps, delays, strict=True)] for i, size in enumerate(sizes)}
        if any(len({at for _, at, _ in frames}) > 1 for frames in made[name].values()):
            raise Refused(f"{theme}/{name}: its point that clicks moves")
    return made


def pointers(made):
    """The Xcursor file of each pointer with all its sizes."""
    return {name: xcursor.write([xcursor.CursorImage(size, size, size, *at, delay, image.convert("RGBa").tobytes("raw", "BGRa"))
                                 for size, frames in sizes.items() for image, at, delay in frames]) for name, sizes in made.items()}


def adwaita(root, listed, names):
    """{name: (pointer, hot spot, picture)} where the Linux set has another picture for a name than for its pointer."""
    made = {}
    for name, pointer in names.items():
        path = root / FOLDERS["linux"] / name
        if path.read_bytes() != (root / FOLDERS["linux"] / listed[pointer]["css"]).read_bytes():
            image = next(i for i in xcursor.decode(path.read_bytes(), path) if i.nominal == PROOF)
            b, g, r, a = Image.frombytes("RGBA", (image.width, image.height), image.pixels).split()
            made[name] = pointer, (image.x, image.y), png(Image.merge("RGBa", (r, g, b, a)).convert("RGBA"))
    return made


LISTED = "files.sha256"      # in every archive that is installed: what the installer compares, and what it may take away again


def installers(root):
    """{kind of archive: {name: words}} of what installs a set, with the ends of lines of its system."""
    return {"windows.zip": {p.name: p.read_text().replace("\n", "\r\n") for p in sorted((root / "install/windows").iterdir())},
            "linux.tar.gz": {"install.sh": (root / "install/linux/install.sh").read_text()}}


def with_list(files, links=()):
    """FILES and their list of sums. LINKS: {name: file}, each with the sum of its file."""
    sums = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    sums |= {name: sums[file] for name, file in dict(links).items()}
    return files | {LISTED: "".join(f"{sums[name]}  {name}\n" for name in sorted(sums)).encode()}


def linux(title, licence, files, about, links=()):
    """A theme as Linux takes it: a folder with index.theme and cursors/, packed the same way each time. LINKS: {name: file}."""
    folder = f"Impossible-{title.replace(' ', '-')}"
    held = {"index.theme": f"[Icon Theme]\nName=Impossible {title}\nComment={about}\n".encode(), **{f"cursors/{n}": d for n, d in files.items()}, **licence}
    held = with_list(held, {f"cursors/{n}": f"cursors/{file}" for n, file in dict(links).items()})
    plain = io.BytesIO()
    with tarfile.open(fileobj=plain, mode="w", format=tarfile.USTAR_FORMAT) as pack:
        for name, data in sorted(held.items()):
            entry = tarfile.TarInfo(f"{folder}/{name}")
            entry.size, entry.mode = len(data), 0o644
            pack.addfile(entry, io.BytesIO(data))
        for name, file in sorted(dict(links).items()):
            entry = tarfile.TarInfo(f"{folder}/cursors/{name}")
            entry.type, entry.linkname, entry.mode = tarfile.SYMTYPE, file, 0o777
            pack.addfile(entry)
    return gzip.compress(plain.getvalue(), 9, mtime=0)


def scaled_steps(sizes):
    """Which steps of the slider of Windows these are, in words."""
    return f"steps of {', '.join(map(str, sizes[:-1]))} and {sizes[-1]}" if len(sizes) > 1 else f"step of {sizes[0]}"


def real(size, at, theme, name, moves, *, theme_title, title):
    """A size that no browser takes as its pointer, as a picture that opens at its real size."""
    still = f"/png/{theme}/{size}/{name}.png"
    calm = f'<source media="(prefers-reduced-motion:reduce)" srcset="{still}">' if moves else ""
    return (f'<details class="real" name="real-{theme}"><summary>See {size} px at its real size</summary><div><span class="zoom" style="--n:{size};--x:{at[0]};--y:{at[1]}"><picture>{calm}'
            f'<img src="{f"/moving/{theme}/{size}/{name}.png" if moves else still}" width="{size}" height="{size}" loading="lazy" alt="{escape(title)}, {escape(theme_title)}, {size} pixels"></picture><i></i></span></div>'
            f'<p>This is a picture and not your pointer: a browser takes one up to {WORN} px. The red square is the point that clicks: {at[0]}, {at[1]}. Press the line above again to close it.</p></details>')


def build(site):
    root = site.root
    listed = json.loads((root / "catalogue.json").read_bytes())
    sets, cursors, names = listed["sets"], listed["cursors"], json.loads((root / "cursors/names.json").read_bytes())
    for name in [*sets, *cursors, *(g for g, _ in listed["groups"]), *(c["css"] for c in cursors.values())]:
        slug(name)
    # Every set has the pointers of names.json, and some have those of `more` too: OWN and HELD say what one set has.
    own = {theme: pack_inputs.own_names(root, theme, names) for theme in sets}
    listed_names = {n: d for each in own.values() for n, d in each.items()}
    older = pack_inputs.plasma(root, names)
    if set(listed_names.values()) != cursors.keys():
        raise Refused(f"catalogue.json and cursors/names.json differ: {', '.join(sorted(set(listed_names.values()) ^ cursors.keys()))}")
    held = {theme: {n: c for n, c in cursors.items() if n in own[theme].values()} for theme in sets}
    word = lambda n: cursors[n].get("second", cursors[n]["css"])     # what a browser shows without the picture
    order = [n for g, _ in listed["groups"] for n, c in cursors.items() if c["group"] == g]
    if sorted(order) != sorted(cursors):
        raise Refused(f"catalogue.json: in no group, or in two: {', '.join(sorted(n for n in cursors if order.count(n) != 1))}")
    for theme in sets:
        try:
            exports.finished(root, theme)
        except ValueError as error:
            raise Refused(str(error)) from None
    copying = {"COPYING": (root / "cursors/COPYING").read_bytes(), "AUTHORS.txt": (root / "cursors/linux/windows/AUTHORS.txt").read_bytes()}
    mit = {"LICENSE.txt": (root / "LICENSE").read_bytes()}
    has = {theme: xcursor.sizes(root, theme) for theme in sets}
    tools = installers(root)
    site.add("install.sh", tools["linux.tar.gz"]["install.sh"].encode())     # the same script fetches a set
    spots, frames, scaled, sizes, archives, version = {}, {}, {}, {}, {}, changes.newest(root)
    # Who takes one file takes the notice with it: the page of each pointer links to these.
    site.add("licence/linux.txt", copying["AUTHORS.txt"] + b"\n" + copying["COPYING"])
    site.add("licence/mit.txt", mit["LICENSE.txt"])
    for theme, about in sets.items():
        every = has[theme]
        made = drawings(root, theme, held[theme], every)
        licence, pictures = copying if theme == "linux" else mit, {}
        # The drawings as they are rendered: a source names some of its colours, and only the tools here know those names.
        drawn = {} if theme == "linux" else pack.theme_drawings(root, theme, own[theme], contract.load(root)[0])
        spots[theme] = {n: [made[n][s][0][1] for s in every] for n in held[theme]}
        frames[theme] = {n: [d for _, _, d in made[n][32]] for n in held[theme] if len(made[n][32]) > 1}
        for name in held[theme]:
            for size in every:
                here = made[name][size]
                for i, (image, _, _) in enumerate(here):
                    pictures[f"{size}/{name}{f'.{i:02}' if len(here) > 1 else ''}.png"] = data = png(image)
                    if len(here) > 1:
                        site.add(f"png/{theme}/{size}/{name}.{i:02}.png", data)
                site.add(f"png/{theme}/{size}/{name}.png", png(here[0][0]))
                if len(here) > 1:
                    site.add(f"moving/{theme}/{size}/{name}.png", moving([i for i, _, _ in here], [d for _, _, d in here]))
            suffix = "ani" if name in frames[theme] else "cur"
            data = (root / f"cursors/{theme}/windows/{cursors[name]['css']}.{suffix}").read_bytes()
            site.add(f"windows/{theme}/{name}.{suffix}", data)
            scaled[theme, name] = [] if theme == "linux" else [size for size in xcursor.SLIDER if size not in wincursor.held(data)]
            if theme != "linux":
                steps = drawn[name].frames
                if name in frames[theme]:
                    times = (steps[0].path.parent / "frames.json").read_bytes()
                    site.add(f"svg/{theme}/{name}.zip", archive({s.path.name: s.source for s in steps} | {"frames.json": times} | licence))
                else:
                    site.add(f"svg/{theme}/{name}.svg", steps[0].source)
        folder = root / f"cursors/{theme}/windows"
        # The scheme needs the files that install.inf names; the other names are for programs and stand in the repository.
        scheme = {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.name == "install.inf" or f"\n{p.name}=1" in (folder / "install.inf").read_text(encoding="utf-8-sig").replace("\r", "")}
        if theme == "linux":
            theme_files = {n: (root / FOLDERS[theme] / n).read_bytes() for n in names}, about["line"], {n: cursors[d]["css"] for n, d in older.items()}
        else:                       # one file for each drawing, with every size, and a link for each other name
            files = pointers(made)
            theme_files = {cursors[n]["css"]: data for n, data in files.items()}, about["line"], {n: cursors[d]["css"] for n, d in (own[theme] | older).items() if n != cursors[d]["css"]}
        packed = licence | {"VERSION.txt": f"Impossible Cursors {version.name}, {version.day}\nSet: {about['title']}\n{site.repository}/releases\n".encode()}
        if theme != "linux":        # what site/make.js puts together in another colour
            for path, data in colours.given(root, theme, own[theme] | older, contract.load(root)[0], title=about["title"], css={n: c["css"] for n, c in held[theme].items()},
                                            papers={n: d.decode() for n, d in packed.items()}, installer=scheme["install.inf"].decode(), tools=tools).items():
                site.add(f"parts/{path}", data)
        given = {"windows.zip": archive(with_list(scheme | packed | {n: w.encode() for n, w in tools["windows.zip"].items()})),
                 "linux.tar.gz": linux(about["title"], packed | {n: w.encode() for n, w in tools["linux.tar.gz"].items()}, *theme_files),
                 "png.zip": archive(pictures | {"hotspots.json": json.dumps({n: {s: at for s, at in zip(every, spots[theme][n])} for n in held[theme]}, indent=1).encode()} | packed)}
        for name, data in given.items():
            site.add(f"download/{theme}-{name}", data)
            sizes[theme, name] = f"{len(data) / 1e6:.1f} MB"
            archives[changes.file_name(version.name, theme, name)] = data
    site.add(f"download/{changes.SUMS}", changes.sums(archives))
    others = adwaita(root, cursors, names)
    for name, (_, _, data) in others.items():
        site.add(f"names/{slug(name.replace('_', '-'))}.png", data)
    for name in ("cursors.css", "cursors.js", "draw.js", "make.js", "own.js", "copy.js", "silk-light.jpg", "silk-dark.jpg"):
        site.add(name, (root / "site" / name).read_bytes())
    for picture in sorted((root / "site/icons").glob("*.png")):
        site.add(f"icons/{picture.name}", picture.read_bytes())
    site.add("catalogue.json", (root / "catalogue.json").read_bytes())
    head = f'<link rel="stylesheet" href="{site.stamp("cursors.css")}">\n'

    first = lambda name, value, text, on: f'<label><input type="radio" name="{name}" value="{value}"{" checked" if on else ""}>{escape(text)}</label>'
    shown = lambda n, more="": f'<img src="/png/{START}/32/{n}.png" alt="" width="32" height="32"{more}>'
    tint = lambda n, c: (f'<label><input type="radio" name="colour" value="{slug(n)}"><i style="--f:{c["fill"]};--e:{c["edge"]}"></i>{escape(c["title"])}'
                         + ("<small>easiest to see</small>" if c.get("easiest") else "") + "</label>")
    tile = lambda n: f'<a href="/cursors/{n}/" data-cursor="{n}"><span class="at">{shown(n, f""" data-shown="{n}" """)}</span><span>{escape(cursors[n]["title"])}</span></a>'
    take = lambda t, f, text: f'<a class="btn" data-take="{t}/{f}" href="/download/{t}-{f}" download="{changes.file_name(version.name, t, f)}" aria-label="{text} {sizes[t, f]}: {escape(sets[t]["title"])}">{text}<small>{sizes[t, f]}</small></a>'
    some = [n for n in order if any(n not in held[t] for t in sets)]     # not every set has these
    def group(g, title):
        mine = [n for n in order if cursors[n]["group"] == g]
        having = [t for t in sets if all(n in held[t] for n in mine)]
        note = "" if len(having) == len(sets) else "".join(f'<p data-lacks="{t}" hidden>The set {escape(s["title"])} has none of these, and a program shows its crosshair in their place.</p>' for t, s in sets.items() if t not in having)
        return f'<section><h3>{escape(title)}</h3>{note}<div class="grid"{f""" data-has="{" ".join(having)}" """ if note else ""}>{"".join(map(tile, mine))}</div></section>'
    import markdown
    # The script starts when curl has all of it. It ends itself, so what comes after it runs only when it is empty or cut.
    command = """sh -c 's=$(curl -fL https://cursors.impossibleos.co/install.sh) && sh -c "$s$(printf "\\nexit 1")" - $0 || exit 1' """ + START
    values = dict(command=escape(command), start=escape(sets[START]["title"]), copy=site.icons["copy"], version=version.name, day=version.day, notes=markdown.markdown(version.notes), releases=f"{site.repository}/releases", sets="".join(first("set", t, s["title"], t == START) for t, s in sets.items()), sizes="".join(first("size", s, f"{s} px", s == 32) for s in sorted({s for sizes in has.values() for s in sizes if s <= WORN})), line=escape(sets[START]["line"]), count=len(cursors),
                  colours=first("colour", "", "Original", True) + "".join(tint(n, c) for n, c in listed["colours"].items()),
                  groups="".join(group(g, t) for g, t in listed["groups"]), tools="".join(f'<label><input type="radio" name="tool" autocomplete="off" value="{n}" data-key="{KEYS[n]}" aria-keyshortcuts="{KEYS[n].upper()}"{" checked" if n == some[0] else ""}><span>{shown(n, f' data-shown="{n}"')}</span>{escape(cursors[n]["title"])}<kbd aria-hidden="true">{KEYS[n].upper()}</kbd></label>' for n in some),
                  inks="".join(f'<label><input type="radio" name="ink" autocomplete="off" value="{value}"{" checked" if i == 0 else ""}><i style="--f:{value}"></i>{title}</label>' for i, (title, value) in enumerate(INKS)),
                  takes="".join(f'<article><h3>{escape(s["title"])}</h3><p>{escape(s["line"])} {escape(s["licence"])}.</p>{take(t, "windows.zip", "For Windows")}{take(t, "linux.tar.gz", "For Linux")}{take(t, "png.zip", "Pictures, all sizes")}</article>' for t, s in sets.items()))
    def filled(file, values):
        text = (root / "site" / file).read_text()
        for part in ("desktop", "all", "plasma"):         # what two pages have
            text = text.replace("{{" + part + "}}\n", (root / f"site/{part}.html").read_text())
        for name, value in values.items():
            text = text.replace("{{" + name + "}}", str(value))
        if "{{" in text:
            raise Refused(f"site/{file} asks for something that is not made")
        return text
    text = filled("index.html", values)
    facts = dict(sets=[START, *(t for t in sets if t != START)], sizes=has, worn=WORN, spots=spots, frames=frames, css={n: word(n) for n in cursors}, said={n: [c["title"], c["says"]] for n, c in cursors.items()}, lines={t: s["line"] for t, s in sets.items()},
                 colours=colours.named(root), titles={t: s["title"] for t, s in sets.items()}, parts={t: site.stamp(f"parts/{t}.json") for t in sets if t != "linux"}, file=changes.file_name(version.name, "SET", "KIND"))
    site.page("", "Impossible Cursors: pointers for Windows, Mac and Linux to try live", f"Four complete sets of mouse pointers, {len(set(names.values()))} in each and {len(cursors) - len(set(names.values()))} more for drawing in three of them, sharp from 24 to {max(map(max, has.values()))} pixels. Try them on the page and download them for Windows, Linux and your own programs.",
              f'{text}<script type="application/json" id="facts">{embed(facts)}</script><script src="{site.stamp("make.js")}"></script><script src="{site.stamp("cursors.js")}"></script><script src="{site.stamp("draw.js")}"></script><script src="{site.stamp("copy.js")}"></script>\n', head=head + '<style id="worn"></style>\n', here="/")

    # The page for a look of one's own has the sets that are drawn here, and the colours of each to begin with.
    ours = {t: s for t, s in sets.items() if t != "linux"}
    base = {t: [json.loads((root / f"cursors/{t}/src/hotspots.json").read_bytes())[k].upper() for k in ("fill", "edge")] for t in ours}
    begin = lambda title, value, look: f'<button type="button" value="{value}">{look}{escape(title)}</button>'
    own = dict(values, sets="".join(first("set", t, s["title"], t == START) for t, s in ours.items()), sizes="".join(first("size", s, f"{s} px", s == 32) for s in sorted({s for t in ours for s in has[t] if s <= WORN})),
               starts=begin("Original", "", "") + "".join(begin(c["title"], f'{c["fill"]},{c["edge"]}', f'<i style="--f:{c["fill"]};--e:{c["edge"]}"></i>') for c in listed["colours"].values()),
               grounds="".join(f'<span{more} style="background:{g}">{shown("arrow", """ data-shown="arrow" """)}{shown("hand", """ data-shown="hand" """)}</span>' for g, more in (("#FFFFFF", ""), ("#C0C0C0", ""), ("#808080", ' class="hard"'), ("#000000", ""))),
               takes="".join(f'<article data-has="{t}"{"" if t == START else " hidden"}><h3>{escape(s["title"])}</h3><p>{escape(s["licence"])}.</p>{take(t, "windows.zip", "For Windows")}{take(t, "linux.tar.gz", "For Linux")}{take(t, "png.zip", "Pictures, all sizes")}</article>' for t, s in ours.items()))
    mine = facts | dict(sets=[START, *(t for t in ours if t != START)], base=base)
    site.page("make/", "Make a mouse pointer in your own colour, for Windows and Linux", "Choose the fill, the edge and its width, see your own pointer change on the page, and take the whole set of pointers for Windows or Linux. It is made in your browser.",
              f'{filled("make.html", own)}<script type="application/json" id="facts">{embed(mine)}</script>' + "".join(f'<script src="{site.stamp(f)}"></script>' for f in ("make.js", "own.js", "cursors.js", "copy.js")) + "\n", head=head + '<style id="worn"></style>\n', here="/")

    for i, name in enumerate(order):
        c, parts, having = cursors[name], [], {t: s for t, s in sets.items() if name in held[t]}
        for theme, about in having.items():
            x, y = spots[theme][name][has[theme].index(PROOF)]
            moves = name in frames[theme]
            picture = f"/moving/{theme}/96/{name}.png" if moves else f"/png/{theme}/96/{name}.png"
            # Who asks for less motion gets the first picture of it.
            calm = f'<source media="(prefers-reduced-motion:reduce)" srcset="/png/{theme}/96/{name}.png">' if moves else ""
            show = lambda alt, calm=calm, picture=picture: f'<picture>{calm}<img src="{picture}" width="96" height="96" alt="{alt}"></picture>'
            suffix = "ani" if moves else "cur"
            html = f"cursor: url({name}-{PROOF}.png) {x} {y}, {word(name)};"
            points = spots[theme][name]
            drawn = "" if theme == "linux" else f'<a class="btn" href="/svg/{theme}/{name}.zip" download>SVG, all pictures</a>' if moves else f'<a class="btn" href="/svg/{theme}/{name}.svg" download>SVG</a>'
            by = "By the GNOME Project, " if theme == "linux" else ""
            notice = f'<a href="/licence/{"linux" if theme == "linux" else "mit"}.txt">{escape(about["licence"].removesuffix(", GNOME Project"))}</a>'
            parts.append(f'<article><h2>{escape(about["title"])}</h2><div class="pad"><div>{show(f"{escape(c['title'])}, {escape(about['title'])}")}</div><div>{show("")}</div></div>'
                         f'<div class="pixels"><div class="zoom" style="--n:{PROOF};--x:{x};--y:{y}"><img src="/png/{theme}/{PROOF}/{name}.png" width="{PROOF}" height="{PROOF}" alt=""><i></i></div><p>At {PROOF} pixels.<br>The red square is the point that clicks: {x}, {y}.</p></div>'
                         + "".join(real(s, at, theme, name, moves, theme_title=about["title"], title=c["title"]) for s, at in zip(has[theme], points) if s > WORN)
                         + f'<div class="get"><a class="btn" href="/windows/{theme}/{name}.{suffix}" download>{suffix.upper()}</a>{drawn}'
                         + "".join(f'<a class="btn" href="/{"moving" if moves else "png"}/{theme}/{s}/{name}.png" download="{name}-{s}.png">{s} px<small>{at[0]}, {at[1]}</small></a>' for s, at in zip(has[theme], points))
                         + f'<p>Beside each size: the point that clicks in it. {f"A browser takes up to {WORN} px, the larger ones are for programs. " if has[theme][-1] > WORN else ""}{f"Windows makes its {scaled_steps(scaled[theme, name])} px from the nearest one, because it cannot load more in one file. " if scaled[theme, name] else ""}This line is for the picture of {PROOF} px:</p>'
                         + f'<div class="snip" style="grid-column:1/-1"><pre tabindex="0"><code>{escape(html)}</code></pre><button class="ib" type="button" aria-label="Copy the code for {escape(about["title"])}" data-copy="{escape(html)}">{site.icons["copy"]}</button></div><p>{by}{notice}.</p></div></article>')
        same = sorted(n for n, d in (listed_names | older).items() if d == name)
        apart = "".join(f'<li><img src="/names/{n.replace("_", "-")}.png" alt="" width="32" height="32"><code>{escape(n)}</code><span>{others[n][1][0]}, {others[n][1][1]}</span></li>' for n in same if n in others)
        apart = apart and f'<h3>Drawn otherwise in the Linux set</h3><p>Adwaita has a picture of its own for these names, here at {PROOF} pixels with its point that clicks:</p><ul class="own-names">{apart}</ul>'
        near = "".join(f'<a class="keep" href="/cursors/{n}/">{shown(n)}{escape(cursors[n]["title"])}</a>' for n in order if cursors[n]["group"] == c["group"] and n != name)
        asked = (f'A website asks for it as <code>{c["css"]}</code>. Linux programs use these names:' if len(having) == len(sets) else
                 f'No browser has a word for it, so a website brings the picture and names <code>{word(name)}</code> as its second choice, as in the lines above. Linux programs use these names, and ask for <code>{word(name)}</code> where a set does not have them:')
        lacks = "".join(f'<p>{escape(s["title"])} has no such pointer: Adwaita is taken as it is. There, programs use its <a class="keep" href="/cursors/{word(name)}/">{escape(cursors[word(name)]["title"].lower())}</a>.</p>' for t, s in sets.items() if t not in having)
        before, after = order[i - 1], order[(i + 1) % len(order)]
        site.page(f"cursors/{name}/", f"{c['title']} pointer for Windows, Mac and Linux, {site.name}", f"The {c['title'].lower()} pointer in {len(having)} sets, as CUR or ANI, SVG and PNG from 24 to {max(map(max, has.values()))} pixels, with the exact point that clicks. {c['says']}",
                  f'<main id="main" tabindex="-1" class="wrap page"><p class="trail"><a class="keep" href="/#all">All pointers</a> / <a class="keep" href="/cursors/{before}/">{escape(cursors[before]["title"])}</a> / <a class="keep" href="/cursors/{after}/">{escape(cursors[after]["title"])}</a></p>'
                  f'<header><h1>{escape(c["title"])}</h1><p>{escape(c["says"])}</p><p>These files are in the original look. <a class="keep" href="/#take">The whole set also comes in six colours</a>.</p>{lacks}</header><div class="three">{"".join(parts)}</div>'
                  f'<section><h2>Which names does it have?</h2><p>{asked}</p><ul class="names">{"".join(f"<li><code>{escape(n)}</code></li>" for n in same)}</ul>{apart}</section>'
                  f'<section><h2>From the same group</h2><div class="more">{near}</div></section></main>', head=head + f'<script src="{site.stamp("copy.js")}" defer></script>\n', here="/")


if __name__ == "__main__":
    sys.exit(main(build, __doc__))
