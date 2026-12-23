#!/usr/bin/env python3
"""Render this repository's own identity from its sources: python3 tools/identity.py

identity/impossible-brand/icon/ holds the sources: icon.svg for frames above 64 pixels and icon-small.svg, a bolder
drawing with three larger paints, for 64 and below. This writes, beside them:

  png/icon-<size>.png       16 to 256, each from the drawing its size takes
  icon.ico                  every Windows frame, built by scripts/campaign-icon.py frames
  banner-light.png, banner-dark.png   the README banners, 2560 x 720
  social-preview.png        GitHub's social preview, 1280 x 640

Needs Pillow, Python Playwright, rsvg-convert and a Chromium (CHROME, or Playwright's headless shell). The wallpaper and the pack icons in the
banners are this repository's own; the wordmark's font (Plus Jakarta Sans, OFL) is read from Google Fonts while
rendering, as Impossible SDK's banners are.
"""
import base64
import glob
from hashlib import sha256
from html import escape
from functools import cache
import json
import os
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "identity" / "impossible-brand"
SIZES = (16, 20, 24, 32, 48, 64, 128, 256)
SMALL_UP_TO = 64
PACK = ("folder_closed", "computer", "settings", "terminal", "recycle_bin_full", "file_image")
TAG = "The art of Impossible OS: every icon, cursor and banner, drawn to one standard."


def run(command, timeout=120):
    """Run a command in its own process group, and stop the whole group if it outlives its timeout."""
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True) as proc:
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            raise SystemExit(f"error: {command[0]} took longer than {timeout} s") from None
    if proc.returncode:
        raise SystemExit(f"error: {' '.join(map(str, command[:2]))} failed: {err.decode(errors='replace').strip()}")
    return out


def chrome():
    found = os.environ.get("CHROME") or shutil.which("chromium") or shutil.which("google-chrome")
    if not found:
        shells = sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell")))
        found = shells[-1] if shells else None
    if not found:
        raise SystemExit("error: no Chromium: set CHROME, or install Playwright's (npx playwright install chromium-headless-shell)")
    return found


def uri(path):
    kind = "image/jpeg" if path.suffix == ".jpg" else "image/svg+xml" if path.suffix == ".svg" else "image/png"
    return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"


