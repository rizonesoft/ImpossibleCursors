"""Extract the pinned art inventory or check palette.json against it."""

import argparse
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.parsers import expat

if __package__:
    from . import os_probe
else:
    import os_probe

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/icons.md"
SEED = "15ee410e2ee86a61d4290686080bc6fca7078399"
# Interim Brand swatches until OS D08 T03 §9 publishes color.themes.high-contrast.
BRAND_CONTRAST = {
    "window_bg": "#000000",
    "text_primary": "#FFFFFF",
    "accent": "#00FFFF",
    "text_on_accent": "#000000",
}
OS_TOKENS = "docs/design/tokens.json"
ROLE = re.compile(r"[a-z][a-z0-9]*(?:\.[a-z0-9]+)+")
HEX = re.compile(r"#[0-9A-F]{6}")
PAINT = {"fill", "stroke", "stop-color", "flood-color"}
OPACITY = {"opacity", "fill-opacity", "stroke-opacity", "stop-opacity"}
# Ordered by the surfaces in the original Palette section.
GUIDE = {
    "Folders": [
        ("manila.front.top", "FFD75E"),
        ("manila.front.bottom", "F5B82E"),
        ("manila.back.top", "F0B429"),
        ("manila.back.bottom", "D9920F"),
        ("manila.tab", "E8A317"),
        ("paper.white", "FFFFFF"),
    ],
    "System objects": [
        ("logo.blue.light", "2EB5F0"),
        ("logo.blue.mid", "2185E6"),
        ("logo.blue.dark", "155CDE"),
        ("folder.glyph.top", "3AA0F5"),
        ("folder.glyph.bottom", "1565D8"),
    ],
    "Neutrals": [("neutral.100", "E6EBF1"), ("neutral.900", "3D4753")],
    "The Recycle Bin": [
        ("glass.interior.dark", "4E6680"),
        ("glass.interior.light", "8CA6C2"),
        ("glass.rim.light", "E8F0F8"),
        ("glass.rim.dark", "7D93AD"),
        ("glass.body.light", "E4F0FB"),
        ("glass.body.dark", "93B0D0"),
    ],
    "The terminal": [
        ("terminal.slate.top", "3A4452"),
        ("terminal.slate.bottom", "1E252E"),
        ("terminal.prompt", "40DAF2"),
    ],
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, f"duplicate key {key}")
        obj[key] = value
    return obj


def read(path=ROOT / "palette.json"):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def paint_value(value):
    # Paint servers can carry a solid fallback after the reference.
    return re.sub(r"^url\(#[^()]+\)(?:\s+|$)", "", value.strip())


def extract():
    code, data = os_probe.run_git(
        [
            "archive",
            "--format=tar",
            SEED,
            "icons/src",
            "identity/logo.svg",
            "identity/shortcuts",
        ],
        ROOT,
        10,
    )
    require(code == 0, f"missing Brand baseline {SEED}")
    usage = {}
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in archive:
            path = member.name
            if not re.fullmatch(
                r"(?:icons/src/[^/]+|identity/shortcuts/[^/]+|identity/logo)\.svg", path
            ):
                continue
            require(member.isfile(), f"{path}: expected a regular file")
            for node in ET.fromstring(archive.extractfile(member).read()).iter():
                for attr, value in node.attrib.items():
                    if attr in PAINT:
                        value = paint_value(value)
                        if value in ("none", ""):
                            continue
                        require(
                            HEX.fullmatch(value), f"{path}: unexpected {attr} {value}"
                        )
                    elif attr not in OPACITY:
                        continue
                    usage.setdefault(attr, {}).setdefault(value, set()).add(path)
    return {
        a: {v: sorted(paths) for v, paths in entries.items()}
        for a, entries in usage.items()
    }


def check_inventory(record, usage, guide):
    require(record["seed"] == SEED, "wrong art seed")
    require(record["usage"] == usage, "stale paint or opacity file associations")
    colors = {color for a, values in usage.items() if a in PAINT for color in values}
    roles = record["roles"]
    require(isinstance(roles, dict), "roles must be an object")
    seen = set()
    for role, entry in roles.items():
        require(
            ROLE.fullmatch(role),
            f"invalid role {role}",
        )
        light = entry["light"]
        require(
            HEX.fullmatch(light) and light not in seen,
            f"{role}: invalid or duplicate {light}",
        )
        require(entry["dark"] == light, f"{role}: theme-neutral dark colour changed")
        seen.add(light)
    require(seen == colors, f"palette coverage differs: {sorted(seen ^ colors)}")
    require(guide.count("\n## Palette\n") == 1, "missing or duplicate Palette section")
    section = guide.split("\n## Palette\n")[1].split("\n## ")[0]
    require(
        not re.search(r"#[a-fA-F0-9]{6}", section), "literal colour in Palette section"
    )
    for family, ordered in GUIDE.items():
        lines = [line for line in section.splitlines() if line.startswith(family)]
        require(
            len(lines) == 1
            and re.findall(r"`([^`]+)`", lines[0]) == [key for key, _ in ordered],
            f"{family}: missing or exchanged palette roles",
        )
        for key, value in ordered:
            require(
                roles.get(key, {}).get("light") == "#" + value, f"{family}: wrong {key}"
            )


