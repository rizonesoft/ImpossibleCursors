"""System SVG validation adapted from Impossible OS scripts/brand_contract.py.

Source commit 67eaf06b1b26b04e6faf1709c635d92136beafea, GPL-3.0-only.
Brand reads the pinned clip targets and checks cost formulas at validation time.
"""
import re
import xml.etree.ElementTree as ET

SVG_NS = "{http://www.w3.org/2000/svg}"
XLINK_HREF = "{http://www.w3.org/1999/xlink}href"
PREDEFINED_ENTITIES = {"amp", "lt", "gt", "quot", "apos"}
HEX = re.compile(r"#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})")
TOKEN = re.compile(r"var\(--([A-Za-z0-9_]+)\)")
LOCAL_URL = re.compile(r"url\(#([^)\s]+)\)")
NUMBER = re.compile(r"[-+]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?")
PATH_ARGS = {"m": 2, "l": 2, "h": 1, "v": 1, "c": 6, "s": 4, "q": 4, "t": 2, "a": 7, "z": 0}


def check_prolog(text: str) -> None:
    text = strip_comments(text)          # comment text is not markup
    head = text[:text.find("<svg")] if "<svg" in text else text
    declaration = re.match(r"\s*<\?xml\s([^?]*)\?>", head.lstrip("\ufeff"))
    if declaration:
        encoding = re.search(r"""\bencoding\s*=\s*["']([^"']*)["']""", declaration.group(1))
        if encoding and encoding.group(1).lower() not in ("utf-8", "utf8"):
            raise ValueError(f"prolog: encoding {encoding.group(1)!r} declared; system icons are UTF-8")
    rest = re.sub(r"^\s*<\?xml\s[^?]*\?>", "", head.lstrip("\ufeff"))
    if re.search(r"<[^\s>/!?<]*:", strip_comments(text)):     # `<` excluded: each attempt ends at the next `<`
        raise ValueError("namespace prefixes on elements are outside the profile")
    if "<![CDATA[" in strip_comments(text):
        raise ValueError("CDATA sections are outside the profile")
    if "<?" in rest or "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise ValueError("prolog: only an XML declaration may precede <svg> (no processing instruction, DOCTYPE or entity)")
    if re.search(r"<\?", text[text.find("<svg"):] if "<svg" in text else ""):
        raise ValueError("prolog: processing instruction inside the document")
    for ref in re.findall(r"&([A-Za-z_][\w.-]*);", text):
        if ref not in PREDEFINED_ENTITIES:
            raise ValueError(f"entity reference &{ref}; is outside the profile")


def path_commands(d: str) -> int:
    """Decoded drawing commands of path data, each implicit repetition counted.

    One left-to-right pass (linear time): a command letter, then its numbers; a comma is allowed
    only between two numbers; the data starts with a moveto; arc flags are single 0 or 1."""
    i, n, count, cmd, args, last = 0, len(d), 0, None, 0, None

    def close():
        nonlocal count
        if cmd is None:
            return
        need = PATH_ARGS[cmd.lower()]
        if need and (args == 0 or args % need):
            raise ValueError(f"path data: {cmd} with {args} numbers")
        count += 1 if need == 0 else args // need

    while True:
        while i < n and d[i] in " \t\r\n":
            i += 1
        if i >= n:
            break
        c = d[i]
        if c == ",":
            if last != "num":
                raise ValueError("path data: a comma must follow a number")
            last, i = "comma", i + 1
            continue
        if c.isalpha():
            if last == "comma":
                raise ValueError("path data: a comma before a command letter")
            if c.lower() not in PATH_ARGS:
                raise ValueError(f"path data: unknown command {c!r}")
            if cmd is None and c not in "Mm":
                raise ValueError("path data must start with a moveto (M or m)")
            close()
            cmd, args, last, i = c, 0, "cmd", i + 1
            continue
        if cmd is None:
            raise ValueError("path data starts with a number")
        if PATH_ARGS[cmd.lower()] == 0:
            raise ValueError("path data: numbers after Z")
        if cmd.lower() == "a" and args % 7 in (3, 4):
            if c not in "01":
                raise ValueError("path data: arc flag must be 0 or 1")
            args, last, i = args + 1, "num", i + 1
            continue
        m = NUMBER.match(d, i)
        if not m:
            raise ValueError(f"path data: unexpected {c!r}")
        args, last, i = args + 1, "num", m.end()
    if last == "comma":
        raise ValueError("path data: a trailing comma")
    close()
    return count


