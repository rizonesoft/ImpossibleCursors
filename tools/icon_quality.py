"""Measure the committed icon family and optionally write native-size inspection sheets."""
import argparse
import csv
from hashlib import sha256
import io
import json
from os import replace
from tempfile import NamedTemporaryFile
from pathlib import Path
import re
import time

from PIL import Image, ImageChops, ImageStat

from check_icons import render

ROOT = Path(__file__).resolve().parents[1]
SIZES = (16, 20, 24, 32, 48, 64, 72, 96, 128, 256)
GROUNDS = {"light": 243, "dark": 32}


def hashes(root):
    entries = {}
    for line in (root / "icons/color/SOURCES.sha256").read_text().splitlines():
        digest, path = line.split("  ", 1)
        if path in entries:
            raise ValueError(f"duplicate fingerprint {path}")
        entries[path] = digest
    return entries


def inventory(root):
    design = json.loads((root / "design/apps.json").read_bytes())
    names = sorted(Path(f).stem for f in design["files"] if f.count(".") == 1)
    expected = {f"icons/apps/{name}{suffix}.svg" for name in names for suffix in ("", ".16", ".24")}
    actual = {p.relative_to(root).as_posix() for p in (root / "icons/apps").rglob("*") if p.is_file()}
    if (len(names) != 40 or len(set(names)) != design["programs"] or sorted(expected) != sorted(design["files"])
            or actual != expected):
        raise ValueError(f"application inventory differs from the 40 approved triples: {actual ^ expected}")
    exports = {f"{size}/{name}.png" for name in names for size in SIZES if size != 20}
    folder = root / "icons/color"
    found = {p.relative_to(folder).as_posix() for p in folder.rglob("*.png") if p.stem in names}
    if found != exports:
        raise ValueError(f"application exports differ: {sorted(found ^ exports)}")
    return names


def composite(image, level):
    result = Image.new("RGB", image.size, (level,) * 3)
    result.paste(image, mask=image.getchannel("A"))
    return result


def measure(root, name, size, digests):
    suffix = ".16" if size == 16 else ".24" if size <= 24 else ""
    source = f"apps/{name}{suffix}.svg"
    export = None if size == 20 else f"{size}/{name}.png"

    def read(folder, path):
        data = (root / folder / path).read_bytes()
        if sha256(data).hexdigest() != digests.get(path):
            raise ValueError(f"stale fingerprint {path}")
        return data

    data = read("icons", source)
    image = Image.frombytes("RGBA", (size, size), b"".join(render(data.decode(), size)))
    if export:
        png = read("icons/color", export)
        with Image.open(io.BytesIO(png)) as stored:
            if (stored.format != "PNG" or stored.size != image.size or stored.n_frames != 1
                    or stored.convert("RGBA").tobytes() != image.tobytes()):
                raise ValueError(f"stale pixels {export}")
    alpha = image.getchannel("A")
    box = alpha.getbbox()
    if not box:
        raise ValueError(f"blank {name} at {size}")
    x, y, right, bottom = box
    row = dict(name=name, size=size, source=source, export=export, source_sha256=digests[source],
               export_sha256=digests.get(export), pixels_sha256=sha256(image.tobytes()).hexdigest(),
               x=x, y=y, right=right, bottom=bottom, clearance=min(x, y, size-right, size-bottom),
               weight=round(ImageStat.Stat(alpha).mean[0] / 255, 5))
    for ground, level in GROUNDS.items():
        luma = composite(image, level).convert("L")
        delta = ImageChops.difference(luma, Image.new("L", image.size, level))
        row[ground] = round(ImageStat.Stat(delta, alpha).mean[0], 2)
    return row, image


def verify(names, current, saved, report):
    if current != saved:
        raise ValueError("stale measurements or size coverage")
    if f"Measurement SHA-256 `{sha256(current).hexdigest()}`" not in report.splitlines():
        raise ValueError("inspection does not cover the current measurements")
    observed = re.findall(r"^- ([a-z0-9_]+) [|] ([0-9]+) px [|] light pass [|] dark pass [|] [^\s].*$",
                          report, re.MULTILINE)
    expected = [(name, str(size)) for name in names for size in SIZES]
    if sorted(observed) != sorted(expected):
        raise ValueError("missing or duplicate visual observations")


def sheets(folder, names, images):
    folder.mkdir(parents=True, exist_ok=True)
    for ground, level in GROUNDS.items():
        for start in range(0, len(names), 4):
            sheet = Image.new("RGB", (sum(SIZES) + 12 * (len(SIZES) + 1), 4 * 264), (level,) * 3)
            for index, name in enumerate(names[start:start + 4]):
                x = 12
                for size in SIZES:
                    sheet.paste(composite(images[name, size], level), (x, index * 264 + (264 - size) // 2))
                    x += size + 12
            sheet.save(folder / f"{ground}-{start // 4 + 1:02}.png")


def save(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        staging = Path(temp.name)
        try:
            temp.write(data)
            temp.close()
            replace(staging, path)
        finally:
            staging.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", choices=["apps"])
    parser.add_argument("--check", action="store_true", help="compare measurements and require all observations")
    parser.add_argument("--sheets", type=Path, help="write light and dark inspection sheets here")
    args = parser.parse_args()
    start = time.monotonic()
    names, digests = inventory(ROOT), hashes(ROOT)
    output = io.StringIO()
    images = {}
    writer = None
    for name in names:
        for size in SIZES:
            row, image = measure(ROOT, name, size, digests)
            if args.sheets:
                images[name, size] = image
            if writer is None:
                writer = csv.DictWriter(output, fieldnames=list(row), lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
    path = ROOT / "docs/quality/apps.csv"
    data = output.getvalue().encode()
    if args.check:
        verify(names, data, path.read_bytes(), path.with_suffix(".md").read_text())
    elif not path.exists() or path.read_bytes() != data:
        save(path, data)
    if args.sheets:
        sheets(args.sheets, names, images)
    print(f"apps: {len(names) * len(SIZES)} views on each ground in {time.monotonic() - start:.3f}s")


if __name__ == "__main__":
    main()
