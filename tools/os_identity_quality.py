"""Verify portable OS identity evidence or replay the source and pinned OS consumer."""
import argparse
import base64
import ctypes
from contextlib import contextmanager
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT/'identity'
REPORT = ROOT/'docs/quality/os-identity.md'
BASE = '2264d57d6b6b235340fea1db1c7a95027f3f712a'
OS = '35688c5f15258083c4db3c31109294e7f51b884b'
SIZES = (16, 24, 32, 48, 64, 128, 256)
GROUNDS = {'light': 243, 'dark': 32}
FONT = 'https://fonts.gstatic.com/s/plusjakartasans/v12/LDIoaomQNQcsA88c7O9yZ4KMCoOg4Ko20yw.woff2'
FONT_HASH = '153fc85b70298beeb1d61a5f723331649e7f23bb77302a66e61cb3e2fbdb5e79'
PICTURE = '''<div align="center">

<br>

<a href="https://impossibleos.co/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="resources/brand/wordmark-dark-bg.png">
    <source media="(prefers-color-scheme: light)" srcset="resources/brand/wordmark-light-bg.png">
    <img alt="Impossible OS" src="resources/brand/wordmark-light-bg.png" width="420">
  </picture>
</a>'''


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def check_readme(text):
    require(text.startswith(PICTURE) and text.count('resources/brand/wordmark-') == 3, 'OS README mappings')


def check_array(size, image, data):
    require(image.tobytes('raw', 'BGRA') == data, f'os_logo_{size}: compiled array differs')


def check_faces(loaded):
    for weight in ('700', '800'):
        require(weight in loaded, f'Plus Jakarta Sans {weight} unavailable')


def selection(mode, source, width):
    require(source == f'resources/brand/wordmark-{mode}-bg.png' and width == 420,
            f'{mode}: README selected {source} at {width}')


def picture(browser, folder):
    # The consumer check separately requires this exact opening at the OS pin.
    origin = 'https://preview.invalid/'
    for mode, ground in GROUNDS.items():
        page = browser.new_page(color_scheme=mode, device_scale_factor=1)
        page.route(origin + 'resources/brand/*', lambda route: route.fulfill(
            path=ART/Path(route.request.url).name, content_type='image/png'))
        page.set_content(f'<base href="{origin}"><style>body{{background:rgb({ground},{ground},{ground})}}</style>'
                         + PICTURE + '</div>')
        img = page.locator('img')
        img.evaluate('el => el.decode()')
        source, width = img.evaluate('el => [el.currentSrc, el.getBoundingClientRect().width]')
        selection(mode, source.removeprefix(origin), width)
        capture = img.screenshot(scale='css')
        name = f'os-readme-{mode}.png'
        print(source.removeprefix(origin), width, digest(capture), file=sys.stderr)
        require(capture == read_capture(name), f'{mode}: browser capture changed')
        if folder:
            (folder/name).write_bytes(capture)
        page.close()


def light_svg(data):
    if b'palette:' not in data:
        return data
    if __package__:
        from .palette import resolve
    else:
        from palette import resolve
    return resolve(data)


def logo_uri():
    svg = light_svg((ART/'logo.svg').read_bytes())
    return b'data:image/svg+xml;base64,' + base64.b64encode(svg)


def refresh_wordmarks():
    """Update only the embedded logo field of each authoring page."""
    if __package__:
        from .palette import save
    else:
        from palette import save
    uri = logo_uri()
    pages = {}
    for mode in GROUNDS:
        path = ART/'src'/f'wordmark-{mode}-bg.html'
        page = path.read_bytes()
        marker = b'<img src="'
        require(page.count(marker) == 1, f'{path}: expected one logo')
        prefix, _, image = page.partition(marker)
        old, end, suffix = image.partition(b'"')
        require(end and old.startswith(b'data:image/svg+xml;base64,'), f'{path}: missing embedded logo')
        if old != uri:
            pages[path] = prefix + marker + uri + end + suffix
    for path, data in pages.items():
        save(path, data)


