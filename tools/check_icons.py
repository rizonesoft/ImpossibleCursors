#!/usr/bin/env python3
"""Check the icons: python3 tools/check_icons.py [--staged] [--measure] [--root <repo>]

--measure compares each validated small drawing’s blur share with the reduced main drawing. Geometry decides edge alignment. Visible paint is checked on the rendered alpha channel.

Every icon, an app icon in icons/apps/ or a system icon in icons/src/, is three drawings: <name>.svg (the main
drawing, 48 grid), <name>.24.svg (drawn for 24 px, used at 20 and 24) and <name>.16.svg (drawn for 16 px, used at
16); from 32 px up the main drawing is used. A small drawing is
redrawn for its size, as Windows 11 does, not the main drawing shrunk. This refuses:

  name       a file in either folder that is not <name>.svg, <name>.24.svg or <name>.16.svg (no subfolders)
  missing    a program without all three drawings
  profile    a root that is not SVG; an element, attribute or transform outside the profile; path data or a
             transform that does not parse; a reference to an id that is not there
  grid       a viewBox other than 0 0 48 48
  empty      a drawing that paints nothing visible
  id         an id without its drawing's prefix (<program>-, <program>-24-, <program>-16-), or used twice in a family
  edge       in a small drawing, a horizontal or vertical edge that does not land on a whole pixel at its size
  cap        in a small drawing, an open stroke with a butt or square cap that ends in a curve
  space      in a main drawing, art outside the live area 4 to 44 (faint shadows and glows aside; the Start mark
             has the 2 to 46 the art rules give it)

The main drawing may use the whole system SVG profile. A small drawing uses a smaller language, so that its edges
can be read exactly from its geometry: plain paths, rectangles, circles, ellipses, lines, polylines and polygons,
gradients, groups, and
`translate` transforms only (no <use>, <symbol>, clipping, nested <svg>, rotation or scaling). Its edges are every
straight horizontal or vertical part of a filled shape (an open subpath's fill closes back to its start), both sides
of a stroked one, and the end of a butt or square cap. At 16 px a pixel is 3 units and at 24 px it is 2; every edge
must sit on a multiple of that. Diagonals, curves, arcs and gradients are anti-aliased by design, as in Windows 11's
small icons, and are not edges here.

--staged checks the drawings as staged for commit (the pre-commit hook): every program with a staged change,
deletions and renames included, read from the index, not the working tree. Exit 0 when everything passes, 1 otherwise.
"""
import argparse
import copy
import io
import itertools
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

if __package__:
    from . import palette
else:
    import palette

SMALL = (16, 24)
MAX_VISITS = 2 * 4096  # One source tree plus the expanded element allowance in contract/os.json.
SVG = "{http://www.w3.org/2000/svg}"
XLINK = "{http://www.w3.org/1999/xlink}"
NAME = re.compile(r"([a-z0-9]+(?:_[a-z0-9]+)*)(?:\.(16|24))?\.svg")
FOLDERS = ("icons/apps", "icons/src")  # the app icons and the system icons
TOLERANCE = 0.01  # of a pixel
LIVE = (4, 44)  # the live area of the 48 grid (docs/icons.md: 2 px outer padding)
SPACE_TOLERANCE = 0.5  # units: anti-aliasing and rounded joins may reach this far past it
MARKS = {"start"}  # the Start button is the logo inside 2-unit padding (docs/icons.md), not the 4 to 44 live area
MARK_AREA = (2, 46)
FAINT = 0.3  # a fill or stroke this transparent or less is a shadow or glow, not art the live area must hold
# The system SVG profile (Impossible OS docs/design/icons.md): paths and basic shapes, fills and strokes, linear and
# radial gradients, opacity, transforms, defs, use, symbol and clipPath. No masks, filters, text or CSS.
ELEMENTS = {"svg", "g", "defs", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "linearGradient",
            "radialGradient", "stop", "use", "symbol", "clipPath", "title", "desc"}
SMALL_ELEMENTS = {"svg", "g", "defs", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon",
                  "linearGradient", "radialGradient", "stop", "title", "desc"}
ATTRIBUTES = {"id", "d", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "fx", "fy", "width", "height",
              "points", "fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-opacity",
              "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "opacity", "transform", "viewBox", "version",
              "offset", "stop-color", "stop-opacity", "gradientUnits", "gradientTransform", "spreadMethod", "href",
              XLINK + "href", "clip-path", "clip-rule", "preserveAspectRatio"}
SMALL_FORBIDDEN_ATTRIBUTES = {"clip-path", "href", XLINK + "href"}
SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "use"}
INHERITED = ("fill", "stroke", "stroke-width", "stroke-linecap", "fill-opacity", "stroke-opacity")
CONTAINERS = ("defs", "clipPath", "symbol", "linearGradient", "radialGradient")
NUMBER = re.compile(r"\s*,?\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)")
FLAG = re.compile(r"\s*,?\s*([01])")
IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


