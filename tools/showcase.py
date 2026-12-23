#!/usr/bin/env python3
"""Make the website from the pack: python3 tools/showcase.py

  python3 tools/showcase.py               write site/index.html, the desktop, and site/assets.html, the list of every asset
  python3 tools/showcase.py --check       compare both with their sources and write nothing
  python3 tools/showcase.py --out FOLDER  write the whole website with a copy of the pack, as .github/workflows/pages.yml does

Every asset of pack/manifest.json has one card with one address. Nothing about an asset is typed here. The copies in
pack/ hold the bytes that the manifest names, checked while they are copied; smaller previews are made beside them.
"""
import argparse
import ctypes
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import re
import shutil
from string import Template
import sys
import tempfile

from PIL import Image

import gallery
import repository
import xcursor

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "tools" / "site"
KINDS = {"icon": "Icons", "cursor": "Cursors", "wallpaper": "Wallpapers", "identity": "Identity"}
THEMES = {"windows-11": "Windows 11", "mac": "Mac", "linux": "Adwaita"}
FOLDERS = {"folder": "Folders", "drive": "Drives", "file": "Files", "system": "System", "app": "Programs"}
PAGES = ("index.html", "assets.html")
TYPES = {".svg": "SVG", ".png": "PNG", ".jpg": "JPEG", ".ico": "Windows icon", ".html": "HTML"}


def words(name):
    text = re.sub(r"[-_/]+", " ", name.removeprefix("app_")).strip()
    return text[:1].upper() + text[1:]


def assets():
    """The assets of the manifest in the order of the page, each with its title, address and licence."""
    manifest = json.loads((ROOT / "pack/manifest.json").read_bytes())
    records, _ = gallery.inventory()
    licences = {theme["name"]: theme["licence"] for theme in manifest["themes"]}
    found = []
    for item in manifest["assets"]:
        kind, theme = item["kind"], item.get("theme")
        if kind not in KINDS or (kind == "cursor") != (theme in THEMES):
            raise ValueError(f"{item['name']}: no place on the website for {kind} {theme or ''}")
        group = records[item["name"]]["category"] if kind == "icon" else theme or kind
        found.append(dict(item, group=group, title=records[item["name"]]["label"] if kind == "icon" else words(Path(item["name"].removeprefix("programs/")).with_suffix("").as_posix() if kind == "identity" else item["name"]),
                          address=re.sub(r"[^A-Za-z0-9_-]+", "-", "-".join(filter(None, (kind, theme, item["name"])))),
                          licence=licences.get(theme, "LICENSE")))
    order = [*FOLDERS, *THEMES, *KINDS]
    found.sort(key=lambda a: (list(KINDS).index(a["kind"]), order.index(a["group"]), a["name"]))
    if len({a["address"] for a in found}) != len(found):
        raise ValueError("two assets have one address")
    return found


def frames(asset, size=32):
    """The images of a cursor at one nominal size, with its click point and its times."""
    images = [f for f in xcursor.decode((ROOT / asset["source"]).read_bytes(), asset["source"]) if f.nominal == size]
    if not images:
        raise ValueError(f"{asset['source']}: no drawing of {size} pixels")
    return images


def preview(asset, size=48):
    """The path below pack/ of the picture that a card shows, and its width and height."""
    if asset["kind"] == "icon":
        return f"icons/color/{size}/{asset['name'].removeprefix('app_')}.png", size, size
    if asset["kind"] == "cursor":
        return f"previews/{asset['theme']}/{asset['name']}.png", 32, 32
    if asset["kind"] == "wallpaper":
        return f"previews/wallpapers/{asset['name']}.webp", 320, 180
    if asset["source"].endswith(".html"):
        return f"identity/{Path(asset['name']).stem}.png", 160, 25
    if asset["source"].endswith(".svg"):
        return asset["source"], 80, 80
    return f"previews/identity/{asset['name']}.webp", 160, 90