def check_contrast(roles, mapping, theme):
    require(
        theme,
        f"origin/main:{OS_TOKENS}: no high-contrast theme in color.themes (OS D08 T03 §9)",
    )
    normalized = {}
    for key, raw in theme.items():
        require(
            isinstance(raw, str)
            and re.fullmatch(r"#?(?:[a-fA-F0-9]{2})?[a-fA-F0-9]{6}", raw),
            f"invalid high-contrast token {key}",
        )
        argb = raw.removeprefix("#").upper()
        normalized[key] = "#" + (
            argb[2:] if len(argb) == 8 and argb.startswith("FF") else argb
        )
    require(
        isinstance(mapping, dict) and set(mapping) == set(roles),
        "contrast token map must cover every art role",
    )
    for role, entry in roles.items():
        token = mapping[role]
        value = entry.get("contrast")
        require(
            isinstance(value, str)
            and HEX.fullmatch(value)
            and normalized.get(token) == value,
            f"{role}: expected the contrast value of {token}",
        )

    return normalized


def luminance(color):
    channels = [byte / 255 for byte in bytes.fromhex(color[1:])]
    linear = [
        x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in channels
    ]
    return sum(weight * x for weight, x in zip((0.2126, 0.7152, 0.0722), linear))


def check_ratios(theme):
    for foreground, background in [
        ("text_primary", "window_bg"),
        ("accent", "window_bg"),
        ("text_on_accent", "accent"),
    ]:
        check_pair(theme, foreground, background)


def check_pair(colors, foreground, background):
    low, high = sorted(luminance(colors[key]) for key in (foreground, background))
    require(
        (high + 0.05) / (low + 0.05) >= 7, f"{foreground}/{background}: ratio below 7:1"
    )


def check_art_pairs(roles):
    colors = {k: v["contrast"] for k, v in roles.items()}
    for mark, surface in [
        ("terminal.prompt", "terminal.slate"),
        ("paper.white", "pdf.red"),
        ("folder.glyph.top", "manila.front"),
        ("folder.glyph.bottom", "manila.front"),
    ]:
        for stop in ("light", "dark") if surface == "pdf.red" else ("top", "bottom"):
            check_pair(colors, mark, f"{surface}.{stop}")


def lint():
    record = read()
    check_inventory(record, extract(), DOC.read_text())
    try:
        checkout = subprocess.check_output(
            [sys.executable, ROOT / "tools/os_probe.py", "locate"], text=True
        ).strip()
    except subprocess.CalledProcessError as exc:
        raise ValueError(exc.output.strip() or "cannot locate OS checkout") from exc
    code, data = os_probe.run_git(["show", f"origin/main:{OS_TOKENS}"], checkout, 5)
    require(code == 0, f"cannot read origin/main:{OS_TOKENS}")
    themes = json.loads(data, object_pairs_hook=unique)["color"]["themes"]
    require(
        isinstance(themes, dict) and {"light", "dark"} <= themes.keys(),
        "invalid OS themes",
    )
    theme = themes.get("high-contrast", BRAND_CONTRAST)
    require(isinstance(theme, dict) and theme, "invalid high-contrast theme")
    colors = check_contrast(record["roles"], record["contrast_tokens"], theme)
    check_ratios(colors)
    check_art_pairs(record["roles"])


# Expat locates real start tags. Scan only their attributes, without
# reserializing the XML or touching references, comments or line endings.
TAG = re.compile(rb"<[^\s/>]+")
ATTRIBUTE = re.compile(rb"""\s+([^\s=]+)\s*=\s*(['"])(.*?)\2""", re.DOTALL)