# ---- parsing ------------------------------------------------------------------------------------------------------
def parse_transform(text, small):
    """The transform as an affine matrix (a, b, c, d, e, f). A small drawing may only translate."""
    if not text or not text.strip():
        return IDENTITY
    parts, pos = [], 0
    while pos < len(text):
        match = re.compile(r"[\s,]*(\w+)\s*\(([^)]*)\)[\s,]*").match(text, pos)
        if not match:
            raise ValueError(f"transform {text!r} does not parse")
        parts.append((match[1], match[2]))
        pos = match.end()
    m = IDENTITY
    for kind, args in parts:
        v = [float(n) for n in re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", args)]
        if small and kind != "translate":
            raise ValueError(f"{kind}() is not allowed in a small drawing, only translate()")
        if kind == "translate" and len(v) in (1, 2):
            t = (1, 0, 0, 1, v[0], v[1] if len(v) == 2 else 0)
        elif kind == "matrix" and len(v) == 6:
            t = tuple(v)
        elif kind == "scale" and len(v) in (1, 2):
            t = (v[0], 0, 0, v[1] if len(v) == 2 else v[0], 0, 0)
        elif kind == "rotate" and len(v) in (1, 3):
            a = math.radians(v[0])
            cx, cy = (v[1], v[2]) if len(v) == 3 else (0, 0)
            if v[0] % 90 == 0:
                cos, sin = ((1, 0), (0, 1), (-1, 0), (0, -1))[int(v[0] % 360 / 90)]
            else:
                cos, sin = math.cos(a), math.sin(a)
            t = (cos, sin, -sin, cos, cx - cos * cx + sin * cy, cy - sin * cx - cos * cy)
        elif kind in ("skewX", "skewY") and len(v) == 1:
            k = math.tan(math.radians(v[0]))
            t = (1, 0, k, 1, 0, 0) if kind == "skewX" else (1, k, 0, 1, 0, 0)
        else:
            raise ValueError(f"transform {kind}({args.strip()}) does not parse")
        m = multiply(m, t)
    return m


def multiply(m, t):
    a, b, c, d, e, f = m
    a2, b2, c2, d2, e2, f2 = t
    return (a * a2 + c * b2, b * a2 + d * b2, a * c2 + c * d2, b * c2 + d * d2, a * e2 + c * f2 + e, b * e2 + d * f2 + f)


def apply(m, p):
    return (m[0] * p[0] + m[2] * p[1] + m[4], m[1] * p[0] + m[3] * p[1] + m[5])


def bezier(p0, c1, c2, p1, steps=16):
    """Points along a cubic Bezier curve, for bounds."""
    out = []
    for i in range(1, steps + 1):
        t = i / steps
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
        out.append((a * p0[0] + b * c1[0] + c * c2[0] + d * p1[0], a * p0[1] + b * c1[1] + c * c2[1] + d * p1[1]))
    return out


def arc(p0, rx, ry, rotation, large, sweep, p1, steps=24):
    """Points along an elliptical arc, from its endpoint form (SVG 1.1 appendix F.6.5), for bounds."""
    rx, ry = abs(rx), abs(ry)
    phi = math.radians(rotation)
    cos, sin = math.cos(phi), math.sin(phi)
    dx, dy = (p0[0] - p1[0]) / 2, (p0[1] - p1[1]) / 2
    x1, y1 = cos * dx + sin * dy, -sin * dx + cos * dy
    scale = (x1 * x1) / (rx * rx) + (y1 * y1) / (ry * ry)
    if scale > 1:
        rx, ry = rx * math.sqrt(scale), ry * math.sqrt(scale)
    num = rx * rx * ry * ry - rx * rx * y1 * y1 - ry * ry * x1 * x1
    den = rx * rx * y1 * y1 + ry * ry * x1 * x1
    k = math.sqrt(max(num / den, 0)) if den else 0.0
    if large == sweep:
        k = -k
    cx1, cy1 = k * rx * y1 / ry, -k * ry * x1 / rx
    cx = cos * cx1 - sin * cy1 + (p0[0] + p1[0]) / 2
    cy = sin * cx1 + cos * cy1 + (p0[1] + p1[1]) / 2

    def angle(ux, uy, vx, vy):
        return math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)

    start = angle(1, 0, (x1 - cx1) / rx, (y1 - cy1) / ry)
    delta = angle((x1 - cx1) / rx, (y1 - cy1) / ry, (-x1 - cx1) / rx, (-y1 - cy1) / ry)
    if not sweep and delta > 0:
        delta -= 2 * math.pi
    elif sweep and delta < 0:
        delta += 2 * math.pi
    out = []
    for i in range(1, steps + 1):
        a = start + delta * i / steps
        out.append((cx + rx * math.cos(a) * cos - ry * math.sin(a) * sin, cy + rx * math.cos(a) * sin + ry * math.sin(a) * cos))
    return out


def between(a, b, *controls):
    """Whether a Bezier curve from a to b is a straight line: every control point lies on the segment."""
    length = math.dist(a, b)
    return all(abs(math.dist(a, c) + math.dist(c, b) - length) <= 1e-6 for c in controls)


def parse_path(d):
    """Subpaths of SVG path data: each {"parts": [("line", a, b) or ("curve", a, b)], "closed": bool}.

    Arc flags are read one character each, so compact forms such as `A3 3 0 0112 12` parse; an arc with a zero radius
    is a straight line, as SVG draws it."""
    arity = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}
    subpaths, current, x, y, sx, sy, pos, cmd = [], None, 0.0, 0.0, 0.0, 0.0, 0, None
    last_c, last_q = None, None  # the previous control points, which S and T reflect
    d = d.strip()
    while pos < len(d):
        start = pos
        letter = re.match(r"[\s,]*([MmLlHhVvZzCcSsQqTtAa])", d[pos:])
        if letter:
            cmd = letter[1]
            pos += letter.end()
        elif cmd in ("Z", "z") and NUMBER.match(d, pos):
            raise ValueError("path data has numbers after a closepath (Z) with no command")
        elif cmd is None:
            raise ValueError(f"path data {d[:20]!r} does not start with a command")
        elif not NUMBER.match(d, pos):
            if d[pos:].strip(" ,\t\r\n"):
                raise ValueError(f"path data has {d[pos:pos + 12]!r} where a number or command belongs")
            break
        up, rel = cmd.upper(), cmd.islower()
        if up == "Z":
            if current is not None:
                if math.dist((x, y), (sx, sy)) > 1e-6:  # float noise from relative arcs is not a closing line
                    current["parts"].append(("line", (x, y), (sx, sy)))
                current["closed"] = True
                current = None
            x, y = sx, sy
            continue
        args = []
        for i in range(arity[up]):
            match = (FLAG if up == "A" and i in (3, 4) else NUMBER).match(d, pos)
            if not match:
                raise ValueError(f"path command {cmd} is missing numbers")
            args.append(float(match[1]))
            pos = match.end()
        if up == "H":
            nx, ny = (x + args[0] if rel else args[0]), y
        elif up == "V":
            nx, ny = x, (y + args[0] if rel else args[0])
        else:
            nx, ny = args[-2], args[-1]
            if rel:
                nx, ny = x + nx, y + ny
        if up == "M":
            current = {"parts": [], "closed": False, "points": [(nx, ny)],
                       "move": (start, x, y)}
            subpaths.append(current)
            sx, sy = nx, ny
            cmd = "l" if rel else "L"  # further pairs after a moveto are linetos
        else:
            if current is None:  # drawing on after a closepath starts a new subpath at its start point
                current = {"parts": [], "closed": False, "points": [(x, y)]}
                subpaths.append(current)
            straight = up in "LHV" or (up == "A" and (args[0] == 0 or args[1] == 0))
            part, ox, oy = len(current["parts"]), *((x, y) if rel else (0.0, 0.0))
            current["parts"].append(("line" if straight else "curve", (x, y), (nx, ny)))
            if up in "CS":
                c2 = (args[-4] + ox, args[-3] + oy)
                c1 = (args[0] + ox, args[1] + oy) if up == "C" else ((2 * x - last_c[0], 2 * y - last_c[1]) if last_c else (x, y))
                current["points"] += bezier((x, y), c1, c2, (nx, ny))
                if between((x, y), (nx, ny), c1, c2):
                    current["parts"][part] = ("line", (x, y), (nx, ny))
                last_c, last_q = c2, None
            elif up in "QT":
                q = (args[0] + ox, args[1] + oy) if up == "Q" else ((2 * x - last_q[0], 2 * y - last_q[1]) if last_q else (x, y))
                current["points"] += bezier((x, y), ((x + 2 * q[0]) / 3, (y + 2 * q[1]) / 3), ((nx + 2 * q[0]) / 3, (ny + 2 * q[1]) / 3), (nx, ny))
                if between((x, y), (nx, ny), q):
                    current["parts"][part] = ("line", (x, y), (nx, ny))
                last_q, last_c = q, None
            else:
                if up == "A" and not straight:
                    current["points"] += arc((x, y), args[0], args[1], args[2], args[3], args[4], (nx, ny))
                current["points"].append((nx, ny))
                last_c = last_q = None
        x, y = nx, ny
    return subpaths