def page(light, width, height, social, name="Brand", line=TAG, icon_file=None, strip=None, looks="", beside=False):
    """One picture. With beside, the strip stands at the right in place of the icon, which moves in front of the name."""
    ink, fill, text = ("#1B1B1B", "linear-gradient(#0067C0,#005FB8)", "#FFFFFF") if light else ("#F5F8FF", "linear-gradient(#66D0FF,#60CDFF)", "#000000")
    veil = "rgba(243,246,252,.92),rgba(243,246,252,.4) 62%,rgba(243,246,252,.2)" if light else "rgba(4,10,30,.85),rgba(4,10,30,.45) 62%,rgba(4,10,30,.25)"
    wall = uri(ROOT / "wallpapers" / f"silk-{'light' if light else 'dark'}.jpg")
    art = icon_file or HERE / "icon" / "icon.svg"
    pack = strip or "".join(f'<img src="{uri(ROOT / ("icons/color/64" if social else "icons/color/96") / (n + ".png"))}" width="44" height="44">' for n in PACK)
    word, gap, tag, icon = (64, 26, 24, 230) if social else (58, 22, 22, 250)
    # Select the exact variable font checked by loaded_fonts, independent of Google's CSS response.
    font = "https://fonts.gstatic.com/s/plusjakartasans/v12/LDIoaomQNQcsA88c7O9yZ4KMCoOg4Ko20yw.woff2"
    image, strips = f'<img class="i" src="{uri(art)}">', f'<div class="p">{pack}</div>'
    lead = image if beside else ''
    return f"""<!doctype html><meta charset="utf-8">
<style>
@font-face{{font-family:'Plus Jakarta Sans';font-weight:400;src:url("{font}")}}
@font-face{{font-family:'Plus Jakarta Sans';font-weight:700;src:url("{font}")}}
@font-face{{font-family:'Plus Jakarta Sans';font-weight:800;src:url("{font}")}}
*{{box-sizing:border-box}}body{{margin:0;width:{width}px;height:{height}px;overflow:hidden;display:flex;align-items:center;
justify-content:space-between;padding:0 {90 if social else 110}px;background:linear-gradient(90deg,{veil}),url({wall}) 100% 45%/cover;
color:{ink};font-family:'Plus Jakarta Sans';{'flex-direction:column;justify-content:center;gap:34px;text-align:center' if social else ''}}}
.w{{font-family:'Plus Jakarta Sans';display:flex;align-items:center;gap:{gap * .9:.0f}px;font-weight:700;font-size:{word}px;
letter-spacing:-.012em;line-height:1;white-space:nowrap;{'justify-content:center' if social else ''}}}
.w span{{font-size:{word * .72:.0f}px;font-weight:800;letter-spacing:.01em;background:{fill};color:{text};padding:{word * .15:.0f}px {word * .27:.0f}px;
border-radius:{word * .13:.0f}px;box-shadow:inset 0 -2px 0 rgba(0,0,0,.22),inset 0 1px 0 rgba(255,255,255,.22)}}
p{{font-size:{tag}px;margin:{gap}px 0 {gap + 4}px;opacity:.86}}.p{{display:flex;gap:14px;{'justify-content:center' if social else ''}}}
.i{{width:{icon}px;height:{icon}px;flex:none}}{looks}</style>
{image if social else ''}
<div><div class="w">{lead}Impossible<span>{escape(name)}</span></div><p>{escape(line)}</p>{'' if beside else strips}</div>
{strips if beside else '' if social else image}"""


def require_face(faces, actual, wanted):
    if (actual != wanted or len(faces) != 1 or not faces[0]['isCustomFont']
            or faces[0]['familyName'] != 'Plus Jakarta Sans'):
        raise ValueError(f'Plus Jakarta Sans {wanted} unavailable')


def loaded_fonts(weights,responses):
    for weight in ('400','700','800'):
        if weight not in weights:
            raise ValueError(f'Plus Jakarta Sans {weight} not loaded')
    expected = '153fc85b70298beeb1d61a5f723331649e7f23bb77302a66e61cb3e2fbdb5e79'
    fonts = [sha256(r.body()).hexdigest() for r in responses if r.request.resource_type == 'font']
    if not fonts or set(fonts) != {expected}:
        raise ValueError('unexpected Plus Jakarta Sans font file')


