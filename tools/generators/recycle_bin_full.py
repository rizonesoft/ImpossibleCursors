#!/usr/bin/env python3
"""Generate icons/src/recycle_bin_full.svg: the empty bin's glass
holding crumpled paper. Original artwork, GPL-3.0-only.

The paper is modelled rather than drawn: each ball has a lumpy outline (16
points, short curve handles so folds keep a slight corner) and is split into
small flat facets by a Delaunay triangulation of the outline plus scattered
interior points; each facet is tilted at random but biased toward the light
(top left), and some shared edges show as creases. The balls rest on each
other from the bottom up to the brim, and the top one sits in the opening,
in front of the back rim and behind the front rim. Seeds are fixed, so the
output is reproducible.

    uv run --no-project --with scipy==1.18.1 tools/generators/recycle_bin_full.py
Adapted from Impossible OS 75c468c32 scripts/site/gen_recycle_bin_full.py.
Needs scipy (Delaunay).
"""
import math
import os
import stat
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import palette

try:
    from scipy.spatial import Delaunay
except ImportError:
    sys.exit("Run uv run --no-project --with scipy==1.18.1 tools/generators/recycle_bin_full.py")

# Select a named facet at the original light intensity before emitting its paths.
try:
    PAINTS = palette.theme_lookup()
    FACETS = {bytes.fromhex(color[1:]): name for name, color in PAINTS.items()}
    if len(FACETS) != len(PAINTS):
        sys.exit("recycle_bin_full: ambiguous light colours in palette.json")
except (OSError, ValueError, KeyError, TypeError) as exc:
    sys.exit(f"recycle_bin_full: palette.json: {exc}")

OUT = Path(__file__).resolve().parents[2] / "icons" / "src" / "recycle_bin_full.svg"
P = "recycle_bin_full"
LIGHT = math.atan2(-1, -1)          # light from the top left
CLIPS = []


def outline(cx, cy, r, seed):
    """A lumpy crumpled outline: 11 points at irregular radii joined with SHORT
    Catmull-Rom handles, so corners are soft but still read as folds."""
    rnd = random.Random(seed)
    n = 16
    pts = []
    for i in range(n):
        a = 2 * math.pi * (i + rnd.uniform(-.3, .3)) / n
        rr = r * rnd.uniform(.9, 1.07)
        pts.append((cx + rr * math.cos(a), cy + rr * .92 * math.sin(a)))
    d = f"M{pts[0][0]:.2f} {pts[0][1]:.2f}"
    for i in range(n):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        k = 8.0                       # 6 = fully smooth; larger keeps a crease at each point
        c1 = (p1[0] + (p2[0] - p0[0]) / k, p1[1] + (p2[1] - p0[1]) / k)
        c2 = (p2[0] - (p3[0] - p1[0]) / k, p2[1] - (p3[1] - p1[1]) / k)
        d += f"C{c1[0]:.2f} {c1[1]:.2f} {c2[0]:.2f} {c2[1]:.2f} {p2[0]:.2f} {p2[1]:.2f}"
    return d + "Z", pts


def shade(t):
    lo, hi = (0xA9, 0xB7, 0xC9), (0xFF, 0xFF, 0xFF)
    rgb = bytes(round(l + (h - l) * t) for l, h in zip(lo, hi))
    if rgb not in FACETS:
        sys.exit(f"recycle_bin_full: no palette role for facet #{rgb.hex().upper()} in palette.json")
    return FACETS[rgb]


def ball(cx, cy, r, seed):
    """Crumpled paper: an irregular triangulation (outline points plus several
    scattered interior points), each flat facet tilted at random but biased
    toward the light, so the planes are uneven in size and direction; only
    some shared edges show as creases."""
    d, pts = outline(cx, cy, r, seed)
    rnd = random.Random(seed * 7 + 1)
    inner = []
    while len(inner) < 11:
        a, rr = rnd.uniform(0, 2 * math.pi), r * math.sqrt(rnd.uniform(0, .8))
        inner.append((cx + rr * math.cos(a), cy + rr * .92 * math.sin(a)))
    allp = pts + inner
    tri = Delaunay(allp)
    facets, edges = [], set()
    for simplex in tri.simplices:
        a, b, c = (allp[k] for k in simplex)
        mx, my = (a[0] + b[0] + c[0]) / 3, (a[1] + b[1] + c[1]) / 3
        # facing: where the facet sits on the ball, plus a random tilt of its plane
        facing = math.atan2(my - cy, mx - cx) + rnd.uniform(-1.3, 1.3)
        dist = min(1, math.hypot(mx - cx, my - cy) / r)
        t = .56 + .44 * math.cos(facing - LIGHT) * (.45 + .55 * dist) + rnd.uniform(-.16, .16)
        t = min(1, max(0, t))
        facets.append(f'<path d="M{a[0]:.2f} {a[1]:.2f}L{b[0]:.2f} {b[1]:.2f}L{c[0]:.2f} {c[1]:.2f}Z" fill="{shade(t)}" stroke="{shade(t)}" stroke-width=".15"/>')
        for u, v in ((simplex[0], simplex[1]), (simplex[1], simplex[2]), (simplex[2], simplex[0])):
            edges.add((min(u, v), max(u, v)))
    n = len(pts)
    creases = [f"M{allp[u][0]:.2f} {allp[u][1]:.2f}L{allp[v][0]:.2f} {allp[v][1]:.2f}"
               for u, v in sorted(edges) if not (u < n and v < n) and rnd.random() < .35]
    clip = f"{P}-b{seed}"
    CLIPS.append(f'<clipPath id="{clip}"><path d="{d}"/></clipPath>')
    return (f'<path d="{d}" fill="palette:paper.facet.210"/>'
            f'<g clip-path="url(#{clip})">{"".join(facets)}'
            f'<path d="{"".join(creases)}" fill="none" stroke="palette:paper.facet.625" stroke-opacity=".5" stroke-width=".35"/></g>'
            f'<path d="{d}" fill="none" stroke="palette:paper.facet.630" stroke-opacity=".55" stroke-width=".45" stroke-linejoin="round"/>')