def scan_points(points: str, tag: str) -> int:
    """The coordinate count of a points list, read in one linear pass (comma only between numbers)."""
    i, n, count, last = 0, len(points), 0, None
    while True:
        spaced = False
        while i < n and points[i] in " \t\r\n":
            i, spaced = i + 1, True
        if i >= n:
            break
        if points[i] == ",":
            if last != "num":
                raise ValueError(f"{tag}: points must be numbers separated by spaces or commas")
            last, i = "comma", i + 1
            continue
        m = NUMBER.match(points, i)
        if not m or (last == "num" and not spaced):
            raise ValueError(f"{tag}: points must be numbers separated by spaces or commas")
        count, last, i = count + 1, "num", m.end()
    if last == "comma" or count % 2:
        raise ValueError(f"{tag}: points must hold coordinate pairs, with no trailing comma")
    return count


GEOMETRY_FORMULAS = {"path": "decoded commands, each implicit repetition counted", "polyline": "points",
                     "polygon": "points + 1"}


def check_geometry_costs(profile: dict) -> None:
    costs = profile["geometry_cost"]
    for tag, formula in GEOMETRY_FORMULAS.items():
        if costs.get(tag) != formula:
            raise ValueError(f"profile: geometry_cost.{tag} must be {formula!r}, which validate_svg implements")
    for tag in ("line", "rect", "rect_rounded", "circle", "ellipse"):
        if type(costs.get(tag)) is not int or costs[tag] < 1:
            raise ValueError(f"profile: geometry_cost.{tag} must be a positive integer")


def _geometry_cost(tag: str, el, costs: dict) -> int:
    if tag == "path":
        return path_commands(el.get("d", ""))
    if tag in ("polyline", "polygon"):
        return scan_points(el.get("points", ""), tag) // 2 + (1 if tag == "polygon" else 0)
    if tag == "rect":
        return costs["rect_rounded"] if (el.get("rx") or el.get("ry")) else costs["rect"]
    if tag in ("line", "circle", "ellipse"):
        return costs[tag]
    return 0


TAG = re.compile(r"""(<[A-Za-z][A-Za-z0-9_:.-]*)((?:\s+[A-Za-z_:][A-Za-z0-9_:.-]*\s*=\s*(?:"[^"]*"|'[^']*'))*)(\s*/?>)""")
ATTR = re.compile(r"""(\s+)([A-Za-z_:][A-Za-z0-9_:.-]*)(\s*=\s*)(["'])(.*?)\4""", re.DOTALL)


def strip_comments(text: str) -> str:
    """The text without XML comments, in one forward pass (an unterminated comment is refused)."""
    out, pos = [], 0
    while True:
        start = text.find("<!--", pos)
        if start < 0:
            out.append(text[pos:])
            return "".join(out)
        end = text.find("-->", start + 4)
        if end < 0:
            raise ValueError("an unterminated XML comment")
        out.append(text[pos:start])
        pos = end + 3


def split_comments(text: str) -> list:
    """[(is_comment, part)] in order, in one forward pass."""
    parts, pos = [], 0
    while True:
        start = text.find("<!--", pos)
        if start < 0:
            parts.append((False, text[pos:]))
            return parts
        end = text.find("-->", start + 4)
        if end < 0:
            raise ValueError("an unterminated XML comment")
        parts += [(False, text[pos:start]), (True, text[start:end + 3])]
        pos = end + 3


def raw_attributes(text: str):
    """(name, raw value) of every attribute of every tag outside comments, as written."""
    for is_comment, part in split_comments(text):
        if is_comment:
            continue
        for tag in TAG.finditer(part):
            for a in ATTR.finditer(tag.group(2)):
                yield a.group(2), a.group(5)


