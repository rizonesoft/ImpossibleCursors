"""Reversal and integration checks for the named-paint sources."""

import io
import json
import os
import shutil
import sys
import tarfile
import xml.etree.ElementTree as ET

import pytest
from gitfixtures import GIT_ENV, REPO, run_tree

from tools import palette as pal

SAMPLE = b"""<svg xmlns='http://www.w3.org/2000/svg'>\r
<!-- fill="#FFFFFF" --><g id="#FFFFFF" fill='none' stroke="url(#FFFFFF)">
<path fill = '#FFFFFF' opacity=".8" stroke="#40DAF2" stop-color="#FFFFFF" flood-color="#FFFFFF"/>
</g></svg>"""
NAMED = (
    SAMPLE.replace(b"'#FFFFFF'", b"'palette:paper.white'")
    .replace(b'"#40DAF2"', b'"palette:terminal.prompt"')
    .replace(b'color="#FFFFFF"', b'color="palette:paper.white"')
)


def cli(*args):
    return run_tree([sys.executable, "tools/palette.py", *args], cwd=REPO, text=False)


def test_commands(tmp_path):
    # Keep the real CLI and its palette lookup, with distinct values for all three themes.
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in ("palette.py", "os_probe.py"):
        shutil.copyfile(REPO / "tools" / name, tools / name)
    record = pal.read()
    record["roles"]["paper.white"].update(dark="#123456", contrast="#FEDCBA")
    record["roles"]["terminal.prompt"].update(dark="#003355", contrast="#00FFFF")
    (tmp_path / "palette.json").write_text(json.dumps(record))

    def command(*args):
        return run_tree(
            [sys.executable, tools / "palette.py", *args], cwd=tmp_path, text=False
        )

    path = tmp_path / "drawing.svg"
    path.write_bytes(SAMPLE)
    code, out, err = command("migrate", path)
    assert code == 0 and not out and path.read_bytes() == NAMED, err
    dark = NAMED.replace(b"palette:paper.white", b"#123456").replace(
        b"palette:terminal.prompt", b"#003355"
    )
    contrast = NAMED.replace(b"palette:paper.white", b"#FEDCBA").replace(
        b"palette:terminal.prompt", b"#00FFFF"
    )
    for theme, expected in [
        ("light", SAMPLE),
        ("dark", dark),
        ("contrast", contrast),
    ]:
        target = tmp_path / "export.svg"
        code, out, err = command("resolve", "--theme", theme, path)
        assert code == 0 and out == expected, err
        code, out, err = command("resolve", path, "--theme", theme, "--out", target)
        assert code == 0 and not out and target.read_bytes() == expected, err
    assert command("resolve", path, "--theme", "absent")[0]
    assert pal.resolve(NAMED, "dark", record["roles"]) == dark


@pytest.mark.parametrize(
    "action,data",
    [
        ("migrate", SAMPLE.replace(b"#40DAF2", b"#012345")),
        ("resolve", NAMED.replace(b"terminal.prompt", b"absent.role")),
        ("migrate", (REPO / "icons/src/recycle_bin_full.svg").read_bytes()),
    ],
    ids=["unknown", "missing", "generated"],
)
def test_refusal(tmp_path, action, data):
    path = tmp_path / "bad.svg"
    path.write_bytes(data)
    target = tmp_path / "out.svg"
    target.write_bytes(b"old")
    code, out, err = cli(
        action,
        path,
        "--out",
        target,
        *(["--theme", "light"] if action == "resolve" else []),
    )
    assert code and not out and os.fsencode(path) in err and b"Traceback" not in err
    assert path.read_bytes() == data and target.read_bytes() == b"old"


def test_failed_replace(tmp_path, monkeypatch):
    target = tmp_path / "out.svg"
    target.write_bytes(b"old")

    def fail(*args):
        raise OSError("write failure")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError, match="write failure"):
        pal.save(target, SAMPLE)
    assert target.read_bytes() == b"old" and list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize("action", ["migrate", "resolve"])