def card(asset):
    shown = preview(asset)
    dark = "dark" in Path(asset["name"]).stem
    ground = f'class="art{" night" if dark else ""}"'
    # loading stands before src: a copy of the picture takes its attributes in order, and would load at once otherwise.
    picture = f'<img loading="lazy" src="pack/{shown[0]}" width="{shown[1]}" height="{shown[2]}" alt="" decoding="async">'
    art = f"<div {ground}>{picture}</div>"
    if asset["kind"] in ("wallpaper", "identity"):  # a small copy opens its original
        art = f'<a {ground} href="pack/{asset["source"]}" aria-label="Open {escape(asset["title"])}">{picture}</a>'
    if asset["kind"] == "icon":
        stem = asset["name"].removeprefix("app_")
        links = [(f"icons/color/{n}/{stem}.png", str(n)) for n in asset["sizes"]]
        sizes = f'<p class="sizes links"><span>PNG</span> {" ".join(f"""<a href="pack/{path}" download aria-label="{escape(asset["title"])}, PNG of {n} pixels">{n}</a>""" for path, n in links)}</p>'
        kind = "SVG"
    elif asset["kind"] == "cursor":
        spot = frames(asset)
        moves = ", moving" if len(spot) > 1 else ""
        sizes = f'<p class="sizes">{asset["sizes"][0]} to {asset["sizes"][-1]} px{moves}, click at {spot[0].x}, {spot[0].y} of {spot[0].width}</p>'
        kind = "Xcursor"
    else:
        size = asset["sizes"]
        kind = TYPES[Path(asset["source"]).suffix]
        sizes = f'<p class="sizes">{" x ".join(map(str, size)) if kind != "Windows icon" else f"{size[0]} to {size[-1]} px"}{"" if not size else ", "}{kind}</p>'.replace('px, Windows icon', 'px')
    return (f'<li id="{asset["address"]}" class="{asset["kind"]}" data-kind="{asset["kind"]}" data-group="{asset["group"]}" tabindex="-1">'
            f'{art}<h3><a href="#{asset["address"]}">{escape(asset["title"])}</a></h3>'
            f'<code>{escape(asset["name"])}</code>{sizes}<p class="take"><a href="pack/{asset["source"]}" download>{kind}'
            f'<span class="hush"> of {escape(asset["title"])}</span></a> <a href="pack/{asset["licence"]}">Licence<span class="hush"> of {escape(asset["title"])}</span></a></p></li>')


def listing(found):
    parts = []
    for kind, heading in KINDS.items():
        groups = {}
        for asset in found:
            if asset["kind"] == kind:
                groups.setdefault(asset["group"], []).append(asset)
        for group, members in groups.items():
            title = f"{heading}: {(FOLDERS | THEMES)[group]}" if group in FOLDERS | THEMES else heading
            parts.append(f'<section aria-labelledby="{kind}-{group}-title"><h2 id="{kind}-{group}-title">{title} <span>{len(members)}</span></h2>'
                         f'<ul>{"".join(map(card, members))}</ul></section>')
    return "\n".join(parts)


def desktop(found):
    """What tools/site/desktop.js needs: the wallpapers, the icons in their folders and every cursor role with its click point."""
    icons, cursors, identity = {}, {}, []
    for asset in found:
        if asset["kind"] == "icon":
            icons.setdefault(asset["group"], []).append([asset["name"].removeprefix("app_"), asset["title"], asset["address"]])
        elif asset["kind"] == "cursor":
            first = frames(asset)
            cursors.setdefault(asset["theme"], {})[asset["name"]] = [first[0].x, first[0].y, len(first) > 1]
        elif asset["kind"] == "identity":
            identity.append([asset["name"], asset["address"], preview(asset)[0]])
    pairs = {}
    for asset in found:
        if asset["kind"] == "wallpaper":
            name, theme = asset["name"].rsplit("-", 1)
            pairs.setdefault(name, []).append(theme)
    if any(sorted(both) != ["dark", "light"] for both in pairs.values()):
        raise ValueError("a wallpaper has no pair")
    defaults = json.loads((ROOT / "defaults.json").read_bytes())
    first = defaults.get("wallpaper", "silk")
    return dict(wallpapers=sorted(pairs, key=lambda n: (n != first, n)), icons=icons, folders=FOLDERS, identity=identity, cursors=cursors,
                themes={t: THEMES[t] for t in THEMES if t in cursors}, sizes=list(gallery.SIZES))


def pages(found=None):
    found = found or assets()
    read = lambda name: (SOURCES / name).read_text(encoding="utf-8")
    projects, programs = repository.family(ROOT)
    links = lambda entries: "\n".join(f'<a href="{e["address"]}">{escape(e["name"])}</a>' for e in entries)
    options = lambda names: "".join(f'<option value="{k}">{v}</option>' for k, v in names.items())
    total = f"{len(found):,}"
    counts = {kind: sum(a["kind"] == kind for a in found) for kind in KINDS}
    common = dict(css=read("site.css"), look=read("look.js").strip(), switch=read("switch.html"), total=total,
        family=links(projects), programs=links(programs), list_css=read("list.css"), list_js=read("list.js"),
        list=Template(read("list.html")).substitute(total=total, kinds=options(KINDS), themes=options(THEMES), sections=listing(found)))
    cards = re.findall(r'<li id="([^"]+)"', common["list"])
    if sorted(cards) != sorted(asset["address"] for asset in assets()):
        raise ValueError("the cards are not the assets of the manifest")
    data = json.dumps(desktop(found), separators=(",", ":")).replace("<", "\\u003c")
    return {
        "assets.html": Template(read("assets.html")).substitute(common),
        "index.html": Template(read("index.html")).substitute(common, desktop_css=read("desktop.css"), desktop_js=read("desktop.js"), data=data,
            counts="".join(f'<li><a href="assets.html?kind={k}"><b>{counts[k]}</b> {v.lower()}</a></li>' for k, v in KINDS.items())),
    }