def wordmarks(folder=None):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROME') or pw.chromium.executable_path,
                                     args=['--force-device-scale-factor=2', '--hide-scrollbars'])
        try:
            print(f'Chromium {browser.version}', file=sys.stderr)
            for mode in GROUNDS:
                name = f'wordmark-{mode}-bg'
                page = browser.new_page(viewport={'width': 900, 'height': 150}, device_scale_factor=2)
                responses = []
                page.on('response', lambda response: responses.append(response))
                page.goto((ART/'src'/f'{name}.html').as_uri())
                loaded = page.evaluate("""async () => {
                    await document.fonts.ready
                    return [...document.fonts].filter(f => f.family.includes('Plus Jakarta Sans')
                        && f.status === 'loaded').map(f => f.weight)
                }""")
                check_faces(loaded)
                require(any(r.url == FONT and digest(r.body()) == FONT_HASH for r in responses), f'{name}: font hash')
                session = page.context.new_cdp_session(page)
                session.send('DOM.enable')
                session.send('CSS.enable')
                root = session.send('DOM.getDocument')['root']['nodeId']
                for selector, weight in [('span', '800'), ('b', '700')]:
                    node = session.send('DOM.querySelector', dict(nodeId=root, selector=selector))
                    faces = session.send('CSS.getPlatformFontsForNode', node)['fonts']
                    actual = page.locator(selector).evaluate('node => getComputedStyle(node).fontWeight')
                    require(actual == weight and len(faces) == 1 and faces[0]['isCustomFont']
                            and faces[0]['familyName'] == 'Plus Jakarta Sans', f'{name}: fallback at {weight}')
                require(page.locator('span').inner_text() == 'Impossible OS', f'{name}: text')
                canvas = Image.open(io.BytesIO(page.screenshot(omit_background=True))).convert('RGBA')
                require(canvas.getbbox() == (48, 36, 1365, 244), f'{name}: untrimmed bounds')
                for a,b,expected in [(48,283,[48,36,256,244]), (283,1128,[318,87,1111,232]),
                                     (1128,1365,[1148,86,1365,204])]:
                    require(bounds(canvas,a,b) == expected, f'{name}: untrimmed part at {a}')
                yield name, canvas.crop(canvas.getbbox())
                page.close()
            picture(browser, folder)
        finally:
            browser.close()


def pinned(repo, revision, path):
    if __package__:
        from .os_probe import run_git
    else:
        from os_probe import run_git
    code, data = run_git(['show', f'{revision}:{path}'], repo, 5)
    require(code == 0, f'cannot read {revision}:{path}')
    return data


def consumer(images, sources, folder):
    checkout = subprocess.check_output([sys.executable, ROOT/'tools/os_probe.py', 'locate'], text=True).strip()
    def read(path):
        return pinned(checkout, OS, path)
    check_readme(read('README.md').decode())
    original, baseline, candidate = {}, {}, {}
    for path in sources:
        rel = path.replace('png/', 'logo/') if path.startswith('png/') else f'brand/{path}'
        target = f'resources/{rel}'
        data = read(target)
        baseline[target] = data
        candidate[target] = (ART/path).read_bytes()
        if path == 'logo.svg':
            candidate[target] = light_svg(candidate[target])
        if path.endswith('.html'):
            expected = data.replace(b'src="../logo.svg"', b'src="' + logo_uri() + b'"')
            require(expected != data and candidate[target] == expected, f'{path}: changed wordmark template')
        before = pinned(ROOT, BASE, f'identity/{path}')
        require(data == before, f'OS resources/{rel} differs from baseline')
        if path.endswith('.png'):
            original[Path(path).stem] = Image.open(io.BytesIO(data)).convert('RGBA')
    if folder:
        inspect(original, folder/'before')
    for name, image in original.items():
        count = gaps(image)
        require(count and not gaps(images[name]), f'{name}: ribbon joins')
        if name.startswith('wordmark'):
            box = (208, 0, 1317, 208)
            require(image.crop(box).tobytes() == images[name].crop(box).tobytes(), f'{name}: lettering drift')
        print(f'{name}: {count} gaps to zero', file=sys.stderr)
    changed = [key for key in baseline if baseline[key] != candidate[key]]
    require(len(changed) == 12 and sum(p.endswith('.html') for p in changed) == 2, 'identity change set')
    outputs = {key: read(key) for key in ('src/kernel/os_logo.c', 'include/kernel/os_logo.h')}
    rehearse(read('tools/convert_icon.py'), outputs, baseline, candidate, original, images)


def rehearse(converter, outputs, baseline, candidate, original, images):
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp)
        (tree/'tools').mkdir()
        (tree/'tools/convert_icon.py').write_bytes(converter)
        for stage, assets, expected in [('original', baseline, original), ('staged', candidate, images),
                                        ('restored', baseline, original)]:
            compiled(tree, assets, outputs, expected, stage)


