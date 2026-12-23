"""Generate the offline icon gallery from the pack and current review evidence."""

import base64
import io
import re
import shutil
import sys
from html import escape
from itertools import groupby
from pathlib import Path
from string import Template

import icon_engine as engine
import os_probe
import palette
import part_new
import polish
import promote
import render
import repository
import score
import sheet
from PIL import Image

import contract
import reconcile

ROOT = engine.ROOT
SIZES = render.SIZES
VERDICTS = {'needs-review': 'Needs review', 'pending': 'Pending', 'finished': 'Finished'}
STATES = {'draft': 'Draft', 'rejected': 'Rejected', 'generated': 'Generated', 'hand-authored': 'Hand-authored'}
GROUPS = {'folder': 'Folders', 'drive': 'Drives', 'file': 'Files', 'system': 'System', 'app': 'Apps'}


def read(path):
    value = reconcile.read(ROOT, path)
    if value is None:
        raise ValueError(f'missing {path}')
    return value


def image(data, size):
    with Image.open(io.BytesIO(data)) as pic:
        if pic.format != 'PNG' or pic.size != (size, size):
            raise ValueError(f'expected {size}px PNG')
        pic.load()
    return 'data:image/png;base64,' + base64.b64encode(data).decode()


def inventory():
    records = engine.ownership(ROOT)
    paths = {}
    manifest = engine.parse(read('pack/manifest.json'))
    for item in manifest['assets']:
        if item['kind'] != 'icon':
            continue
        key = item['name']
        if key in paths or item['sizes'] != list(SIZES):
            raise ValueError(f'{key}: duplicate icon or unexpected sizes')
        if any(item[field] != records[key][field] for field in ('status', 'requested_by')):
            raise ValueError(f'{key}: stale pack metadata')
        paths[key] = Path(item['source'])
    if paths.keys() != records.keys():
        raise ValueError('incomplete icon manifest')
    guide = read('docs/icons.md')
    lines = guide.decode().splitlines()
    for key, source in paths.items():
        label = lines[promote.catalogue_position(lines, key, source) - 1].split('|')[1].strip()
        if not label:
            raise ValueError(f'{key}: missing display name')
        records[key] = dict(records[key], label=label)
    _, rows, index, _ = part_new.draft_rows(guide)
    for path in sorted((ROOT / 'icons/drafts').glob('*.svg')):
        key = path.stem
        if key in paths:
            raise ValueError(f'{key}: ambiguous draft')
        paths[key] = path.relative_to(ROOT)
        meta = engine.parse(read(str(paths[key].with_suffix('.json'))))
        needed = rows[index[key, False]].split('|')[3].strip()
        records[key] = {'category': meta['category'], 'status': 'draft', 'requested_by': [needed]}
    return records, paths


def pictures(path, spec):
    if path.parent.name != 'drafts':
        return {n: image(read(f'icons/color/{n}/{path.stem}.png'), n) for n in SIZES}
    roles = engine.parse(read('palette.json'))['roles']
    svg = palette.transform(
        read(str(path)), palette.theme_lookup('light', roles), tokens=spec['tokens'], token_theme='light'
    )
    return {n: image(render.convert(shutil.which('rsvg-convert'), svg, n), n) for n in SIZES}


def approved_review(key, report, spec, cache):
    """Use visual evidence for approved art without creating a draft attempt."""
    app = key.startswith('app_')
    if report['rejections']:
        return {}, ''
    path = f'icons/approved/{key}.json'
    raw = reconcile.read(ROOT, path)
    allowed = ('hand-authored',) if app else ('hand-authored', 'generated')
    if raw is None or engine.ownership(ROOT).get(key, {}).get('status') not in allowed:
        return {}, ''
    item = engine.mapping(engine.parse(raw, path), ('name', 'sources', 'sheet_pixels', 'judged', 'closest'))
    if item['name'] != key or not polish.digest(item['sheet_pixels']):
        raise ValueError(f'{path}: invalid evidence')
    judged = engine.mapping(item['judged'], score.JUDGED)
    for name in score.JUDGED:
        point = engine.mapping(judged[name], ('status', 'reason'))
        if point['status'] not in ('pass', 'fail') or not polish.text(point['reason']):
            raise ValueError(f'{path}: invalid {name} judgement')
    folder, name, design = ('apps', key[4:], 'apps') if app else ('src', key, 'system-icons')
    sources = [f'icons/{folder}/{name}{suffix}.svg' for suffix in ('', '.16', '.24')]
    manifest = reconcile.read(ROOT, f'design/{design}.json')
    try:
        approved = os_probe.design_manifest(design, manifest or b'{}')['files']
    except os_probe.NotMet:
        approved = []
    if any(approved.count(p) != 1 for p in sources):
        return {}, ('App' if app else 'System') + ' drawing approval is missing or invalid.'
    if cache is None:
        cache = {}
    views = sheet.sources(ROOT, key, spec, validated=cache.setdefault('validated', {}))
    pixels, closest = sheet.layout(key, spec, views, cache=cache.setdefault('pictures', {}), paired_root=ROOT)
    if (item.get('closest') != closest or item['sources'] != {p: report['inputs'][p] for p in sources}
            or item['sheet_pixels'] != render.digest(pixels)):
        return {}, 'Approved artwork or comparison sheet has changed. Review again.'
    return judged, 'Approved artwork reviewed at actual sizes on light and dark backgrounds.'


