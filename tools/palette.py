"""Read palette.json and resolve the role and token paints of a drawing."""
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.parsers import expat

ROOT = Path(__file__).resolve().parents[1]
ROLE = re.compile(r"[a-z][a-z0-9]*(?:\.[a-z0-9]+)+")
HEX = re.compile(r"#[0-9A-F]{6}")
PAINT = {"fill", "stroke", "stop-color", "flood-color"}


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


