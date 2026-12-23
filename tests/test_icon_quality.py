"""Icon quality checks use real drawings and the shipped export format."""
import hashlib
import io
import json
import math
import os
import re
import shutil

import pytest
import icon_quality as qa
from gitfixtures import REPO


@pytest.mark.parametrize("directory,name,size", [("apps", "browser", 16), ("src", "camera", 16), ("src", "camera", 24)])
def test_stale_export_even_with_updated_hash(tmp_path, directory, name, size):
    source = f"{directory}/{name}.{size}.svg"
    export = f"{size}/{name}.png"
    for old, new in [("icons/" + source, "icons/" + source),
                     (f"icons/color/{size}/calendar.png", "icons/color/" + export)]:
        path = tmp_path / new
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / old, path)
    hashes = {key: hashlib.sha256((tmp_path / base / key).read_bytes()).hexdigest()
              for base, key in [("icons", source), ("icons/color", export)]}
    with pytest.raises(ValueError, match="pixels"):
        qa.measure(tmp_path, name, size, hashes, directory)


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


@pytest.mark.parametrize("family", list(qa.FAMILIES))
def test_cli_reads_own_report(tmp_path, monkeypatch, family):
    import sys
    (tmp_path / "docs/quality").mkdir(parents=True)
    for path in ("design", "icons"):
        (tmp_path / path).symlink_to(REPO / path)
    for name in qa.FAMILIES:
        for ext in ("csv", "md"):
            path = f"docs/quality/{name}.{ext}"
            shutil.copyfile(REPO / path, tmp_path / path)
    record = "docs/quality/system-24-inspections.csv"
    shutil.copyfile(REPO / record, tmp_path / record)
    (tmp_path / f"docs/quality/{family}.md").write_text("missing results")
    monkeypatch.setattr(qa, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["icon_quality.py", family, "--check"])
    with pytest.raises(ValueError, match="inspection"):
        qa.main()


@pytest.mark.parametrize("size", [16, 24])
def test_missing_system_drawing(tmp_path, size):
    (tmp_path / "design").symlink_to(REPO / "design")
    shutil.copytree(REPO / "icons/src", tmp_path / "icons/src")
    shutil.copy2(REPO / "icons/status.json", tmp_path / "icons")
    (tmp_path / f"icons/src/camera.{size}.svg").unlink()
    with pytest.raises(ValueError, match=f"camera.{size}.svg"):
        qa.inventory(tmp_path, f"system-{size}")


@pytest.fixture
def later(tmp_path):
    (tmp_path / "design").symlink_to(REPO / "design")
    # Links, not copies: a case takes a link away before it writes in its place.
    for folder in ("apps", "src", "color"):
        shutil.copytree(REPO / "icons" / folder, tmp_path / "icons" / folder, copy_function=os.symlink)
    shutil.copy2(REPO / "icons/status.json", tmp_path / "icons")
    return tmp_path


def test_a_later_family_stays_out_of_the_approved_groups():
    assert "folder_fonts" in qa.inventory(REPO, "later")
    for family in ("system-16", "system-24", "system-main"):
        names = qa.inventory(REPO, family)
        assert len(names) == 88 and "folder_fonts" not in names


@pytest.mark.parametrize("status", [None, "drfat"])
def test_a_later_family_without_a_known_status_is_named(later, status):
    path = later / "icons/status.json"
    records = json.loads(path.read_text())
    records["folder_fonts"].pop("status")
    if status:
        records["folder_fonts"]["status"] = status
    path.write_text(json.dumps(records))
    with pytest.raises(ValueError, match="no known status to folder_fonts"):
        qa.inventory(later, "later")


def test_an_export_that_a_retired_family_left_behind_is_refused(later):
    shutil.copy2(later / "icons/color/16/folder_music.png", later / "icons/color/16/retired_folder.png")
    with pytest.raises(ValueError, match="without a drawing: 16/retired_folder.png"):
        qa.inventory(later, "later")


@pytest.mark.parametrize("family", ["later", "system-16", "system-24", "system-main"])
@pytest.mark.parametrize("problem,match", [("missing", "folder_fonts.24.svg"), ("unregistered", "stray.svg")])
def test_a_later_family_is_complete_and_registered(later, family, problem, match):
    if problem == "missing":
        (later / "icons/src/folder_fonts.24.svg").unlink()
    else:
        shutil.copy2(later / "icons/src/folder_fonts.svg", later / "icons/src/stray.svg")
    with pytest.raises(ValueError, match=match):
        qa.inventory(later, family)