def judgement(key, report, spec, *, cache=None):
    rounds = polish.history(key, reconcile.read(ROOT, f'icons/polish/{key}.json'))
    judged, label = approved_review(key, report, spec, cache)
    if judged or label or not rounds:
        return judged, label
    last = rounds[-1]
    pixels = bytearray()
    cache = {} if cache is None else cache  # the drawings that the other cards have rendered already
    views = sheet.sources(ROOT, key, spec, validated=cache.setdefault('validated', {}))
    png, _ = sheet.compute(key, spec, views, subject_pixels=pixels, cache=cache.setdefault('pictures', {}))
    current = (
        render.digest(png) == last['sheet_sha256']
        and render.digest(pixels) == last['subject']
        and report['rejections'] == last['score']['rejections']
    )
    label = f'Round {last["round"]} · {escape(last["revision"])}'
    if current:
        return last['judged'], label
    prior = ''.join(
        f'<li>{escape(k.replace("_", " "))} · {v["status"]} · {escape(v["reason"])}</li>'
        for k, v in last['judged'].items()
    )
    return {}, f'Earlier artwork · {label}<ul>{prior}</ul>'


def rubric(report, judged, note, state):
    points = report['points'] | judged
    rows = []
    failed = []
    for key in (*polish.POINTS, *score.rejection_points(report['rejections'])):
        point = points[key]
        status = point['status']
        title = key.replace('_', ' ').capitalize()
        if status in ('fail', 'not measured'):
            failed.append(title)
        detail = point.get('reason') or ', '.join(point.get('errors', []))
        if point.get('value') is not None:
            value = point['value']
            if key == 'contrast':
                detail = (
                    'Too few contrasting pixels'
                    if value < 0
                    else f'All sizes meet the threshold by at least {value} pixels.'
                )
            elif key == 'distance':
                detail = f'Closest match differs by {value} pixels. Minimum {point["threshold"]}.'
            else:
                detail = f'{value} issues. {detail}' if value else 'No issues found.'
        if status == 'pending' and not detail:
            detail = 'Awaiting visual review'
        for name, test in point.get('measurements', {}).items():
            if test['status'] == 'fail':
                label = name.replace('/', ' ') + ' px' if key == 'contrast' else name
                detail += f'\n{label} ({test["value"]} of {test["threshold"]} required)'
        result = 'Needs review' if status == 'fail' else status.capitalize()
        rows.append(
            f'<li><b>{title}</b><span>{escape(detail)}</span>'
            f'<strong class="{status.split()[0]}">{result}</strong></li>'
        )
    pending = sum(p['status'] == 'pending' for p in points.values())
    passed = sum(p['status'] == 'pass' for p in points.values())
    summary = f'{passed} passed'
    if failed:
        summary += f' · {len(failed)} Needs review'
    if pending:
        summary += f' · {pending} pending'
    warning = f'<small class="fail">{", ".join(failed)}</small>' if failed else ''
    verdict = 'needs-review' if failed else 'pending' if pending else 'finished'
    if state in ('draft', 'rejected') and verdict == 'finished':
        verdict = None
    return (
        verdict,
        (
            f'<details><summary>Score <span>{summary}{warning}</span></summary>'
            f'<ol>{"".join(rows)}</ol>{note}</details>'
        ),
    )


def tiles(key, images, sizes):
    figures = ''.join(
        f'<figure><img width="{n}" height="{n}" alt="{key} at {n} pixels" '
        f'src="{images[n]}"><figcaption>{n}</figcaption></figure>'
        for n in sizes
    )
    return (
        f'<div class="pair"><div class="tile light"><b>Light</b><div>{figures}</div></div>'
        '<div class="tile dark"><b>Dark</b></div></div>'
    )


def card(key, record, state, images, report, judged, note, preview):
    name = record.get('label') or key.removeprefix('app_').replace('_', ' ').title()
    people = ', '.join(escape(p) for p in record['requested_by']) or 'No requester listed'
    label = 'Unpublished preview · Needed by' if preview else 'Requested by' if record['requested_by'] else ''
    history = ''
    if report['rejections']:
        reasons = report['rejections']
        for i, reason in enumerate(reasons, 1):
            title = 'Rejected' if state == 'rejected' and i == len(reasons) else 'Earlier rejection'
            history += f'<p class="reason">R{i} · {title} · {escape(reason)}</p>'
        history = '<aside><b>Rejection history</b>' + history + '</aside>'
    verdict, details = rubric(report, judged, note, state)
    group = 'Outstanding' if state in ('draft', 'rejected') else VERDICTS[verdict]
    if verdict:
        colour = {'needs-review': 'fail', 'pending': 'pending', 'finished': 'pass'}[verdict]
        verdict = f'<span class="verdict {colour}" data-verdict="{verdict}">{VERDICTS[verdict]}</span>'
    return (
        group,
        f'''<article data-key="{key}" data-state="{state}" data-category="{record['category']}">
<div class="heading"><h3>{escape(name)}</h3><div>{verdict or ''}<span class="badge {state}">{STATES[state]}</span></div></div>
<code>{key}</code>
{tiles(key, images, (128, 16, 24, 32, 48, 64))}
<p class="people">{label} {people}</p>{history}
<details class="extra" open><summary>More sizes <span>72, 96, 256 px</span></summary>
{tiles(key, images, (72, 96))}
<p class="scroll-hint">Scroll sideways to compare both 256 px tiles.</p>
<div class="large">{tiles(key, images, (256,))}</div></details>
{details}
</article>''',
    )


