"""The pointers in another colour and with a bolder edge, for people who do not find a thin one.

A picture is the sum of its fill, its edge and the rest, so two renders of a drawing give it in any colour. The website
carries these parts, and site/make.js puts them together in the browser. Nothing coloured is kept in the repository."""
import copy
import gzip
import hashlib
import json
import math
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

import palette
import rsvg
import wincursor
import xcursor
from PIL import Image, ImageChops

import pack
import pack_inputs

BOLD = 48           # from this size up a wider edge is drawn; a smaller picture has no room for it
WIDTHS = ("plain", "bold", "extra")      # how many of the 32 units of a drawing its edge is wider all round: 0, 1 and 2
LIBRSVG = "2.61.3"  # another one rounds in another way, and the website would not be the same bytes
HOLE = 2.5          # units around a middle that has no edge, as that of the dot, which every ring leaves free
SVG = "{http://www.w3.org/2000/svg}"
LEAST = 3           # to one, as WCAG asks of a thing that has to be seen


def luminance(colour):
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return sum(w * (c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4) for w, c in zip((.2126, .7152, .0722), parts, strict=True))


def contrast(one, other):
    low, high = sorted((luminance(one), luminance(other)))
    return (high + .05) / (low + .05)


def named(root):
    """{name: {title, fill, edge}} of catalogue.json, each of them easy to see on every ground from black to white."""
    listed = json.loads((root / "catalogue.json").read_bytes())["colours"]
    greys = [f"#{i:02X}{i:02X}{i:02X}" for i in range(256)]
    for name, row in listed.items():
        fill, edge = row["fill"], row["edge"]
        if not re.fullmatch("[a-z]+", name) or not all(palette.HEX.fullmatch(c) for c in (fill, edge)):
            raise ValueError(f"catalogue.json: the colour {name} is not written as the others")
        if contrast(fill, edge) < LEAST:
            raise ValueError(f"catalogue.json: the fill and the edge of {name} are only {contrast(fill, edge):.2f} to 1 beside each other, not {LEAST}")
        for grey in greys:
            if max(contrast(fill, grey), contrast(edge, grey)) < LEAST:
                raise ValueError(f"catalogue.json: on {grey} neither the fill nor the edge of {name} has {LEAST} to 1")
    if [bool(row.get("easiest")) for row in listed.values()].count(True) != 1:
        raise ValueError("catalogue.json: one colour, and only one, is the easiest to see")
    return listed


def bold(source, edge, by=1):
    """The drawing with an EDGE that is BY of its 32 units wider all round. It stands on a field that is as much larger, so the
    whole is drawn smaller and nothing is cut off."""
    root = ET.fromstring(source)
    root.set("viewBox", f"-{by} -{by} {32 + 2 * by} {32 + 2 * by}")
    under = ET.Element(SVG + "g", {"stroke-linejoin": "round"})
    shadows = ET.Element(SVG + "g")

    def grow(element, target, held, times, *, colour):
        """ELEMENT again in TARGET, in one colour and wider by BY units on each side. HELD is what its groups say of it."""
        if element.tag == SVG + "defs":
            return
        if element.get("stroke") == "none":      # the middle of the dot, whose neighbours stay free
            return
        held = {**held, **{k: v for k, v in element.attrib.items() if k in ("fill", "stroke", "stroke-width", "stroke-linecap")}}
        for found in re.findall(r"scale\(([-.\d]+)\)", element.get("transform", "")):
            times *= float(found)
        made = ET.SubElement(target, element.tag, {k: v for k, v in element.attrib.items()
                                                   if k not in ("fill", "stroke", "stroke-width", "fill-opacity", "stroke-opacity", "stroke-linejoin")})
        if element.tag in (SVG + "g", SVG + "svg"):
            for child in element:
                if child.get("fill-opacity") is None:
                    grow(child, made, held, times, colour=colour)
            return
        line = float(held.get("stroke-width", 1)) if held.get("stroke", "none") != "none" else 0
        made.attrib.update({"fill": "none" if held.get("fill") == "none" else colour, "stroke": colour, "stroke-width": f"{line + 2 * by / times:.4f}"})
        if held.get("fill") == "none" and element.tag == SVG + "circle" and middle:
            # The ring around a point grows to both sides, but what lies beside the point stays free.
            r = float(element.get("r"))
            inner, outer = r - line / 2, r + line / 2 + by / times
            inner = max(inner - by / times, min(inner, HOLE))
            made.attrib.update({"r": f"{(inner + outer) / 2:.4f}", "stroke-width": f"{outer - inner:.4f}"})
        if held.get("fill") == "none" and element.tag == SVG + "path" and held.get("stroke-linecap", "butt") == "butt":
            # A wider line that ends flat is no longer, so its end is drawn again all around, as far away.
            for step in range(16):
                x, y = (by * turn(step * math.pi / 8) / times for turn in (math.cos, math.sin))
                again = ET.SubElement(ET.SubElement(target, SVG + "g", {"transform": f"translate({x:.4f} {y:.4f})"}), element.tag, made.attrib)
                again.set("stroke-width", f"{line:.4f}")

    def shade(element, target):
        """The soft shadow below a shape, as much wider as its edge, taken out of where it stood."""
        for child in list(element):
            if child.get("fill-opacity") is not None:
                made = ET.SubElement(target, child.tag, {k: v for k, v in child.attrib.items() if k != "fill-opacity"})
                made.attrib.update({"stroke": child.get("fill"), "stroke-width": str(2 * by), "stroke-linejoin": "round", "opacity": child.get("fill-opacity")})
                element.remove(child)
            elif child.tag == SVG + "g":
                shade(child, ET.SubElement(target, child.tag, {k: v for k, v in child.attrib.items() if k == "transform"}))

    middle = any(element.get("stroke") == "none" for element in root.iter())
    drawing = copy.deepcopy(root)
    shade(root, shadows)
    for child in drawing:
        grow(child, under, {}, 1, colour=edge)
    root.insert(0, under)
    root.insert(0, shadows)
    return ET.tostring(root)


