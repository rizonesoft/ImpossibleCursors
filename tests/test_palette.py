"""Art palette tests against an independent source inventory and a complete test theme."""

import io
import itertools
import json
import re
import sys
import xml.etree.ElementTree as ET

import pytest
from gitfixtures import REPO, run_tree

from tools import palette as pal


def test_extraction():
    # Read the pinned blobs separately from the extractor's archive.
    code, listing, error = run_tree(
        [
            "git",
            "--no-replace-objects",
            "ls-tree",
            "-r",
            "--name-only",
            pal.SEED,
            "icons/src",
            "identity/shortcuts",
            "identity/logo.svg",
        ],
        cwd=REPO,
    )
    assert code == 0, error
    files = sorted(p for p in listing.splitlines() if p.endswith(".svg"))
    assert len(files) == 268
    expected = {}
    code, output, error = run_tree(
        ["git", "--no-replace-objects", "cat-file", "--batch"],
        cwd=REPO,
        text=False,
        input_data="".join(f"{pal.SEED}:{path}\n" for path in files).encode(),
    )
    assert code == 0, error
    blobs = io.BytesIO(output)
    for path in files:
        _, kind, size = blobs.readline().split()
        assert kind == b"blob"
        svg = blobs.read(int(size))
        assert blobs.read(1) == b"\n"
        for node in ET.fromstring(svg).iter():
            for attr, value in node.attrib.items():
                if value.startswith("url(#") and ") " in value:
                    value = value.split()[-1]
                if re.fullmatch("#[0-9A-F]{6}", value) or attr.endswith("opacity"):
                    expected.setdefault(attr, {}).setdefault(value, set()).add(path)
    expected = {
        a: {v: sorted(paths) for v, paths in values.items()}
        for a, values in expected.items()
    }
    code, out, err = run_tree([sys.executable, "tools/palette.py", "extract"], cwd=REPO)
    assert code == 0, err
    assert json.loads(out) == expected == pal.read()["usage"]
    assert len(pal.read()["roles"]) == 315
    assert set(expected) >= {
        "fill-opacity",
        "stroke-opacity",
        "stop-opacity",
        "opacity",
    }


def test_real_inventory():
    pal.check_inventory(pal.read(), pal.extract(), pal.DOC.read_text())


def test_external_input():
    incomplete = pal.read()
    with pytest.raises(ValueError, match="high-contrast"):
        pal.check_contrast(incomplete["roles"], {}, {})
    roles = {"test.edge": {"contrast": "#010203"}, "test.body": {"contrast": "#AABBCC"}}
    mapping = {"test.edge": "stroke", "test.body": "surface"}
    theme = {"stroke": "#010203", "surface": "#AABBCC"}
    pal.check_contrast(roles, mapping, theme)
    with pytest.raises(ValueError, match="test.edge"):
        pal.check_contrast(
            roles, mapping, {"stroke": theme["surface"], "surface": theme["stroke"]}
        )


@pytest.mark.parametrize(
    "case", ["missing", "extra", "duplicate", "file", "opacity", "dark", "doc", "swap"]
)
def test_reject(case):
    record = pal.read()
    roles = record["roles"]
    guide = pal.DOC.read_text()
    if case == "missing":
        del roles["logo.blue.mid"]
    elif case == "extra":
        roles["unseen.edge"] = {"light": "#010203", "dark": "#010203"}
    elif case == "duplicate":
        roles["other.blue"] = roles["logo.blue.mid"]
    elif case == "file":
        record["usage"]["fill"]["#FFFFFF"].remove("icons/src/folder_closed.svg")
    elif case == "opacity":
        record["usage"]["fill-opacity"]["1.0"].remove(
            "icons/src/folder_documents.24.svg"
        )
    elif case == "dark":
        roles["logo.blue.mid"]["dark"] = "#010203"
    elif case == "doc":
        guide = guide.replace("manila.front.top", "")
    else:
        guide = (
            guide.replace("glass.rim.light", "TEMP")
            .replace("glass.rim.dark", "glass.rim.light")
            .replace("TEMP", "glass.rim.dark")
        )
    with pytest.raises(ValueError):
        pal.check_inventory(record, pal.extract(), guide)


def test_duplicate_keys(tmp_path):
    path = tmp_path / "palette.json"
    path.write_text('{"roles": {}, "roles": {}}')
    with pytest.raises(ValueError, match="duplicate"):
        pal.read(path)


def interim_fixture():
    record = pal.read()
    for name, role in record["roles"].items():
        role["contrast"] = pal.BRAND_CONTRAST[record["contrast_tokens"][name]]
    return record


