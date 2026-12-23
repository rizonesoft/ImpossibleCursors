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
from xml.etree import ElementTree

from PIL import Image, ImageChops, ImageDraw, ImageStat

from check_icons import render
import palette

ROOT = Path(__file__).resolve().parents[1]
SIZES = (16, 20, 24, 32, 48, 64, 72, 96, 128, 256)
STATUSES = ("draft", "generated", "hand-authored")
FAMILIES = {"apps": SIZES, "system-16": (16,), "system-24": (20, 24), "system-main": SIZES[3:],
            "later": SIZES}
GROUNDS = {"light": 243, "dark": 32}


def hashes(root):
    entries = {}
    for line in (root / "icons/color/SOURCES.sha256").read_text().splitlines():
        digest, path = line.split("  ", 1)
        if path in entries:
            raise ValueError(f"duplicate fingerprint {path}")
        entries[path] = digest
    return entries


def drawings(directory, names):
    return {f"icons/{directory}/{name}{suffix}.svg" for name in names for suffix in ("", ".16", ".24")}


def inventory(root, family="apps"):
    """List the families of one group: an approved record of design/, or the system families drawn after it."""
    directory, file, count, key = ("apps", "apps", 40, "programs") if family == "apps" else (
        "src", "system-icons", 88, "icons")
    design = json.loads((root / f"design/{file}.json").read_bytes())
    names = sorted(Path(f).stem for f in design["files"] if f.count(".") == 1)
    later = {}
    if directory == "src":
        records = json.loads((root / "icons/status.json").read_bytes())
        later = {name: record for name, record in records.items()
                 if not name.startswith("app_") and name not in names}
    expected = drawings(directory, names)
    actual = {p.relative_to(root).as_posix() for p in (root / "icons" / directory).rglob("*") if p.is_file()}
    extra = drawings(directory, later)
    if (len(names) != count or len(set(names)) != design[key] or sorted(expected) != sorted(design["files"])
            or actual != expected | extra):
        raise ValueError(f"{family} inventory differs from the {count} approved triples and the later families "
                         f"of icons/status.json: {sorted(actual ^ (expected | extra))}")
    folder = root / "icons/color"
    if family == "later":
        if unknown := sorted(n for n, record in later.items() if record.get("status") not in STATUSES):
            raise ValueError(f"icons/status.json gives no known status to {', '.join(unknown)}")
        names = sorted(name for name, record in later.items() if record["status"] != "draft")
        known = {p.stem for part in ("apps", "src") for p in (root / "icons" / part).glob("*.svg")}
        if stray := sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*.png") if p.stem not in known):
            raise ValueError(f"exports without a drawing: {', '.join(stray)}")
    exports = {f"{size}/{name}.png" for name in names for size in SIZES if size != 20}
    found = {p.relative_to(folder).as_posix() for p in folder.rglob("*.png") if p.stem in names}
    if found != exports:
        raise ValueError(f"{family} exports differ: {sorted(found ^ exports)}")
    return names


def composite(image, level):
    result = Image.new("RGB", image.size, (level,) * 3)
    result.paste(image, mask=image.getchannel("A"))
    return result


def check_edges(svg, size, name):
    """Keep the pixel scale and expose an extra half-canvas on each side."""
    root = ElementTree.fromstring(svg)
    if root.get("viewBox") != "0 0 48 48":
        raise ValueError(f"unexpected viewBox for {name}")
    root.set("viewBox", "-24 -24 96 96")
    expanded = ElementTree.tostring(root, encoding="unicode")
    image = Image.frombytes("RGBA", (size*2, size*2), b"".join(render(expanded, size*2)))
    x, y, right, bottom = image.getchannel("A").getbbox()
    if min(x, y, size*2-right, size*2-bottom) < size//2:
        raise ValueError(f"spill outside {name} at {size} px")