def numbers(text):
    return [float(n) for n in re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", text or "")]


def outline(element):
    """The shape as subpaths in its own coordinates, in the same form parse_path gives, or None if it has none."""
    tag = element.tag.replace(SVG, "")

    def num(key):
        return float(element.get(key, 0.0))

    if tag == "path":
        return parse_path(element.get("d", ""))
    if tag == "rect":
        x, y, w, h = num("x"), num("y"), num("width"), num("height")
        if w <= 0 or h <= 0:
            return []
        rx, ry = element.get("rx"), element.get("ry")
        rx, ry = float(rx if rx is not None else (ry or 0)), float(ry if ry is not None else (rx or 0))
        rx, ry = min(rx, w / 2), min(ry, h / 2)
        parts = []
        if w - 2 * rx > 1e-9:  # the straight part of the top and bottom sides
            parts += [("line", (x + rx, y), (x + w - rx, y)), ("line", (x + w - rx, y + h), (x + rx, y + h))]
        if h - 2 * ry > 1e-9:  # the straight part of the left and right sides
            parts += [("line", (x + w, y + ry), (x + w, y + h - ry)), ("line", (x, y + h - ry), (x, y + ry))]
        return [{"parts": parts or [("curve", (x, y), (x, y))], "closed": True}]
    if tag in ("circle", "ellipse"):
        rx = num("r") if tag == "circle" else num("rx")
        ry = num("r") if tag == "circle" else num("ry")
        cx, cy = num("cx"), num("cy")
        return [{"parts": [("curve", (cx - rx, cy), (cx - rx, cy))], "closed": True}] if rx > 0 and ry > 0 else []
    if tag == "line":
        a, b = (num("x1"), num("y1")), (num("x2"), num("y2"))
        return [{"parts": [("line", a, b)], "closed": False}] if a != b else []
    if tag in ("polyline", "polygon"):
        p = numbers(element.get("points"))
        pts = list(zip(p[0::2], p[1::2]))
        parts = [("line", a, b) for a, b in itertools.pairwise(pts)]
        if tag == "polygon" and len(pts) > 2:
            parts.append(("line", pts[-1], pts[0]))
        return [{"parts": parts, "closed": tag == "polygon"}] if parts else []
    return None


# ---- edges --------------------------------------------------------------------------------------------------------
def shape_points(element, subpaths):
    """Points that bound a shape, in its own coordinates: every path sample, rectangle corner, line end, and a ring of
    points around a circle or ellipse."""
    tag = element.tag.replace(SVG, "")
    if tag in ("circle", "ellipse"):
        cx, cy = float(element.get("cx", 0)), float(element.get("cy", 0))
        rx = float(element.get("r", 0) if tag == "circle" else element.get("rx", 0))
        ry = float(element.get("r", 0) if tag == "circle" else element.get("ry", 0))
        return [(cx + rx * math.cos(a / 24 * 2 * math.pi), cy + ry * math.sin(a / 24 * 2 * math.pi)) for a in range(24)]
    if tag == "rect" and subpaths:
        x, y = float(element.get("x", 0)), float(element.get("y", 0))
        w, h = float(element.get("width")), float(element.get("height"))
        rx = min(float(element.get("rx", element.get("ry", 0))), w/2)
        ry = min(float(element.get("ry", element.get("rx", 0))), h/2)
        if not rx or not ry:
            return [(x, y), (x+w, y), (x, y+h), (x+w, y+h)]
        # Match the 24 samples per quarter arc used by equivalent path commands.
        centers = [(x+w-rx, y+h-ry), (x+rx, y+h-ry), (x+rx, y+ry), (x+w-rx, y+ry)]
        return [(cx + rx*math.cos(a*math.pi/48), cy + ry*math.sin(a*math.pi/48))
                for i, (cx, cy) in enumerate(centers) for a in range(i*24, i*24+25)]
    points = []
    for sub in subpaths:
        points += sub.get("points") or []
        for part in sub["parts"]:
            points += [part[1], part[2]]
    return points


def edge_problems(subpaths, m, paint, size, name):
    """Each straight horizontal or vertical edge that does not land on a whole pixel at `size`, and each cap that
    cannot be checked. Small drawings only translate, so lengths in the drawing are lengths on screen."""
    unit, problems = 48 / size, []
    half = paint["width"] / 2 if paint["stroke"] else 0.0
    for sub in subpaths:
        parts = [(kind, apply(m, a), apply(m, b)) for kind, a, b in sub["parts"]]
        fill_parts = list(parts)
        if paint["fill"] and not sub["closed"] and parts and parts[-1][2] != parts[0][1]:
            fill_parts.append(("line", parts[-1][2], parts[0][1]))  # an open subpath's fill closes to its start
        if paint["fill"] and not paint["stroke"]:
            for kind, a, b in fill_parts:
                problems += straight_edges(kind, a, b, [0.0], unit, size, name)
        if paint["stroke"]:
            for kind, a, b in parts:
                problems += straight_edges(kind, a, b, [-half, half], unit, size, name)
            if not sub["closed"] and parts and paint["cap"] in ("butt", "square"):
                grow = half if paint["cap"] == "square" else 0.0
                for (kind, a, b), at_start in ((parts[0], True), (parts[-1], False)):
                    end, toward = (a, b) if at_start else (b, a)
                    if kind == "curve":
                        problems.append(f"cap: {name}: an open stroke ends in a curve at {end[0]:g},{end[1]:g} with a "
                                        f"{paint['cap']} cap; use a round cap or end it in a straight line")
                        continue
                    for axis in (0, 1):
                        other = 1 - axis
                        if math.isclose(end[axis], toward[axis], abs_tol=1e-6) and not math.isclose(end[other], toward[other], abs_tol=1e-6):
                            outward = -1 if end[other] < toward[other] else 1
                            problems.append(check(end[other] + outward * grow, unit, size, name, other))
    return [p for p in problems if p]


def step_problems(subpaths, m, paint, size, name):
    """A diagonal or curve drawn as pixel stairs: five or more straight edges in a row that alternate between
    horizontal and vertical and keep one direction on each axis, with steps of at most two pixels between the first
    and the last. A plus sign turns back after four. Shorter stairs, and stairs built from separate shapes, are not
    seen here: the reviewer judges those on the sheet."""
    limit = 2 * 48 / size + 1e-6
    for sub in subpaths:
        parts = [(kind, apply(m, a), apply(m, b)) for kind, a, b in sub["parts"]]
        closed = sub["closed"] or paint["fill"]  # a fill closes an open path to its start
        if closed and parts and parts[-1][2] != parts[0][1]:
            parts.append(("line", parts[-1][2], parts[0][1]))
        edges = []  # [axis, signed length, start], or None where the outline is not horizontal or vertical
        for kind, a, b in parts:
            dx, dy = b[0] - a[0], b[1] - a[1]
            if kind == "line" and abs(dx) <= 1e-6 and abs(dy) <= 1e-6:
                continue
            axis = 1 if abs(dx) <= 1e-6 else 0 if abs(dy) <= 1e-6 else None
            edge = None if kind != "line" or axis is None else [axis, (dx, dy)[axis], a]
            if edge and edges and edges[-1] and runs_on(edges[-1], edge):
                edges[-1][1] += edge[1]
            else:
                edges.append(edge)
        if closed and len(edges) > 1 and edges[0] and edges[-1] and runs_on(edges[-1], edges[0]):
            last = edges.pop()
            edges[0] = [last[0], last[1] + edges[0][1], last[2]]
        if closed:
            edges += edges[:4]  # stairs may run through the start point
        for first in range(len(edges) - 4):
            run = edges[first:first + 5]
            if (None not in run and all(run[i][0] != run[i + 1][0] for i in range(4))
                    and all(run[i][1] * run[i + 2][1] > 0 for i in range(3))
                    and all(abs(run[i][1]) <= limit for i in (1, 2, 3))):
                x, y = run[0][2]
                return [f"steps: {name}: a diagonal is stepped into pixels from {x:g},{y:g}; draw it smooth"]
    return []


def runs_on(edge, after):
    """Whether one straight edge continues another in the same direction."""
    return edge[0] == after[0] and edge[1] * after[1] > 0


def straight_edges(kind, a, b, offsets, unit, size, name):
    if kind != "line" or math.dist(a, b) <= 1e-6:
        return []
    out = []
    for axis in (0, 1):  # axis 0: a vertical part (x fixed); axis 1: a horizontal part (y fixed)
        if math.isclose(a[axis], b[axis], abs_tol=1e-6):
            out += [check(a[axis] + o, unit, size, name, axis) for o in offsets]
    return out


def check(value, unit, size, name, axis):
    pixels = value / unit
    if abs(pixels - round(pixels)) <= TOLERANCE:
        return None
    line = "vertical" if axis == 0 else "horizontal"
    return (f"edge: {name}: a {line} edge at {'xy'[axis]}={value:g} lands at {pixels:.2f} px at {size} px, not on a "
            f"whole pixel (a multiple of {unit:g} units)")


# ---- one drawing --------------------------------------------------------------------------------------------------
def opacity(value):
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return 1.0


def square_plate(parts, matrix, points=()):
    """Find four opposed straight sides even when the corners approach a circle."""
    horizontal, vertical = set(), set()
    axis = None
    for kind, start, end in parts:
        if kind != 'line':
            continue
        x, y = apply(matrix, start)
        u, v = apply(matrix, end)
        # Test in an orthonormal basis aligned with the first side.
        # Side lengths and perpendicularity are independent of rotation.
        if axis is None:
            length = math.hypot(u - x, v - y)
            if length <= 1e-9:
                continue
            axis = (u - x) / length, (v - y) / length
        c, s = axis
        x, y = c * x + s * y, c * y - s * x
        u, v = c * u + s * v, c * v - s * u
        # Matrix products can leave a sub-nanounit residue.
        flat_x = math.isclose(x, u, rel_tol=0, abs_tol=1e-9)
        flat_y = math.isclose(y, v, rel_tol=0, abs_tol=1e-9)
        if not flat_x and not flat_y:  # A cut corner, as on a folded sheet.
            return None
        if flat_y and not flat_x:
            horizontal.add(round(y, 9))
        if flat_x and not flat_y:
            vertical.add(round(x, 9))
    if len(vertical) == len(horizontal) == 2:
        left, right = sorted(vertical)
        top, bottom = sorted(horizontal)
        if math.isclose(right - left, bottom - top):
            # Compare the transformed contour to the actual screen bounds.
            if not points:
                points = [(c * x - s * y, s * x + c * y)
                          for x in (left, right) for y in (top, bottom)]
            else:
                points = [apply(matrix, point) for point in points]
            xs, ys = zip(*points)
            return min(xs), min(ys), max(xs), max(ys)
    return None


def rounded_plate(alpha, bounds):
    """Fit a rounded square to the four visible corners, independent of paint density."""
    left, top, right, bottom = bounds
    if min(right - left, bottom - top) < 4:
        return False

    def span(line):
        # Locate the outside edges. Interpolate the antialiased boundary
        # against its own adjacent paint, never against the subject inside.
        def edge(samples):
            for i, value in enumerate(samples):
                if value:
                    boundary = samples[i:i + 3]
                    return i + len(boundary) - sum(boundary) / max(boundary)
            return len(samples)
        return edge(line), len(line) - edge(line[::-1])

    x, y = (left + right) // 2, (top + bottom) // 2
    l, r = span(alpha.crop((0, y, alpha.width, y + 1)).tobytes())
    t, b = span(alpha.crop((x, 0, x + 1, alpha.height)).tobytes())
    if abs((r - l) - (b - t)) > 1:
        return False
    if abs(l - left) > 1 or abs(r - right) > 1 or abs(t - top) > 1 or abs(b - bottom) > 1:
        return False
    # Fold four edge profiles onto one corner. A real rounded panel
    # follows one ellipse, even when the two radii differ.
    corners = [[], [], [], []]
    radius = min(r - l, b - t) / 2
    for row in range(top, bottom):
        v = min(row + .5 - t, b - row - .5)
        if not .18 * radius <= v <= .60 * radius:
            continue
        lo, hi = span(alpha.crop((0, row, alpha.width, row + 1)).tobytes())
        pair = 0 if row < y else 2
        for index, u in enumerate((lo - l, r - hi)):
            u = max(0, u)
            corners[pair + index].append((u, v))
    if not all(corners):
        return False
    def offset(v, ry):
        return 1 - math.sqrt(1 - max(0, 1 - v / ry)**2)

    # Exclude disks first. Fractional edge samples give subpixel precision.
    for samples in corners:
        extra = sum(radius * offset(v, radius) - u for u, v in samples)
        if extra <= .04 * len(samples):
            return False

    # Fit the horizontal radius by least squares for each possible
    # vertical radius, accepting only a common fit within a pixel.
    points = list(itertools.chain.from_iterable(corners))
    for ry in range(math.ceil(radius), 0, -1):
        factors = [offset(v, ry) for _, v in points]
        divisor = sum(f * f for f in factors)
        if not divisor:
            return all(u <= 1 for u, _ in points)
        rx = sum(u * f for (u, _), f in zip(points, factors)) / divisor
        if rx <= radius + 1 and all(abs(rx * f - u) <= 1 for (u, _), f in zip(points, factors)):
            return True
    return False


def path_contours(element):
    """Replay each moveto from its original current point, including relative moves."""
    if element.tag != SVG + 'path':
        return
    data = element.get('d', '').strip()
    if len(re.findall('[Mm]', data)) < 2:
        return
    moves = [sub['move'] for sub in parse_path(data) if 'move' in sub]
    for (start, x, y), (end, _, _) in zip(moves, moves[1:] + [(len(data), 0, 0)]):
        yield f'M{x} {y} ' + data[start:end]


def isolate_layers(root, layers, first, *, single=False, contour=None):
    """Keep a panel with or without subsequent paint, preserving use instances."""
    tree = copy.deepcopy(root)
    mapped = dict(zip(root.iter(), tree.iter()))
    ids = {node.get("id"): node for node in root.iter() if node.get("id")}
    excluded = layers[:first] + (layers[first + 1:] if single else [])
    omitted = [path for path, _, _ in excluded]
    for depth, node in enumerate(layers[first][0]):
        # Hide complete excluded instances at their first divergence.
        for path in omitted:
            if path[depth] is not node:
                mapped[path[depth]].set("opacity", "0")
        omitted = [path for path in omitted if path[depth] is node]
        if not omitted:
            break

        # Only the instance spanning the cut needs a private definition.
        # Other references to the same source keep their original paint.
        attr = "href" if "href" in node.attrib else XLINK + "href"
        original = ids[node.get(attr)[1:]]
        instance = copy.deepcopy(original)
        for child in instance.iter():
            child.attrib.pop("id", None)
        name = f"plate-instance-{depth}"
        while name in ids:
            name += "_"
        instance.set("id", name)
        ElementTree.SubElement(tree, SVG + "defs").append(instance)
        mapped[node].set(attr, "#" + name)
        mapped = dict(zip(original.iter(), instance.iter()))
    if contour is not None:
        mapped[layers[first][0][-1]].set("d", contour)
    return tree


def panel_marks(box, foreground, image):
    """Check the structure crossing the panel edge, independent of the glyph."""
    l, t, r, b = box
    shapes = []
    for _, _, points in foreground:
        if points:
            xs, ys = zip(*points)
            shapes.append((min(xs), min(ys), max(xs), max(ys)))
    # A bound sheet has a full-width header and separate tabs across its top.
    if (any(x == l and u == r and y == t and t < v < b for x, y, u, v in shapes)
            and len({x for x, y, u, v in shapes if l < x < u < r and y < t < v < b}) >= 2):
        return False
    # An overlapping card covers a corner and carries its own inset detail
    # outside the first face. A shadow alone has no such foreground.
    for i, (x, y, u, v) in enumerate(shapes):
        if not ((x < l < u < r or l < x < r < u) and (y < t < v < b or t < y < b < v)):
            continue
        pixels = tuple(round(z * image.width / 48) for z in (x, y, u, v))
        if not modeled_frame(image, pixels):
            continue
        if any(x < a < c < u and y < h < k < v and (a < l or h < t or c > r or k > b)
               for a, h, c, k in shapes[i + 1:]):
            return False
    return True


def app_rule(root, rows=None, plates=(), layers=(), clipped_outlines=None):
    """App diagnostics shared by the artist, pack and single-family checks."""
    if rows is None:
        if any(node.tag.rsplit('}', 1)[-1] in ('text', 'tspan', 'textPath') for node in root.iter()):
            return 'profile: app text must be drawn as original shapes'
        return None

    from PIL import Image, ImageChops
    size = len(rows)
    image = Image.frombytes('RGBA', (size, size), b''.join(rows))
    alpha = image.getchannel('A')
    if alpha.getextrema()[0]:
        return 'grid: app tile covers the entire canvas'

    problem = app_silhouette(image, alpha, plates, clipped_outlines)
    if problem or not layers:
        return problem

    # Inspect a candidate in its own coordinates. Paint before and
    # after it can each extend the silhouette, even at full opacity.
    bounds = alpha.getbbox()
    if not bounds or modeled_frame(image, bounds):
        return None

    def diagnostic(index, single, contour=None):
        tree = isolate_layers(root, layers, index, single=single, contour=contour)
        pixels = render(ElementTree.tostring(tree, encoding="unicode"), size)
        return Image.frombytes('RGBA', (size, size), b''.join(pixels))

    for first, (_, boxes, geometry) in enumerate(layers):
        if not boxes:
            continue
        foreground = layers[first + 1:]
        contours = list(path_contours(layers[first][0][-1]))
        if foreground and not contours and all(not fills and shape == geometry for _, fills, shape in foreground):
            continue
        # Keep the visible outer rim of a card in front of another object.
        if first and any(modeled_frame(image, tuple(round(v * size / 48) for v in box))
                         for box in layers[first - 1][1]):
            continue
        visible = [plate for plate in boxes if any(plate is item for item in plates)]
        face = diagnostic(first, False) if first else image
        if first and foreground and (problem := app_silhouette(face, face.getchannel('A'), visible, clipped_outlines)):
            return problem
        # Inspect the painted bounds, including caps, joins and clips.
        # The same panel and composite are shared by all its contours.
        surface = diagnostic(first, True) if foreground else face
        if not any(panel_marks(box, foreground, image) for box in boxes):
            continue
        delta = ImageChops.difference(surface, face)
        coverage = surface.getchannel('A')
        if extent := coverage.getbbox():
            left, top, right, bottom = extent
            surround = alpha.crop((left - 1, top - 1, right + 1, bottom + 1))
            # Measure the whole face including its edge. Ignore partial
            # edge coverage at a connector, but keep every fully painted
            # edge pixel even when the entire face is translucent.
            if surround.getextrema()[0] < 255:
                change = ImageChops.difference(image.crop(extent), surface.crop(extent))
                mask = coverage.crop(extent)
                peak = mask.getextrema()[1]
                if min(mask.size) > 2:
                    fringe = mask.point(lambda value, peak=peak: 255 if value < peak else 0)
                    fringe.paste(0, (1, 1, mask.width - 1, mask.height - 1))
                    change.paste((0, 0, 0, 0), mask=fringe)
                if (any(band.getbbox() for band in change.split())
                        and (problem := app_silhouette(image, coverage, visible, clipped_outlines))):
                    return problem
        for contour in itertools.chain([None], contours):
            panel = coverage
            if contour is not None:
                # Intersect with the actual fill to retain holes and clipping.
                individual = diagnostic(first, True, contour).getchannel('A')
                panel = ImageChops.darker(individual, coverage)
                # A detached panel has the same silhouette obligations as a
                # standalone drawing. Use the final colours, including paint
                # visible through translucent fills and clipped openings.
                if (panel.getbbox() and panel.getbbox() == individual.getbbox()
                        and (problem := app_silhouette(image, panel, visible, clipped_outlines))):
                    return problem
            solid = panel.point(lambda a: 255 if a else 0)
            if not ImageChops.subtract(face.getchannel('A'), solid).getbbox():
                continue
            if not any(ImageChops.multiply(band, solid).getbbox() for band in delta.split()):
                continue
            if problem := app_silhouette(face, panel, visible, clipped_outlines):
                return problem
    return None


def modeled_frame(image, bounds):
    """Distinguish an opaque, top-lit rim from a flat or transparent surround."""
    left, top, right, bottom = bounds
    size = image.width
    step = max(1, round(size / 48))
    if not (0 <= left < right <= size and 0 <= top < bottom <= size):
        return False
    if min(right - left, bottom - top) <= 2 * step or bounds == (0, 0, size, size):
        return False
    y = (top + bottom) // 2
    for x, dx in ((left, step), (right - 1, -step)):
        levels = []
        for row in (y - step, y, y + step):
            # A subpixel stroke can extend beyond the opaque surface.
            direction = 1 if dx > 0 else -1
            edge = next((pixel for i in range(step)
                         if (pixel := image.getpixel((x + direction * i, row)))[3] == 255), None)
            face = image.getpixel((x + dx, row))
            if edge is None or face[3] != 255 or max(abs(a - b) for a, b in zip(edge, face)) < 32:
                return False
            levels.append(sum(face[:3]))
        if not levels[0] > levels[1] > levels[2]:
            return False
    return True


def contour_visible(alpha, points):
    """A clip can expose a square contour or cut it down to a disk."""
    scale = alpha.width / 48
    for x, y in points:
        x, y = round(x * scale), round(y * scale)
        if not alpha.crop((x - 1, y - 1, x + 1, y + 1)).getbbox():
            return False
    return True


def app_silhouette(image, alpha, plates, clipped_outlines):
    size = image.width
    bounds = alpha.getbbox()
    if not bounds:
        return None
    left, top, right, bottom = bounds
    width, height = right - left, bottom - top
    # Native drawings cannot rotate. Only main drawings can project a
    # square with elliptical corners to unequal screen dimensions.
    if size in SMALL and abs(width - height) > 1:
        return None
    # Source and clipping contours are both possible silhouettes. Match
    # bounds, then require the clipped result to retain the proposed edge.
    outlined = False
    for plate in plates:
        if all(abs(coord * size / 48 - pixel) <= 1 for coord, pixel in zip(plate, bounds)):
            points = (clipped_outlines or {}).get(id(plate))
            if not points or contour_visible(alpha, points):
                outlined = True
                break
    # Native edges already sit on whole pixels. An unmatched 5 by 4
    # rectangle remains a rectangle even when its coverage is high.
    if not outlined and size in SMALL and width != height:
        return None
    if not outlined and abs(width - height) > 2:
        return None
    if not outlined and size not in SMALL:
        outlined = rounded_plate(alpha, bounds)
    if not outlined and (abs(width - height) > 1 or sum(alpha.tobytes()) < 255 * width * height * .90):
        return None
    # A closed stroke around a shorter object leaves an interior gap.
    # Composite coverage alone cannot establish a filled plate there.
    if not outlined:
        x, y = (left + right) // 2, (top + bottom) // 2
        if (not alpha.crop((left, y, right, y + 1)).getextrema()[0]
                or not alpha.crop((x, top, x + 1, bottom)).getextrema()[0]):
            return None
    # A folded page has one cut corner. A plain plate has matching corners.
    corners = [alpha.getpixel((x, y)) for x in (left, right - 1) for y in (top, bottom - 1)]
    if corners.count(0) == 1:
        return None
    # A solid colour sample has no foreground subject. Still refuse an
    # empty plate spanning the live area or a rounded tile on its own.
    if width < round(40 * size / 48) and alpha.crop(bounds).getextrema()[0]:
        colors = image.crop(bounds).convert('RGB').getextrema()
        # Native edges are grid aligned. On a fractional main edge,
        # antialiasing can reduce coverage but cannot increase it.
        opacity = image.getchannel('A')
        low, high = opacity.crop(bounds).getextrema()
        if size not in SMALL and min(width, height) > 2:
            low = opacity.crop((left + 1, top + 1, right - 1, bottom - 1)).getextrema()[0]
        opacity_range = low, high
        if all(hi - lo < 3 for lo, hi in (*colors, opacity_range)):
            return None
    if modeled_frame(image, bounds):
        return None
    return 'grid: app tile behind the subject, draw a free-standing object'


def symbol_viewport(node, symbol, viewport):
    """Map symbol coordinates into the use rectangle before applying placement."""
    width, height = (float(node.get(attr, default)) for attr, default in zip(("width", "height"), viewport))
    if not all(math.isfinite(v) and v >= 0 for v in (width, height)):
        raise ValueError("invalid symbol viewport")
    if not width or not height:
        return None
    box = symbol.get("viewBox")
    if box is None:
        return IDENTITY, (width, height)
    left, top, w, h = map(float, re.split(r"\s*,\s*|\s+", box.strip()))
    if not all(map(math.isfinite, (left, top, w, h))) or w <= 0 or h <= 0:
        raise ValueError("invalid symbol viewBox")
    sx, sy = width / w, height / h
    dx = dy = 0
    ratio = symbol.get("preserveAspectRatio", "xMidYMid meet").strip()
    match = re.fullmatch(r"(?:defer\s+)?(none|x(Min|Mid|Max)Y(Min|Mid|Max))(?:\s+(meet|slice))?", ratio)
    if not match:
        raise ValueError("invalid symbol preserveAspectRatio")
    if match[1] != "none":
        sx = sy = (max if match[4] == "slice" else min)(sx, sy)
        align = {"Min": 0, "Mid": 0.5, "Max": 1}
        dx = (width - w * sx) * align[match[2]]
        dy = (height - h * sy) * align[match[3]]
    transform = (sx, 0, 0, sy, dx - left * sx, dy - top * sy)
    if not all(map(math.isfinite, transform)):
        raise ValueError("invalid symbol scale")
    return transform, (w, h)


def check_drawing(text, name, owner, size, others, *, raster=None, captures=None, geometry_only=False, app=False, pictures=None):
    """Problems with one drawing. `owner` is its id prefix, `size` its pixel size (None for the main drawing),
    `others` the prefixes this drawing must not use (the small drawings' own)."""
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError as error:
        return [f"profile: {name} is not well-formed XML ({error})"], set()
    if root.tag != SVG + "svg":
        return [f"profile: {name} has root {root.tag!r}, not an SVG <svg>"], set()
    problems, ids, painted = [], set(), False
    if app and (problem := app_rule(root)):
        problems.append(f"{problem} in {name}")
    if root.get("viewBox") != "0 0 48 48":
        problems.append(f"grid: {name} has viewBox {root.get('viewBox')!r}, not '0 0 48 48'")
    by_id = {e.get("id"): e for e in root.iter() if e.get("id")}
    every_id = set(by_id)

    allowed = SMALL_ELEMENTS if size else ELEMENTS

    remaining = MAX_VISITS

    def visit():
        nonlocal remaining
        remaining -= 1
        if remaining < 0:
            raise RecursionError("drawing traversal limit")

    def instance_target(node, matrix, references, viewport):
        href = node.get("href") or node.get(XLINK + "href") or "#"
        target = by_id.get(href[1:])
        if target is None or target in references:
            return None
        offset = (1, 0, 0, 1, float(node.get("x", 0)), float(node.get("y", 0)))
        if not all(map(math.isfinite, offset)):
            raise ValueError("invalid use position")
        matrix = multiply(matrix, offset)
        if target.tag == SVG + "symbol":
            mapped = symbol_viewport(node, target, viewport)
            if mapped is None:
                return None
            transform, viewport = mapped
            matrix = multiply(matrix, transform)
        return target, matrix, references | {target}, viewport

    def clip_shapes(node, matrix, references, viewport):
        visit()
        matrix = multiply(matrix, parse_transform(node.get("transform"), small=False))
        if node.tag == SVG + "use":
            if placed := instance_target(node, matrix, references, viewport):
                yield from clip_shapes(*placed)
        elif node.tag in (SVG + "g", SVG + "symbol", SVG + "clipPath"):
            for child in node:
                yield from clip_shapes(child, matrix, references, viewport)
        else:
            for path in outline(node) or ():
                yield path["parts"], matrix, shape_points(node, [path])

    def walk(element, m, style, alpha, in_defs, depth, references=frozenset(), instance=False, clips=(), uses=(),
             viewport=(48, 48)):
        nonlocal painted
        visit()
        tag = element.tag.replace(SVG, "")
        if not element.tag.startswith(SVG) or tag not in allowed or (tag == "svg" and depth):
            where = f"a small drawing ({name})" if size else name
            problems.append(f"profile: <{tag}> is not allowed in {where}")
            return
        for attr in element.attrib:
            if attr not in ATTRIBUTES or (size and attr in SMALL_FORBIDDEN_ATTRIBUTES):
                problems.append(f"profile: {attr.replace(XLINK, 'xlink:')}= on <{tag}> in {name}")
        ident = element.get("id")
        if ident is not None and not references:
            if not ident.startswith(owner + "-") or any(ident.startswith(o + "-") for o in others):
                problems.append(f"id: {ident!r} in {name} does not start with {owner + '-'!r}")
            if ident in ids:
                problems.append(f"id: {ident!r} is used twice in {name}")
            ids.add(ident)
        for ref in re.findall(r"url\(#([^)]+)\)", " ".join(element.attrib.values())) + \
                [v[1:] for k, v in element.attrib.items() if k in ("href", XLINK + "href") and v.startswith("#")]:
            if ref not in every_id:
                problems.append(f"profile: {name} refers to #{ref}, which is not in the drawing")
        try:
            m = multiply(m, parse_transform(element.get("transform"), small=bool(size)))
        except ValueError as error:
            problems.append(f"profile: {name}: {error}")
            return
        style = {**style, **{k: element.get(k) for k in INHERITED if element.get(k) not in (None, "inherit")}}
        alpha *= opacity(element.get("opacity", 1))
        # A symbol paints only as the root of a use instance. Nested definitions stay inert.
        in_defs = in_defs or (tag in CONTAINERS and not (instance and tag == "symbol")) or tag in ("title", "desc")
        if app and not in_defs and (ref := element.get("clip-path")):
            target = by_id.get(ref.removeprefix("url(#").removesuffix(")"))
            if target is not None and target.tag == SVG + "clipPath":
                try:
                    for parts, matrix, points in clip_shapes(target, m, references, viewport):
                        if plate := square_plate(parts, matrix, points):
                            clips = (*clips, plate)
                            clipped_outlines[id(plate)] = [apply(matrix, pt) for pt in points]
                except ValueError as error:
                    problems.append(f"profile: {name}: {error}")
            # A non-square clip also constrains the original contour.
            clips = (*clips, None)
        if tag in SHAPES and not in_defs:
            try:
                subpaths = outline(element)
            except ValueError as error:
                problems.append(f"profile: {name}: {error}")
                subpaths = []
            try:
                stroke_width = float(style.get("stroke-width") or 1)
            except ValueError:
                problems.append(f"profile: {name}: stroke-width {style.get('stroke-width')!r} is not a number")
                stroke_width = 1.0
            paint = {
                "fill": style.get("fill", "#000") != "none" and alpha * opacity(style.get("fill-opacity", 1)) > 0,
                "stroke": style.get("stroke", "none") != "none" and stroke_width > 0
                          and alpha * opacity(style.get("stroke-opacity", 1)) > 0,
                "width": stroke_width,
                "cap": style.get("stroke-linecap", "butt"),
            }
            if tag == "use":
                try:
                    placed = instance_target(element, m, references, viewport)
                except ValueError:
                    problems.append(f"profile: {name}: invalid use position")
                    return
                if placed:
                    target, matrix, chain, box = placed
                    walk(target, matrix, style, alpha, False, depth + 1, chain, True, clips, (*uses, element), box)
            elif subpaths and any(s["parts"] for s in subpaths) and (paint["fill"] or paint["stroke"]):
                painted = True
                if app:
                    geometry = tuple(apply(m, pt) for pt in shape_points(element, subpaths))
                    layers.append(((*uses, element), [], geometry))
                    if paint["fill"]:
                        for candidate in clips:
                            if candidate:
                                layers[-1][1].append(candidate)
                                plates.append(candidate)
                        for contour in subpaths:
                            points = shape_points(element, [contour])
                            if plate := square_plate(contour["parts"], m, points):
                                if clips:
                                    clipped_outlines[id(plate)] = [apply(m, pt) for pt in points]
                                layers[-1][1].append(plate)
                                plates.append(plate)
                            elif points:
                                # Keep every cell in a compound grid, including
                                # rectangular neighbours of square contours.
                                xs, ys = zip(*(apply(m, pt) for pt in points))
                                layers[-1][1].append((min(xs), min(ys), max(xs), max(ys)))
                if size:
                    problems.extend(edge_problems(subpaths, m, paint, size, name))
                    problems.extend(step_problems(subpaths, m, paint, size, name))
                else:
                    solid_fill = paint["fill"] and alpha * opacity(style.get("fill-opacity", 1)) > FAINT
                    solid_stroke = paint["stroke"] and alpha * opacity(style.get("stroke-opacity", 1)) > FAINT
                    # A faint shadow or glow is not the art the live area holds, and a clipped shape is bounded by its
                    # clip, which is art of its own.
                    if (solid_fill or solid_stroke) and not element.get("clip-path"):
                        grow = stroke_width / 2 * math.sqrt(abs(m[0] * m[3] - m[1] * m[2])) if solid_stroke else 0.0
                        for point in shape_points(element, subpaths):
                            x, y = apply(m, point)
                            extent[0], extent[1] = min(extent[0], x - grow), min(extent[1], y - grow)
                            extent[2], extent[3] = max(extent[2], x + grow), max(extent[3], y + grow)
        for child in element:
            walk(child, m, style, alpha, in_defs or tag in SHAPES, depth + 1, references, clips=clips, uses=uses, viewport=viewport)

    plates, layers, clipped_outlines = [], [], {}
    extent = [math.inf, math.inf, -math.inf, -math.inf]
    try:
        walk(root, IDENTITY, {}, 1.0, False, 0)
    except RecursionError:
        return [*problems, f"profile: {name}: drawing traversal limit exceeded"], ids
    if size is None and extent[0] < math.inf:
        area = MARK_AREA if owner in MARKS else LIVE
        lo, hi = area[0] - SPACE_TOLERANCE, area[1] + SPACE_TOLERANCE
        x0, y0, x1, y1 = extent
        if x0 < lo or y0 < lo or x1 > hi or y1 > hi:
            problems.append(f"space: {name}: the art spans x {x0:.1f} to {x1:.1f}, y {y0:.1f} to {y1:.1f}; "
                            f"it must stay inside the live area {area[0]} to {area[1]}")
    # A path can have segments but zero area. Evaluate actual composited paint, including
    # clipping, transparent gradients and cancellation of overlapping contours.
    if geometry_only:
        return problems, ids
    # Report a backing plate even when its extent also fails the grid.
    if painted and (not problems or (app and all(
            issue.startswith(("space:", "edge:")) for issue in problems))):
        try:
            pixels = (render(text, size or 256) if captures is None else
                      render(text, size or 256, captures=captures))
            if pictures is not None:
                from PIL import Image
                width = size or 256
                pictures[text.encode(), width] = Image.frombytes("RGBA", (width, width), b"".join(pixels))
            painted = any(any(row[3::4]) for row in pixels)
            if app and (problem := app_rule(root, pixels, plates, layers, clipped_outlines)):
                problems.append(f"{problem} in {name}")
            if raster and size:
                problems.extend(raster(root, size, pixels))
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            problems.append(f"render: {name}: {error}")
    if not painted:
        problems.append(f"empty: {name} paints nothing visible")
    return problems, ids


def check_family(program, read, *, app=False):
    """Problems with one program's three drawings; `read(filename)` gives a drawing's text or None."""
    problems, seen = [], {}
    drawings = [(f"{program}.svg", program, None, [f"{program}-16", f"{program}-24"])]
    drawings += [(f"{program}.{s}.svg", f"{program}-{s}", s, []) for s in SMALL]
    for filename, owner, size, others in drawings:
        text = read(filename)
        if text is None:
            what = "the main drawing" if size is None else f"the drawing for {size} px"
            problems.append(f"missing: {filename}, {what}")
            continue
        found, ids = check_drawing(text, filename, owner, size, others, app=app)
        problems += found
        for ident in ids:
            if ident in seen:
                problems.append(f"id: {ident!r} is in both {seen[ident]} and {filename}")
            seen[ident] = filename
    return problems


# ---- where the drawings come from -------------------------------------------------------------------------------
def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True, timeout=60).stdout