def validate_svg(text: str, contract: dict, literal_colours: bool = False, *, paints=None) -> None:
    """Raise ValueError unless the SVG lies inside the system SVG profile."""
    profile, tokens = contract["profile"], contract["tokens"]["values"]
    check_geometry_costs(profile)
    limits = profile["limits"]
    check_prolog(text)
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise ValueError(f"not well-formed XML: {error}") from None
    elements, forbidden = profile["elements"], set(profile["forbidden"])
    drawing_attrs = set(profile["drawing_attributes"])
    ids, parent, geometry = {}, {}, {}

    def tag_of(el):
        if not el.tag.startswith(SVG_NS):
            raise ValueError(f"element {el.tag!r} is outside the SVG namespace")
        return el.tag[len(SVG_NS):]

    def walk(el, depth):
        tag = tag_of(el)
        if depth > limits["nesting"]:
            raise ValueError(f"nesting deeper than {limits['nesting']}")
        if tag in forbidden or tag not in elements:
            raise ValueError(tag)
        allowed = set(elements[tag]["attributes"]) | (drawing_attrs if elements[tag]["drawing"] else set())
        for attr in el.attrib:
            local = "href" if attr == XLINK_HREF else attr.split("}")[-1]
            if attr.startswith("{") and attr != XLINK_HREF:
                raise ValueError(f"<{tag}> attribute {attr!r} is outside the profile")
            if local not in allowed:
                raise ValueError(f"<{tag}> attribute {local!r} is outside the profile")
        geometry[el] = _geometry_cost(tag, el, profile["geometry_cost"])   # every element, drawn or not
        if el.get("id") is not None:
            if el.get("id") in ids:
                raise ValueError(f"duplicate id {el.get('id')!r}")
            ids[el.get("id")] = el
        for child in el:
            parent[child] = el
            walk(child, depth + 1)

    if tag_of(root) != "svg":
        raise ValueError(f"the root element is <{tag_of(root)}>, not <svg>")
    if len(TAG.findall(strip_comments(text))) != sum(1 for _ in root.iter()):
        raise ValueError("a start tag uses names or attributes outside ASCII XML names; the profile reads only those")
    for name, raw in raw_attributes(text):
        # resolve_paint and the consumers read these attributes as written, so they must not
        # spell anything through character or entity references.
        if name.split(":")[-1] in ("fill", "stroke", "stop-color", "clip-path", "href") and "&" in raw:
            raise ValueError(f"{name}: character and entity references are not allowed in paint and reference values")
    walk(root, 1)

    def target(ref: str, kinds, what: str):
        el = ids.get(ref)
        if el is None:
            raise ValueError(f"{what} #{ref} does not resolve")
        if tag_of(el) not in kinds:
            raise ValueError(f"{what} #{ref} resolves to <{tag_of(el)}>, not {'/'.join(sorted(kinds))}")
        return el

    gradients = {"linearGradient", "radialGradient"}
    paint = profile["paint"]
    for el in root.iter():
        tag = tag_of(el)
        for attr in ("fill", "stroke", "stop-color"):
            value = el.get(attr)
            if value is None:
                continue
            # Validate named Brand solids at the paint boundary. Geometry and
            # references are checked independently of palette resolution.
            if paints and value in paints:
                value = paints[value]
            kinds = paint[attr]
            if value != value.strip():
                raise ValueError(f"<{tag}> {attr}={value!r}: no leading or trailing spaces in paint values")
            if value == "none" and "none" in kinds:
                continue
            if HEX.fullmatch(value) and "hex" in kinds:
                continue
            m = TOKEN.fullmatch(value)
            if m and "token" in kinds:
                if literal_colours:
                    raise ValueError(f"<{tag}> {attr}={value!r}: this renderer takes literal colours only")
                if m.group(1) not in tokens:
                    raise ValueError(f"<{tag}> {attr}={value!r}: unknown token {m.group(1)!r}")
                continue
            m = LOCAL_URL.fullmatch(value)
            if m and "gradient" in kinds:
                target(m.group(1), gradients, f"<{tag}> {attr}")
                continue
            raise ValueError(f"<{tag}> {attr}={value!r} is outside the paint grammar")
        clip = el.get("clip-path")
        if clip is not None and clip.strip() != "none":
            m = LOCAL_URL.fullmatch(clip.strip())
            if not m:
                raise ValueError(f"<{tag}> clip-path={clip!r} must be none or url(#id)")
            target(m.group(1), set(profile["references"]["clip-path"]["targets"]), f"<{tag}> clip-path")
        if el.get("href") is not None and el.get(XLINK_HREF) is not None:
            raise ValueError(f"<{tag}> carries both href and xlink:href; use one")
        href = el.get("href", el.get(XLINK_HREF))
        if href is not None:
            if not href.startswith("#"):
                raise ValueError(f"<{tag}> href={href!r}: only a same-document #id is allowed")
            target(href[1:], set(profile["references"]["href"]["targets"]), f"<{tag}> href")

    # Expanded cost. Each element gets ONE summary, independent of the paint it inherits:
    # (elements, commands, use depth, shapes whose fill is inherited, shapes whose stroke is
    # inherited). A use instance or clip application charges its target's summary again, and an
    # element that sets fill or stroke charges the paint server once per inheriting shape below it,
    # so painted shapes are counted as SVG draws them while the work stays linear in the document.
    memo, active = {}, set()
    cap_elements, cap_commands, cap_depth = limits["elements"], limits["path_commands"], limits["use_depth"]
    cap_shapes = cap_elements + 1
    shapes = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}

    def server(value):
        m = LOCAL_URL.fullmatch((value or "").strip())
        return ids[m.group(1)] if m and tag_of(ids[m.group(1)]) in gradients else None

    def edges(el):
        """(element, kind) for everything el draws: kind is child, use, clip or server."""
        tag, out = tag_of(el), []
        href = el.get("href", el.get(XLINK_HREF))
        if tag == "use" and href:
            out.append((ids[href[1:]], "use"))
        clip = (el.get("clip-path") or "").strip()
        if LOCAL_URL.fullmatch(clip):
            out.append((ids[LOCAL_URL.fullmatch(clip).group(1)], "clip"))
        for attr in ("fill", "stroke"):
            if server(el.get(attr)) is not None:
                out.append((server(el.get(attr)), "server"))
        for child in el:
            if tag_of(child) in ("defs", "clipPath", "symbol") or tag_of(child) in gradients:
                continue   # definitions draw only where referenced, and are charged there
            out.append((child, "child"))
        return out

    def summarise(el):
        tag = tag_of(el)
        elements_n, commands, depth, nfill, nstroke = 1, geometry[el], 0, 0, 0
        for target, kind in edges(el):
            e, c, d, f, s = memo[target]
            if kind == "server":
                continue                    # charged below, once per shape that paints with it
            elements_n, commands = elements_n + e, commands + c
            depth = max(depth, d + (1 if kind == "use" else 0))
            if kind != "clip":              # clip geometry is not painted
                nfill, nstroke = nfill + f, nstroke + s
        if tag in shapes:
            nfill, nstroke = nfill + 1, nstroke + 1
        for attr, count in (("fill", nfill), ("stroke", nstroke)):
            if el.get(attr) is not None:    # this element decides the paint of every inheriting shape below
                srv = server(el.get(attr))
                if srv is not None:
                    elements_n += count * memo[srv][0]
                if attr == "fill":
                    nfill = 0
                else:
                    nstroke = 0
        return (min(elements_n, cap_elements + 1), min(commands, cap_commands + 1), min(depth, cap_depth + 1),
                min(nfill, cap_shapes), min(nstroke, cap_shapes))

    def cost(start):
        """The summary of start, by an explicit-stack depth-first walk with cycle detection."""
        stack = [(start, False)]
        while stack:
            el, done = stack.pop()
            if done:
                memo[el] = summarise(el)
                active.discard(el)
                continue
            if el in memo:
                continue
            if el in active:
                raise ValueError(f"reference cycle through <{tag_of(el)}> {('#' + el.get('id')) if el.get('id') else ''}")
            active.add(el)
            stack.append((el, True))
            for target, _ in edges(el):
                if target in memo:
                    continue
                if target in active:
                    raise ValueError(f"reference cycle through <{tag_of(target)}> "
                                        f"{('#' + target.get('id')) if target.get('id') else ''}")
                stack.append((target, False))
        return memo[start]

    for el in ids.values():          # a cycle among referenced definitions is refused even when nothing draws it
        cost(el)
    total = cost(root)
    if total[0] > cap_elements:
        raise ValueError(f"expanded drawing exceeds {cap_elements} elements")
    if total[1] > cap_commands:
        raise ValueError(f"expanded drawing exceeds {cap_commands} geometry commands")
    if total[2] > cap_depth:
        raise ValueError(f"use references nest deeper than {cap_depth}")