def measure(root, name, size, digests, directory="apps", lookup=None):
    suffix = ".16" if size == 16 else ".24" if size <= 24 else ""
    source = f"{directory}/{name}{suffix}.svg"
    export = None if size == 20 else f"{size}/{name}.png"

    def read(folder, path):
        data = (root / folder / path).read_bytes()
        if sha256(data).hexdigest() != digests.get(path):
            raise ValueError(f"stale fingerprint {path}")
        return data

    data = read("icons", source)
    # The file check above covers the stored XML. Inspection measurements
    # describe the resolved input that produced the observed pixels.
    if b"palette:" in data:
        data = palette.transform(data, lookup if lookup is not None else palette.theme_lookup())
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
    row = dict(name=name, size=size, source=source, export=export, source_sha256=sha256(data).hexdigest(),
               export_sha256=digests.get(export), pixels_sha256=sha256(image.tobytes()).hexdigest(),
               x=x, y=y, right=right, bottom=bottom, clearance=min(x, y, size-right, size-bottom),
               weight=round(ImageStat.Stat(alpha).mean[0] / 255, 5))
    if directory == "src" and row["clearance"] == 0:
        check_edges(data.decode(), size, name)
    for ground, level in GROUNDS.items():
        luma = composite(image, level).convert("L")
        delta = ImageChops.difference(luma, Image.new("L", image.size, level))
        row[ground] = round(ImageStat.Stat(delta, alpha).mean[0], 2)
    return row, image


def check_states(states):
    if states["recycle_bin_empty"] == states["recycle_bin_full"]:
        raise ValueError("Recycle Bin states have identical rendered pixels")


ASPECTS = {
    "edges": {"clear", "soft-readable"},
    "spacing": {"separate"},
    "contrast": {"visible", "subtle-visible"},
    "identity": {"matches"},
    "weight": {"light", "normal", "bold"},
    "alignment": {"centred", "offset"},
    "clipping": {"inside", "edge-contained"},
}


def judgment(aspects):
    if len(aspects) != len(ASPECTS):
        raise ValueError("incomplete visual observations")
    for (aspect, outcomes), value in zip(ASPECTS.items(), aspects, strict=True):
        if value != "failed" and value not in outcomes:
            raise ValueError(f"invalid {aspect} in visual observations")
    return "pending" if "failed" in aspects else "pass"


# Detect process language independently of the subject or vocabulary of the art.
# A noun like "check" is also a visible tick, so distinguish assignments from icons.
WORKFLOW = re.compile(
    r"""\b(?:
        (?:inspect|review|verif|examin|assess|schedul|await|defer|skip|recheck|postpon|reschedul)\w*
        | (?:un|not\s+(?:yet\s+)?)(?:checked|seen|tested|finished|done|started|viewed|looked|evaluated|inspected|verified|reviewed)
        | (?:wait|depend|work|block)(?:s|ed|ing)?\s+(?:on|for|until|in|by)
        | (?:no|without)\s+(?:result|observation|data|evidence|report|details?|comment|notes?|decision)s?
        | (?:need|require|remain)s?\s+(?:to|checking|work|confirmation|approval)
        | (?:to|must|should|will|shall|please|could|would)\s+(?:be|do|check|follow|look|test|confirm|view|finish|complete)
        | (?:have|has|had|did|was|were)(?:n['’]t|\s+not)\s+(?:yet\s+)?(?:seen|see|looked|look|checked|check|finished|tested)
        | (?:come|go|get|circle)\s+back|return\s+to|revisit|follow\s+up
        | pending|planned|incomplete|later|tomorrow|outstanding|todo|tbd|placeholder|tbc|tba
        | (?:check|checking|checked)\s+(?:the|this|that|it|later|soon|tomorrow)
        | (?:not|none)\s+(?:yet|available|applicable|recorded|complete)
    )\b""", re.IGNORECASE | re.VERBOSE,
)


def describes_view(note):
    return not WORKFLOW.search(note) and not note.rstrip().endswith("?")