def from_tree(root, where):
    folder = root / where
    files = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()) if folder.is_dir() else []

    def read(f):
        path = folder / f
        return path.read_text(encoding="utf-8") if f in files and path.is_file() else None
    return files, read, None


def from_index(root, where):
    prefix = where + "/"
    listed = git(root, "ls-files", "--cached", "-z", "--", where).decode().split("\0")
    files = sorted(p[len(prefix):] for p in listed if p.startswith(prefix))
    changed = git(root, "diff", "--cached", "--no-renames", "--name-only", "-z", "--", where).decode().split("\0")
    touched = {p[len(prefix):] for p in changed if p.startswith(prefix)}

    def read(f):
        return git(root, "show", f":{prefix}{f}").decode("utf-8") if f in files else None
    return files, read, touched


# The original diagnostic compares straight edges on an eightfold render.
SCALE, SPREAD = 8, 64


def render(svg, size, *, captures=None):
    from PIL import Image

    if "palette:" in svg or "var(" in svg:
        svg = palette.transform(svg.encode(), palette.theme_lookup(), token_theme="light", allow_literals=True).decode()
    if __package__:
        from .supervised import supervised
    else:
        from supervised import supervised
    data = supervised(["rsvg-convert", "-w", str(size), "-h", str(size)], svg.encode(), 60)
    with Image.open(io.BytesIO(data)) as image:
        if image.format != "PNG" or image.size != (size, size):
            raise ValueError(f"invalid rsvg-convert output at {size}px")
        pixels = image.convert("RGBA").tobytes()
        if captures is not None:
            captures[size] = data
    return [pixels[i:i + 4 * size] for i in range(0, len(pixels), 4 * size)]


