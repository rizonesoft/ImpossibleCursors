"""Render approved 32-grid drawings to little-endian Xcursor files."""
import hashlib
import json
import struct
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

import palette
import rsvg
import svg_profile
from PIL import Image, ImageChops, __version__

IMAGE = 0xfffd0002
SIZES = (24, 32, 48, 64, 96)     # of every Xcursor file in this repository, which Impossible OS reads


# The steps of the slider of Windows that the nine sizes of a set leave out. Only its Windows files have them.
SLIDER = (80, 112, 144, 160, 176, 208, 224, 240)


def sizes(root, theme):
    """The sizes that catalogue.json names for a set. Its archive for Linux and its pictures have exactly these."""
    named = json.loads((root / 'catalogue.json').read_bytes())['sets'].get(theme, {}).get('sizes')
    if (not isinstance(named, list) or any(type(n) is not int or not 0 < n <= 256 for n in named)
            or named != sorted(set(named)) or not set(SIZES) <= set(named)):
        raise ValueError(f'catalogue.json: the sizes of {theme} are {named}')
    return tuple(named)


def rendered(root, theme):
    """All sizes in which a set that is drawn here is rendered: its own, and the steps of the slider if catalogue.json names
    them. An older release has none."""
    steps = json.loads((root / 'catalogue.json').read_bytes())['sets'].get(theme, {}).get('slider', [])
    if steps not in ([], list(SLIDER)):
        raise ValueError(f'catalogue.json: the steps of the slider for {theme} are {steps}')
    return tuple(sorted({*sizes(root, theme), *steps}))


class CursorImage(NamedTuple):
    nominal: int
    width: int
    height: int
    x: int
    y: int
    delay: int
    pixels: bytes  # Little-endian premultiplied ARGB, stored as B, G, R, A.


def image_chunks(data, path):
    """Read the pack's image-only Xcursor profile in table order."""
    if len(data) < 16:
        raise ValueError(f'{path}: truncated Xcursor header')
    magic, start, version, count = struct.unpack_from('<4sIII', data)
    table_end = start + 12 * count
    if magic != b'Xcur' or version != 65536 or start < 16 or not count or table_end > len(data):
        raise ValueError(f'{path}: invalid Xcursor header or table')
    chunks = []
    for i in range(count):
        kind, nominal, pos = struct.unpack_from('<III', data, start + 12*i)
        if kind != IMAGE or not nominal or not table_end <= pos <= len(data) - 36:
            raise ValueError(f'{path}: invalid Xcursor table entry {i}')
        header, tag, size, revision, w, h, x, y, delay = struct.unpack_from('<9I', data, pos)
        end = pos + 36 + 4*w*h
        if ((header, tag, size, revision) != (36, IMAGE, nominal, 1)
                or not x < w <= 256 or not y < h <= 256 or end > len(data)):
            raise ValueError(f'{path}: invalid Xcursor frame {i} at {pos}')
        chunks.append((pos, end, nominal, w, h, x, y, delay))
    previous = table_end
    for pos, end, *_ in sorted(chunks):
        if pos < previous:
            raise ValueError(f'{path}: overlapping Xcursor images at {pos}')
        previous = end
    if previous != len(data):
        raise ValueError(f'{path}: trailing bytes after Xcursor images')
    return chunks


def decode(data, path):
    """Return every image, including repeated nominal sizes in an animation."""
    images = []
    for pos, end, *fields in image_chunks(data, path):
        image = CursorImage(*fields, data[pos+36:end])
        b, g, r, a = Image.frombytes('RGBA', (image.width, image.height), image.pixels).split()
        peak = ImageChops.lighter(ImageChops.lighter(b, g), r)
        if ImageChops.subtract(peak, a).getbbox():
            raise ValueError(f'{path}: invalid premultiplied pixels at {pos}')
        images.append(image)
    return images