def point(drawing, size, wide):
    """The point that clicks in a picture of SIZE. On a larger field it has moved with its tip."""
    if not wide or size < BOLD:
        return drawing.position(size)
    return tuple(place(value, size, drawing.centre, int(wide)) for value in drawing.hotspot)


def place(value, size, centre, by=1):
    field = 32 + 2 * by
    if centre:
        return -(-(2 * (value + by) + 1) * size // (2 * field)) - 1
    return ((value + by) * size + field // 2) // field


def drawings(root, theme, names, spec, colours, *, wide):
    """{drawing: [the SVG of each of its pictures]} in COLOURS, which are (fill, edge), with an edge that is WIDE units wider."""
    made = pack.theme_drawings(root, theme, names, spec, colours)
    return {name: [bold(frame.source, colours[1], int(wide)) if wide else frame.source for frame in drawing.frames] for name, drawing in made.items()}


def render(source, size, cache):
    pixels = []
    xcursor.render("a drawing in a colour", size, cache, source=source, straight=pixels)
    return pixels[0].convert("RGBa")


def split(black, filled, edged):
    """The planes of a picture: how much of each pixel is fill, how much is edge, how opaque it is, and the red, green and blue
    of the rest. BLACK has a black fill and a black edge, FILLED a white fill, EDGED a white edge. Each layer of a drawing is
    rounded in each colour for itself, so the mean of the three is nearer to every colour than one of them."""
    r, g, b, a = black.split()
    fill, edge = (ImageChops.subtract(one.convert("RGBa"), black).split()[:3] for one in (filled, edged))
    return b"".join(plane.tobytes() for plane in (*(Image.merge("RGB", three).convert("L", (1 / 3, 1 / 3, 1 / 3, 0)) for three in (fill, edge)), a, r, g, b))


def parts(root, theme, names, spec, *, wide):
    """{size: the planes of every picture of a set, one after the other}, and {drawing: the number of its pictures}."""
    if (said := rsvg.version()) != LIBRSVG:
        raise ValueError(f"the parts of the colours are drawn with librsvg {LIBRSVG}, and this is {said}: .github/drawn.sh has it")
    looks = [drawings(root, theme, names, spec, pair, wide=wide) for pair in (("#000000", "#000000"), ("#FFFFFF", "#000000"), ("#000000", "#FFFFFF"))]
    sizes = [size for size in xcursor.rendered(root, theme) if not wide or size >= BOLD]
    jobs = [(source, size) for size in sizes for name in sorted(looks[0]) for three in zip(*(look[name] for look in looks), strict=True) for source in three]
    cache = xcursor.FrameCache(root, pack.publish)
    with ThreadPoolExecutor(2) as pool:
        made = iter(list(pool.map(lambda job: render(*job, cache), jobs)))
    counts = {name: len(looks[0][name]) for name in sorted(looks[0])}
    return {size: b"".join(split(next(made), next(made), next(made)) for _ in range(sum(counts.values()))) for size in sizes}, counts


def given(root, theme, names, spec, *, title, css, papers, installer, tools):
    """The files of a set that site/make.js reads, below /parts/: {path: bytes}."""
    drawn, every = pack.theme_drawings(root, theme, names, spec), xcursor.rendered(root, theme)
    files, counts = {}, {}
    for wide, called in enumerate(WIDTHS):
        made, counts = parts(root, theme, names, spec, wide=wide)
        files |= {f"{theme}/{called}-{size}.bin": gzip.compress(data, 9, mtime=0) for size, data in made.items()}
    table = {name: {"css": css[name], "delays": [frame.delay for frame in drawn[name].frames],
                    "ticks": wincursor.rates([frame.delay for frame in drawn[name].frames]) if counts[name] > 1 else None,
                    **{called: [point(drawn[name], size, wide) for size in every] for wide, called in enumerate(WIDTHS)}} for name in counts}
    roles = [[f"{role}{'.ani' if counts[names[alias]] > 1 else '.cur'}", names[alias]] for role, alias in wincursor.roles(names)]
    roles += [[f"{name}.cur", name] for name in pack_inputs.loose(root, theme)]
    facts = dict(set=theme, title=title, sizes=xcursor.sizes(root, theme), every=every, slider=xcursor.SLIDER, drawings=table, roles=roles, installer=installer, tools=tools,
                 links={alias: css[name] for alias, name in names.items() if alias != css[name]}, papers=papers,
                 sums={path: hashlib.sha256(data).hexdigest() for path, data in files.items()})
    return files | {f"{theme}.json": json.dumps(facts, separators=(",", ":")).encode()}
