"""Check the Brand identity offline or reproduce the family from an empty directory."""
import argparse
import io
import json
from pathlib import Path
import struct
import runpy
import subprocess
import sys
import tempfile
import time

from PIL import Image, ImageChops

if __package__:
    from . import identity as art, os_identity_quality as qa
else:
    import identity as art
    import os_identity_quality as qa

ROOT = art.ROOT
REPORT = ROOT/'docs/quality/brand.md'
DESKTOP = ROOT/'identity/desktop-preview.png'
BASE = '74e04f1052d621eeb59adcd5a5d878cc7be5fb44'
EXPORTS = ['icon.ico', *art.PROMOS, *(f'png/icon-{n}.png' for n in art.SIZES)]
DRAWINGS = ['icon/icon.svg','icon/icon-small.svg']


def sources():
    paths = {str(p.relative_to(art.HERE)) for p in art.HERE.rglob('*') if p.is_file()}
    qa.require(paths == set(EXPORTS+DRAWINGS), f'identity inventory: {paths ^ set(EXPORTS+DRAWINGS)}')
    files = [art.HERE/p for p in paths] + [DESKTOP, ROOT/'tools/identity.py', ROOT/'scripts/campaign-icon.py']
    files += [ROOT/f'icons/color/{n}/{icon}.png' for n in (64,96) for icon in art.PACK]
    files += [ROOT/f'wallpapers/silk-{mode}.jpg' for mode in qa.GROUNDS]
    return {str(path.relative_to(ROOT)):qa.digest(path.read_bytes()) for path in sorted(files)}


def picture(text):
    opening, end, _ = text.partition('</picture>')
    prefix = 'identity/impossible-brand/banner-'
    qa.require(opening.startswith('<picture>') and end and opening.count('<source') == 2 and
               opening.count('<img') == 1 and f'src="{prefix}light.png" width="100%"' in opening, 'README fallback')
    for mode in qa.GROUNDS:
        qa.require(f'media="(prefers-color-scheme: {mode})" srcset="{prefix}{mode}.png"' in opening,
                   f'README {mode}')
    return opening+end


WIDTHS = {'light':800, 'dark':800, 'fallback':640}


def selections(markup):
    captures = {}
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=art.chrome())
        try:
            for mode in ('light','dark','fallback'):
                page = browser.new_page(viewport={'width':WIDTHS[mode],'height':320},color_scheme='dark' if mode == 'dark' else 'light')
                page.route('https://preview.invalid/**',lambda route: route.fulfill(
                    path=art.HERE/Path(route.request.url).name, content_type='image/png'))
                html = markup if mode != 'fallback' else markup[markup.index('<img'):].split('</picture>')[0]
                page.set_content('<style>body{margin:0}</style><base href="https://preview.invalid/">'+html)
                src,w,h = page.locator('img').evaluate('async e=>{await e.decode();return [e.currentSrc,e.naturalWidth,e.naturalHeight]}')
                expected = 'dark' if mode == 'dark' else 'light'
                qa.require(src == f'https://preview.invalid/identity/impossible-brand/banner-{expected}.png'
                           and (w,h) == (2560,720),f'README {mode} selection')
                captures[mode] = page.locator('img').screenshot()
                page.close()
        finally:
            browser.close()
    return captures


def decisions(views, reviewed):
    for key,row in views.items():
        note = reviewed.get(key,{})
        required = 'pending OS reconciliation' if key.startswith('desktop/') else 'keep'
        qa.require(note.get('rgb') == row['rgb'] and note.get('decision') == required, f'{key}: unreviewed')
        row['decision'] = note['decision']


