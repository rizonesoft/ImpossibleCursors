"""Application quality checks use real drawings and the shipped export format."""
import hashlib
import shutil

import pytest
import icon_quality as qa
from gitfixtures import REPO


def test_stale_export_even_with_updated_hash(tmp_path):
    source = "apps/browser.16.svg"
    export = "16/browser.png"
    for old, new in [("icons/" + source, "icons/" + source),
                     ("icons/color/16/calendar.png", "icons/color/" + export)]:
        path = tmp_path / new
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / old, path)
    hashes = {key: hashlib.sha256((tmp_path / base / key).read_bytes()).hexdigest()
              for base, key in [("icons", source), ("icons/color", export)]}
    with pytest.raises(ValueError, match="pixels"):
        qa.measure(tmp_path, "browser", 16, hashes)


def test_changed_measurement_or_missing_observation():
    names = ["browser", "calendar"]
    report = f"Measurement SHA-256 `{hashlib.sha256(b'new').hexdigest()}`\n\n- browser | All sizes on both grounds. Globe clear.\n- calendar | Dates clear."
    qa.verify(names, b"new", b"new", report)
    with pytest.raises(ValueError, match="measurements"):
        qa.verify(names, b"new", b"old", report)
    with pytest.raises(ValueError, match="inspection"):
        qa.verify(names, b"updated", b"updated", report)
    with pytest.raises(ValueError, match="observations"):
        qa.verify(names, b"new", b"new", report.rsplit("\n", 1)[0])


def test_twenty_uses_24_without_an_export():
    row, image = qa.measure(REPO, "browser", 20, qa.hashes(REPO))
    assert image.size == (20, 20)
    assert row["source"] == "apps/browser.24.svg" and row["export"] is None
