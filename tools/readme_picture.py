#!/usr/bin/env python3
"""Draw the showcase of README.md from the pack: python3 tools/readme_picture.py

docs/images/showcase-light.webp and showcase-dark.webp (2560 x 1760) show every icon, twenty Windows 11 cursors and the
five wallpaper pairs. docs/quality/readme-picture.json keeps the hash of both pictures and of all they were drawn from. --check
compares them and draws nothing.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile

from PIL import Image

if __package__:
    from . import identity as art
else:
    import identity as art

FOLDER = art.ROOT / "docs" / "images"
RECORD = art.ROOT / "docs" / "quality" / "readme-picture.json"
PICTURES = {"showcase-light.webp": "light", "showcase-dark.webp": "dark"}
SIZE = (1280, 880)
CURSORS = ("arrow", "help", "crosshair", "text", "hand", "grab", "grabbing", "move", "ns-resize", "ew-resize",
           "nwse-resize", "nesw-resize", "col-resize", "row-resize", "zoom-in", "zoom-out", "copy", "alias", "not-allowed", "cell")
WALLPAPERS = ("silk", "faultline", "strata", "tideglass", "vesper")


def icons():
    """Every icon of the pack in order of its name, the system icons before the programs."""
    names = [a["name"] for a in json.loads((art.ROOT / "pack/manifest.json").read_bytes())["assets"] if a["kind"] == "icon"]
    names.sort(key=lambda name: (name.startswith("app_"), name))
    return [art.ROOT / f"icons/color/96/{name.removeprefix('app_')}.png" for name in names]


def cursors():
    return [art.ROOT / f"cursors/windows-11/src/{name}.svg" for name in CURSORS]


def wallpapers(theme):
    return [art.ROOT / f"wallpapers/{name}-{theme}.jpg" for name in WALLPAPERS]


def sources():
    return [Path(__file__).resolve(), *icons(), *cursors(), *wallpapers("light"), *wallpapers("dark")]


def page(theme):
    light = theme == "light"
    glass = "rgba(255,255,255,.62)" if light else "rgba(16,28,62,.55)"
    edge = "rgba(30,60,120,.14)" if light else "rgba(255,255,255,.13)"
    tags = lambda files: "".join(f'<img src="{art.uri(file)}">' for file in files)
    return f"""<!doctype html><meta charset="utf-8"><style>
*{{box-sizing:border-box}}body{{margin:0;width:{SIZE[0]}px;height:{SIZE[1]}px;overflow:hidden;padding:32px 40px;display:flex;flex-direction:column;
gap:20px;background:url({art.uri(wallpapers(theme)[0])}) center/cover}}
section{{display:grid;background:{glass};border-radius:16px;box-shadow:inset 0 0 0 1px {edge}}}
.icons{{grid-template-columns:repeat(16,1fr);padding:16px 20px;row-gap:16px;flex:1;align-content:space-evenly;justify-items:center}}.icons img{{width:48px;height:48px}}
.cursors{{grid-template-columns:repeat(20,1fr);padding:12px 20px;justify-items:center}}.cursors img{{width:32px;height:32px}}
.walls{{display:flex;gap:16px}}.walls img{{flex:1;min-width:0;border-radius:10px;box-shadow:0 0 0 1px {edge}}}
</style><section class="icons">{tags(icons())}</section><section class="cursors">{tags(cursors())}</section>
<div class="walls">{tags(wallpapers(theme))}</div>"""


def draw(folder):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        engine = pw.chromium.launch(executable_path=art.chrome())
        try:
            tab = engine.new_page(viewport=dict(width=SIZE[0], height=SIZE[1]), device_scale_factor=2)
            for name, theme in PICTURES.items():
                tab.set_content(page(theme))
                tab.evaluate("Promise.all([...document.images].map(img => img.decode()))")
                boxes = tab.evaluate("[...document.images].map(i => { const r = i.getBoundingClientRect(); return [r.x, r.y, r.right, r.bottom] })")
                if any(x < 0 or y < 0 or right > SIZE[0] or bottom > SIZE[1] or right <= x or bottom <= y for x, y, right, bottom in boxes):
                    raise ValueError(f"{name}: a picture is clipped or missing")
                shot = folder / "shot.png"
                tab.screenshot(path=str(shot))
                with Image.open(shot) as image:
                    image.convert("RGB").save(folder / name, quality=92, method=6)
                shot.unlink()
        finally:
            engine.close()


def entry(folder):
    def digest(path):
        return sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    return dict(pictures={name: digest(folder / name) for name in PICTURES},
                sources={str(path.relative_to(art.ROOT)): digest(path) for path in sources()})


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    current = RECORD.is_file() and json.loads(RECORD.read_bytes()) == entry(FOLDER)
    if parser.parse_args(arguments).check:
        if not current:
            raise SystemExit("error: stale showcase; run python3 tools/readme_picture.py")
        return
    if current:
        return
    with tempfile.TemporaryDirectory() as tmp:
        draw(Path(tmp))
        FOLDER.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory() as other:
            record = Path(other) / RECORD.name
            record.write_text(json.dumps(entry(Path(tmp)), indent=1) + "\n")
            # The record comes last. A write that fails puts all back; a run killed before it is found by --check and mended by the next.
            art.publish(Path(tmp), FOLDER, [(record, RECORD)])


if __name__ == "__main__":
    sys.exit(main())