# Bottom-up pile: the larger balls settle low and the pile reaches the brim.
PILE = [(18.2, 37.4, 6.4, 11), (29.8, 37.8, 6.2, 12), (24.0, 28.6, 6.8, 13), (15.4, 23.2, 5.6, 14), (32.6, 22.8, 5.6, 15)]
MOUTH = (24.2, 15.6, 6.4, 16)      # tops the pile and sits in the opening
pile_svg = "".join(ball(*b) for b in PILE)
mouth_svg = ball(*MOUTH)
body = "M8.4 12.4 13.2 41c.2 1.3 4.9 2.3 10.8 2.3s10.6-1 10.8-2.3l4.8-28.6z"

svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" width="48" height="48">
<!-- Generated by tools/generators/recycle_bin_full.py; edit the generator, not this file.
     The empty bin's glass, holding crumpled paper that rests on itself from the bottom to the brim;
     the top ball sits in the opening, in front of the back rim and behind the front rim. -->
<defs><linearGradient id="{P}-inside" x1="0" y1="0" x2="0" y2="1" gradientUnits="objectBoundingBox"><stop offset="0" stop-color="palette:glass.interior.dark"/><stop offset="1" stop-color="palette:glass.interior.light"/></linearGradient><linearGradient id="{P}-back" x1="0" y1="0" x2="0" y2="1" gradientUnits="objectBoundingBox"><stop offset="0" stop-color="palette:glass.wall.shade" stop-opacity=".55"/><stop offset="1" stop-color="palette:glass.rim.reflection" stop-opacity=".35"/></linearGradient><linearGradient id="{P}-glass" x1="0" y1="0" x2="1" y2="0" gradientUnits="objectBoundingBox"><stop offset="0" stop-color="palette:glass.body.light" stop-opacity=".55"/><stop offset="0.45" stop-color="palette:glass.wall.reflection" stop-opacity=".22"/><stop offset="1" stop-color="palette:glass.body.dark" stop-opacity=".6"/></linearGradient><linearGradient id="{P}-rim" x1="0" y1="8.4" x2="0" y2="16.4" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="palette:glass.rim.light"/><stop offset="1" stop-color="palette:glass.rim.dark"/></linearGradient><linearGradient id="{P}-spec" x1="0" y1="0" x2="1" y2="0" gradientUnits="objectBoundingBox"><stop offset="0" stop-color="palette:paper.white" stop-opacity="0"/><stop offset="0.45" stop-color="palette:paper.white" stop-opacity=".55"/><stop offset="1" stop-color="palette:paper.white" stop-opacity="0"/></linearGradient><clipPath id="{P}-interior"><path d="{body}"/><ellipse cx="24" cy="12.4" rx="15.6" ry="4"/></clipPath>{"".join(CLIPS)}</defs>
<path d="{body}" fill="url(#{P}-back)"/>
<ellipse cx="24" cy="12.4" rx="15.6" ry="4" fill="url(#{P}-inside)"/>
<ellipse cx="24" cy="12.4" rx="15.6" ry="4" fill="none" stroke="url(#{P}-rim)" stroke-width="1.8"/>
<path d="M11.6 10.4C15 9.4 19.3 8.9 24 8.9" fill="none" stroke="palette:paper.white" stroke-opacity=".85" stroke-linecap="round"/>
<g clip-path="url(#{P}-interior)">{pile_svg}</g>
{mouth_svg}
<path d="M8.4 12.4C8.4 14.6 15.4 16.4 24 16.4s15.6-1.8 15.6-4L34.8 41c-.2 1.3-4.9 2.3-10.8 2.3s-10.6-1-10.8-2.3z" fill="url(#{P}-glass)"/>
<path d="M11.2 17.2c2.1.8 3.7 1.1 5.4 1.3l2.2 23.8c-1.8-.3-3.5-.7-4.6-1.2z" fill="url(#{P}-spec)"/>
<path d="M8.9 13.6 13.4 40.7C13.6 42.1 18.5 43.2 24 43.2S34.4 42.1 34.6 40.7L39.1 13.6" fill="none" stroke="palette:glass.rim.shadow" stroke-opacity=".75" stroke-width=".9"/>
<path d="M8.4 12.4A15.6 4 0 0 0 39.6 12.4" fill="none" stroke="url(#{P}-rim)" stroke-width="1.8"/>
</svg>
'''

def publish(data):
    palette.transform(data, PAINTS)
    try:
        fd = os.open(OUT, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise ValueError(f"expected regular output {OUT}: {exc}") from exc
    else:
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError(f"expected regular output {OUT}")
            if stream.read(len(data) + 1) == data:
                return
    palette.save(OUT, data)
    print(f"wrote {OUT.relative_to(OUT.parents[2])}")


try:
    publish(svg.encode())
except (OSError, ValueError) as exc:
    sys.exit(f"recycle_bin_full: {exc}")