def test_a_later_family_needs_its_own_exports_and_evidence(later):
    path = REPO / "docs/quality/later.csv"
    data, report = path.read_bytes(), path.with_suffix(".md").read_text()
    names = qa.inventory(later, "later")
    assert qa.verify(names, data, data, report, qa.FAMILIES["later"]) == []
    with pytest.raises(ValueError, match="observations"):
        qa.verify([*names, "folder_new"], data, data, report, qa.FAMILIES["later"])
    (later / "icons/color/16/folder_fonts.png").unlink()
    shutil.copy2(later / "icons/color/16/folder_music.png", later / "icons/color/16/folder_fonts.png")
    with pytest.raises(ValueError, match="stale fingerprint 16/folder_fonts.png"):
        qa.measure(later, "folder_fonts", 16, qa.hashes(later), "src")
    (later / "icons/color/16/folder_fonts.png").unlink()
    with pytest.raises(ValueError, match="16/folder_fonts.png"):
        qa.inventory(later, "later")


def test_the_readme_counts_the_live_drawings():
    text = (REPO / "README.md").read_text()
    definitions = len(list((REPO / "icons/defs").glob("*.json")))
    families = len([p for p in (REPO / "icons/src").glob("*.svg") if p.name.count(".") == 1])
    assert f"| {definitions} system definitions composed" in text and f"| {families} system icons with main" in text


def test_system_measurements_and_observations():
    path = REPO / "docs/quality/system-16.csv"
    data, report = path.read_bytes(), path.with_suffix(".md").read_text()
    names = qa.inventory(REPO, "system-16")
    with pytest.raises(ValueError, match="measurements"):
        qa.verify(names, data, data[:-1], report, (16,))
    with pytest.raises(ValueError, match="observations"):
        qa.verify(names, data, data, report.replace("- camera |", "- xxx |"), (16,))


@pytest.mark.parametrize("size", [16, 24])
def test_system_strokes_cover_one_pixel(size):
    from xml.etree import ElementTree
    thin = []
    for path in sorted((REPO / "icons/src").glob(f"*.{size}.svg")):
        for node in ElementTree.parse(path).iter():
            if node.get("stroke", "none") != "none" and float(node.get("stroke-width", "1")) < 48 / size:
                thin.append((path.name, node.get("stroke-width")))
    assert not thin, thin


