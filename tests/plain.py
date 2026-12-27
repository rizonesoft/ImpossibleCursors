"""The colours of a drawing in plain numbers, worked out apart from tools/palette.py and tools/xcursor.py."""
import json
import re
import struct
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def plain(text, src):
    """TEXT of a drawing in SRC, as its set shows it: the inverse of the fill is the edge, and the other way round."""
    info = json.loads((src / 'hotspots.json').read_bytes())
    colours = {name: entry['light'] for name, entry in json.loads((ROOT / 'palette.json').read_bytes())['roles'].items()}
    if 'fill' in info:
        colours |= {'cursor.fill': info['fill'], 'cursor.edge': info['edge'],
                    'cursor.fill.inverse': info['edge'], 'cursor.edge.inverse': info['fill']}
    return re.sub(r'palette:([a-z0-9.-]+)', lambda m: colours[m[1]], text)


def covered(alpha, first, last, beside):
    """The pixels outside of the field from FIRST to LAST, but less than BESIDE away from it, that are not clear."""
    def away(v): return max(first - v - 1, v - last)
    near = [v for v in range(alpha.width) if away(v) < beside - .01]
    return [(x, y, alpha.getpixel((x, y))) for x in near for y in near if max(away(x), away(y)) > -.01 and alpha.getpixel((x, y))]


def one_bit(data):
    """{size: (the point, the pixels that Windows turns round)} of a CUR whose pictures have one bit."""
    kind, count = struct.unpack_from('<2xHH', data)
    assert kind == 2
    made = {}
    for i in range(count):
        wide, high, _, _, x, y, length, at = struct.unpack_from('<BBBBHHII', data, 6 + 16 * i)
        head, width, height, planes, bits, packed, _, _, _, used, _ = struct.unpack_from('<IIIHHIIIIII', data, at)
        size, row = width, -(-width // 32) * 4
        assert (wide, high, height, head, planes, bits, packed, used) == (size % 256, size % 256, 2 * size, 40, 1, 1, 0, 2) and length == 48 + 2 * row * size
        assert data[at + 40:at + 48] == b'\0\0\0\0\xff\xff\xff\0'
        colour, screen = (np.unpackbits(np.frombuffer(data, np.uint8, row * size, start).reshape(size, row), axis=1)[::-1, :size] for start in (at + 48, at + 48 + row * size))
        assert screen.all()     # the screen is kept everywhere, so a pixel is either turned round or as it was
        made[size] = (x, y), colour.astype(bool)
    return made
