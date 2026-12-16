"""Replay approved wallpaper masters with the pinned desktop scaler."""
import argparse
import ctypes
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from PIL import Image

if __package__:
    from . import pack_inputs
else:
    import pack_inputs

ROOT = Path(__file__).resolve().parents[1]
BASE = '28501bcabc56def06e733fe313d5d483b0a5308a'
OS = '35688c5f15258083c4db3c31109294e7f51b884b'
PAIRS = ('silk', 'vesper', 'tideglass', 'faultline', 'strata')
VIEWS = {'native': (0, 2560, 1440), 'hd': (0, 1920, 1080), 'fill': (1, 1024, 768),
         'stretch': (0, 1024, 768), 'fit': (2, 1024, 768), 'center': (3, 1024, 768),
         'tile': (4, 2880, 1620)}


def check_board(board, target='README.md#wallpapers'):
    if target != 'README.md#wallpapers' or board.count('## Wallpapers\n') != 1:
        raise ValueError('wallpaper board target')
    rows = board.split('## Wallpapers\n', 1)[-1].split('\n## ', 1)[0].strip().splitlines()
    if rows[:2] != ['| Pair | Light | Dark |', '| --- | --- | --- |'] or len(rows) != 7:
        raise ValueError('wallpaper board structure')
    for name in PAIRS:
        if rows.count(f'| {name.title()} | ![Light](wallpapers/{name}-light.jpg) | ![Dark](wallpapers/{name}-dark.jpg) |') != 1:
            raise ValueError(f'{name}: board targets')


def blob(root, commit, path):
    return subprocess.check_output(['git', '-C', root, 'show', f'{commit}:{path}'])


@contextmanager
def renderer():
    import numpy as np
    checkout = subprocess.check_output([sys.executable, ROOT / 'tools/os_probe.py', 'locate'], text=True).strip()
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        for src in ('include/stb_image.h', 'include/stb_truetype.h', 'src/kernel/image_scale.c'):
            (scratch / Path(src).name).write_bytes(blob(checkout, OS, src))
        for name in ('kernel/image.h', 'gfx.h', 'libc/string.h', 'kernel/klog.h', 'kernel/types.h'):
            header = scratch / name
            header.parent.mkdir(exist_ok=True)
            header.touch()
        library = scratch / 'renderer.so'
        subprocess.run(['cc', '-shared', '-fPIC', '-O2', '-I', tmp, ROOT / 'tools/wallpaper_host.c',
                        '-o', library, '-lm'], check=True)
        host = ctypes.CDLL(str(library))
        host.decode.argtypes = [ctypes.c_char_p, ctypes.c_void_p]
        host.render.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
        host.labels.argtypes = [ctypes.c_char_p, ctypes.c_void_p]
        mask = np.zeros((256, 128), dtype=np.uint8)
        if host.labels(blob(checkout, OS, 'resources/fonts/selawk.ttf'), mask.ctypes.data):
            raise ValueError('Selawik label mask')

        def render(path):
            return render_views(host, path)

        render.mask = mask
        yield render


def render_views(host, path):
    import numpy as np
    source = np.empty((1440, 2560, 4), dtype=np.uint8)
    if host.decode(os.fsencode(path), source.ctypes.data):
        raise ValueError(f'{path}: decode failed')
    for view, (mode, width, height) in VIEWS.items():
        pixels = np.empty((height, width, 4), dtype=np.uint8)
        if host.render(source.ctypes.data, mode, width, height, pixels.ctypes.data):
            raise ValueError(f'{path}: scale failed')
        yield view, pixels


def check_jpeg(path):
    with Image.open(path) as image:
        if (image.format != 'JPEG' or image.mode != 'RGB' or image.size != (2560, 1440)
                or image.info.get('progressive') or 274 in image.getexif()
                or path.stat().st_size > pack_inputs.MAX_JPEG_BYTES):
            raise ValueError(f'{path}: JPEG profile')
        image.load()