def test_live_caption_strokes_form_two_open_letters():
    from PIL import Image
    drawing = (REPO / "icons/src/live_captions.16.svg").read_text()
    image = Image.frombytes("RGBA", (16, 16), b"".join(qa.render(drawing, 16))).convert("L")
    # The approved 2026-12-21 bar leaves one clear pixel each side, so the unchanged letters start at column 6.
    letters = ["".join("#" if image.getpixel((x, y)) < 128 else "." for x in range(6, 13))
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


@pytest.mark.parametrize("size", [20, 24])
def test_shared_system_drawing(size):
    assert size in qa.FAMILIES["system-24"]
    row, image = qa.measure(REPO, "camera", size, qa.hashes(REPO), "src")
    assert image.size == (size, size)
    assert row["source"] == "src/camera.24.svg"
    assert row["export"] == ("24/camera.png" if size == 24 else None)


@pytest.mark.parametrize("size,x,y,w,h", [(20, 8, 8, 10, 4), (24, 10, 9, 11, 6)])
def test_caption_counters_at_shared_sizes(size, x, y, w, h):
    from PIL import Image
    svg = (REPO / "icons/src/live_captions.24.svg").read_text()
    im = Image.frombytes("RGBA", (size, size), b"".join(qa.render(svg, size))).convert("L")
    rows = ["".join("#" if im.getpixel((i, j)) < 140 else "." for i in range(x, x+w))
            for j in range(y, y+h)]
    bar, stem = ("####..####", "#.....#...") if size == 20 else ("####...####", "#......#...")
    assert rows == [bar] * (h//2 - 1) + [stem, stem] + [bar] * (h//2 - 1)


GOOD = "clear separate visible matches normal centred inside"
FAILED = GOOD.replace("visible", "failed")


def test_each_ground_needs_a_result_and_description(tmp_path, monkeypatch):
    monkeypatch.setattr(qa, "ROOT", tmp_path)
    path = tmp_path / "docs/quality/system-24-inspections.csv"
    path.parent.mkdir(parents=True)
    data = b"name,size,clearance\ncamera,20,1\ncamera,24,1\n"
    digest = hashlib.sha256(data).hexdigest()
    path.write_text(
        "measurement,name,size,ground,result,note,owner,disposition,edges,spacing,contrast,identity,weight,alignment,clipping\n"
        f"{digest},camera,24,light,pass,Lens clear,,,{GOOD.replace(' ', ',')}\n"
        f"{digest},camera,24,dark,pass,Centre clear,,,{GOOD.replace(' ', ',')}\n"
        f"{digest},camera,20,light,pass,Lens ring clear,owner impossible/main,disposition D03 T01 §2 consumer repair,{GOOD.replace(' ', ',')}\n"
        f"{digest},camera,20,dark,pending,Lens vanishes,owner impossible/main,disposition D03 T01 §2 consumer repair,{FAILED.replace(' ', ',')}\n"
    )
    header = f"Measurement SHA-256 `{hashlib.sha256(data).hexdigest()}`\n"
    header += "- camera | 24 px | light pass | Lens clear | dark pass | Centre clear\n"
    row = "- camera | 20 px | light pass | Lens ring clear | dark pending | Lens vanishes"
    handoff = " | owner impossible/main | disposition D03 T01 §2 consumer repair"
    def reviewed_line(line):
        name, size, *details = line[2:].split(" | ")
        sha = hashlib.sha256(data).hexdigest()
        comments = []
        states = [FAILED if "pending" in details[index] else GOOD for index in (0, 2)]
        line += f" | light {states[0]} | dark {states[1]}"
        for i, ground in enumerate(("light", "dark")):
            digest = qa.observation_digest(sha, name, size.split()[0], *details[2*i:2*i+2], details[4:], states[i].split())
            comments.append(f"<!-- inspected {name} {size.split()[0]} {ground} {digest} -->")
        return line + "\n" + "\n".join(comments) + "\n"

    top, other = header.splitlines()
    header = top + "\n" + reviewed_line(other)
    for bad in [row, row + " | owner impossible/main", (row + handoff).replace("Lens vanishes", "TODO"),
                row.replace("pending", "pass").replace("Lens ring clear", "...")]:
        with pytest.raises(ValueError, match="observations"):
            qa.verify(["camera"], data, data, header + reviewed_line(bad), (20, 24))
    assert qa.verify(["camera"], data, data, header + reviewed_line(row + handoff), (20, 24)) == [("camera", "20", "dark")]


def test_reject_todo_in_shared_note():
    header = f"Measurement SHA-256 `{hashlib.sha256(b'a').hexdigest()}`\n"
    with pytest.raises(ValueError, match="observations"):
        qa.verify(["camera"], b"a", b"a", header + "- camera | 16 px | light pass | dark pass | TODO", (16,))


@pytest.mark.parametrize("size", [20, 24])
def test_outside_viewbox(size):
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><rect x="-4" width="20" height="24"/></svg>'
    with pytest.raises(ValueError, match="spill"):
        qa.check_edges(svg, size, "camera")
    qa.check_edges(svg.replace('x="-4"', 'x="0"'), size, "camera")


@pytest.mark.parametrize("family,changed", [("system-24", 16), ("system-24", 48), ("system-16", 48)])
def test_changed_reference_invalidates_record(tmp_path, monkeypatch, family, changed):
    import sys
    (tmp_path / "docs/quality").mkdir(parents=True)
    monkeypatch.setattr(qa, "ROOT", tmp_path)
    monkeypatch.setattr(qa, "inventory", lambda *_: ["recycle_bin_empty", "recycle_bin_full"])
    monkeypatch.setattr(qa, "hashes", lambda *_: {})
    revisions = {}

    def measure(root, name, size, *args):
        return {"pixels_sha256": name + str(size) + revisions.get(size, "")}, None

    monkeypatch.setattr(qa, "measure", measure)
    monkeypatch.setattr(sys, "argv", ["icon_quality.py", family])
    qa.main()
    path = tmp_path / f"docs/quality/{family}.csv"
    original = path.read_bytes()
    revisions[changed] = "altered"
    qa.main()
    assert original != path.read_bytes()
    with pytest.raises(ValueError, match="measurements"):
        qa.verify([], path.read_bytes(), original, "")


@pytest.mark.parametrize("family", ["apps", "system-16"])
def test_older_reports_require_both_passes(family):
    path = REPO / f"docs/quality/{family}.csv"
    data = path.read_bytes()
    report = path.with_suffix(".md").read_text()
    line = next(line for line in report.splitlines() if " | light pass | " in line)
    changed = line.split(" | light pass")[0] + " | light pending | Rim unclear | dark pass | Rim clear"
    changed += " | owner impossible/main | disposition D03 T01 §2 check rim"
    with pytest.raises(ValueError, match="observations"):
        qa.verify(qa.inventory(REPO, family), data, data, report.replace(line, changed), qa.FAMILIES[family])


@pytest.mark.parametrize("placeholder", ["N/A", "n.a.", "not applicable", "None", "pending", "TBC"])
def test_shared_notes_need_observations(tmp_path, monkeypatch, placeholder):
    with pytest.raises(ValueError, match="(missing|expected descriptive) visual observations: camera 20 px light"):
        revise_camera(tmp_path, monkeypatch, "20", note=placeholder)


def test_edge_check_parses_root_attributes():
    svg = (REPO / "icons/src/folder_open.24.svg").read_text()
    qa.check_edges(svg.replace('"', "'"), 24, "folder_open")


@pytest.mark.parametrize("size", [20, 24])
@pytest.mark.parametrize("name", ["drive_optical", "file_disk_image"])
def test_disc_hub_is_open(size, name):
    from PIL import Image
    svg = (REPO / f"icons/src/{name}.24.svg").read_text()
    image = Image.frombytes("RGBA", (size, size), b"".join(qa.render(svg, size)))
    optical = name == "drive_optical"
    x, y = size // 2, (16 if optical else 29) * size // 48
    for column in (x-1, x):
        r, g, b, alpha = image.getpixel((column, y))
        if optical:
            assert alpha == 0
        else:
            assert alpha == 255 and min(r, g, b) > 220
    assert image.getpixel((x-3, y))[0] < 205


@pytest.mark.parametrize("old,new,where", [
    ("Dark body frames blue glass", "Not inspected", "camera 20 px light"),
    ("Lens rim picks out the centre", "Review scheduled for next week", "camera 20 px dark"),
    ("Two blue arcs remain distinct", "The wrong drawing", "settings_update 24 px dark"),
])
def test_unreviewed_ground_edits(old, new, where):
    path = REPO / "docs/quality/system-24.csv"
    data, report = path.read_bytes(), path.with_suffix(".md").read_text()
    assert old in report
    with pytest.raises(ValueError, match=where):
        qa.verify(qa.inventory(REPO, "system-24"), data, data, report.replace(old, new), (20, 24))


@pytest.mark.parametrize("note", ["Not inspected", "No review yet", "Still to do", "Scheduled for later",
                                  "Inspection skipped", "Dark ground not checked", "Waiting on artwork"])
def test_uninspected_even_after_digest_refresh(note):
    path = REPO / "docs/quality/system-24.csv"
    data, report = path.read_bytes(), path.with_suffix(".md").read_text()
    def digest(text):
        return qa.observation_digest(hashlib.sha256(data).hexdigest(), "camera", "20", "light pass", text, [], GOOD.replace("clear", "soft-readable").replace("inside", "edge-contained").split())

    old = "Dark body frames blue glass"
    edited = report.replace(old, note).replace(digest(old), digest(note))
    assert digest(note) in edited
    with pytest.raises(ValueError, match="camera 20 px light"):
        qa.verify(qa.inventory(REPO, "system-24"), data, data, edited, (20, 24))


def test_only_reviewed_descriptions_can_replace_an_inspection(tmp_path, monkeypatch):
    import csv
    path = REPO / "docs/quality/system-24.csv"
    data, report = path.read_bytes(), path.with_suffix(".md").read_text()
    names = qa.inventory(REPO, "system-24")
    old = "Dark body frames blue glass"
    measurement = hashlib.sha256(data).hexdigest()

    def edit(note):
        def digest(text):
            return qa.observation_digest(measurement, "camera", "20", "light pass", text, [], GOOD.replace("clear", "soft-readable").replace("inside", "edge-contained").split())
        return report.replace(old, note).replace(digest(old), digest(note))

    for note in ("Need to check lens", "Inspect the glass later", "Lens belongs to another camera",
                 "The report title", "Glass is clear", "Review request for the blue lens"):
        with pytest.raises(ValueError, match="camera 20 px light"):
            qa.verify(names, data, data, edit(note), (20, 24))

    # New descriptions are accepted when the independent inspection record agrees.
    record = "docs/quality/system-24-inspections.csv"
    rows = list(csv.DictReader((REPO / record).read_text().splitlines()))
    monkeypatch.setattr(qa, "ROOT", tmp_path)
    (tmp_path / record).parent.mkdir(parents=True)
    skipped = ("Not inspected", "Need to check lens", "Have to verify the lens is clear",
               "Should check the red shutter", "Checking later", "To be done", "Review the clear lens",
               "Skipped because the edge was invisible", "Lens inspection is pending", "I will check it",
               "Waiting on artwork", "Still to do", "No review yet", "Scheduled for later",
               "Inspection skipped", "Dark ground not checked", "Awaiting confirmation",
               "Lens still needs checking", "Not done", "Not yet examined", "To be assessed",
               "No result yet", "I haven't looked", "Pending signoff", "To follow", "No observation",
               "Come back to this", "Inspection still needed")
    observed = ("Lens has no clipped edges", "Red shutter remains distinct",
                "Blue glass encircles the pupil", "Faint glint surrounds the lens",
                "No halo around the shutter", "Small glint does not overlap the outer ring",
                "White check can be seen against green")
    for note in (*skipped, *observed):
        next(r for r in rows if r["name"] == "camera" and r["size"] == "20" and r["ground"] == "light")["note"] = note
        with (tmp_path / record).open("w") as out:
            writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        if note in skipped:
            with pytest.raises(ValueError, match="camera 20 px light"):
                qa.verify(names, data, data, edit(note), (20, 24))
        else:
            assert qa.verify(names, data, data, edit(note), (20, 24)) == []


@pytest.mark.parametrize("result,aspects", [
    ("pass", ("clear", "separate", "visible", "matches")),
    ("pass", ("soft-readable", "separate", "subtle-visible", "matches")),
    ("pending", ("failed", "separate", "visible", "matches")),
    ("pending", ("clear", "separate", "failed", "failed")),
])
def test_explicit_ground_decision(result, aspects):
    assert qa.judgment((*aspects, "normal", "centred", "inside")) == result


def test_unfinished_or_unknown_decisions():
    original = GOOD.split()
    for index in range(len(original)):
        for bad in ("", "pending", "unseen", "pass", "N/A", "TBD", "Come back to this"):
            row = original.copy()
            row[index] = bad
            with pytest.raises(ValueError, match="observations"):
                qa.judgment(row)
    for bad in [original[1:], original + ["clear"], original[::-1]]:
        with pytest.raises(ValueError, match="observations"):
            qa.judgment(bad)


def test_cli_derives_ground_outcome(tmp_path, monkeypatch, capsys):
    import csv
    import sys
    folder = tmp_path / "docs/quality"
    folder.mkdir(parents=True)
    for name in ("icons", "design"):
        (tmp_path / name).symlink_to(REPO / name)
    monkeypatch.setattr(qa, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["icon_quality.py", "system-24", "--check"])
    source = REPO / "docs/quality"
    shutil.copyfile(source / "system-24.csv", folder / "system-24.csv")
    record = "system-24-inspections.csv"
    with (source / record).open() as f:
        rows = list(csv.DictReader(f))
    original = (source / "system-24.md").read_text().splitlines()
    for result in ("pass", "pending"):
        lines = original.copy()
        index = next(i for i, line in enumerate(lines) if line.startswith("- camera | 20 px |"))
        parts = lines[index].split(" | ")[:6]
        assignments = ["owner impossible/main", "disposition D08 T01 §13 verify consumer"] if result == "pending" else []
        decisions = []
        for row in rows:
            if (row["name"], row["size"]) != ("camera", "20"):
                continue
            ground = row["ground"]
            if ground == "light":
                row.update(result=result, contrast="failed", note="Lens fades into background")
            row["owner"], row["disposition"] = assignments or ("", "")
            aspects = [row[field] for field in qa.ASPECTS]
            decisions.append(ground + " " + " ".join(aspects))
            offset = 2 if ground == "light" else 4
            parts[offset:offset+2] = [ground + " " + row["result"], row["note"]]
            digest = qa.observation_digest(row["measurement"], "camera", "20", *parts[offset:offset+2],
                                           assignments, aspects)
            marker = f"<!-- inspected camera 20 {ground} "
            lines[next(i for i, line in enumerate(lines) if line.startswith(marker))] = marker + digest + " -->"
        lines[index] = " | ".join(parts + assignments + decisions)
        (folder / "system-24.md").write_text("\n".join(lines))
        with (folder / record).open("w") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        if result == "pass":
            with pytest.raises(ValueError, match="contradictory visual observations: camera 20 px light"):
                qa.main()
        else:
            qa.main()
            assert "Pending repair: camera 20 px on light" in capsys.readouterr().out
            monkeypatch.setattr(sys, "argv", [*sys.argv, "--release"])
            with pytest.raises(ValueError, match="unresolved icon repairs"):
                qa.main()


def revise_camera(tmp_path, monkeypatch, size, note=None, clipping=None):
    """Change the field notes, report and checksum together, preserving measured pixels."""
    import csv
    folder = REPO / "docs/quality"
    record = "system-24-inspections.csv"
    with (folder / record).open() as source:
        rows = list(csv.DictReader(source))
    target = tmp_path / "docs/quality"
    target.mkdir(parents=True)
    data = (folder / "system-24.csv").read_bytes()
    lines = (folder / "system-24.md").read_text().splitlines()
    row = next(r for r in rows if (r["name"], r["size"], r["ground"]) == ("camera", size, "light"))
    if note is not None:
        row["note"] = note
    if clipping is not None:
        row["clipping"] = clipping
    with (target / record).open("w") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    aspects = [row[key] for key in qa.ASPECTS]
    digest = qa.observation_digest(row["measurement"], "camera", size, "light pass", row["note"], [], aspects)
    for i, line in enumerate(lines):
        if line.startswith(f"- camera | {size} px |"):
            parts = line.split(" | ")
            parts[3], parts[-2] = row["note"], "light " + " ".join(aspects)
            lines[i] = " | ".join(parts)
        if line.startswith(f"<!-- inspected camera {size} light "):
            lines[i] = f"<!-- inspected camera {size} light {digest} -->"
    monkeypatch.setattr(qa, "ROOT", tmp_path)
    qa.verify(qa.inventory(REPO, "system-24"), data, data, "\n".join(lines), (20, 24))


@pytest.mark.parametrize("size,clipping", [("20", "inside"), ("24", "edge-contained")])
def test_observations_match_measured_clearance(tmp_path, monkeypatch, size, clipping):
    with pytest.raises(ValueError, match=f"clearance.*camera {size} px light"):
        revise_camera(tmp_path, monkeypatch, size, clipping=clipping)


def save_strip_inspection(folder, digest, lines):
    records = ["name,ground,digest"]
    for line in lines:
        name, ground = line[2:].split(" | ")[:2]
        key = hashlib.sha256((digest + "\n" + line).encode()).hexdigest()
        records.append(f"{name},{ground},{key}")
    (folder / "system-main-inspections.csv").write_text("\n".join(records) + "\n")


def test_main_reports_require_both_complete_strips(tmp_path, monkeypatch):
    sizes = (32, 48, 64, 72, 96, 128, 256)
    assert qa.FAMILIES["system-main"] == sizes
    verdicts = ", ".join(f"{s} pass ok" for s in sizes)
    header = f"Measurement SHA-256 `{hashlib.sha256(b'fresh').hexdigest()}`\n"
    light = f"- camera | light | {verdicts} | Blue lens separates from rim"
    dark = f"- camera | dark | {verdicts} | Silver rim defines body"
    folder = tmp_path / "docs/quality"
    folder.mkdir(parents=True)
    monkeypatch.setattr(qa, "ROOT", tmp_path)
    save_strip_inspection(folder, hashlib.sha256(b"fresh").hexdigest(), [light, dark])
    for broken in [light, light + "\n" + light, light + "\n" + dark.replace("72 pass ok, ", ""),
                   light + "\n" + dark.replace("48 pass", "48 unchecked"),
                   light + "\n" + dark.split("Silver")[0]]:
        with pytest.raises(ValueError, match="observations"):
            qa.verify(["camera"], b"fresh", b"fresh", header + broken, sizes)
    report = header + light + "\n" + dark
    assert qa.verify(["camera"], b"fresh", b"fresh", report, sizes) == []
    with pytest.raises(ValueError, match="measurements"):
        qa.verify(["camera"], b"fresh", b"old", report, sizes)


@pytest.mark.parametrize("size", [32, 48, 64, 72, 96, 128, 256])
def test_stale_main_png_with_matching_fingerprint(tmp_path, size):
    directory = tmp_path / "icons/color" / str(size)
    directory.mkdir(parents=True)
    (tmp_path / "icons/src").symlink_to(REPO / "icons/src")
    image = directory / "camera.png"
    shutil.copyfile(REPO / f"icons/color/{size}/computer.png", image)
    digests = qa.hashes(REPO)
    digests[f"{size}/camera.png"] = hashlib.sha256(image.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="stale pixels"):
        qa.measure(tmp_path, "camera", size, digests, "src")


@pytest.mark.parametrize("name,x,y", [
    ("computer_management", 20, 29), ("system_information", 20, 29),
    ("settings_system", 24, 34), ("device_manager", 18, 26),
    ("settings_personalization", 23.257 - 3 * .898, 24 + 7 * .898),
    ("network", 24, 24.953 + .6 * .9612), ("network_computer", 24, 28),
    ("computer_management", 20, 33), ("system_information", 20, 33),
    ("settings_system", 24, 38.5), ("device_manager", 18, 30),
    ("settings_personalization", 23.257 - 3 * .898, 24 + 11.5 * .898),
    ("network", 24, 24.953 + 4.2 * .9612), ("network_computer", 24, 31.6),
    ("store", 17, 16), ("store", 31, 16),
])
def test_opaque_joins(name, x, y):
    for size in qa.FAMILIES["system-main"]:
        image = qa.Image.open(REPO / f"icons/color/{size}/{name}.png").convert("RGBA")
        assert image.getpixel((int(x*size/48), int(y*size/48)))[3] == 255, (name, size)


def test_registry_cube_faces_meet():
    # Probe each three-face junction inside the cube, away from the gaps between cubes.
    from tools.palette import resolve
    tree = qa.ElementTree.fromstring(resolve((REPO / "icons/src/registry_editor.svg").read_bytes()))
    tops = tree.findall(".//{*}polygon[@fill='url(#registry_editor-rfl0)']")
    assert len(tops) == 26
    for size in (96, 128, 256):
        image = qa.Image.open(REPO / f"icons/color/{size}/registry_editor.png")
        for top in tops:
            x, y = map(float, top.get("points").split()[2].split(","))
            point = tuple(int((offset + (axis - 24)*.99)*size/48) for offset, axis in [(22.715,x), (24,y)])
            assert image.getpixel(point)[3] == 255, (size, point)


@pytest.mark.parametrize("pair", [("folder_closed", "folder_open"), ("recycle_bin_empty", "recycle_bin_full")])
def test_swapped_state_names(pair):
    for size in qa.FAMILIES["system-main"]:
        images = {name: qa.Image.open(REPO / f"icons/color/{size}/{name}.png") for name in pair}
        for name in pair:
            qa.check_identity(name, images[name])
            with pytest.raises(ValueError, match=name):
                qa.check_identity(name, images[pair[1-pair.index(name)]])


def test_native_layout(tmp_path):
    sizes = qa.FAMILIES["system-main"]
    names = qa.inventory(REPO, "system-main")
    images = {(name, size): qa.Image.new("RGBA", (size, size), (i, j, 120, 255))
              for i, name in enumerate(names) for j, size in enumerate(sizes)}
    qa.sheets(tmp_path, names, images, sizes)
    assert len(list(tmp_path.glob("*.png"))) == 44
    for ground in qa.GROUNDS:
        for i, name in enumerate(names):
            with qa.Image.open(tmp_path / f"{ground}-{i//4+1:02}.png") as page:
                y = i % 4 * 264
                assert len(page.crop((12, y, 200, y+28)).getcolors()) > 1
                x = 12
                for size in sizes:
                    top = y + (264-size)//2
                    assert page.crop((x, top, x+size, top+size)).tobytes() == images[name, size].convert("RGB").tobytes()
                    x += size + 12


def test_main_cli_failed_aspect(tmp_path, monkeypatch, capsys):
    import sys
    folder = tmp_path / "docs/quality"
    folder.mkdir(parents=True)
    names = ["recycle_bin_empty", "recycle_bin_full", "camera"]
    monkeypatch.setattr(qa, "ROOT", tmp_path)
    monkeypatch.setattr(qa, "inventory", lambda *_: names)
    hashes = qa.hashes(REPO)
    monkeypatch.setattr(qa, "hashes", lambda *_: hashes)
    measure = qa.measure
    monkeypatch.setattr(qa, "measure", lambda root, *args: measure(REPO, *args))
    monkeypatch.setattr(sys, "argv", ["icon_quality.py", "system-main"])
    qa.main()
    sys.argv.append("--check")
    digest = hashlib.sha256((folder / "system-main.csv").read_bytes()).hexdigest()
    report = folder / "system-main.md"
    results = ", ".join(f"{s} pass ok" for s in qa.FAMILIES["system-main"])
    lines = [f"Measurement SHA-256 `{digest}`"]
    for name in names:
        for ground in qa.GROUNDS:
            lines.append(f"- {name} | {ground} | {results} | Clear outer rim")
    lines[-1] = lines[-1].replace("72 pass ok", "72 pass seams").replace("Clear outer rim", "Broken rim at 72")
    save_strip_inspection(folder, digest, lines[1:])
    report.write_text("\n".join(lines))
    with pytest.raises(ValueError, match="camera 72 px dark"):
        qa.main()
    lines[-1] = lines[-1].replace("72 pass", "72 pending")
    save_strip_inspection(folder, digest, lines[1:])
    report.write_text("\n".join(lines))
    with pytest.raises(ValueError, match="unassigned"):
        qa.main()
    lines[-1] += " | owner impossible/main | disposition D03 T01 §2 reconcile rim"
    save_strip_inspection(folder, digest, lines[1:])
    report.write_text("\n".join(lines))
    qa.main()
    assert "Pending repair: camera 72 px on dark" in capsys.readouterr().out


@pytest.mark.parametrize("name", ["start", "computer", "resource_monitor", "drive_removable"])
def test_no_background_through_solid_material(name):
    for size in qa.SIZES:
        _, image = qa.measure(REPO, name, size, qa.hashes(REPO), "src")
        alpha = image.getchannel("A")
        if name == "start":
            assert alpha.getpixel((size//2, size//2)) == 0
        for x in range(1, size-1):
            # Smaller stands leave intentional air between bezel and foot on both sides.
            if name in ("computer", "resource_monitor") and size <= 24 and abs(x + .5 - size/2) > size/24:
                continue
            for y in range(1, size-1):
                for dx, dy in [(1, 0), (0, 1)]:
                    if alpha.getpixel((x-dx, y-dy)) == alpha.getpixel((x+dx, y+dy)) == 255:
                        assert alpha.getpixel((x, y)) == 255, (name, size, x, y)


@pytest.mark.parametrize("name", ["empty", "full"])
def test_glass_outline_continuous(name):
    image = qa.Image.open(REPO / f"icons/color/256/recycle_bin_{name}.png")
    for x in (71, 184):
        assert max(image.getpixel((x, y))[0] for y in range(216, 220)) < 155


def test_full_rim_uses_one_gradient():
    image = qa.Image.open(REPO / "icons/color/256/recycle_bin_full.png")
    for x in (44, 211):
        assert all(image.getpixel((x, y))[3] == 255 for y in range(64, 68))
        assert abs(image.getpixel((x, 65))[0] - image.getpixel((x, 67))[0]) < 15


def caption_letters(image, size):
    """The dark runs of the CC badge in the upper half of the letters, in their middle row and in the lower half."""
    left, right, top, bottom = (round(v * size / 48) for v in (21, 40, 18.8, 29.2))
    middle = size // 2

    def runs(rows):
        dark = "".join("#" if min(image.getpixel((x, y)) for y in rows) < 126 else " " for x in range(left, right))
        return [run.span() for run in re.finditer("#+", dark)]
    return runs(range(top, middle)), runs([middle]), runs(range(middle + 1, bottom))


def two_open_letters(image, size):
    """Two letters with a clear gap: a stem at the left, and an arm to the right of it both above and below."""
    upper, stems, lower = caption_letters(image, size)
    return len(upper) == len(stems) == len(lower) == 2 and all(
        abs(stem[0] - arm[0]) <= size / 32 and 2 * (stem[1] - stem[0]) <= arm[1] - arm[0]
        for arms in (upper, lower) for stem, arm in zip(stems, arms))


@pytest.mark.parametrize("n", qa.FAMILIES["system-main"])
def test_main_caption_separate(n):
    image = qa.Image.open(REPO / f"icons/color/{n}/live_captions.png").convert("L")
    assert two_open_letters(image, n), caption_letters(image, n)
    closed = image.copy()
    closed.paste(0, tuple(round(v * n / 48) for v in (22, 23, 30, 25)))
    assert not two_open_letters(closed, n)
    joined = image.copy()
    joined.paste(0, tuple(round(v * n / 48) for v in (22, 27, 39, 29)))
    assert not two_open_letters(joined, n)
    box = tuple(round(v * n / 48) for v in (21, 18.8, 40, 29.2))
    mirrored = image.copy()
    mirrored.paste(image.crop(box).transpose(qa.Image.Transpose.FLIP_LEFT_RIGHT), box)
    assert not two_open_letters(mirrored, n)
    left, top, right, bottom = box
    stems = image.crop((left, n // 2, right, n // 2 + 1))
    for rows in (range(top, n // 2), range(n // 2 + 1, bottom)):
        armless = image.copy()
        for y in rows:
            armless.paste(stems, (left, y))
        assert not two_open_letters(armless, n)


def test_replaced_main_observation():
    path = REPO / "docs/quality/system-main.csv"
    data = path.read_bytes()
    report = path.with_suffix(".md").read_text()
    previous = "Two open Cs fit tightly against the right of the yellow plate"
    changed = report.replace("Two open Cs on a wide yellow badge", previous)
    assert changed != report
    with pytest.raises(ValueError, match="live_captions light"):
        qa.verify(qa.inventory(REPO, "system-main"), data, data, changed, qa.FAMILIES["system-main"])


def test_the_restore_badge_keeps_its_place_inside_the_canvas():
    from PIL import Image
    from gitfixtures import run_tree

    def pixels(data):
        with Image.open(data) as image:
            return {(x, y): image.convert("RGBA").getpixel((x, y)) for x in range(16) for y in range(16)}

    path = "icons/color/16/file_recovery.png"
    # The badge of the drawing before the glass bin came. Only the edge of the canvas may cut it.
    before = pixels(io.BytesIO(run_tree(["git", "show", f"d4df0c4:{path}"], cwd=REPO, text=False)[1]))
    now = pixels(REPO / path)
    green = {at for at, (r, g, b, _) in before.items() if g > max(r, b) + 40}
    assert len(green) == 26 and green == {at for at, (r, g, b, _) in now.items() if g > max(r, b) + 40}
    assert max(abs(a - b) for at in green for a, b in zip(before[at], now[at])) <= 5
    assert not any(alpha for (x, y), (*_, alpha) in now.items() if 15 in (x, y))
    # Its outline is the old circle, centre 34.5 and the same radius, and leaves it only on the straight cut at 45.
    source = (REPO / "icons/src/file_recovery.16.svg").read_text()
    for radius, stop in ((12.6, "g2"), (10.8, "g3")):
        path = re.search(rf'd="([^"]+)" fill="url\(#file_recovery-16-{stop}\)"', source)[1]
        ends = []
        for step in re.findall("[MAH][^MAHZ]+", path):
            numbers = [float(number) for number in step[1:].split()]
            assert step[0] != "A" or numbers[:2] == [radius, radius]
            ends.append((numbers[0], ends[-1][1]) if step[0] == "H" else tuple(numbers[-2:]))
        assert len(ends) == 4 and all(45 in at and abs(math.dist(at, (34.5, 34.5)) - radius) < 0.01 for at in ends)
