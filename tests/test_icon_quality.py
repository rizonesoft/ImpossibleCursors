"""Icon quality checks use real drawings and the shipped export format."""
import hashlib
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
    (tmp_path / f"icons/src/camera.{size}.svg").unlink()
    with pytest.raises(ValueError, match=f"camera.{size}.svg"):
        qa.inventory(tmp_path, f"system-{size}")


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


@pytest.mark.parametrize("changed", [16, 48])
def test_changed_reference_invalidates_record(tmp_path, monkeypatch, changed):
    import sys
    (tmp_path / "docs/quality").mkdir(parents=True)
    monkeypatch.setattr(qa, "ROOT", tmp_path)
    monkeypatch.setattr(qa, "inventory", lambda *_: ["recycle_bin_empty", "recycle_bin_full"])
    monkeypatch.setattr(qa, "hashes", lambda *_: {})
    revisions = {}

    def measure(root, name, size, *args):
        return {"pixels_sha256": name + str(size) + revisions.get(size, "")}, None

    monkeypatch.setattr(qa, "measure", measure)
    monkeypatch.setattr(sys, "argv", ["icon_quality.py", "system-24"])
    qa.main()
    path = tmp_path / "docs/quality/system-24.csv"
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