def inventory(baseline):
    board = 'design/wallpapers.json'
    catalog = pack_inputs.unique_json(board, (ROOT / board).read_bytes())
    pack_inputs.check_wallpapers(catalog)
    check_board((ROOT / 'README.md').read_text(), catalog.get('board'))
    pack = json.loads((ROOT / 'pack/manifest.json').read_bytes())
    expected = [{'name': name, **{m: f'wallpapers/{name}-{m}.jpg' for m in ('light', 'dark')}} for name in PAIRS]
    files = [row[m] for row in expected for m in ('light', 'dark')]
    actual = {str(path.relative_to(ROOT)) for path in (ROOT / 'wallpapers').glob('*')}
    if actual != set(files):
        raise ValueError(f'wallpapers: missing {sorted(set(files) - actual)}, unexpected {sorted(actual - set(files))}')
    selected = json.loads((ROOT / 'defaults.json').read_bytes())['wallpaper']
    if (catalog['pairs'] != list(PAIRS) or catalog['files'] != files or pack['wallpapers'] != expected
            or catalog['default'] not in PAIRS or selected not in PAIRS or pack['defaults']['wallpaper'] != selected):
        raise ValueError('wallpaper inventory or default')
    assets = [a for a in pack['assets'] if a['kind'] == 'wallpaper']
    if sorted(a['source'] for a in assets) != sorted(files):
        raise ValueError('manifest wallpaper sources')
    for f in files:
        check_jpeg(ROOT / f)
        data = (ROOT / f).read_bytes()
        asset = next(a for a in assets if a['source'] == f)
        if (asset['sha256'] != baseline['sources'][f] or hashlib.sha256(data).hexdigest() != asset['sha256']
                or asset['name'] != Path(f).stem or asset['status'] != catalog['status'][Path(f).stem.split('-')[0]]):
            raise ValueError(f'{f}: selected master or manifest mismatch')
    return [ROOT / f for f in files]


def labels(rgb, mask):
    import numpy as np
    region = rgb[:256, -128:]
    shadow = np.zeros_like(mask)
    shadow[1:, 1:] = mask[:-1, :-1]
    # gfx_text.c blit_cached_glyph uses an eight-bit shift for partial coverage.
    def blend(dest, coverage, color):
        a = coverage[..., None].astype(np.uint32)
        mixed = (color * a + dest * (255 - a)) >> 8
        return np.where(a == 0, dest, np.where(a == 255, color, mixed))

    bg = blend(region, shadow, 0)
    region[:] = blend(bg, mask, 255)
    srgb = bg / 255
    linear = np.where(srgb <= .04045, srgb / 12.92, ((srgb + .055) / 1.055) ** 2.4)
    contrast = 1.05 / (.05 + linear @ [.2126, .7152, .0722])
    return [contrast[y:y+16][mask[y:y+16] >= 128].min() for y in (72, 156, 240)]


def measure(name, pixels, mask, folder):
    import numpy as np
    rgb = pixels[:, :, :3]
    gray = np.asarray(Image.fromarray(rgb).convert('L'), dtype=np.int16)
    dx, dy = abs(np.diff(gray, axis=1)), abs(np.diff(gray, axis=0))
    edge = max(dx.mean(axis=0).max(), dy.mean(axis=1).max())
    block = (dx[:, 7::8].mean() + dy[7::8].mean()) / 2
    detail = (dx.mean() + dy.mean()) / 2
    flat = 50 * ((dx == 0).mean() + (dy == 0).mean())
    ratios = labels(rgb, mask)
    digest = hashlib.sha256(rgb.tobytes()).hexdigest()[:20]
    view = name.split('/')[1]
    issues = []
    if min(ratios) < 4.5:
        issues.append('C')
    if view == 'tile':
        issues.append('T')
    if view == 'stretch':
        issues.append('S')
    if folder:
        image = Image.fromarray(pixels).convert('RGB')
        image.save(folder / (name.replace('/', '-') + '.png'), compress_level=1)
    flags = '+'.join(issues) or 'ok'
    decision = 'OS' if issues else 'pass'
    values = '/'.join(f'{n:.2f}' for n in ratios)
    return (f'| {name} | {digest} | {gray.mean():.1f} | {detail:.2f} | {block:.2f} | {flat:.1f} | '
            f'{edge:.2f} | {values} | {flags} | {decision} |')