def inspection_record(measurement):
    """Read the separate field notes. Report maintenance cannot grant a pass."""
    accepted = {}
    with (ROOT / "docs/quality/system-24-inspections.csv").open(newline="") as source:
        rows = csv.reader(source)
        if next(rows, []) != ["measurement", "name", "size", "ground", "result", "note", "owner", "disposition", *ASPECTS]:
            raise ValueError("invalid visual observations header")
        for digest, name, size, ground, result, note, owner, disposition, *aspects in rows:
            key = name, size, ground
            if key in accepted or digest != measurement:
                raise ValueError(f"duplicate or stale visual observations: {name} {size} px {ground}")
            try:
                actual = judgment(aspects)
            except ValueError as error:
                raise ValueError(f"{error}: {name} {size} px {ground}") from error
            if result != actual:
                raise ValueError(f"contradictory visual observations: {name} {size} px {ground}")
            accepted[key] = result, note, owner, disposition, aspects
    return accepted


def observation_digest(measurement, name, size, verdict, note, handoff, aspects):
    """Bind a reviewed ground to its pixels, result and any repair assignment."""
    values = [measurement, name, size, verdict, note, *handoff, aspects]
    return sha256(json.dumps(values).encode()).hexdigest()


def check_identity(name, image):
    """At the mouth, full has white paper and empty has blue shadow.
    Below the tab, open exposes paper where closed has a yellow front.
    """
    if name in ("recycle_bin_empty", "recycle_bin_full"):
        paper = image.getpixel((image.width // 2, image.height // 4))[0] > 180
        expected = "recycle_bin_full" if paper else "recycle_bin_empty"
    elif name in ("folder_closed", "folder_open"):
        paper = image.getpixel((image.width // 2, int(image.height * .38)))[2] > 160
        expected = "folder_open" if paper else "folder_closed"
    else:
        return
    if name != expected:
        raise ValueError(f"{name} at {image.width} px depicts {expected}")


def verify_strips(names, sizes, report, measurement):
    # The independent inspection log is never regenerated by the measurement command.
    inspected = {}
    with (ROOT / "docs/quality/system-main-inspections.csv").open(newline="") as source:
        rows = csv.reader(source)
        if next(rows, []) != ["name", "ground", "digest"]:
            raise ValueError("invalid strip observations header")
        for name, ground, digest in rows:
            if (name, ground) in inspected:
                raise ValueError(f"duplicate strip observations: {name} {ground}")
            inspected[name, ground] = digest
    required = {(name, ground) for name in names for ground in GROUNDS}
    aspects = {*ASPECTS, "gradients", "seams", "silhouette", "overshoot"}
    pending = []
    for line in report.splitlines():
        if not line.startswith("- ") or " | " not in line:
            continue
        fields = line[2:].split(" | ")
        if len(fields) not in (4, 6):
            raise ValueError("incomplete strip observations")
        name, ground, results, description, *assignment = fields
        decisions = results.split(", ")
        if ((name, ground) not in required or len(decisions) != len(sizes)
                or not describes_view(description) or len(re.findall(r"[a-zA-Z]+", description)) < 2):
            raise ValueError(f"invalid strip observations: {name} {ground}")
        required.remove((name, ground))
        failed = False
        for size, decision in zip(sizes, decisions, strict=True):
            if decision == f"{size} pass ok":
                continue
            prefix = f"{size} pending "
            if not decision.startswith(prefix) or not set(decision[len(prefix):].split("+")) <= aspects:
                raise ValueError(f"invalid strip observations: {name} {size} px {ground}")
            failed = True
            pending.append((name, str(size), ground))
        if failed:
            if (len(assignment) != 2 or not re.fullmatch(r"owner [\w-]+/[\w-]+", assignment[0])
                    or not re.fullmatch(r"disposition D[0-9]+ T[0-9]+ §[0-9]+ \S.*", assignment[1])):
                raise ValueError(f"unassigned strip observations: {name} {ground}")
        elif assignment:
            raise ValueError(f"unexpected handoff in strip observations: {name} {ground}")
        digest = sha256(f"{measurement}\n{line}".encode()).hexdigest()
        if inspected.pop((name, ground), None) != digest:
            raise ValueError(f"stale strip observations: {name} {ground}")
    if required or inspected:
        raise ValueError(f"missing or unexpected strip observations: {sorted(required | inspected.keys())}")
    return pending


def verify(names, current, saved, report, sizes=SIZES):
    if current != saved:
        raise ValueError("stale measurements or size coverage")
    if f"Measurement SHA-256 `{sha256(current).hexdigest()}`" not in report.splitlines():
        raise ValueError("inspection does not cover the current measurements")
    if sizes == FAMILIES["system-main"]:
        return verify_strips(names, sizes, report, sha256(current).hexdigest())
    measurement = sha256(current).hexdigest()
    reviewed = set(report.splitlines())
    inspections = inspection_record(measurement) if sizes == (20, 24) else {}
    if sizes == (20, 24):
        measured = csv.DictReader(io.StringIO(current.decode()))
        clearance = {(r["name"], r["size"]): int(r["clearance"]) for r in measured}
    observed = []
    pending = []
    for line in report.splitlines():
        match = re.fullmatch(r"- ([a-z0-9_]+) [|] ([0-9]+) px [|] (.*)", line)
        if not match:
            continue
        name, size, details = match.groups()
        fields = details.split(" | ")
        if sizes == (20, 24):
            fields, decisions = fields[:-2], fields[-2:]
        if len(fields) == 3 and sizes in (SIZES, (16,)):
            # Existing app and 16 px reports share one description across grounds.
            fields.insert(1, fields[-1])
        if len(fields) not in (4, 6):
            raise ValueError("incomplete visual observations")
        unresolved = []
        for ground, verdict, note in (("light", *fields[:2]), ("dark", *fields[2:4])):
            if sizes == (20, 24):
                decision = decisions[0 if ground == "light" else 1]
                if not decision.startswith(ground + " "):
                    raise ValueError(f"missing visual observations: {name} {size} px {ground}")
                aspects = decision.split()[1:]
                digest = observation_digest(measurement, name, size, verdict, note, fields[4:], aspects)
                if f"<!-- inspected {name} {size} {ground} {digest} -->" not in reviewed:
                    raise ValueError(f"unreviewed visual observations: {name} {size} px {ground}")
                owner, disposition = fields[4:] or ["", ""]
                entry = (verdict.removeprefix(ground + " "), note, owner, disposition, aspects)
                if not describes_view(note):
                    raise ValueError(f"expected descriptive visual observations: {name} {size} px {ground}")
                if inspections.pop((name, size, ground), None) != entry:
                    raise ValueError(f"unconfirmed visual observations: {name} {size} px {ground}")
                expected_clip = "inside" if clearance[name, size] else "edge-contained"
                if aspects[-1] not in (expected_clip, "failed"):
                    raise ValueError(f"clearance contradicts visual observations: {name} {size} px {ground}")
            words = re.findall("[a-z]+", note.lower())
            if (not words or (sizes == (20, 24) and len([w for w in words if len(w) > 1]) < 2)
                    or set(words) & {"todo", "tbd", "placeholder", "tbc"}
                    or "".join(words) in {"na", "none", "pending", "notapplicable", "notavailable"}):
                raise ValueError(f"missing visual observations: {name} {size} px {ground}")
            if verdict == ground + " pending" and sizes == (20, 24):
                unresolved.append((name, size, ground))
            elif verdict != ground + " pass":
                raise ValueError("invalid visual observations")
        if unresolved:
            if (len(fields) != 6 or not re.fullmatch(r"owner [a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+", fields[4])
                    or not re.fullmatch(r"disposition D[0-9]+ T[0-9]+ §[0-9]+ .+", fields[5])):
                raise ValueError("unassigned visual observations")
            pending.extend(unresolved)
        elif len(fields) != 4:
            raise ValueError("unexpected handoff in visual observations")
        observed.append((name, size))
    expected = [(name, str(size)) for name in names for size in sizes]
    if inspections or sorted(observed) != sorted(expected):
        raise ValueError("missing or duplicate visual observations")
    return pending


def small_sheets(folder, names, images, sizes):
    """Compare small drawings in increasing order with the main drawing on the right."""
    folder.mkdir(parents=True, exist_ok=True)
    for ground, level in GROUNDS.items():
        for start in range(0, len(names), 44):
            page = Image.new("RGB", (960, 11 * 78), (level,) * 3)
            label = ImageDraw.Draw(page)
            for i, name in enumerate(names[start:start + 44]):
                x, y = (i % 4) * 240, (i // 4) * 78
                label.text((x + 12, y + 2), name, fill=(255-level,) * 3)
                for j, size in enumerate(sizes):
                    page.paste(composite(images[name, size], level), (x + 12 + j * 54, y + 40 - size // 2))
            page.save(folder / f"{ground}-{start // 44 + 1:02}.png")


def sheets(folder, names, images, sizes):
    folder.mkdir(parents=True, exist_ok=True)
    for ground, level in GROUNDS.items():
        for start in range(0, len(names), 4):
            sheet = Image.new("RGB", (sum(sizes) + 12 * (len(sizes) + 1), 4 * 264), (level,) * 3)
            for index, name in enumerate(names[start:start + 4]):
                x = 12
                if sizes == FAMILIES["system-main"]:
                    ImageDraw.Draw(sheet).text((12, index * 264 + 8), name, fill=(255-level,)*3)
                for size in sizes:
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
    parser.add_argument("family", choices=FAMILIES)
    parser.add_argument("--check", action="store_true", help="compare measurements and require all observations")
    parser.add_argument("--release", action="store_true", help="check evidence and reject pending repairs")
    parser.add_argument("--sheets", type=Path, help="write light and dark inspection sheets here")
    args = parser.parse_args()
    start = time.monotonic()
    sizes = FAMILIES[args.family]
    system = args.family != "apps"
    directory = "src" if system else "apps"
    names, digests = inventory(ROOT, args.family), hashes(ROOT)
    lookup = palette.theme_lookup() if system else None
    comparison = tuple(sorted({16, *sizes, 48})) if args.family in ("system-16", "system-24") else ()
    states = {size: {} for size in sizes}
    output = io.StringIO()
    images = {}
    writer = None
    for name in names:
        references = {}
        for reference in comparison:
            if reference not in sizes:
                ref, picture = measure(ROOT, name, reference, digests, directory, lookup)
                if args.sheets:
                    images[name, reference] = picture
                references[f"reference_{reference}_sha256"] = ref["pixels_sha256"]
        for size in sizes:
            row, image = measure(ROOT, name, size, digests, directory, lookup)
            row.update(references)
            if args.family == "system-main":
                check_identity(name, image)
            if system and name.startswith("recycle_bin_"):
                states[size][name] = row["pixels_sha256"]
            if args.sheets:
                images[name, size] = image
            if writer is None:
                writer = csv.DictWriter(output, fieldnames=list(row), lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
    if system and args.family != "later":  # the two bins are in the approved groups
        for pair in states.values():
            check_states(pair)
    path = ROOT / f"docs/quality/{args.family}.csv"
    data = output.getvalue().encode()
    if args.check or args.release:
        pending = verify(names, data, path.read_bytes(), path.with_suffix(".md").read_text(), sizes)
        for name, size, ground in pending:
            print(f"Pending repair: {name} {size} px on {ground}")
        if args.release and pending:
            raise ValueError(f"{args.family}: {len(pending)} unresolved icon repairs")
    elif not path.exists() or path.read_bytes() != data:
        save(path, data)
    if args.sheets:
        if comparison:
            small_sheets(args.sheets, names, images, comparison)
        else:
            sheets(args.sheets, names, images, sizes)
    print(f"{args.family}: {len(names) * len(sizes)} views on each ground in {time.monotonic() - start:.3f}s")


if __name__ == "__main__":
    main()
