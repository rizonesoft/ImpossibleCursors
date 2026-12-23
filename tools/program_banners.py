#!/usr/bin/env python3
"""Draw the README banners of the programs: python3 tools/program_banners.py [program ...]

design/program-banners.json holds the facts of each program: its name, one line, its approved icon and a strip of pieces from
its own design. A program without an icon in icons/apps keeps one beside its banners, and its sizes are drawn too.
For each this writes identity/programs/<program>/banner-light.png, banner-dark.png and social-preview.png, in the style and
with the renderer of tools/identity.py. docs/quality/program-banners.json keeps the hash of every picture and of all it was
drawn from; --check compares them and draws nothing.
"""
import argparse
from hashlib import sha256
from html import escape
import io
import json
import re
from pathlib import Path
import sys
import tempfile
import xml.etree.ElementTree as ET

from PIL import Image, ImageChops

if __package__:
    from . import identity as art
else:
    import identity as art

PROGRAMS = art.ROOT / "identity" / "programs"
RECORD = art.ROOT / "docs" / "quality" / "program-banners.json"
FACTS = art.ROOT / "design" / "program-banners.json"
NUMBER = {"1": ("#0063A8", "#60CDFF"), "2": ("#18703A", "#6CDB93"), "3": ("#B3261E", "#FF8A80")}
FLAG = '<svg width="22" height="22" viewBox="0 0 22 22"><path fill="currentColor" d="M4 2h2.4v1h11.6l-3 4.5 3 4.5H6.4v8H4z"/></svg>'
# The pinned font has no root sign.
ROOT = ('<svg width="13" height="19" viewBox="0 0 13 19"><path fill="none" stroke="currentColor" stroke-width="2" '
        'stroke-linejoin="round" stroke-linecap="round" d="M1 10.5l2.2-1L6 17.5L10 1.5H12.5"/></svg>')


def picture(fact):
    """The icon of a program: a name in icons/apps, or the path of an icon drawn beside its banners."""
    return art.ROOT / (fact["icon"] if fact["icon"].endswith(".svg") else f"icons/apps/{fact['icon']}.svg")


def own_icon(fact):
    """Whether the icon belongs to these banners, so that its PNG sizes and icon.ico are made here too."""
    return fact["icon"].endswith(".svg")


SVG = "{http://www.w3.org/2000/svg}"
TAGS = {"svg", "g", "path", "circle", "ellipse", "rect", "line", "polyline", "polygon", "defs", "mask"}
LOOK = {"viewBox", "width", "height", "x", "y", "d", "cx", "cy", "r", "rx", "ry", "x1", "y1", "x2", "y2", "points", "transform", "opacity", "fill", "fill-rule",
        "clip-rule", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "id", "mask", "maskUnits", "data-layer"}


def symbol(path):
    """The drawing of a card, 40 pixels wide. It goes into the page of the browser, so only known shapes and looks are written."""
    if not path.is_file():
        raise ValueError(f"unknown symbol {path.name}")
    text = path.read_text(encoding="utf-8")
    try:
        root = ET.fromstring(text) if "<!" not in text and "<?" not in text else None
    except ET.ParseError:
        root = None
    if root is None or root.tag != SVG + "svg" or any(
            part.tag.removeprefix(SVG) not in TAGS or not set(part.attrib) <= LOOK or any("url(" in v.replace("url(#", "") for v in part.attrib.values())
            for part in root.iter()):
        raise ValueError(f"{path.name}: a symbol holds shapes alone")
    root.set("width", "40")
    root.set("height", "40")
    for part in root.iter():
        part.tag = part.tag.removeprefix(SVG)
        if part.attrib.pop("data-layer", None) == "accent":
            part.set("class", "accent")
    return ET.tostring(root, encoding="unicode")


def files(fact):
    return art.outputs() if own_icon(fact) else list(art.PROMOS)


def cards(fact):
    return fact["strip"][0][1].startswith("card")