def spread(pixels):
    """The largest difference in any premultiplied channel across a run of pixels."""
    return max(max(p[k] for p in pixels) - min(p[k] for p in pixels) for k in range(4))


def blur_share(svg, size):
    """The share of painted pixels at `size` that a horizontal or vertical edge cuts through, on an 8x render.

    Diagonals and curves are anti-aliased by design, as in Windows 11's small icons, so they are not counted. A
    straight horizontal or vertical edge inside a pixel is what renders soft: in the 8 x 8 block of that pixel the
    colour changes, while every row (a horizontal edge) or every column (a vertical edge) stays uniform."""
    rows, painted, cut = render(svg, size * SCALE), 0, 0
    for by in range(size):
        for bx in range(size):
            block = []
            for y in range(by * SCALE, (by + 1) * SCALE):
                row = rows[y]
                line = []
                for x in range(bx * SCALE, (bx + 1) * SCALE):
                    r, g, b, a = row[x * 4:x * 4 + 4]
                    line.append((r * a // 255, g * a // 255, b * a // 255, a))  # premultiplied: transparency counts
                block.append(line)
            if not any(p[3] for line in block for p in line):
                continue
            painted += 1
            if spread([p for line in block for p in line]) <= SPREAD:
                continue
            flat_rows = all(spread(line) <= SPREAD // 4 for line in block)
            flat_cols = all(spread([line[i] for line in block]) <= SPREAD // 4 for i in range(SCALE))
            if flat_rows or flat_cols:
                cut += 1
    return cut / painted if painted else 0.0


def main(argv=None):
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--measure", action="store_true")
    parser.add_argument("--staged", action="store_true")
    parser.add_argument("--inventory", action="store_true",
                        help="check staged names and identity before check.py verifies every drawing")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    if args.inventory and (not args.staged or args.measure):
        parser.error("--inventory requires --staged without --measure")
    problems, counts = [], {}
    roles = lookup = tokens = None
    changed_palette = args.staged and bool(git(args.root, "diff", "--cached", "--name-only", "--", "palette.json"))

    changed_contract = args.staged and bool(git(args.root, "diff", "--cached", "--name-only", "--", "contract/os.json"))

    def light(filename, text):
        nonlocal roles, lookup, tokens
        if text is None or (filename.startswith("icons/apps/") and "palette:" not in text and "var(" not in text):
            return text
        try:
            if lookup is None:
                data = (git(args.root, "show", ":palette.json") if args.staged else
                        (args.root / "palette.json").read_bytes())
                roles = json.loads(data, object_pairs_hook=palette.unique)["roles"]
                lookup = palette.theme_lookup("light", roles)
            if "var(" in text and tokens is None:
                raw = (git(args.root, "show", ":contract/os.json") if args.staged else
                       (args.root / "contract/os.json").read_bytes())
                tokens = json.loads(raw)["tokens"]
            return palette.transform(text.encode(), lookup, tokens=tokens, token_theme="light",
                                     allow_literals=filename.startswith("icons/apps/")).decode()
        except (KeyError, ValueError, TypeError, OSError, subprocess.CalledProcessError) as error:
            problems.append(f"palette: {filename}: {error}")
            return None

    for where in ("identity", "identity/shortcuts"):
        files, read, touched = from_index(args.root, where) if args.staged else from_tree(args.root, where)
        for f in files:
            relevant = f == "logo.svg" if where == "identity" else f.endswith(".svg")
            if relevant and (touched is None or changed_palette or changed_contract or f in touched):
                light(f"{where}/{f}", read(f))

    for where in FOLDERS:
        files, read, touched = from_index(args.root, where) if args.staged else from_tree(args.root, where)
        if changed_palette or changed_contract:
            touched = files
        icons = set()
        for f in sorted(touched if touched is not None else files):
            match = NAME.fullmatch(f)
            if not match:
                if f in files:
                    problems.append(f"name: {where}/{f} is not <name>.svg, <name>.24.svg or <name>.16.svg")
                continue
            icons.add(match[1])
        counts[where] = len(icons)
        if args.inventory:
            continue
        present = {m[1] for m in map(NAME.fullmatch, files) if m}
        for icon in sorted(icons):
            if icon in present:  # otherwise the whole family was removed in this commit
                drawings = {f: light(f"{where}/{f}", read(f))
                            for f in (f"{icon}.svg", f"{icon}.16.svg", f"{icon}.24.svg")}
                app = where == "icons/apps" or icon.startswith("app_")
                errors = check_family(icon, drawings.get, app=app)
                problems += errors
                if args.measure and not errors:
                    for size in SMALL:
                        try:
                            share = blur_share(drawings[f"{icon}.{size}.svg"], size)
                            shrunk = blur_share(drawings[f"{icon}.svg"], size)
                        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                            problems.append(f"measure: {where}/{icon} at {size} px: {error}")
                            continue
                        print(f"{icon:14} {size} px  drawn {share:.2f}  main shrunk {shrunk:.2f}")
    for problem in problems:
        print(problem)
    detail = ", ".join(f"{n} in {where}" for where, n in counts.items())
    if not args.measure:
        print(f"check_icons: {sum(counts.values())} icons ({detail}), {len(problems)} problems")
    return 1 if problems else 0

if __name__ == "__main__":
    sys.exit(main())