def test_full_lint_against_fixture(monkeypatch):
    record = interim_fixture()
    roles = record["roles"]
    themes = {"light": {}, "dark": {}}
    original = pal.os_probe.run_git

    def fixture_git(args, cwd, limit):
        if args[0] == "archive":
            return original(args, cwd, limit)
        assert args == ["show", f"origin/main:{pal.OS_TOKENS}"]
        return 0, json.dumps({"color": {"themes": themes}}).encode()

    monkeypatch.setattr(pal, "read", lambda: record)
    monkeypatch.setattr(pal.subprocess, "check_output", lambda *a, **kw: "fixture")
    monkeypatch.setattr(pal.os_probe, "run_git", fixture_git)
    pal.lint()
    assert (
        roles["terminal.prompt"]["contrast"] != roles["terminal.slate.top"]["contrast"]
    )
    themes["high-contrast"] = {}
    with pytest.raises(ValueError, match="high-contrast"):
        pal.lint()
    theme = dict(
        pal.BRAND_CONTRAST,
        accent="#F0FFFF",
        window_bg="#101010",
        text_on_accent="#101010",
    )
    themes["high-contrast"] = theme
    with pytest.raises(ValueError, match="expected the contrast"):
        pal.lint()
    for name, role in roles.items():
        role["contrast"] = theme[record["contrast_tokens"][name]]
    pal.lint()
    a, b = "terminal.prompt", "terminal.slate.top"
    roles[a]["contrast"], roles[b]["contrast"] = (
        roles[b]["contrast"],
        roles[a]["contrast"],
    )
    with pytest.raises(ValueError, match="expected the contrast"):
        pal.lint()
    del themes["high-contrast"]
    del themes["dark"]
    with pytest.raises(ValueError):
        pal.lint()


def test_low_contrast():
    with pytest.raises(ValueError, match="ratio"):
        pal.check_ratios(dict(pal.BRAND_CONTRAST, accent="#333333"))


def test_numbered_shades_run_from_light_to_dark():
    def luminance(hex_color):
        rgb = [channel / 255 for channel in bytes.fromhex(hex_color[1:])]
        linear = [
            c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb
        ]
        return sum(w * c for w, c in zip((0.2126, 0.7152, 0.0722), linear))

    roles = pal.read()["roles"]
    for family in ("neutral", "blue", "paper.facet"):
        shades = sorted(
            (int(n), luminance(entry["light"]))
            for name, entry in roles.items()
            for prefix, _, n in [name.rpartition(".")]
            if prefix == family and n.isdigit()
        )
        assert shades and all(
            a >= b for (_, a), (_, b) in itertools.pairwise(shades)
        ), family


def test_invalid_theme_and_roles():
    record = pal.read()
    with pytest.raises(ValueError, match="roles"):
        pal.check_inventory({**record, "roles": []}, pal.extract(), pal.DOC.read_text())
    for value in (None, "broken"):
        with pytest.raises(ValueError, match="focus_outer"):
            pal.check_contrast(
                record["roles"],
                record["contrast_tokens"],
                {**pal.BRAND_CONTRAST, "focus_outer": value},
            )


def test_os_case():
    record = interim_fixture()
    pal.check_contrast(
        record["roles"],
        record["contrast_tokens"],
        {**pal.BRAND_CONTRAST, "accent": "#00ffff"},
    )


def test_role_pairs():
    record = pal.read()
    roles = record["roles"]
    pal.check_art_pairs(roles)
    for stop in ("pdf.red.light", "pdf.red.dark"):
        original = roles[stop]["contrast"]
        roles[stop]["contrast"] = roles["paper.white"]["contrast"]
        with pytest.raises(ValueError, match=stop):
            pal.check_art_pairs(roles)
        roles[stop]["contrast"] = original
    roles["terminal.prompt"]["contrast"] = roles["terminal.slate.top"]["contrast"]
    record["contrast_tokens"]["terminal.prompt"] = record["contrast_tokens"][
        "terminal.slate.top"
    ]
    with pytest.raises(ValueError, match="terminal.prompt"):
        pal.check_art_pairs(roles)


def test_locator_failure(monkeypatch):
    def missing(*args, **kwargs):
        raise pal.subprocess.CalledProcessError(
            1, "locate", output="OS sibling unavailable"
        )

    monkeypatch.setattr(pal.subprocess, "check_output", missing)
    with pytest.raises(ValueError, match="OS sibling unavailable"):
        pal.lint()