def read_capture(mode, data, recorded):
    qa.require(qa.digest(data) == recorded[mode]['sha256'], f'{mode}: changed browser capture')
    with Image.open(io.BytesIO(data),formats=['PNG']) as im:
        qa.require(im.size == (WIDTHS[mode],WIDTHS[mode]*9//32), f'{mode}: browser dimensions')
        im.load()
        return im.convert('RGB')



def ico(path):
    data = path.read_bytes()
    sizes = (16,20,24,32,40,48,64,96,128,256)
    qa.require(data[:6] == struct.pack('<HHH',0,1,len(sizes)), 'icon.ico: header')
    start = 6+16*len(sizes)
    for i,n in enumerate(sizes):
        *fields,length,offset = struct.unpack_from('<4B2H2I',data,6+16*i)
        qa.require(fields == [n%256,n%256,0,0,1,32] and offset == start and 0 < length <= len(data)-start,
                   f'icon.ico/{n}: directory')
        start += length
        with Image.open(io.BytesIO(data[offset:start]),formats=['PNG']) as im:
            qa.require(im.size == (n,n) and im.mode == 'RGBA', f'icon.ico/{n}: pixels')
            yield n,im.copy()
    qa.require(start == len(data),'icon.ico: trailing bytes')


def inspect(folder):
    views = {}
    if folder:
        folder.mkdir(parents=True)
    def add(key, im, ground):
        flat = im.convert('RGB') if ground is None else qa.composite(im,qa.GROUNDS[ground])
        views[key] = dict(size=list(im.size),rgb=qa.digest(flat.tobytes()),bounds=list(im.getbbox()),
                          luma=list(flat.convert('L').getextrema()))
        if folder:
            flat.save(folder/(key.replace('/','_')+'.png'))
    for path,proof in zip(DRAWINGS,[REPORT.with_name('brand-mark-48.png'),art.HERE/'png/icon-48.png']):
        with Image.open(proof) as im:
            qa.require(im.size == (48,48),path)
            for mode in qa.GROUNDS:
                add(f'{path}/{mode}',im,mode)
    for n,im in ico(art.HERE/'icon.ico'):
        for mode in qa.GROUNDS:
            add(f'ico/{n}/{mode}',im,mode)
    for n in art.SIZES:
        path = art.HERE/f'png/icon-{n}.png'
        art.validate(path,(n,n),'RGBA')
        with Image.open(path) as im:
            for mode in qa.GROUNDS:
                add(f'png/{n}/{mode}',im,mode)
    for name,(w,h,scale) in art.PROMOS.items():
        art.validate(art.HERE/name,(w*scale,h*scale),'RGB')
        with Image.open(art.HERE/name) as im:
            add(name,im,None)
            add(name+'/half',im.resize((im.width//2,im.height//2), Image.Resampling.LANCZOS),None)
    with Image.open(DESKTOP) as desktop:
        qa.require(desktop.size == (1600,960),'desktop-preview.png')
        add('desktop/1600',desktop,None)
        add('desktop/860',desktop.resize((860,516),Image.Resampling.LANCZOS),None)
    return views


def replay(markup,folder):
    with tempfile.TemporaryDirectory() as tmp:
        fresh = Path(tmp)
        metrics = art.generate(fresh)
        for name in EXPORTS:
            qa.require((fresh/name).read_bytes() == (art.HERE/name).read_bytes(), f'{name}: stale export')
        for size in art.SIZES:
            src = 'icon-small.svg' if size <= 64 else 'icon.svg'
            data = art.run(['rsvg-convert','-w',str(size),str(art.HERE/'icon'/src)])
            qa.require(Image.open(io.BytesIO(data)).tobytes() == Image.open(fresh/f'png/icon-{size}.png').tobytes(),
                       f'png/{size}: drawing')
        resize = runpy.run_path(str(ROOT/'scripts/campaign-icon.py'))['resize']
        drawings = {}
        for src, proof in zip(DRAWINGS,[REPORT.with_name('brand-mark-48.png'),art.HERE/'png/icon-48.png']):
            native = art.run(['rsvg-convert',str(art.HERE/src)])
            qa.require(native == proof.read_bytes(), f'{src}: stale native proof')
            data = art.run(['rsvg-convert','-w','256',str(art.HERE/src)])
            drawings[src] = Image.open(io.BytesIO(data)).convert('RGBA').tobytes()
        for size,frame in ico(art.HERE/'icon.ico'):
            source = drawings['icon/icon-small.svg' if size <= 64 else 'icon/icon.svg']
            qa.require(frame.tobytes() == resize(256,256,source,size),f'icon.ico/{size}: wrong drawing')
        for name,info in metrics.items():
            print(name,info['browser'],info['.w'],info['.w span'],info['p'],file=sys.stderr)
    captures = selections(markup)
    checkout = subprocess.check_output([sys.executable,ROOT/'tools/os_probe.py','locate'],text=True).strip()
    path = 'resources/brand/desktop-preview.png'
    remote = qa.pinned(checkout,qa.OS,path)
    qa.require(remote == qa.pinned(checkout,'75c468c3263d59f4aa281f42bfdabf2098dbd529',path),'OS seed drift')
    qa.require(DESKTOP.read_bytes() == qa.pinned(ROOT,BASE,'identity/desktop-preview.png'),'Brand desktop drift')
    lines = qa.pinned(checkout,qa.OS,'README.md').decode().splitlines()
    qa.require(any(f'src="{path}"' in line and 'width="860"' in line for line in lines),'OS README desktop')
    os_image = Image.open(io.BytesIO(remote)).convert('RGB')
    delta = ImageChops.difference(os_image,Image.open(DESKTOP).convert('RGB'))
    qa.require(delta.getbbox() == (0,0,1600,913),'desktop difference')
    if folder:
        os_image.save(folder/'os-desktop.png')
        os_image.resize((860,516),Image.Resampling.LANCZOS).save(folder/'os-860.png')
        for name in art.PROMOS:
            (folder/('before-'+name)).write_bytes(qa.pinned(ROOT,BASE,'identity/impossible-brand/'+name))


    return captures


def verify(saved, record):
    for key,row in record['views'].items():
        qa.require(saved['views'].get(key) == row, f'{key}: wrong or missing observation')
    for path,value in record['files'].items():
        qa.require(saved['files'].get(path) == value, f'{path}: stale')
    qa.require(saved == record, 'stale report or inventory')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--render',action='store_true')
    parser.add_argument('--previews',type=Path)
    args = parser.parse_args()
    if not args.check and not args.render:
        parser.error('creating evidence requires --render')
    start = time.monotonic()
    markup = picture((ROOT/'README.md').read_text())
    files = sources()
    with qa.previews(args.previews) as folder:
        views = inspect(folder)
        live = replay(markup,folder) if args.render else {}
        evidence = json.loads(REPORT.with_name('brand-inspection.json').read_bytes())
        for mode in WIDTHS:
            path = REPORT.with_name(f'brand-readme-{mode}.png')
            data = path.read_bytes()
            if live:
                qa.require(data == live[mode], f'{mode}: stale browser capture')
            shot = read_capture(mode,data,evidence['captures'])
            source = 'banner-dark.png' if mode == 'dark' else 'banner-light.png'
            qa.require(evidence['captures'][mode]['source'] == qa.digest((art.HERE/source).read_bytes()),
                       f'{mode}: stale browser source')
            views['readme/'+mode] = dict(size=list(shot.size),rgb=qa.digest(shot.tobytes()),source=source)
            if folder:
                (folder/path.name).write_bytes(data)
        decisions(views,evidence['views'])
        record = dict(files=files,views=views,report=qa.digest(REPORT.read_bytes()))
        if args.check:
            verify(json.loads(REPORT.with_suffix('.json').read_bytes()),record)
        else:
            print(json.dumps(record,indent=2))
    print(f'{len(views)} views in {time.monotonic()-start:.3f}s',file=sys.stderr)


if __name__ == '__main__':
    main()