def reference(render, path):
    """Independent geometry checks before applying foreground pixels."""
    views = dict(render(path))
    src = views['native']
    checks = {
        'Selawik': hashlib.sha256(render.mask).hexdigest() ==
                   '2e5147e093e3ea671bf26dc6b3ca10fc034cdd9ebdd5df33023621ad7f8362aa',
        'center': (views['center'] == src[336:1104, 768:1792]).all(),
        'tile': (views['tile'][1440:, 2560:] == src[:180, :320]).all(),
        'fit': not views['fit'][:96, :, :3].any() and not views['fit'][-96:, :, :3].any(),
        'fill': (views['fill'][0, 0] == src[0, 320]).all(),
        'hd': (views['hd'][3, 3] == src[4, 4]).all(),
        'stretch': (views['stretch'][0, 0, :3] == src[0, :2, :3].astype(int).sum(axis=0) // 2).all(),
    }
    for name, match in checks.items():
        if not match:
            raise ValueError(f'{name}: reference pixels differ')
    return views


ASPECTS = {'sharpness', 'alignment', 'weight', 'spacing', 'clipping', 'crop', 'banding',
           'compression', 'seam', 'assignment'}
HEADER = ['', '| Master/view | RGB hash | Y | D | B | F | E | Label ratios | Flags | Owner |',
          '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']


def validate(report, baseline, paths):
    names = [f'{path.stem}/{view}' for path in paths for view in VIEWS]
    parts = report.split('## View measurements\n')
    if len(parts) != 2 or parts[1].splitlines()[:3] != HEADER:
        raise ValueError('missing, duplicate or relabelled measurements')
    lines = parts[1].splitlines()[3:]
    notes = hashlib.sha256(parts[0].encode()).hexdigest()
    if notes != baseline['inspection']:
        raise ValueError('inspection changed, recheck all views including ' + ', '.join(names))
    changed = []
    for i, name in enumerate(names):
        if i >= len(lines) or not lines[i].startswith(f'| {name} |'):
            raise ValueError(f'{name}: missing or exchanged view')
        row = lines[i]
        _, view = name.split('/')
        ratios, flags, decision = [part.strip() for part in row.split('|')[-4:-1]]
        observations = baseline['observations'].get(name, {})
        if set(observations) != ASPECTS or set(observations.values()) - {'clear', 'defect'}:
            raise ValueError(f'{name}: incomplete inspection')
        defects = sorted(k for k, value in observations.items() if value == 'defect')
        issues = []
        if min(map(float, ratios.split('/'))) < 4.5:
            issues.append('C')
        if view == 'tile':
            issues.append('T')
        if view == 'stretch':
            issues.append('S')
        owner = 'pending' if defects else 'OS' if issues else 'pass'
        if flags != ('+'.join(issues) or 'ok') or decision != owner:
            raise ValueError(f'{name}: contradictory disposition')
        if defects:
            raise ValueError(f'{name}: pending source decision for {", ".join(defects)}')
        if hashlib.sha256((notes + row).encode()).hexdigest() != baseline['views'].get(name):
            changed.append(name)
    if changed:
        raise ValueError('evidence differs from inspected views: ' + ', '.join(changed))
    if len(lines) != len(names) or set(baseline['observations']) != set(names) or set(baseline['views']) != set(names):
        raise ValueError('unexpected view evidence')
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, default=ROOT / 'docs/quality/wallpapers.md')
    parser.add_argument('--check', action='store_true', required=True)
    parser.add_argument('--verify-os', action='store_true', help='replay pinned sources using cc and NumPy')
    parser.add_argument('--previews', type=Path, help='save inspected views to a new directory')
    args = parser.parse_args()
    start = time.monotonic()
    baseline = json.loads((ROOT / 'docs/quality/wallpapers.json').read_bytes())
    paths = inventory(baseline)
    rows = validate(args.report.read_text(), baseline, paths)
    if args.previews:
        args.previews.mkdir(exist_ok=False)
    if args.verify_os or args.previews:
        with renderer() as render:
            count = 0
            for path in paths:
                if path.read_bytes() != blob(ROOT, BASE, path.relative_to(ROOT)):
                    raise ValueError(f'{path}: baseline mismatch')
                views = reference(render, path).items() if not count else render(path)
                for view, pixels in views:
                    name = f'{path.stem}/{view}'
                    if rows[count] != measure(name, pixels, render.mask, args.previews):
                        raise ValueError(f'{name}: pinned OS replay differs')
                    count += 1
        print(f'Pinned OS replay matched {count} views')
    print(f'{len(paths)} masters, {len(rows)} inspected views in {time.monotonic()-start:.2f}s')


if __name__ == '__main__':
    try:
        main()
    except ValueError as error:
        sys.exit(str(error))
