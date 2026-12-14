"""Approved drawings stay published while their evidence is checked."""
import json
import shutil

import gallery
import pytest
import render
import score
from gitfixtures import REPO
from test_validate import SPEC


def test_native_approval_and_bytes():
    import approved
    paths = ['icons/apps/notepad' + suffix + '.svg' for suffix in ('', '.16', '.24')]
    data = {p: (REPO / p).read_bytes() for p in paths}
    approved.sources('notepad', paths, data, data)
    for listed in (paths[:-1], [*paths, paths[-1]]):
        with pytest.raises(ValueError, match='notepad.24.svg'):
            approved.sources('notepad', listed, data, data)
    with pytest.raises(ValueError, match='notepad.16.svg'):
        approved.sources('notepad', paths, data, data | {paths[1]: b'changed'})


def test_misrendered_native():
    import approved
    _, families, _ = render.inventory('light')
    main = families['notepad'][0][1]
    wrong = render.convert(shutil.which('rsvg-convert'), main, 16)
    with pytest.raises(ValueError, match='16/notepad.png'):
        approved.export('notepad', 16, families['notepad'], wrong, render.digest(wrong))


def test_unavailable_measurement():
    import approved
    points = {k: {'status': 'pass'} for k in gallery.polish.MECHANICAL}
    points['distance'] = {'status': 'fail', 'measurements': {'peer': {'status': 'not measured'}}}
    with pytest.raises(ValueError, match='distance'):
        approved.measured('app_demo', points)
    points['distance']['measurements']['peer']['status'] = 'fail'
    assert approved.measured('app_demo', points) == ['distance']


def test_approved_review(monkeypatch):
    key = 'app_notepad'
    before = (REPO / 'icons/status.json').read_bytes()
    report = json.loads(next(score.batch(SPEC, [key]))[1])
    judged, note = gallery.judgement(key, report, SPEC)
    assert sorted(judged) == sorted(score.JUDGED)
    assert 'Approved' in note
    evidence = json.loads((REPO / 'icons/approved/app_notepad.json').read_bytes())
    evidence['judged']['light'] = {'status': 'fail', 'reason': 'Shadow falls to the left'}
    original = gallery.reconcile.read
    def read(root, path):
        if str(path) == 'icons/approved/app_notepad.json':
            return json.dumps(evidence).encode()
        return original(root, path)
    monkeypatch.setattr(gallery.reconcile, 'read', read)
    judged, note = gallery.judgement(key, report, SPEC)
    verdict, detail = gallery.rubric(report, judged, note, 'hand-authored')
    assert verdict == 'needs-review' and 'Shadow falls to the left' in detail
    evidence['sheet_pixels'] = '0' * 64
    assert not gallery.judgement(key, report, SPEC)[0]
    assert (REPO / 'icons/status.json').read_bytes() == before


def test_missing_approval_in_working_copy(monkeypatch):
    import approved
    original = gallery.read
    missing = 'icons/apps/notepad.24.svg'
    def read(path):
        raw = original(path)
        if path != 'design/apps.json':
            return raw
        data = json.loads(raw)
        data['files'].remove(missing)
        return json.dumps(data).encode()
    monkeypatch.setattr(gallery, 'read', read)
    monkeypatch.setattr(approved, 'committed', lambda ref, path: original(path))
    with pytest.raises(ValueError, match=missing):
        approved.verify('0' * 40, ['notepad'], SPEC)
