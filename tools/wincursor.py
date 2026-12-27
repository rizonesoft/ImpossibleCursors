"""Windows multi-image cursors and RIFF animated cursors."""
import functools
import io
import struct
from typing import NamedTuple

from PIL import Image
from xcursor import SIZES, SLIDER


class ImageFrame(NamedTuple):
    x: int
    y: int
    image: Image.Image


def require(ok, message):
    if not ok:
        raise ValueError(message)


def mask(image):
    # DIB AND rows are bottom up, high bit first, padded to whole DWORDs.
    w = image.width
    stride = ((w + 31) // 32) * 4
    transparent = image.getchannel('A').point([255] + [0]*255, '1')
    return transparent.tobytes('raw', '1', stride, -1)


@functools.lru_cache(maxsize=512)    # fit() asks for all pictures of an animation, and then cur() for the same ones
def packed(mode, size, pixels, optimize):
    output = io.BytesIO()
    Image.frombytes(mode, size, pixels).save(output, format='PNG', optimize=optimize)
    return output.getvalue()


def bitmap(image, *, dib=False, optimize=False):
    w, h = image.size
    if not dib:
        return packed(image.mode, image.size, image.tobytes(), optimize)
    pixels = image.tobytes('raw', 'BGRA', 0, -1)
    header = struct.pack('<IiiHH6I', 40, w, h*2, 1, 32, 0, len(pixels), 0, 0, 0, 0)
    return header + pixels + mask(image)


def directory(sizes):
    """The pictures of a CUR file as (size, is it a DIB). Where a file holds a DIB at all, LoadImageW takes the nearest DIB
    and scales it, and never a PNG. So up to 96 there is a DIB of every size, with a PNG beside the large ones. A DIB of 256
    has 270 KB, and Windows loads no ANI with so many bytes before its last picture (FAR): a set with larger sizes holds
    PNGs alone, which Windows takes at every size. tests/windows_sizes.py asks it."""
    if wide(sizes):
        return [(size, False) for size in sizes]
    return [(size, size < 48) for size in sizes] + [(size, True) for size in sizes if size >= 48]


def wide(sizes):
    return sizes[-1] > 96


# Windows loads no ANI in which a picture of a step begins behind this byte of the step. How large the step is does not
# matter: asked on 2026-12-26, one of 105 KB whose last picture begins at 62663 is shown, and one of 76 KB with 66112 is not.
FAR = 0xffff


def held(data):
    """The sizes in a CUR, or in the first picture of an ANI."""
    if data[:4] == b'RIFF':
        at = data.find(b'icon', data.find(b'fram')) + 8
        require(at > 8, 'an ANI without pictures')
        data = data[at:]
    count = struct.unpack_from('<H', data, 4)[0]
    require(len(data) >= 6 + 16*count, 'invalid CUR directory')
    return tuple(sorted({data[6 + 16*i] or 256 for i in range(count)}))


def fitting(found, sizes):
    """The sizes FOUND in an ANI, when they are what its rule allows: all of SIZES but some steps of the slider."""
    require(set(sizes) - set(found) <= set(SLIDER) and set(found) <= set(sizes), f'an ANI with the sizes {found}')
    return found


def fit(steps):
    """The STEPS of an animation without the steps of the slider for which Windows would not load it.
    The smallest come first, because more people use them."""
    sizes = [frame.image.width for frame in steps[0]]
    if not set(SLIDER) <= set(sizes):
        return steps
    # Each picture is written once here and once in cur(), so what is measured is what the file gets.
    weight = [{size: len(bitmap(frame.image, optimize=True)) for size, frame in zip(sizes, step, strict=True)} for step in steps]
    kept = set(sizes) - set(SLIDER)
    for size in SLIDER:
        *before, _ = sorted(kept | {size})
        if max(6 + 16*(len(before) + 1) + sum(step[s] for s in before) for step in weight) > FAR:
            break
        kept.add(size)
    return [[frame for frame in step if frame.image.width in kept] for step in steps]


def cur(images):
    sizes = [image.width for _, _, image in images]
    require(sizes and sizes == sorted(set(sizes)) and sizes[-1] <= 256, 'invalid cursor sizes')
    listed = directory(sizes)
    table = bytearray(struct.pack('<3H', 0, 2, len(listed)))
    chunks = bytearray()
    for size, dib in listed:
        x, y, image = images[sizes.index(size)]
        require(image.size == (size, size) and image.mode == 'RGBA', 'invalid cursor bitmap')
        require(0 <= x < size and 0 <= y < size, 'invalid cursor hotspot')
        payload = bitmap(image, dib=dib, optimize=wide(sizes))
        table.extend(struct.pack('<4B2H2I', size % 256, size % 256, 0, 0, x, y, len(payload),
                                 6 + 16*len(listed) + len(chunks)))     # one byte: 256 is written as 0
        chunks.extend(payload)
    return bytes(table + chunks)


def read_bitmap(data, size, *, dib=False):
    if not dib:
        require(data.startswith(b'\x89PNG\r\n\x1a\n') and data.endswith(b'IEND\xaeB\x60\x82'), 'invalid cursor PNG')
        pos = 8
        while pos + 12 <= len(data):
            length, tag = struct.unpack_from('>I4s', data, pos)
            pos += length + 12
            if tag == b'IEND':
                require(length == 0 and pos == len(data), 'invalid cursor PNG end')
                break
        else:
            raise ValueError('missing cursor PNG end')
        try:
            with Image.open(io.BytesIO(data), formats=['PNG']) as image:
                require(image.mode == 'RGBA' and image.size == (size, size), 'invalid cursor PNG format')
                image.verify()
            with Image.open(io.BytesIO(data), formats=['PNG']) as image:
                return image.copy()
        except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
            raise ValueError('corrupt cursor PNG') from exc
    end = 40 + 4*size*size
    require(len(data) == end + 4*((size+31)//32)*size and struct.unpack_from('<IiiHH6I', data) ==
            (40, size, 2*size, 1, 32, 0, end-40, 0, 0, 0, 0), 'invalid cursor DIB')
    image = Image.frombytes('RGBA', (size, size), data[40:end], 'raw', 'BGRA', 0, -1)
    require(data[end:] == mask(image), 'invalid cursor AND mask')
    return image


def read_cur(data, sizes=SIZES):
    listed = directory(sizes)
    start = 6 + 16*len(listed)
    require(len(data) >= start and struct.unpack_from('<3H', data) == (0, 2, len(listed)), 'invalid CUR header')
    images = []
    for i, (size, dib) in enumerate(listed):
        w, h, colours, reserved, x, y, length, pos = struct.unpack_from('<4B2H2I', data, 6+16*i)
        require((w, h, colours, reserved) == (size % 256, size % 256, 0, 0) and x < size and y < size
                and pos == start and pos + length <= len(data), 'invalid CUR directory')
        start += length
        frame = ImageFrame(x, y, read_bitmap(data[pos:start], size, dib=dib))
        if i >= len(sizes):
            require(frame == images[sizes.index(size)], 'inconsistent CUR fallback')
        else:
            images.append(frame)
    require(start == len(data), 'trailing CUR data')
    return images


def rates(delays):
    elapsed = ticks = 0
    result = []
    for delay in delays:
        require(0 < delay <= 0xffffffff, 'invalid animation delay')
        elapsed += 60*delay
        step = max(1, (elapsed + 500)//1000 - ticks)
        result.append(step)
        ticks += step
    return result


def chunk(tag, body):
    return tag + struct.pack('<I', len(body)) + body + bytes(len(body) % 2)


def ani(frames, delays):
    count = len(frames)
    require(count == len(delays) and count > 1, 'invalid animation length')
    require(all(struct.unpack_from('<I', frame, 6 + 16*i + 12)[0] <= FAR for frame in frames for i in range(struct.unpack_from('<H', frame, 4)[0])),
            'Windows does not load an animation with so many bytes before its last picture')
    ticks = rates(delays)
    header = struct.pack('<9I', 36, count, count, 0, 0, 0, 0, ticks[0], 3)
    body = (b'ACON' + chunk(b'anih', header) + chunk(b'rate', struct.pack(f'<{count}I', *ticks))
            + chunk(b'seq ', struct.pack(f'<{count}I', *range(count)))
            + chunk(b'LIST', b'fram' + b''.join(chunk(b'icon', frame) for frame in frames)))
    return chunk(b'RIFF', body)


def chunks(data):
    pos = 0
    while pos < len(data):
        require(pos + 8 <= len(data), 'truncated RIFF chunk')
        key, length = struct.unpack_from('<4sI', data, pos)
        pos += 8
        end = pos + length
        require(end <= len(data) and (length % 2 == 0 or data[end:end+1] == b'\0'), 'invalid RIFF length')
        yield key, data[pos:end]
        pos = end + length % 2


def read_ani(data, sizes=SIZES):
    require(len(data) >= 12 and struct.unpack_from('<4sI4s', data) == (b'RIFF', len(data)-8, b'ACON'),
            'invalid ANI header')
    parts = list(chunks(data[12:]))
    require([key for key, _ in parts] == [b'anih', b'rate', b'seq ', b'LIST'], 'invalid ANI chunks')
    header, rate, seq, listing = (body for _, body in parts)
    require(len(header) == 36 and listing[:4] == b'fram', 'invalid ANI frame header')
    length, count, steps, w, h, bits, planes, default, flags = struct.unpack('<9I', header)
    require(count > 1 and steps == count and len(seq) == len(rate) == 4*count
            and (length, w, h, bits, planes, flags) == (36, 0, 0, 0, 0, 3), 'invalid ANI metadata')
    ticks = list(struct.unpack(f'<{count}I', rate))
    require(all(ticks) and ticks[0] == default and struct.unpack(f'<{count}I', seq) == tuple(range(count)),
            'invalid ANI timing or sequence')
    frames = []
    for key, body in chunks(listing[4:]):
        require(key == b'icon' and len(frames) < count, 'invalid ANI frame')
        frames.append(read_cur(body, sizes))
    require(len(frames) == count, 'missing ANI frames')
    return frames, ticks


def from_xcursor(images):
    """The size groups of an Xcursor file as [[picture of each size] of each step], and the delays."""
    count, extra = divmod(len(images), len(SIZES))
    require(count and not extra, 'incomplete Xcursor size groups')
    steps, delays = [], []
    for step in range(count):
        variants = []
        delay = images[step].delay
        for index, size in enumerate(SIZES):
            source = images[index*count + step]
            require((source.nominal, source.width, source.height, source.delay) == (size, size, size, delay),
                    'inconsistent Xcursor frame groups')
            image = Image.frombytes('RGBa', (size, size), source.pixels, 'raw', 'BGRa').convert('RGBA')
            variants.append(ImageFrame(source.x, source.y, image))
        steps.append(variants)
        delays.append(delay)
    return steps, delays


def from_drawing(drawing, straight):
    """The same of a drawing and its pictures {size: [picture of each step]}."""
    return ([[ImageFrame(*drawing.position(size), pictures[step]) for size, pictures in straight.items()]
             for step in range(len(drawing.frames))], [frame.delay for frame in drawing.frames])


def convert(steps, delays):
    """One multi-size cursor, or an animation of one for each step."""
    frames = [cur(variants) for variants in (fit(steps) if len(steps) > 1 else steps)]
    return ('.cur', frames[0]) if len(frames) == 1 else ('.ani', ani(frames, delays))


# Windows scheme order. Each pair is the installed stem and the source alias.
ROLES = (
    ('arrow', 'arrow'), ('help', 'help'), ('working', 'progress'), ('busy', 'wait'),
    ('crosshair', 'crosshair'), ('text', 'text'), ('pen', 'crosshair'), ('unavailable', 'not-allowed'),
    ('vertical', 'ns-resize'), ('horizontal', 'ew-resize'), ('nwse', 'nwse-resize'),
    ('nesw', 'nesw-resize'), ('move', 'move'), ('alternate', 'arrow'), ('hand', 'pointer'),
    ('pin', 'arrow'), ('person', 'pointer'),
)


def roles(names):
    """ROLES for a set with these names. Windows shows NWPen for handwriting: a set with a pencil has that there."""
    return [(stem, 'pencil' if stem == 'pen' and 'pencil' in names else alias) for stem, alias in ROLES]


def scheme(theme, names, documents=()):
    """Register a selectable scheme without changing the active scheme. DOCUMENTS: files that are copied beside it."""
    folder = 'Cursors\\Impossible-' + theme
    # As "Mouse Properties" writes a scheme itself: with the full path it asks whether to replace the scheme that was chosen.
    paths = ','.join(f'%%SystemRoot%%\\{folder}\\{name}' for name in names)
    # Preserve customized Mac registrations on reinstall (FLG_ADDREG_NOCLOBBER).
    flags = '0x00020002' if theme == 'mac' else '0x00020000'     # 0x00020000: Windows puts its folder into the text
    copies = [*names, *documents]
    lines = ['[Version]', 'Signature="$Windows NT$"', '', '[DefaultInstall]',
             'CopyFiles=CursorFiles', 'AddReg=CursorScheme', '', '[DestinationDirs]',
             f'CursorFiles=10,"{folder}"', '', '[CursorFiles]', *copies, '',
             '[SourceDisksNames]', '1="Impossible cursors",,,', '', '[SourceDisksFiles]',
             *(name + '=1' for name in copies), '', '[CursorScheme]',
             f'HKCU,"Control Panel\\Cursors\\Schemes","Impossible {theme}",{flags},"{paths}"', '']
    return '\r\n'.join(lines).encode('ascii')


def former(data):
    """An install.inf as the versions before 1.4.4 wrote it, for the check of their archives."""
    return data.replace(b'%%SystemRoot%%', b'%10%').replace(b',0x0002000', b',0x0000000')
