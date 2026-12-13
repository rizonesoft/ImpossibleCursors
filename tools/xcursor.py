"""Render approved 32-grid drawings to little-endian Xcursor files."""
import hashlib
import io
import json
import struct
import subprocess
from pathlib import Path

from PIL import Image, __version__

IMAGE = 0xfffd0002
SIZES = (24, 32, 48, 64, 96)


def validate_os(data, path):
    """The OS selects the first closest nominal image from a 512 KiB read."""
    prefix = data[:524288]
    try:
        magic, start, _, count = struct.unpack_from('<4sIII', prefix)
        if magic != b'Xcur' or start < 16 or not 0 < count <= (len(prefix) - start) // 12:
            raise ValueError
        entries = struct.iter_unpack('<III', prefix[start:start+12*count])
        frames = [(nominal, pos) for kind, nominal, pos in entries if kind == IMAGE]
        selected = min(frames, key=lambda frame: abs(frame[0] - 24))
        for nominal, pos in frames:
            header, kind, size, _, w, h, x, y, _ = struct.unpack_from('<9I', data, pos)
            limit, end = (48, len(prefix)) if (nominal, pos) == selected else (256, len(data))
            if (header != 36 or kind != IMAGE or nominal != size or not x < w <= limit
                    or not y < h <= limit or pos + header + w*h*4 > end):
                raise ValueError
        return sorted({size for size, _ in frames})
    except (ValueError, struct.error):
        raise ValueError(f'{path}: invalid frame or selected pixels outside first 524288 bytes') from None


class FrameCache:
    """Build acceleration only. Pack verification always renders from source."""

    def __init__(self, root, publish):
        self.folder = root / 'build/cursor-frames'
        if self.folder.resolve() != self.folder:
            raise ValueError('linked cursor cache')
        self.publish = publish
        self.version = (Path(__file__).read_bytes() + __version__.encode()
                        + subprocess.check_output(['rsvg-convert', '--version']))


def render(frame, size, cache):
    source = frame.read_bytes()
    if cache:
        digest = hashlib.sha256(cache.version + source).digest()
        path = cache.folder / f'{digest.hex()}-{size}'
        if path.is_file() and not path.is_symlink():
            stored = path.read_bytes()
            pixels = stored[32:]
            if len(pixels) == size*size*4 and stored[:32] == hashlib.sha256(digest + pixels).digest():
                return pixels
    png = subprocess.check_output(['rsvg-convert', '-w', str(size), '-h', str(size)], input=source)
    with Image.open(io.BytesIO(png)) as image:
        rgba = image.convert('RGBA')
        if rgba.size != (size, size) or not rgba.getbbox():
            raise ValueError(f'{frame}: blank or incorrectly sized')
        pixels = rgba.convert('RGBa').tobytes('raw', 'BGRa')
    if cache:
        cache.publish(path, hashlib.sha256(digest + pixels).digest() + pixels)
    return pixels


def scale(value, size, pixel_centre):
    # A pixel index denotes the centre of its unit square. At an exact boundary keep the lower index.
    if pixel_centre:
        return ((2 * value + 1) * size - 1) // 64
    return (value * size + 16) // 32


def encode(src, drawing, hotspot, cache=None, pixel_centre=False):
    if len(hotspot) != 2 or any(type(c) is not int or not 0 <= c < 32 for c in hotspot):
        raise ValueError(f'{drawing}: invalid hotspot')
    folder = src / drawing
    frames = [src / f'{drawing}.svg']
    delays = [0]
    if folder.is_dir():
        frames = sorted(folder.glob('*.svg'))
        delays = json.loads((folder / 'frames.json').read_bytes())['delays_ms']
        if (len(frames) < 2 or len(frames) != len(delays)
                or any(type(d) is not int or not 0 < d <= 0xffffffff for d in delays)
                or any(p.name != f'{i:02}.svg' for i, p in enumerate(frames))):
            raise ValueError(f'{folder}: invalid animation frames or delays')
    count = len(SIZES) * len(frames)
    table = bytearray(struct.pack('<4sIII', b'Xcur', 16, 65536, count))
    chunks = bytearray()
    for size in SIZES:
        x, y = (scale(v, size, pixel_centre) for v in hotspot)
        for frame, delay in zip(frames, delays):
            pixels = render(frame, size, cache)
            table.extend(struct.pack('<III', IMAGE, size, 16 + 12*count + len(chunks)))
            chunks.extend(struct.pack('<9I', 36, IMAGE, size, 1, size, size, x, y, delay))
            chunks.extend(pixels)
    return bytes(table + chunks)