def validate_os(data, path):
    """The OS selects the first closest nominal image from a 512 KiB read."""
    if len(data) >= 16:
        _, start, _, count = struct.unpack_from('<4sIII', data)
        if start + count*12 > 524288:
            raise ValueError(f'{path}: Xcursor table outside first 524288 bytes')
    chunks = image_chunks(data, path)
    _, end, _, w, h, *_ = min(chunks, key=lambda chunk: abs(chunk[2] - 24))
    if max(w, h) > 48 or end > 524288:
        raise ValueError(f'{path}: invalid frame or selected pixels outside first 524288 bytes')
    return sorted({chunk[2] for chunk in chunks})


class FrameCache:
    """Build acceleration only. Pack verification always renders from source."""

    def __init__(self, root, publish):
        self.folder = root / 'build/cursor-frames'
        if self.folder.resolve() != self.folder:
            raise ValueError('linked cursor cache')
        self.publish = publish
        self.version = (Path(__file__).read_bytes() + __version__.encode()
                        + rsvg.version().encode())


def render(frame, size, cache, *, source=None, straight=None):
    if source is None:
        source = frame.read_bytes()
    if cache:
        profile = b'rgba' if straight is not None else b'BGRa'
        digest = hashlib.sha256(cache.version + profile + source).digest()
        path = cache.folder / f'{digest.hex()}-{size}'
        if path.is_file() and not path.is_symlink():
            stored = path.read_bytes()
            pixels = stored[32:]
            if len(pixels) == size*size*4 and stored[:32] == hashlib.sha256(digest + pixels).digest():
                if straight is not None:
                    rgba = Image.frombytes('RGBA', (size, size), pixels)
                    straight.append(rgba)
                    return rgba.convert('RGBa').tobytes('raw', 'BGRa')
                return pixels
    rgba = rsvg.draw(source, size)
    if rgba.size != (size, size) or not rgba.getbbox():
        raise ValueError(f'{frame}: blank or incorrectly sized')
    if straight is not None:
        straight.append(rgba)
    pixels = rgba.convert('RGBa').tobytes('raw', 'BGRa')
    if cache:
        stored = rgba.tobytes() if straight is not None else pixels
        cache.publish(path, hashlib.sha256(digest + stored).digest() + stored)
    return pixels


def scale(value, size, pixel_centre):
    # A pixel index denotes the centre of its unit square. At an exact boundary keep the lower index.
    if pixel_centre:
        return ((2 * value + 1) * size - 1) // 64
    return (value * size + 16) // 32


# Standalone cursor paints in the two original designs at a6fab0c. New paints use palette roles.
LITERALS = """000000 0088FF 00D9FF 1048EE 133568 508EFF C5E7FF D9EFFF E02020 FFF FFFFFF
0084F8 02AF79 181039 21113F 2DB84D 4429D4 56ECFF 63F7D4 848AFF C31C94 FD84EE FF315D FF9107 FF9DB0 FF9B45 FFF574"""


class Frame(NamedTuple):
    path: Path
    source: bytes
    delay: int


class Drawing(NamedTuple):
    hotspot: tuple
    centre: bool
    frames: tuple

    def position(self, size):
        result = tuple(scale(v, size, self.centre) for v in self.hotspot)
        if not all(0 <= v < size for v in result):
            raise ValueError(f'{self.frames[0].path}: hotspot outside {size}px')
        return result


def resolve_frame(path, spec, paints):
    source = path.read_bytes()
    try:
        text = source.decode()
        svg_profile.validate_svg(text, spec, literal_colours=True, paints=paints)
        root = ET.fromstring(text)
        if (root.get('viewBox'), root.get('width'), root.get('height')) != ('0 0 32 32', '32', '32'):
            raise ValueError('expected a 32 by 32 cursor')
        return palette.transform(source, paints, tokens=spec['tokens'])
    except ValueError as error:
        raise ValueError(f'{path}: {error}') from error