def verify_files(tree, expected, stage='restored'):
    for path, data in expected.items():
        file = tree/path
        require(file.is_file() and file.read_bytes() == data, f'{stage} {path}: missing or stale')


def compiled(tree, assets, outputs, images, stage):
    for path, data in assets.items():
        dest = tree/path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    for path in outputs:
        dest = tree/path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.unlink(missing_ok=True)
    subprocess.run([sys.executable, 'tools/convert_icon.py'], cwd=tree, check=True, stdout=subprocess.PIPE)
    verify_files(tree, assets, stage)
    if stage == 'staged':
        c = 'src/kernel/os_logo.c'
        require((tree/c).is_file() and (tree/c).read_bytes() != outputs[c], f'{stage} {c}: missing or stale')
        verify_files(tree, {'include/kernel/os_logo.h': outputs['include/kernel/os_logo.h']}, stage)
    else:
        verify_files(tree, outputs, stage)
    for path in outputs:
        print(stage, path, digest((tree/path).read_bytes()), file=sys.stderr)
    check_library(tree, images, stage)


def check_library(tree, images, stage):
    # Use a different path per stage so dlopen cannot reuse the previous mapping.
    library_name = f'{stage}.so'
    helper = tree/'select.c'
    helper.write_text('#include "include/kernel/os_logo.h"\n'
                      'int selected(int h) { return OS_LOGO_SIZE_FOR_HEIGHT(h); }\n'
                      'const void *logo(int h) { return OS_LOGO_FOR_HEIGHT(h); }\n')
    subprocess.run(['cc', '-shared', '-fPIC', 'src/kernel/os_logo.c', 'select.c', '-o', library_name],
                   cwd=tree, check=True)
    library = ctypes.CDLL(str(tree/library_name))
    library.logo.restype = ctypes.c_void_p
    for size in SIZES:
        pixels = (ctypes.c_uint32 * (size*size)).in_dll(library, f'os_logo_{size}_pixels')
        check_array(size, images[f'os_logo_{size}'], bytes(pixels))
    for height, size in [(2159, 128), (2160, 256)]:
        require(library.selected(height) == size, f'splash at {height}')
        check_array(size, images[f'os_logo_{size}'], ctypes.string_at(library.logo(height), size*size*4))


def read_capture(name):
    path = REPORT.with_name(name)
    limit = 256 * 1024
    try:
        with open(path, 'rb', opener=lambda p, flags: os.open(p, flags | os.O_NOFOLLOW | os.O_NONBLOCK)) as stream:
            require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), f'{name}: expected regular file')
            data = stream.read(limit + 1)
        require(len(data) <= limit, f'{name}: oversized capture')
        with Image.open(io.BytesIO(data), formats=['PNG']) as image:
            require(image.size == (420, 67), f'{name}: dimensions')
            image.verify()
        return data
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as error:
        raise ValueError(f'{name}: {error}') from error


def captures():
    records = {}
    for mode in GROUNDS:
        name = f'os-readme-{mode}.png'
        data = read_capture(name)
        records[name] = dict(mode=mode, size=[420,67], sha256=digest(data),
                             source=f'resources/brand/wordmark-{mode}-bg.png')
    return records


def inputs():
    names = [f'png/os_logo_{n}.png' for n in SIZES]
    require({p.name for p in (ART/'png').iterdir()} == {Path(n).name for n in names},
            f'expected {names}')
    paths = ['logo.svg', *names]
    for mode in GROUNDS:
        paths.extend([f'src/wordmark-{mode}-bg.html', f'wordmark-{mode}-bg.png'])
    return {path: digest((ART/path).read_bytes()) for path in paths}


def gaps(image):
    # An internal crack has solid ink on both sides. Ignore the wordmark text.
    n = image.height
    alpha = image.getchannel('A').load()
    return sum(alpha[x,y] < 255 and (alpha[x-1,y] == alpha[x+1,y] == 255 or
                                     alpha[x,y-1] == alpha[x,y+1] == 255)
               for x in range(1,n-1) for y in range(1,n-1))


def render(images, sources, folder):
    for n in SIZES:
        name = f'os_logo_{n}'
        png = subprocess.check_output(['rsvg-convert', '-w', str(n)], input=light_svg((ART/'logo.svg').read_bytes()))
        require(Image.open(io.BytesIO(png)).convert('RGBA').tobytes() == images[name].tobytes(), f'{name}: SVG disparity')
    for name, image in wordmarks(folder):
        require(image.tobytes() == images[name].tobytes(), f'{name}: HTML disparity')
    consumer(images, sources, folder)