def programs():
    """The facts of every program banner, checked: a name, a line, an approved icon and a strip of known pieces."""
    facts = json.loads(FACTS.read_bytes())
    for key, fact in facts.items():
        if not re.fullmatch("[a-z][a-z0-9-]*", key):
            raise ValueError(f"{key}: a program is named in small letters, digits and hyphens")
        if set(fact) - {"symbols"} != {"name", "line", "icon", "strip"} or not all(fact.values()):
            raise ValueError(f"{key}: needs a name, a line, an icon and a strip")
        if not picture(fact).is_file():
            raise ValueError(f"{key}: unknown icon {fact['icon']}")
        if own_icon(fact) and picture(fact) != art.ROOT / "identity/programs" / key / "icon/icon.svg":
            raise ValueError(f"{key}: its own icon belongs at identity/programs/{key}/icon/icon.svg")
        if not all(isinstance(piece, list) and len(piece) == 2 and all(isinstance(v, str) for v in piece) for piece in fact["strip"]):
            raise ValueError(f"{key}: every piece of the strip is a text and a look")
        if cards(fact) and len(fact["strip"]) != 15:
            raise ValueError(f"{key}: the cards fill three rows of five, not {len(fact['strip'])} places")
        if not cards(fact) and not 6 <= len(fact["strip"]) <= 9:
            raise ValueError(f"{key}: a strip has six to nine pieces, not {len(fact['strip'])}")
        for text, look in fact["strip"]:
            if not look.split() or not set(look.split()) <= LOOKS:
                raise ValueError(f"{key}: unknown piece {[text, look]}")
            if "card" in look.split():
                if look not in ("card", "card chosen") or not re.fullmatch(r"[A-Z][A-Za-z]+ [0-9A-F]{4}", text):
                    raise ValueError(f"{key}: unknown piece {[text, look]}")
                drawing = PROGRAMS / key / "symbols" / f"{text.split()[0]}.svg"
                symbol(drawing)
                if sha256(drawing.read_bytes()).hexdigest() != fact.get("symbols", {}).get(drawing.stem):
                    raise ValueError(f"{key}: {drawing.name} is not the drawing whose digest the facts name")
            if look == "scene" and not (PROGRAMS / key / "scenes" / f"{text}.png").is_file():
                raise ValueError(f"{key}: unknown scene {text}")
    return facts


LOOKS = {"key", "function", "operator", "equals", "covered", "open", "hexagon", "cell", "chosen", "filled", "scene", "card"}


def pieces(light):
    """The looks of the strip, in the colours of the programs' own designs."""
    pick = lambda day, night: day if light else night
    shade = pick("0 1px 2px rgba(20,40,80,.28)", "0 1px 2px rgba(0,0,0,.5)")
    return f"""
.p>b,.cells>b{{width:44px;height:44px;display:flex;align-items:center;justify-content:center;font:700 21px/1 'Plus Jakarta Sans';
border-radius:6px;color:{pick('#1B1B1B', '#F5F8FF')}}}
.key,.function,.operator{{background:{pick('#FFFFFF', '#323C49')};box-shadow:{shade}}}
.function{{font-size:17px!important}}
.operator{{color:{pick('#006A86', '#60CDFF')}!important;font-size:25px!important}}
.equals{{background:linear-gradient(#FFB057,#FF9A3C);color:#1B1B1B!important;font-size:25px!important;box-shadow:{shade}}}
.covered{{background:{pick('linear-gradient(#C3D3E4,#A9C0D8)', 'linear-gradient(#5A6F88,#48596E)')};color:{pick('#B34700', '#FFA045')}!important;box-shadow:{shade},inset 0 -2px 0 rgba(0,0,0,.16)}}
.open{{background:{pick('#FFFFFF', '#1D2631')};box-shadow:{shade}}}
.hexagon{{width:46px!important;height:52px!important;margin:-4px -3px;border-radius:0!important;box-shadow:none;clip-path:polygon(50% 0,100% 25%,100% 75%,50% 100%,0 75%,0 25%)}}
.cells{{display:flex;border-radius:7px;overflow:hidden;box-shadow:{shade}}}
.cell{{border-radius:0!important;background:{pick('#FFFFFF', '#1D2A36')};box-shadow:inset -1px 0 0 {pick('#C9D6E4', '#3A4C5E')}}}
.cell:nth-child(3n+1):not(:first-child){{border-left:2px solid {pick('#6D88A8', '#8FB0CF')}!important}}
.chosen{{background-color:{pick('#0B5CBE', '#60DDFF')};color:{pick('#FFFFFF', '#10202C')}!important}}
.filled{{color:{pick('#006A86', '#60DDFF')}!important}}
.card{{width:104px!important;height:92px!important;border-radius:9px!important;position:relative;font:400 12px 'Plus Jakarta Sans'!important;
text-align:left;background:{pick('rgba(255,255,255,.72)', 'rgba(18,32,70,.72)')};box-shadow:inset 0 0 0 1px {pick('rgba(30,60,120,.16)', 'rgba(255,255,255,.16)')}}}
.card *{{position:absolute}}.card svg{{left:12px;top:12px}}.card svg *{{position:static}}.card i{{right:11px;top:10px;font-size:11px;font-style:normal;opacity:.7}}
.card u{{left:12px;bottom:9px;text-decoration:none;opacity:.86}}.accent{{color:{pick('#0067C0', '#60CDFF')}}}
.card.chosen{{background:linear-gradient(#A66BF2,#5A22B8);color:#FFFFFF!important;box-shadow:none}}.card.chosen *{{opacity:1}}
.p img.scene{{width:78px;height:44px;border-radius:6px;box-shadow:{shade},0 0 0 1px {pick('rgba(20,40,80,.18)', 'rgba(255,255,255,.22)')}}}"""