def look(info, src, colours=None):
    """The paints of the two colours of a pointer, its fill and its edge. Some shapes of a set have them the other way round
    in the set's own look, as the white hands of Mac: these name the inverse, and in other COLOURS they are like the rest."""
    if not colours and 'fill' not in info and 'edge' not in info:
        return {}     # a set from before the two had names, as in the releases up to 1.2.1: its drawings name neither
    own = [info.get('fill'), info.get('edge')]
    if any(not isinstance(value, str) or not palette.HEX.fullmatch(value) for value in own):
        raise ValueError(f'{src}: invalid fill or edge {own}')
    fill, edge = colours or own
    turned = (fill, edge) if colours else (edge, fill)
    return dict(zip(('palette:cursor.fill', 'palette:cursor.edge', 'palette:cursor.fill.inverse', 'palette:cursor.edge.inverse'), (fill, edge, *turned)))


def load_drawings(src, keys, spec, roles, colours=None):
    """Read one validated snapshot shared by previews and the Xcursor encoder. COLOURS is (fill, edge) for another look."""
    if not isinstance(roles, dict):
        raise TypeError('palette.json: expected a cursor role map')
    paints = palette.theme_lookup(roles=roles)
    paints.update({f'#{literal}': f'#{literal}' for literal in LITERALS.split()})
    paints['white'] = '#FFFFFF'
    info = palette.read(src / 'hotspots.json')
    if not isinstance(info, dict) or info.get('grid') != 32 or not isinstance(info.get('hotspots'), dict):
        raise ValueError(f'{src}: expected a 32-grid hotspot map')
    paints.update(look(info, src, colours))
    hotspots = info['hotspots']
    if keys != hotspots.keys():
        raise ValueError(f'{src}: hotspot map mismatch: {sorted(keys ^ hotspots.keys())}')
    centres = info.get('pixel_centres', [])
    if not isinstance(centres, list) or any(not isinstance(k, str) or k not in keys for k in centres):
        raise ValueError(f'{src}: invalid pixel_centres {centres!r}')
    result = {}
    for key in sorted(keys):
        point = hotspots[key]
        if not isinstance(point, list) or len(point) != 2 or any(type(c) is not int or not 0 <= c < 32 for c in point):
            raise ValueError(f'{key}: invalid hotspot')
        folder = src / key
        files = [src / f'{key}.svg']
        delays = [0]
        if folder.is_dir():
            files = sorted(folder.glob('*.svg'))
            try:
                meta = palette.read(folder / 'frames.json')
            except ValueError as error:
                raise ValueError(f'{folder}: {error}') from error
            delays = meta.get('delays_ms') if isinstance(meta, dict) else None
            if (not isinstance(delays, list) or len(files) < 2 or len(files) != len(delays)
                    or any(type(d) is not int or not 0 < d <= 0xffffffff for d in delays)
                    or any(p.name != f'{i:02}.svg' for i, p in enumerate(files))):
                raise ValueError(f'{folder}: invalid animation frames or delays')
        frames = tuple(Frame(path, resolve_frame(path, spec, paints), delay)
                       for path, delay in zip(files, delays, strict=True))
        result[key] = Drawing(tuple(point), key in centres, frames)
    return result


def write(images):
    """The file of these images, in their order."""
    table = bytearray(struct.pack('<4sIII', b'Xcur', 16, 65536, len(images)))
    chunks = bytearray()
    for image in images:
        table.extend(struct.pack('<III', IMAGE, image.nominal, 16 + 12*len(images) + len(chunks)))
        chunks.extend(struct.pack('<9I', 36, IMAGE, image.nominal, 1, *image[1:6]))
        chunks.extend(image.pixels)
    return bytes(table + chunks)


def encode(drawing, cache=None, *, straight=None, wanted=SIZES):
    """The Xcursor file of a drawing. STRAIGHT takes {size: pictures} of every wanted size, also those the file has not."""
    jobs = [(size, frame, None if straight is None else []) for size in wanted for frame in drawing.frames]
    images = []
    with ThreadPoolExecutor(2) as pool:     # librsvg lets go of the interpreter while it draws
        made = pool.map(lambda job: render(job[1].path, job[0], cache, source=job[1].source, straight=job[2]), jobs)
        for (size, frame, kept), pixels in zip(jobs, made, strict=True):
            if straight is not None:
                straight.setdefault(size, []).extend(kept)
            if size in SIZES:
                images.append(CursorImage(size, size, size, *drawing.position(size), frame.delay, pixels))
    return write(images)