def test_command_failed_replace(action, tmp_path, monkeypatch, capsys):
    path = tmp_path / "drawing.svg"
    path.write_bytes(SAMPLE if action == "migrate" else NAMED)
    argv = ["palette.py", action, str(path)]
    if action == "resolve":
        target = tmp_path / "out.svg"
        target.write_bytes(b"previous")
        argv.extend(["--theme", "contrast", "--out", str(target)])
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}

    def fail(*args):
        raise OSError("replacement refused")

    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(SystemExit) as exc:
        pal.main()
    assert str(path) in str(exc.value.code) and "replacement refused" in str(
        exc.value.code
    )
    assert not capsys.readouterr().out
    assert before == {p: p.read_bytes() for p in tmp_path.iterdir()}


MIGRATION = "39fc5f3aace3738e623c47dbf0f74093271696ed"


CANDIDATES = [MIGRATION]
if "BRAND_MIGRATION_CANDIDATE" in os.environ:
    CANDIDATES.append(os.environ["BRAND_MIGRATION_CANDIDATE"])


def snapshot(commit):
    code, data, err = run_tree(
        [
            "git",
            "--no-replace-objects",
            "archive",
            "--format=tar",
            commit,
            *(["palette.json"] if commit != pal.SEED else []),
            "icons/color/SOURCES.sha256",
            "icons/src",
            "identity/logo.svg",
            "identity/shortcuts",
        ],
        cwd=REPO,
        text=False,
    )
    assert code == 0, err
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        return {m.name: archive.extractfile(m).read() for m in archive if m.isfile()}


@pytest.mark.parametrize("candidate", CANDIDATES)
def test_reversal(candidate):
    before, after = snapshot(pal.SEED), snapshot(candidate)
    roles = json.loads(after.pop("palette.json"))["roles"]
    by_light = {v["light"]: "palette:" + k for k, v in roles.items()}
    assert before.keys() == after.keys()
    count = 0
    for name, original in before.items():
        if not name.endswith(".svg"):
            continue
        current = after[name]
        if name == "icons/src/recycle_bin_full.svg":
            assert current == original and b"Generated by" in current.splitlines()[1]
            continue
        count += 1
        for a, b in zip(
            ET.fromstring(original).iter(),
            ET.fromstring(current).iter(),
            strict=True,
        ):
            assert b.attrib == {
                k: " ".join(by_light.get(part, part) for part in v.split(" "))
                if k in {"fill", "stroke", "stop-color", "flood-color"}
                else v
                for k, v in a.attrib.items()
            }, name
        assert pal.resolve(current, "light", roles) == original, name
        assert pal.migrate(original, roles) == current
    assert count == 267


@pytest.mark.parametrize("role", ["terminal.prompt", "boot.tcg.fill"])
def test_staged_roles(tmp_path, role):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | GIT_ENV

    def git(*args):
        code, out, err = run_tree(["git", *args], cwd=tmp_path, env=env)
        assert not code, err
        return out

    git("init", "-q")
    (tmp_path / "icons/src").mkdir(parents=True)
    (tmp_path / "icons/apps").mkdir()
    record = pal.read()
    path = tmp_path / "palette.json"
    path.write_text(json.dumps(record))
    for suffix in ("", ".16", ".24"):
        name = "terminal" + suffix + ".svg"
        (tmp_path / "icons/src" / name).write_bytes(
            (REPO / "icons/src" / name).read_bytes()
        )
    boot = "identity/shortcuts/boot-tcg.svg"
    (tmp_path / boot).parent.mkdir(parents=True)
    (tmp_path / boot).write_bytes((REPO / boot).read_bytes())
    git("add", ".")
    git("commit", "-qm", "seed")
    original = path.read_bytes()
    del record["roles"][role]
    path.write_text(json.dumps(record))
    git("add", "palette.json")
    path.write_bytes(original)

    def check():
        code, out, err = run_tree(
            [
                sys.executable,
                REPO / "tools/check_icons.py",
                "--staged",
                "--root",
                tmp_path,
            ],
            cwd=tmp_path,
            env=env,
        )
        assert code and role in out + err and "Traceback" not in err

    check()
    git("add", "palette.json")
    svg = tmp_path / (boot if role.startswith("boot") else "icons/src/terminal.svg")
    svg.write_bytes(svg.read_bytes().replace(role.encode(), (role + "2").encode()))
    git("add", svg)
    record["roles"][role + "2"] = pal.read()["roles"][role]
    path.write_text(json.dumps(record))
    check()