def shoot(browser, html, out, width, height, scale, pieces=len(PACK), ground=False):
    """Draw one picture. With ground, the result also holds the picture without its elements."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        engine = pw.chromium.launch(executable_path=browser, args=[f'--force-device-scale-factor={scale}'])
        try:
            tab = engine.new_page(viewport=dict(width=width,height=height), device_scale_factor=scale)
            responses = []
            tab.on("response",lambda response: responses.append(response))
            tab.set_content(html)
            tab.evaluate("""async () => {
                await document.fonts.ready
                await Promise.all([...document.images].map(img => img.decode()))
            }""")
            weights = tab.evaluate("""() => [...document.fonts].filter(f =>
                f.status === 'loaded' && f.family.includes('Plus Jakarta Sans')).map(f => f.weight)""")
            loaded_fonts(weights,responses)
            session = tab.context.new_cdp_session(tab)
            session.send('DOM.enable')
            session.send('CSS.enable')
            root = session.send('DOM.getDocument')['root']['nodeId']
            result = dict(browser=engine.version)
            for selector, weight in [('.w','700'),('.w span','800'),('p','400')]:
                node = session.send('DOM.querySelector', dict(nodeId=root,selector=selector))
                faces = session.send('CSS.getPlatformFontsForNode',node)['fonts']
                actual = tab.locator(selector).evaluate('el => getComputedStyle(el).fontWeight')
                require_face(faces,actual,weight)
                result[selector] = [faces[0]['familyName'],actual]
            # Every other word, such as a key or a card: a font of this computer would draw it differently elsewhere.
            for node in session.send('DOM.querySelectorAll', dict(nodeId=root,selector='.p *'))['nodeIds']:
                other = [f['familyName'] for f in session.send('CSS.getPlatformFontsForNode',dict(nodeId=node))['fonts']
                         if not f['isCustomFont'] or f['familyName'] != 'Plus Jakarta Sans']
                if other:
                    raise ValueError(f'{out.name}: a piece is drawn in {other[0]}, not in Plus Jakarta Sans')
            result['boxes'] = tab.evaluate("""() => [...document.querySelectorAll('.i,.w,.w span,p,.p>*:not(.cells),.cells>*')].map(el=>{
                let {x,y,right,bottom}=el.getBoundingClientRect()
                return [x,y,right,bottom]
            })""")
            if len(result['boxes']) != 4+pieces or any(x < 0 or y < 0 or r > width or b > height or x>=r or y>=b
                                                 for x,y,r,b in result['boxes']):
                raise ValueError(f'{out.name}: missing or clipped element')
            tab.screenshot(path=str(out))
            if ground:
                tab.add_style_tag(content='body>*,.p>*{visibility:hidden!important}')
                result['ground'] = tab.screenshot()
            return result
        finally:
            engine.close()


PROMOS = {'banner-light.png': (1280,360,2), 'banner-dark.png': (1280,360,2),
          'social-preview.png': (1280,640,1)}
ICO_SIZES = (16,20,24,32,40,48,64,96,128,256)


def outputs():
    return [*(f'png/icon-{size}.png' for size in SIZES), 'icon.ico', *PROMOS]


def dependencies(path):
    common = ['tools/identity.py']
    master, small = 'icon/icon.svg', 'icon/icon-small.svg'
    if path == 'icon.ico':
        return common+[master,small,'scripts/campaign-icon.py']
    if path in PROMOS:
        wall = 'light' if path == 'banner-light.png' else 'dark'
        size = 64 if path == 'social-preview.png' else 96
        return common+[master,f'wallpapers/silk-{wall}.jpg',*(f'icons/color/{size}/{n}.png' for n in PACK)]
    size = int(Path(path).stem.split('-')[1])
    return common+[small if size <= SMALL_UP_TO else master]


def pending():
    record = ROOT/'docs/quality/brand.json'
    if not record.is_file():
        return outputs()
    hashes = json.loads(record.read_bytes())['files']
    @cache
    def same(name):
        local = name in outputs() or name.startswith('icon/')
        file = (HERE if local else ROOT)/name
        key = 'identity/impossible-brand/'+name if local else name
        return file.is_file() and hashes.get(key) == sha256(file.read_bytes()).hexdigest()
    return [name for name in outputs() if not all(same(p) for p in [name,*dependencies(name)])]


def icons(folder, home, selected=None):
    """The PNG sizes and icon.ico of the icon in home/icon."""
    if selected is None:
        selected = outputs()
    png = folder/'png'
    png.mkdir()
    for size in SIZES:
        if f'png/icon-{size}.png' not in selected:
            continue
        source = home/'icon'/('icon-small.svg' if size <= SMALL_UP_TO else 'icon.svg')
        run(['rsvg-convert','-w',str(size),'-h',str(size),str(source),'-o',str(png/f'icon-{size}.png')])
        validate(png/f'icon-{size}.png',(size,size),'RGBA')
    if 'icon.ico' in selected:
        build_ico(folder, home)


def generate(folder, selected=None):
    if selected is None:
        selected = outputs()
    icons(folder, HERE, selected)
    results = {}
    for name,(width,height,scale) in PROMOS.items():
        if name not in selected:
            continue
        html = page(name=='banner-light.png',width,height,name=='social-preview.png')
        results[name] = shoot(chrome(),html,folder/name,width,height,scale)
        validate(folder/name,(width*scale,height*scale),'RGB')
    return results


def build_ico(folder, home):
    """Every frame is drawn at its own size from the drawing for that size, and none is made smaller from another."""
    with tempfile.TemporaryDirectory() as tmp:
        frames = []
        for size in ICO_SIZES:
            source = home/'icon'/('icon-small.svg' if size <= SMALL_UP_TO else 'icon.svg')
            one = Path(tmp)/f'{size}.png'
            run(['rsvg-convert','-w',str(size),'-h',str(size),str(source),'-o',str(one)])
            validate(one,(size,size),'RGBA')
            frames.append((size,one.read_bytes()))
        (folder/'icon.ico').write_bytes(runpy.run_path(str(ROOT/'scripts/campaign-icon.py'))['pack_ico'](frames))
    with Image.open(folder/'icon.ico',formats=['ICO']) as icon:
        if icon.ico.sizes() != {(n,n) for n in ICO_SIZES} or len(icon.ico.entry) != len(ICO_SIZES):
            raise ValueError('icon.ico: missing or duplicate frame')
        for size in ICO_SIZES:
            icon.ico.getimage((size,size)).load()


def validate(path, size, mode):
    if not path.is_file():
        raise ValueError(f'{path.name}: missing render')
    with Image.open(path,formats=['PNG']) as image:
        image.load()
        if image.size != size or image.mode != mode or not image.getbbox():
            raise ValueError(f'{path.name}: invalid render')
        if mode == 'RGB':
            left,top,right,bottom = ((213,447,1067,475) if size == (1280,640) else (220,347,1785,397))
            for part in range(8):
                x = left + (right-left)*part//8
                end = left + (right-left)*(part+1)//8
                low,high = image.crop((x,top,end,bottom)).convert('L').getextrema()
                if high-low < 120:
                    raise ValueError(f'{path.name}: missing tagline at column {x}')
            # The title, palette and icon strip each need substantial ink.
            boxes = ([(365,350,920,430),(520,90,760,321),(470,505,810,550)] if size == (1280,640)
                     else [(220,180,1200,320),(1840,110,2340,610),(220,449,888,537)])
            for box in boxes:
                hist = image.crop(box).convert('L').histogram()
                if min(sum(hist[:168]),sum(hist[185:])) < sum(hist)*0.02:
                    raise ValueError(f'{path.name}: incomplete region {box}')


def publish(folder, home=None, last=()):
    """Install every file of folder in home, then the pairs (new file, its place) of last. A failure puts all of them back."""
    home = home or HERE
    # Stage both the new bytes and recovery links before touching any live path.
    tmp = Path(tempfile.mkdtemp(dir=home.parent))
    changes = []
    installed = []
    try:
        files = [(source,home/source.relative_to(folder)) for source in sorted(folder.rglob('*')) if source.is_file()]
        for source,dest in [*files,*last]:
            if dest.is_file() and dest.read_bytes() == source.read_bytes():
                continue
            dest.parent.mkdir(parents=True,exist_ok=True)
            staged = tmp/f'new-{len(changes)}'
            backup = tmp/f'old-{len(changes)}'
            shutil.copyfile(source,staged)
            if dest.exists():
                os.link(dest,backup)
            changes.append((dest,staged,backup))
        for dest,staged,backup in changes:
            staged.replace(dest)
            installed.append((dest,backup))
    except BaseException:
        try:
            for dest,backup in reversed(installed):
                if backup.exists():
                    os.replace(backup,dest)
                else:
                    dest.unlink()
        except OSError as error:
            raise RuntimeError(f'publication rollback failed, recovery files in {tmp}') from error
        shutil.rmtree(tmp)
        raise
    shutil.rmtree(tmp)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        generate(Path(tmp), pending())
        publish(Path(tmp))


if __name__ == '__main__':
    main()
