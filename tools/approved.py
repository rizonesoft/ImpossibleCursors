"""Check already selected app families against a pinned Brand revision and the gallery."""
import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

import gallery
import icon_engine as engine
import os_probe
import polish
import render
import score

import contract

ROOT = Path(__file__).resolve().parents[1]


def paths(name):
    return [f'icons/apps/{name}{suffix}.svg' for suffix in ('', '.16', '.24')]


def sources(name, listed, expected, current):
    for path in paths(name):
        if not isinstance(listed, list) or listed.count(path) != 1:
            raise ValueError(f'{path}: missing or duplicate design approval')
        if not expected.get(path) or expected[path] != current.get(path):
            raise ValueError(f'{path}: approved source changed')


def export(name, size, drawings, png, fingerprint):
    source = size if size in (16, 24) else 0
    expected = render.convert(shutil.which('rsvg-convert'), drawings[source][1], size)
    if expected != png or render.digest(png) != fingerprint:
        raise ValueError(f'icons/color/{size}/{name}.png: wrong render or fingerprint')


def measured(key, points):
    failed = []
    for name in polish.MECHANICAL:
        point = points[name]
        for result in (point, *point.get('measurements', {}).values()):
            if result['status'] not in ('pass', 'fail'):
                raise ValueError(f'{key}: {name} not measured')
        if point['status'] == 'fail':
            failed.append(name)
    return failed


def committed(ref, path):
    data = os_probe.show(ROOT, f'{ref}:{path}', None)
    if data is None:
        raise ValueError(f'{path}: missing at {ref}')
    return data


def check_notes(row, failed):
    marker = re.search(r'\[failed: ([a-z0-9_,]+)\] *\|$', row)
    recorded = marker[1].split(',') if marker else []
    if sorted(recorded) != sorted(failed):
        raise ValueError(f'{row}: expected failed points {failed}')


def snapshot():
    return os_probe.head_commit(ROOT, None), gallery.inputs(), gallery.read('site/icons.html')


def verify(base, names, spec):
    if not re.fullmatch('[a-f0-9]{40}', base) or len(set(names)) != len(names):
        raise ValueError('expected a full baseline commit and unique app names')
    start = snapshot()
    results = []
    design = 'design/apps.json'
    listed = os_probe.design_manifest('apps', gallery.read(design))['files']
    baseline = os_probe.design_manifest('apps', committed(base, design))['files']
    published = os_probe.design_manifest('apps', committed(start[0], design))['files']
    for name in names:
        if not re.fullmatch('[a-z0-9_]+', name):
            raise ValueError(f'invalid app: {name}')
        before = {p: committed(base, p) for p in paths(name)}
        sources(name, listed, before, {p: gallery.read(p) for p in before})
        sources(name, baseline, before, before)
        sources(name, published, before, {p: committed(start[0], p) for p in before})
        engine.validate_one('app_' + name)
    _, families, _ = render.inventory('light')
    hashes = {path: value for value, path in
              (line.split('  ', 1) for line in gallery.read('icons/color/SOURCES.sha256').decode().splitlines())}
    manifest = engine.parse(gallery.read('pack/manifest.json'))['assets']
    page = gallery.read('site/icons.html').decode()
    guide = gallery.read('docs/icons.md').decode().splitlines()
    cache = {}
    for key, data in score.batch(spec, ['app_' + n for n in names]):
        name = key[4:]
        entry, = [a for a in manifest if a['kind'] == 'icon' and a['name'] == key]
        if (entry['status'] != 'hand-authored' or entry['sizes'] != list(render.SIZES)
                or entry['source'] != paths(name)[0]):
            raise ValueError(f'{key}: incorrect manifest entry')
        for size in render.SIZES:
            path = f'{size}/{name}.png'
            png = gallery.read('icons/color/' + path)
            export(name, size, families[name], png, hashes[path])
        report = engine.parse(data)
        failed = measured(key, report['points'])
        judged, note = gallery.approved_review(key, report, spec, cache)
        if not judged:
            raise ValueError(f'{key}: current visual review required')
        failed.extend(k for k, v in judged.items() if v['status'] == 'fail')
        row, = [line for line in guide if f'| {key} | {entry["source"]} |' in line]
        check_notes(row, failed)
        verdict, detail = gallery.rubric(report, judged, note, entry['status'])
        card = page.split(f'<article data-key="{key}"', 1)[-1].split('</article>', 1)[0]
        if page.count(f'<article data-key="{key}"') != 1 or detail not in card or f'data-verdict="{verdict}"' not in card:
            raise ValueError(f'{key}: missing or stale gallery review')
        results.append(f'{key}: hand-authored, 3 approved SVGs, {len(render.SIZES)} PNGs, {len(judged)} judgements, {verdict}')
    if snapshot() != start:
        raise ValueError('approval inputs changed during verification')
    print('\n'.join(results))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base')
    parser.add_argument('names', nargs='+')
    args = parser.parse_args()
    try:
        with render.render_lock():
            spec, _ = contract.load(ROOT)
            verify(args.base, args.names, spec)
    except (os_probe.NotMet, ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, contract.ContractError) as error:
        sys.exit(f'approved: {error}')