def transform(svg, lookup, *, tokens=None, token_theme=None, allow_literals=False):
    parser = expat.ParserCreate("UTF-8")
    parser.ordered_attributes = True
    pieces = []
    cursor = 0
    root = True

    def start(tag, attrs):
        nonlocal cursor, root, tokens
        if root:
            prefix, _, name = tag.rpartition(":")
            namespaces = dict(zip(attrs[::2], attrs[1::2], strict=True))
            namespace = (
                namespaces.get("xmlns:" + prefix)
                if prefix
                else namespaces.get("xmlns", "http://www.w3.org/2000/svg")
            )
            require(
                name == "svg" and namespace == "http://www.w3.org/2000/svg",
                "expected an SVG drawing",
            )
            root = False
        pos = TAG.match(svg, parser.CurrentByteIndex).end()
        for i in range(0, len(attrs), 2):
            attr = ATTRIBUTE.match(svg, pos)
            require(
                attr and attr[1].decode() == attrs[i], f"unsupported attribute in {tag}"
            )
            pos = attr.end()
            if attrs[i] not in PAINT:
                continue
            value = paint_value(attrs[i + 1])
            if value in ("none", ""):
                continue
            token = re.fullmatch(r"var\(--([A-Za-z0-9_]+)\)", value)
            raw = attr[3].rstrip()
            require(raw.endswith(value.encode()), f"{attrs[i]} unknown paint {value}")
            if token:
                if tokens is None:
                    tokens = read(ROOT / "contract/os.json")["tokens"]
                require(token[1] in tokens["values"], f"{attrs[i]} unknown token {value}")
                if token_theme is None:
                    continue
                colors = tokens["values"][token[1]]
                replacement = colors.get(token_theme, colors[tokens["fallback_theme"]])
            elif allow_literals and re.fullmatch(r"#[0-9A-Fa-f]{3}(?:[0-9A-Fa-f]{3}(?:[0-9A-Fa-f]{2})?)?", value):
                continue
            else:
                key = value.upper() if value.startswith("#") else value
                require(key in lookup, f"{attrs[i]} unknown paint {value}")
                replacement = lookup[key]
            end = attr.start(3) + len(raw)
            pieces.extend(
                (svg[cursor : end - len(value.encode())], replacement.encode())
            )
            cursor = end

    def refuse_doctype(*_):
        raise ValueError("SVG doctypes are unsupported")

    parser.StartDoctypeDeclHandler = refuse_doctype
    parser.StartElementHandler = start
    try:
        parser.Parse(svg, True)
    except expat.ExpatError as exc:
        raise ValueError(f"invalid SVG: {exc}") from exc
    # The byte scanner needs original qualified names. Check their bindings separately.
    try:
        ET.fromstring(svg)
    except ET.ParseError as exc:
        raise ValueError(f"invalid SVG: {exc}") from exc
    pieces.append(svg[cursor:])
    return b"".join(pieces)


def migrate(svg, roles):
    lines = svg.splitlines()
    require(
        len(lines) < 2 or b"Generated by" not in lines[1], "edit the generator instead"
    )
    require(isinstance(roles, dict), "expected a role map")
    lookup = {}
    for key, entry in roles.items():
        require(ROLE.fullmatch(key), f"invalid role {key}")
        require(HEX.fullmatch(entry["light"]), f"invalid light colour for {key}")
        lookup[entry["light"]] = "palette:" + key
    require(len(lookup) == len(roles), "ambiguous light paint")
    return transform(svg, lookup)


def theme_lookup(theme="light", roles=None):
    if roles is None:
        roles = read()["roles"]
    require(isinstance(roles, dict), "expected a role map")
    lookup = {}
    for key, entry in roles.items():
        require(ROLE.fullmatch(key), f"invalid role {key}")
        color = entry.get(theme) if isinstance(entry, dict) else None
        require(isinstance(color, str) and HEX.fullmatch(color), f"invalid {theme} colour for {key}")
        lookup["palette:" + key] = color
    return lookup


def resolve(svg, theme="light", roles=None, *, source=None):
    try:
        return transform(svg, theme_lookup(theme, roles), token_theme=theme)
    except ValueError as exc:
        if source is None:
            raise
        raise ValueError(f"{source}: {exc}") from exc


def drawing_output(path, data):
    target = path.resolve()
    if target.parent == ROOT / 'icons/src' and target.suffix == '.svg' and '.' not in target.stem:
        definition = ROOT / 'icons/defs' / (target.stem + '.json')
        require(not definition.exists() and not definition.is_symlink(), 'edit the generator instead')
        if target.exists():
            metadata = read(ROOT / 'icons/status.json')
            record = metadata.get(target.stem) if isinstance(metadata, dict) else None
            require(isinstance(record, dict) and record.get('status') in ('hand-authored', 'draft'),
                    'edit the generator instead')
            ledger = ROOT / 'icons/fingerprints.json'
            if ledger.exists():
                records = read(ledger)
                require(isinstance(records, dict) and target.stem not in records, 'edit the generator instead')
    if path.is_file() and not path.is_symlink():
        with path.open("rb") as stream:
            stream.readline()
            require(
                b"Generated by" not in stream.readline(), "edit the generator instead"
            )
    save(path, data)


def save(path, data):
    require(
        not path.is_symlink() and (not path.exists() or path.is_file()),
        f"not a regular output: {path}",
    )
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
            stream.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("extract", "lint", "migrate", "resolve"):
        sub = actions.add_parser(action)
        if action in ("migrate", "resolve"):
            sub.add_argument("input", type=Path)
            sub.add_argument("--out", type=Path)
        if action == "resolve":
            sub.add_argument(
                "--theme", choices=("light", "dark", "contrast"), required=True
            )
    args = parser.parse_args()
    try:
        if args.action == "extract":
            print(json.dumps(extract(), indent=2, sort_keys=True))
        elif args.action == "lint":
            lint()
        else:
            svg = args.input.read_bytes()
            if args.action == "migrate":
                drawing_output(args.out or args.input, migrate(svg, read()["roles"]))
            else:
                data = resolve(svg, args.theme)
                if args.out:
                    require(
                        args.input.resolve() != args.out.resolve(),
                        "output would overwrite the source",
                    )
                    drawing_output(args.out, data)
                else:
                    sys.stdout.buffer.write(data)
    except (ValueError, KeyError, TypeError, OSError, os_probe.NotMet) as exc:
        sys.exit(f"palette: {getattr(args, 'input', 'palette.json')}: {exc}")


if __name__ == "__main__":
    main()