@pytest.mark.parametrize("candidate", CANDIDATES)
def test_render_bytes_and_fingerprints(candidate):
    import hashlib

    code, changes, err = run_tree(
        [
            "git",
            "--no-replace-objects",
            "diff",
            "--name-only",
            pal.SEED,
            candidate,
            "--",
            "icons/color/*.png",
            "identity/*.png",
            "identity/shortcuts/*.ico",
        ],
        cwd=REPO,
    )
    assert code == 0 and not changes, (changes, err)
    entries = snapshot(candidate)
    hashes = dict(
        line.split("  ")[::-1]
        for line in entries["icons/color/SOURCES.sha256"].decode().splitlines()
    )
    for key, data in entries.items():
        if key.startswith("icons/src/"):
            assert (
                hashlib.sha256(data).hexdigest() == hashes[key.removeprefix("icons/")]
            ), key


def test_live_fingerprints():
    import hashlib

    hashes = dict(
        line.split("  ")[::-1]
        for line in (REPO / "icons/color/SOURCES.sha256").read_text().splitlines()
    )
    for path in (REPO / "icons/src").glob("*.svg"):
        assert (
            hashlib.sha256(path.read_bytes()).hexdigest() == hashes["src/" + path.name]
        )


def test_render_named_paint():
    from check_icons import render

    source = '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"><rect width="1" height="1" fill="palette:terminal.prompt"/></svg>'
    assert b"".join(render(source, 1)) == bytes.fromhex("40DAF2FF")


def test_resolve_with_unknown_name_writes_nothing(tmp_path):
    path = tmp_path / "broken.svg"
    path.write_bytes(NAMED.replace(b"terminal.prompt", b"missing.name"))
    code, out, err = cli("resolve", path, "--theme", "dark")
    assert code and not out and b"missing.name" in err


def test_wrong_root(tmp_path):
    path = tmp_path / "input.svg"
    data = b'<document fill="#FFFFFF"/>'
    path.write_bytes(data)
    code, out, err = cli("migrate", path)
    assert code and not out and path.read_bytes() == data and b"SVG" in err


def test_invalid_role_cannot_break_xml():
    with pytest.raises(ValueError, match="role"):
        pal.migrate(b'<svg fill="#FFFFFF"/>', {'paper"&.white': {"light": "#FFFFFF"}})


@pytest.mark.parametrize("value", ["#012345", "url(#x) #012345"])
def test_unmapped_literal(value):
    with pytest.raises(ValueError, match="paint"):
        pal.resolve(f'<svg fill="{value}"/>'.encode(), "contrast")


def test_package(tmp_path):
    svg = tmp_path / "icons/src"
    svg.mkdir(parents=True)
    for path in (REPO / "icons/src").glob("terminal*.svg"):
        (svg / path.name).write_bytes(path.read_bytes())
    (tmp_path / "palette.json").write_bytes((REPO / "palette.json").read_bytes())
    code, out, err = run_tree(
        [sys.executable, "-m", "tools.check_icons", "--root", tmp_path], cwd=REPO
    )
    assert code == 0, (out, err)


def test_live_source_roundtrip():
    roles = pal.read()["roles"]
    for path in [
        *(REPO / "icons/src").glob("*.svg"),
        REPO / "identity/logo.svg",
        *(REPO / "identity/shortcuts").glob("*.svg"),
    ]:
        data = path.read_bytes()
        light = pal.resolve(data, "light", roles, source=path)
        if b"Generated by" not in data.partition(b"\n")[2].partition(b"\n")[0]:
            assert pal.migrate(light, roles) == data, path
        for theme in ("dark", "contrast"):
            ET.fromstring(pal.resolve(data, theme, roles, source=path))


