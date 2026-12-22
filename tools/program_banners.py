#!/usr/bin/env python3
"""Draw the README banners of the programs: python3 tools/program_banners.py [program ...]

design/program-banners.json holds the facts of each program: its name, one line, its approved icon and a strip of pieces from
its own design. For each this writes identity/programs/<program>/banner-light.png, banner-dark.png and
social-preview.png, in the style and with the renderer of tools/identity.py. docs/quality/program-banners.json keeps the
hash of every picture and of all it was drawn from; --check compares them and draws nothing.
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


def programs():
    """The facts of every program banner, checked: a name, a line, an approved icon and a strip of known pieces."""
    facts = json.loads(FACTS.read_bytes())
    for key, fact in facts.items():
        if not re.fullmatch("[a-z][a-z0-9-]*", key):
            raise ValueError(f"{key}: a program is named in small letters, digits and hyphens")
        if set(fact) != {"name", "line", "icon", "strip"} or not all(fact.values()):
            raise ValueError(f"{key}: needs a name, a line, an icon and a strip")
        if not (art.ROOT / "icons" / "apps" / f"{fact['icon']}.svg").is_file():
            raise ValueError(f"{key}: unknown icon {fact['icon']}")
        if not all(isinstance(piece, list) and len(piece) == 2 and all(isinstance(v, str) for v in piece) for piece in fact["strip"]):
            raise ValueError(f"{key}: every piece of the strip is a text and a look")
        if not 6 <= len(fact["strip"]) <= 9:
            raise ValueError(f"{key}: a strip has six to nine pieces, not {len(fact['strip'])}")
        for text, look in fact["strip"]:
            if not look.split() or not set(look.split()) <= LOOKS:
                raise ValueError(f"{key}: unknown piece {[text, look]}")
            if look == "scene" and not (PROGRAMS / key / "scenes" / f"{text}.png").is_file():
                raise ValueError(f"{key}: unknown scene {text}")
    return facts


LOOKS = {"key", "function", "operator", "equals", "covered", "open", "hexagon", "cell", "chosen", "filled", "scene"}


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
.p img.scene{{width:78px;height:44px;border-radius:6px;box-shadow:{shade},0 0 0 1px {pick('rgba(20,40,80,.18)', 'rgba(255,255,255,.22)')}}}"""


def strip(key, fact, light):
    out = []
    for text, look in fact["strip"]:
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
    return [art.ROOT / "tools/identity.py", art.ROOT / "tools/program_banners.py", art.ROOT / f"icons/apps/{fact['icon']}.svg",
            art.ROOT / "wallpapers/silk-light.jpg", art.ROOT / "wallpapers/silk-dark.jpg", *scenes]


def entry(key, fact, folder):
    def digest(path):
        return sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    return dict(facts=sha256(json.dumps(fact, sort_keys=True).encode()).hexdigest(),
                sources={str(p.relative_to(art.ROOT)): digest(p) for p in sources(key, fact)},
                pictures={name: digest(folder / name) for name in art.PROMOS})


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


def draw(key, fact, folder):
    folder.mkdir(parents=True)
    for name, (width, height, scale) in art.PROMOS.items():
        light = name == "banner-light.png"
        html = art.page(light, width, height, name == "social-preview.png", fact["name"], fact["line"],
                        art.ROOT / "icons" / "apps" / f"{fact['icon']}.svg", strip(key, fact, light), pieces(light))
        result = art.shoot(art.chrome(), html, folder / name, width, height, scale, len(fact["strip"]), ground=True)
        with Image.open(folder / name, formats=["PNG"]) as image:
            if image.size != (width * scale, height * scale) or image.mode != "RGB":
                raise ValueError(f"{key}/{name}: invalid render")
        inked(folder / name, result["ground"], result["boxes"], scale)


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
        art.publish(fresh, PROGRAMS)
    # The record comes last: a run killed before it leaves an old record, which --check finds and the next run mends.
    text = json.dumps(record, indent=1) + "\n"
    if not RECORD.is_file() or RECORD.read_text() != text:
        draft = RECORD.with_suffix(".tmp")
        draft.write_text(text)
        draft.replace(RECORD)


if __name__ == "__main__":
    sys.exit(main())
