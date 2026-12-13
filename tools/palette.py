"""Extract the pinned art inventory or check palette.json against it."""

import argparse
import io
import json
import re
import subprocess
import sys
import tarfile
import xml.etree.ElementTree as ET
from pathlib import Path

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
                        if value == "none" or value.startswith("url(#"):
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
            re.fullmatch(r"[a-z][a-z0-9]*(?:\.[a-z0-9]+)+", role),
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("extract", "lint"))
    args = parser.parse_args()
    try:
        if args.action == "extract":
            print(json.dumps(extract(), indent=2, sort_keys=True))
        else:
            lint()
    except (ValueError, KeyError, TypeError, OSError, os_probe.NotMet) as exc:
        sys.exit(f"palette: {exc}")