def bounds(image, left, right):
    x, y, r, b = image.crop((left, 0, right, image.height)).getbbox()
    return [left+x, y, left+r, b]


def composite(image, ground):
    # Pinned Start button and fully faded-in splash use truncating integer division.
    rgb = bytes((c*a + ground*(255-a))//255 for r,g,b,a in image.get_flattened_data() for c in (r,g,b))
    return Image.frombytes('RGB', image.size, rgb)


def inspect(images, folder=None):
    views = {}
    if folder:
        folder.mkdir(parents=True, exist_ok=False)
    def record(key, image, ground, decision):
        flat = composite(image, ground)
        diff = ImageChops.difference(flat, Image.new('RGB', image.size, (ground,)*3)).convert('L')
        row = dict(size=list(image.size), rgb=digest(flat.tobytes()), peak=diff.getextrema()[1],
                   bounds=list(image.getbbox()), solid=image.getchannel('A').histogram()[255], decision=decision)
        if key.startswith('wordmark'):
            cuts = [round(i*image.width/1317) for i in (0,235,1080,1317)]
            row['part_peak'] = [diff.crop((a,0,b,image.height)).getextrema()[1]
                                for a,b in zip(cuts,cuts[1:])]
        if key.startswith('wordmark') and image.width == 1317:
            row['parts'] = [bounds(image, a, b) for a,b in [(0,208),(208,1093),(1093,1317)]]
        views[key] = row
        if folder:
            flat.save(folder/(key.replace('/', '_')+'.png'))
    for name, image in images.items():
        word = name.startswith('wordmark')
        size = (1317, 208) if word else (int(name.split('_')[-1]),)*2
        require(image.size == size, f'{name}: dimensions')
        for mode, ground in GROUNDS.items():
            decision = 'opposite ground only' if word and mode not in name else 'intended'
            record(f'{name}/{mode}', image, ground, decision)
            if word:
                small = image.resize((420, 66), Image.Resampling.LANCZOS)
                record(f'{name}/420-{mode}', small, ground, decision)
    for name, ground in [('closed', 45), ('open', 61)]:
        record('start/'+name, images['os_logo_32'], ground, 'intended')
    for n in (128, 256):
        record(f'splash/{n}', images[f'os_logo_{n}'], 0, 'intended')
    return views


@contextmanager
def previews(dest):
    if dest is None:
        yield None
        return
    require(not dest.exists(), f'{dest} already exists')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        staged = Path(temp)/'views'
        yield staged
        staged.rename(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--refresh-wordmarks', action='store_true')
    parser.add_argument('--render', action='store_true')
    parser.add_argument('--previews', type=Path)
    args = parser.parse_args()
    if args.refresh_wordmarks:
        require(not args.check and not args.render and not args.previews, 'use --refresh-wordmarks alone')
        refresh_wordmarks()
        return
    start = time.monotonic()
    sources = inputs()
    resolved_logo = digest(light_svg((ART/"logo.svg").read_bytes()))
    shots = captures()
    if args.check:
        baseline = json.loads(REPORT.with_suffix('.json').read_bytes())
        require(baseline.get("resolved_logo") == resolved_logo, 'logo.svg: stale resolved drawing')
        for name, shot in shots.items():
            require(baseline['captures'].get(name) == shot, f'{name}: stale browser capture')
        for path, value in sources.items():
            require(baseline['sources'].get(path) == value, f'{path}: changed source or export')
    images = {Path(path).stem: Image.open(ART/path).convert('RGBA') for path in sources if path.endswith('.png')}
    with previews(args.previews) as folder:
        views = inspect(images, folder)
        if args.render:
            render(images, sources, folder)
        if args.check:
            for key, row in views.items():
                require(baseline['views'].get(key) == row, f'{key}: missing or stale measurement or decision')
            require(baseline == dict(sources=sources, resolved_logo=resolved_logo, captures=shots, views=views, report=digest(REPORT.read_bytes())), 'stale report')
        else:
            print(json.dumps(dict(sources=sources, resolved_logo=resolved_logo, captures=shots, views=views, report=digest(REPORT.read_bytes())), indent=2))
    print(f'{len(sources)} inputs, {len(views)} views in {time.monotonic()-start:.3f}s', file=sys.stderr)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as error:
        sys.exit(str(error))
