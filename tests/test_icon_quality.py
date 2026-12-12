"""Icon quality checks use real drawings and the shipped export format."""
import hashlib
import shutil

import pytest
import icon_quality as qa
from gitfixtures import REPO


@pytest.mark.parametrize("directory,name", [("apps", "browser"), ("src", "camera")])
def test_stale_export_even_with_updated_hash(tmp_path, directory, name):
    source = f"{directory}/{name}.16.svg"
    export = f"16/{name}.png"
    for old, new in [("icons/" + source, "icons/" + source),
                     ("icons/color/16/calendar.png", "icons/color/" + export)]:
        path = tmp_path / new
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / old, path)
    hashes = {key: hashlib.sha256((tmp_path / base / key).read_bytes()).hexdigest()
              for base, key in [("icons", source), ("icons/color", export)]}
    with pytest.raises(ValueError, match="pixels"):
        qa.measure(tmp_path, name, 16, hashes, directory)


def test_changed_measurement_or_missing_observation():
    names = ["browser", "calendar"]
    report = f"Measurement SHA-256 `{hashlib.sha256(b'new').hexdigest()}`\n"
    report += "\n".join(f"- {name} | {size} px | light pass | dark pass | clear"
                        for name in names for size in qa.SIZES)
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


def test_colorpicker_wheel_is_solid_inside_its_rim():
    digests = qa.hashes(REPO)
    for size in qa.SIZES:
        _, image = qa.measure(REPO, "colorpicker", size, digests)
        radius = (21 if size == 16 else 20 if size <= 24 else 19) * size / 48
        alpha = image.getchannel("A")
        for x in range(size):
            for y in range(size):
                if (x + .5 - size/2)**2 + (y + .5 - size/2)**2 <= (radius - 1)**2:
                    assert alpha.getpixel((x, y)) == 255, (size, x, y)


def test_atomic_measurement_failure(tmp_path, monkeypatch):
    path = tmp_path / "measure.csv"
    path.write_bytes(b"complete")

    def fail(*args):
        raise OSError("full")

    monkeypatch.setattr(qa, "replace", fail)
    with pytest.raises(OSError):
        qa.save(path, b"new")
    assert list(tmp_path.iterdir()) == [path] and path.read_bytes() == b"complete"


def test_display_export_is_unexpected(tmp_path):
    shutil.copytree(REPO / "icons/apps", tmp_path / "icons/apps")
    shutil.copytree(REPO / "design", tmp_path / "design")
    shutil.copytree(REPO / "icons/color", tmp_path / "icons/color")
    assert len(qa.inventory(tmp_path)) == 40
    extra = tmp_path / "icons/color/20/browser.png"
    extra.parent.mkdir()
    extra.write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="20/browser"):
        qa.inventory(tmp_path)


def test_missing_one_observed_size():
    report = (REPO / "docs/quality/apps.md").read_text()
    data = (REPO / "docs/quality/apps.csv").read_bytes()
    with pytest.raises(ValueError, match="observations"):
        qa.verify(qa.inventory(REPO), data, data, report.replace("- browser | 20 px | light pass", "- browser | 20 px | unchecked"))


def test_single_size_prose_cannot_replace_observations():
    data = (REPO / "docs/quality/apps.csv").read_bytes()
    names = qa.inventory(REPO)
    report = f"Measurement SHA-256 `{hashlib.sha256(data).hexdigest()}`\n"
    report += "\n".join(f"- {name} | 16 20 24 32 48 64 72 96 128 256 | Only 16 px inspected." for name in names)
    with pytest.raises(ValueError, match="observations"):
        qa.verify(names, data, data, report)


def test_identical_recycle_states():
    with pytest.raises(ValueError, match="Recycle Bin"):
        qa.check_states({"recycle_bin_empty": "same", "recycle_bin_full": "same"})


@pytest.mark.parametrize("family", ["apps", "system-16"])
def test_cli_reads_own_report(tmp_path, monkeypatch, family):
    import sys
    (tmp_path / "docs/quality").mkdir(parents=True)
    for path in ("design", "icons"):
        (tmp_path / path).symlink_to(REPO / path)
    for name in ("apps", "system-16"):
        for ext in ("csv", "md"):
            path = f"docs/quality/{name}.{ext}"
            shutil.copyfile(REPO / path, tmp_path / path)
    (tmp_path / f"docs/quality/{family}.md").write_text("missing results")
    monkeypatch.setattr(qa, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["icon_quality.py", family, "--check"])
    with pytest.raises(ValueError, match="inspection"):
        qa.main()


def test_missing_system_drawing(tmp_path):
    (tmp_path / "design").symlink_to(REPO / "design")
    shutil.copytree(REPO / "icons/src", tmp_path / "icons/src")
    (tmp_path / "icons/src/camera.16.svg").unlink()
    with pytest.raises(ValueError, match="camera.16.svg"):
        qa.inventory(tmp_path, "system-16")


def test_system_measurements_and_observations():
    path = REPO / "docs/quality/system-16.csv"
    data, report = path.read_bytes(), path.with_suffix(".md").read_text()
    names = qa.inventory(REPO, "system-16")
    with pytest.raises(ValueError, match="measurements"):
        qa.verify(names, data, data[:-1], report, (16,))
    with pytest.raises(ValueError, match="observations"):
        qa.verify(names, data, data, report.replace("- camera |", "- xxx |"), (16,))


def test_system_16_strokes_cover_one_pixel():
    from xml.etree import ElementTree
    thin = []
    for path in sorted((REPO / "icons/src").glob("*.16.svg")):
        for node in ElementTree.parse(path).iter():
            if node.get("stroke", "none") != "none" and float(node.get("stroke-width", "1")) < 3:
                thin.append((path.name, node.get("stroke-width")))
    assert not thin, thin


def test_live_caption_strokes_form_two_open_letters():
    from PIL import Image
    drawing = (REPO / "icons/src/live_captions.16.svg").read_text()
    image = Image.frombytes("RGBA", (16, 16), b"".join(qa.render(drawing, 16))).convert("L")
    letters = ["".join("#" if image.getpixel((x, y)) < 128 else "." for x in range(7, 14))
               for y in range(6, 10)]
    assert letters == ["###.###", "#...#..", "#...#..", "###.###"]


@pytest.mark.parametrize("placeholder", [".", " *!? ", "...", "  "])
def test_missing_visual_note_with_pass_labels(placeholder):
    path = REPO / "docs/quality/system-16.csv"
    data = path.read_bytes()
    lines = path.with_suffix(".md").read_text().splitlines()
    index = next(i for i, line in enumerate(lines) if line.startswith("- camera |"))
    lines[index] = lines[index].rsplit(" | ", 1)[0] + " | " + placeholder
    with pytest.raises(ValueError, match="observations"):
        qa.verify(qa.inventory(REPO, "system-16"), data, data, "\n".join(lines), (16,))