def page(cards):
    def options(items):
        return ''.join(f'<option value="{key}">{name}</option>' for key, name in items.items())

    sections = []
    priority = ['Outstanding', *VERDICTS.values()]
    order = sorted(cards, key=lambda item: (priority.index(item[0]), list(GROUPS).index(item[1]), item[2]))
    for (group_name, category), group in groupby(order, lambda item: item[:2]):
        content = list(group)
        title = f'{group_name} · {GROUPS[category]}'
        sections.append(
            f'<section><h2>{title} <span>{len(content)}</span></h2>'
            f'<div class="grid">{"".join(c[3] for c in content)}</div></section>'
        )
    return (
        Template(read('tools/gallery.html').decode())
        .substitute(
            css=read('tools/gallery.css').decode(),
            js=read('tools/gallery.js').decode(),
            logo=image(read('identity/png/os_logo_32.png'), 32),
            categories=options(GROUPS),
            states=options(STATES | VERDICTS),
            total=len(cards),
            family='\n'.join(f'<a href="{e["address"]}">{e["name"]}</a>' for e in sum(repository.family(ROOT), [])),
            sections='\n'.join(sections),
        )
        .encode()
    )


def inputs():
    paths = ['design/family.json', 'pack/manifest.json', 'identity/png/os_logo_32.png', 'docs/icons.md']
    for base, pattern in [('icons', '**/*'), ('tools', 'gallery.*'), ('tools/site', '*')]:
        for path in (ROOT / base).glob(pattern):
            if path.is_symlink():
                raise ValueError(f'linked gallery input: {path}')
            if path.is_file():
                paths.append(str(path.relative_to(ROOT)))
    approval = {p: reconcile.read(ROOT, p) for p in ('design/apps.json', 'design/system-icons.json')}
    return engine.inputs() | approval | {path: render.digest(read(path)) for path in paths}


def outputs(spec, write_scores=False, validated=None, *, verify_site=False, raster_cache=None):
    before = inputs()
    scores = {}
    records, paths = inventory()
    if verify_site:
        # Reject missing or duplicate cards before rendering and scoring the pack.
        keys = re.findall(rb'<article data-key="([^"]+)"', reconcile.read(ROOT, 'site/icons.html') or b'')
        if sorted(keys) != sorted(key.encode() for key in records):
            raise ValueError('stale icon gallery membership, run python3 tools/gallery.py')
    cards = []
    sheet_cache = {'pictures': {} if raster_cache is None else raster_cache}
    for key, data in score.batch(spec, sorted(records), validated, pictures=sheet_cache['pictures']):
        record = records[key]
        filename = f'build/icons/{key}.score.json'
        if write_scores:
            scores[filename] = (reconcile.read(ROOT, filename), data)
        report = engine.parse(data, filename)
        state = record['status']
        if state == 'draft' and report['rejections']:
            state = 'rejected'
        group, html = card(
            key,
            record,
            state,
            pictures(paths[key], spec),
            report,
            *judgement(key, report, spec, cache=sheet_cache),
            paths[key].parent.name == 'drafts',
        )
        cards.append((group, record['category'], key, html))
    import showcase  # it reads the inventory of this module
    result = {f'site/{name}': text.encode() for name, text in showcase.pages().items()}
    result['site/icons.html'] = page(cards)
    if inputs() != before:
        raise ValueError('inputs changed during gallery build')
    for filename, (old, data) in scores.items():
        engine.publish(filename, old, data)
    if scores and inputs() != before:
        raise ValueError('inputs changed during score publication')
    return result


def verify(spec, validated, *, raster_cache=None):
    expected = outputs(spec, validated=validated, verify_site=True, raster_cache=raster_cache)
    site = ROOT / 'site'
    if (
        not site.is_dir()
        or site.is_symlink()
        or {str(p.relative_to(ROOT)) for p in site.iterdir()} != expected.keys()
        or any(reconcile.read(ROOT, path) != data for path, data in expected.items())
    ):
        raise ValueError('stale icon gallery, run python3 tools/gallery.py')


def main():
    with render.render_lock(), contract.pinned(ROOT) as (spec, _):
        promote.check_table(ROOT)
        made = outputs(spec, write_scores=True)
        import showcase  # it reads the inventory of this module
        showcase.publish(ROOT / 'site', {Path(path).name: data for path, data in made.items()})
        print('Generated the three pages of site/')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, contract.ContractError) as exc:
        sys.exit(f'gallery: {exc}')