def test_editor_colors(tmp_path):
    path = tmp_path / "mixed.svg"
    path.write_bytes(b'<svg fill="  #40daF2 " stroke="url(#id)   #ffffff  "/>')
    code, out, err = cli("migrate", path)
    assert code == 0 and not out, err
    assert (
        path.read_bytes()
        == b'<svg fill="  palette:terminal.prompt " stroke="url(#id)   palette:paper.white  "/>'
    )
    assert cli("resolve", path, "--theme", "light")[:2] == (
        0,
        b'<svg fill="  #40DAF2 " stroke="url(#id)   #FFFFFF  "/>',
    )


def test_closed_stdout(tmp_path, monkeypatch):
    path = tmp_path / "art.svg"
    path.write_bytes(NAMED)

    class Broken:
        def write(self, _):
            raise BrokenPipeError("reader closed")

    from types import SimpleNamespace

    monkeypatch.setattr(sys, "stdout", SimpleNamespace(buffer=Broken()))
    monkeypatch.setattr(
        sys, "argv", ["palette.py", "resolve", str(path), "--theme", "light"]
    )
    with pytest.raises(SystemExit, match="reader closed"):
        pal.main()


def test_every_role(tmp_path):
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in ("palette.py", "os_probe.py"):
        shutil.copyfile(REPO / "tools" / name, tools / name)
    record = pal.read()
    themes = ["light", "dark", "contrast"]
    roles = record["roles"]
    for i, entry in enumerate(roles.values()):
        for j, theme in enumerate(themes):
            entry[theme] = f"#{3 * i + j:06X}"
    (tmp_path / "palette.json").write_text(json.dumps(record))
    path = tmp_path / "roles.svg"

    def drawing(colors):
        return (
            "<svg>" + "".join(f'<path fill="{color}"/>' for color in colors) + "</svg>"
        ).encode()

    path.write_bytes(drawing("palette:" + key for key in roles))
    for theme in themes:
        code, out, err = run_tree(
            [sys.executable, tools / "palette.py", "resolve", path, "--theme", theme],
            cwd=tmp_path,
            text=False,
        )
        assert code == 0 and out == drawing(entry[theme] for entry in roles.values()), (
            err
        )


def test_undeclared_prefix():
    with pytest.raises(ValueError, match="prefix"):
        pal.resolve(b'<svg><q:path fill="palette:paper.white"/></svg>')


def test_editor_comment_does_not_allow_literals():
    with pytest.raises(ValueError, match="paint"):
        pal.resolve(
            b'<svg>\n<!-- Generated by editor -->\n<path fill="#FFFFFF"/></svg>'
        )


@pytest.mark.parametrize("action", ["migrate", "resolve"])
def test_protect_generated_destination(tmp_path, action):
    target = tmp_path / "full.svg"
    original = (REPO / "icons/src/recycle_bin_full.svg").read_bytes()
    target.write_bytes(original)
    source = tmp_path / "drawing.svg"
    source.write_bytes(SAMPLE if action == "migrate" else NAMED)
    code, out, err = cli(
        action,
        source,
        "--out",
        target,
        *(["--theme", "light"] if action == "resolve" else []),
    )
    assert code and not out and b"generator" in err and target.read_bytes() == original


def test_staged_literal_logo(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | GIT_ENV
    logo = tmp_path / "identity/logo.svg"
    logo.parent.mkdir()
    logo.write_bytes(pal.resolve((REPO / "identity/logo.svg").read_bytes()))
    (tmp_path / "palette.json").write_bytes((REPO / "palette.json").read_bytes())
    for args in [("init", "-q"), ("add", ".")]:
        assert not run_tree(["git", *args], cwd=tmp_path, env=env)[0]
    code, out, err = run_tree(
        [sys.executable, REPO / "tools/check_icons.py", "--root", tmp_path, "--staged"],
        cwd=tmp_path,
        env=env,
    )
    assert code and "identity/logo.svg" in out + err and "unknown paint" in out + err