def still(image):
    b, g, r, a = Image.frombytes("RGBA", (image.width, image.height), image.pixels).split()
    premultiplied = Image.merge("RGBa", (r, g, b, a))
    return premultiplied.convert("RGBA")


def copy(folder, found):
    """The pack beside the pages: each file with the digest of the manifest, and the small previews."""
    def put(path, wanted=None):
        data = (ROOT / path).read_bytes()
        if wanted and sha256(data).hexdigest() != wanted:
            raise ValueError(f"{path} is not the file of the manifest")
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def small(path, image, **options):
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        image.save(target, **options)
    for licence in {asset["licence"] for asset in found}:
        put(licence)
    for asset in found:
        put(asset["source"], asset["sha256"])
        if asset["kind"] == "icon":
            for size in asset["sizes"]:
                put(f"icons/color/{size}/{asset['name'].removeprefix('app_')}.png")
            for variant in asset["variants"].values():
                put(variant["source"], variant["sha256"])
        elif asset["kind"] == "cursor":
            images = [still(f) for f in frames(asset)]
            small(f"previews/{asset['theme']}/{asset['name']}.png", images[0])
            small(f"previews/{asset['theme']}/{asset['name']}-64.png", still(frames(asset, 64)[0]))
            if len(images) > 1:
                small(f"previews/{asset['theme']}/{asset['name']}.webp", images[0], save_all=True, append_images=images[1:],
                      duration=[f.delay for f in frames(asset)], loop=0, lossless=True)
        elif asset["kind"] == "wallpaper":
            with Image.open(ROOT / asset["source"]) as image:
                small(f"previews/wallpapers/{asset['name']}.webp", image.convert("RGB").resize((640, 360), Image.LANCZOS), quality=82)
                small(f"previews/wallpapers/{asset['name']}-1600.webp", image.convert("RGB").resize((1600, 900), Image.LANCZOS), quality=84)
                small(f"previews/wallpapers/{asset['name']}-2560.webp", image.convert("RGB"), quality=84)
        elif preview(asset)[0].startswith("previews/"):
            with Image.open(ROOT / asset["source"]) as image:
                image = image.convert("RGBA")
                image.thumbnail((640, 360), Image.LANCZOS)
                small(preview(asset)[0], image, quality=88)


def publish(site, made):
    """Give the folder of the pages its new pages in one step. A whole new folder is written beside it, then both change
    their names at once, so whatever stops a run, the visible pages are all old or all new and each is whole."""
    drafts = site.parent / "build"
    for left in drafts.glob("site.*"):  # by a run that was killed
        shutil.rmtree(left)
    if all((site / name).is_file() and (site / name).read_bytes() == data for name, data in made.items()):
        return
    drafts.mkdir(exist_ok=True)
    site.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="site.", dir=drafts) as draft:
        whole = Path(draft) / "site"
        shutil.copytree(site, whole)
        for name, data in made.items():
            (whole / name).write_bytes(data)
        libc = ctypes.CDLL(None, use_errno=True)
        here, exchange = -100, 2  # AT_FDCWD and RENAME_EXCHANGE of renameat2(2)
        if libc.renameat2(here, os.fsencode(whole), here, os.fsencode(site), exchange):
            raise OSError(ctypes.get_errno(), f"{site} did not get its new pages: {os.strerror(ctypes.get_errno())}")


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", type=Path)
    options = parser.parse_args(arguments)
    found = assets()
    made = pages(found)
    site = ROOT / "site"
    if options.check:
        old = [name for name, text in made.items() if not (site / name).is_file() or (site / name).read_text(encoding="utf-8") != text]
        if old:
            raise SystemExit(f"error: stale website: {', '.join(old)}; run python3 tools/showcase.py")
        return
    if options.out:
        if options.out.exists():
            raise SystemExit(f"error: {options.out} exists")
        options.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=f"{options.out.name}.", dir=options.out.parent) as draft:
            whole = Path(draft) / "site"
            copy(whole / "pack", found)
            for page in site.glob("*.html"):
                shutil.copyfile(page, whole / page.name)
            for name, text in made.items():
                (whole / name).write_text(text, encoding="utf-8")
            whole.rename(options.out)  # the folder gets its name when it is whole
        return
    publish(site, {name: text.encode() for name, text in made.items()})


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as error:
        sys.exit(f"error: {error}")