CARDS = """body{padding:0 70px!important}.p{display:grid!important;grid-template-columns:repeat(5,104px);gap:10px!important}
.w{font-size:52px!important}.w span{font-size:38px!important}.w .i{width:66px;height:66px;margin-right:6px}
p{line-height:1.42;max-width:430px;margin-bottom:0!important}"""


def shown(fact, social):
    """The pieces of one picture: a square picture has room for the first row of cards."""
    return fact["strip"][:5] if social and cards(fact) else fact["strip"]


def strip(key, fact, light, social=False):
    out = []
    for text, look in shown(fact, social):
        if look.startswith("card"):
            name, code = text.split()
            drawing = symbol(PROGRAMS / key / "symbols" / f"{name}.svg")
            out.append(f'<b class="{look}">{drawing}<i>{escape(code)}</i><u>{escape(name)}</u></b>')
            continue
        if look == "scene":
            out.append(f'<img class="scene" src="{art.uri(PROGRAMS / key / "scenes" / (text + ".png"))}">')
            continue
        ink = f' style="color:{NUMBER[text][0 if light else 1]}!important"' if "open" in look and text in NUMBER else ""
        out.append(f'<b class="{look}"{ink}>{FLAG if text == "flag" else escape(text).replace('√', ROOT)}</b>')
    row = "".join(out)
    return f'<div class="cells">{row}</div>' if fact["strip"][0][1].startswith("cell") else row


def sources(key, fact):
    """Every file the pictures of one program are drawn from."""
    scenes = [PROGRAMS / key / "scenes" / f"{text}.png" for text, look in fact["strip"] if look == "scene"]
    scenes += [PROGRAMS / key / "symbols" / f"{text.split()[0]}.svg" for text, look in fact["strip"] if look.startswith("card")]
    if own_icon(fact):
        scenes += [picture(fact).with_name("icon-small.svg"), art.ROOT / "scripts/campaign-icon.py"]
    return [art.ROOT / "tools/identity.py", art.ROOT / "tools/program_banners.py", picture(fact),
            art.ROOT / "wallpapers/silk-light.jpg", art.ROOT / "wallpapers/silk-dark.jpg", *scenes]


def entry(key, fact, folder):
    def digest(path):
        return sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    return dict(facts=sha256(json.dumps(fact, sort_keys=True).encode()).hexdigest(),
                sources={str(p.relative_to(art.ROOT)): digest(p) for p in sources(key, fact)},
                pictures={name: digest(folder / name) for name in files(fact)})


def stale(facts):
    """The programs whose pictures are missing, changed by hand or older than what they are drawn from."""
    saved = json.loads(RECORD.read_bytes()) if RECORD.is_file() else {}
    wrong = [key for key, fact in facts.items() if saved.get(key) != entry(key, fact, PROGRAMS / key)]
    return wrong + sorted(set(saved) - set(facts))


def inked(path, ground, boxes, scale):
    """Every element of the page changed the bare ground where the browser placed it."""
    with Image.open(path, formats=["PNG"]) as image, Image.open(io.BytesIO(ground), formats=["PNG"]) as bare:
        change = ImageChops.difference(image.convert("RGB"), bare.convert("RGB")).convert("L").point(lambda v: 255 if v > 8 else 0)
    for box in boxes:
        part = change.crop([round(v * scale) for v in box])
        if part.histogram()[255] < part.width * part.height * .1:
            raise ValueError(f"{path.name}: nothing drawn at {box}")


def symbols(path, boxes, pieces, scale):
    """Every card shows its symbol, 40 pixels wide and 12 from its corner."""
    with Image.open(path, formats=["PNG"]) as image:
        for (x, y, *_), (text, _) in zip([b for b in boxes if round(b[2] - b[0]) == 104], pieces, strict=True):
            low, high = image.crop([round(v * scale) for v in (x + 12, y + 12, x + 52, y + 52)]).convert("L").getextrema()
            if high - low < 80:
                raise ValueError(f"{path.name}: the card {text} has no symbol")


def draw(key, fact, folder):
    folder.mkdir(parents=True)
    for name, (width, height, scale) in art.PROMOS.items():
        light, social = name == "banner-light.png", name == "social-preview.png"
        beside = cards(fact) and not social
        html = art.page(light, width, height, social, fact["name"], fact["line"], picture(fact),
                        strip(key, fact, light, social), pieces(light) + (CARDS if beside else ""), beside)
        result = art.shoot(art.chrome(), html, folder / name, width, height, scale, len(shown(fact, social)), ground=True)
        with Image.open(folder / name, formats=["PNG"]) as image:
            if image.size != (width * scale, height * scale) or image.mode != "RGB":
                raise ValueError(f"{key}/{name}: invalid render")
        inked(folder / name, result["ground"], result["boxes"], scale)
        if cards(fact):
            symbols(folder / name, result["boxes"], shown(fact, social), scale)
    if own_icon(fact):
        art.icons(folder, PROGRAMS / key)


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("program", nargs="*")
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args(arguments)
    facts = programs()
    unknown = set(options.program) - set(facts)
    if unknown:
        raise SystemExit(f"error: no such program: {', '.join(sorted(unknown))}")
    wrong = stale(facts)
    if options.check:
        if wrong:
            raise SystemExit(f"error: stale banners: {', '.join(wrong)}; run python3 tools/program_banners.py")
        return
    lost = [key for key in wrong if key not in facts and any((PROGRAMS / key / name).exists() for name in art.PROMOS)]
    if lost:
        raise SystemExit(f"error: {', '.join(lost)}: pictures without facts; restore the facts, or delete identity/programs/{lost[0]}")
    with tempfile.TemporaryDirectory() as tmp:
        fresh = Path(tmp) / "programs"
        fresh.mkdir()
        saved = json.loads(RECORD.read_bytes()) if RECORD.is_file() else {}
        for key in options.program or [key for key in wrong if key in facts]:
            draw(key, facts[key], fresh / key)
            saved[key] = entry(key, facts[key], fresh / key)
        record = {key: saved[key] for key in facts if key in saved}
        # The record comes last: a run killed before it leaves an old record, which --check finds and the next run mends.
        written = Path(tmp) / "record.json"
        written.write_text(json.dumps(record, indent=1) + "\n")
        art.publish(fresh, PROGRAMS, [(written, RECORD)])


if __name__ == "__main__":
    sys.exit(main())
