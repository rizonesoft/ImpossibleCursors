"""tools/os_probe.py against throwaway repositories laid out like this machine: the OS outside the sibling folder,
other checkouts beside this repository, and HEAD, working trees and origin/main that disagree."""
import json
import os
import shutil
import sys
import signal
import time
from pathlib import Path

import pytest
from gitfixtures import (
    GIT_ENV,
    PROBE,
    REPO,
    clone,
    commit_files,
    git,
    make_remote,
    run_probe,
    run_tree,
)

# locate

def test_locate_discovers_the_os_two_levels_up(world):
    assert run_probe(world["brand"], "locate") == (0, str(world["os"]))


def test_locate_configured_path_wins_over_discovery(world):
    other = clone(world["os_bare"], world["tmp"] / "hidden" / "deep" / "os2")
    (world["brand"] / ".conclave").mkdir()
    (world["brand"] / ".conclave" / "local.toml").write_text(f'[paths]\nimpossible_os = "{other}"\n')
    assert run_probe(world["brand"], "locate") == (0, str(other))
    (world["brand"] / ".conclave" / "local.toml").write_text("[paths]\n")
    assert run_probe(world["brand"], "locate") == (0, str(world["os"]))


@pytest.mark.parametrize("text, expected", [
    ("[paths\n", "invalid .conclave/local.toml"),
    ('[paths]\nimpossible_os = "/no/such/place"\n', "is not a git checkout"),
    ("[paths]\nimpossible_os = 3\n", "is not a string"),
])
def test_locate_refuses_bad_settings(world, text, expected):
    (world["brand"] / ".conclave").mkdir()
    (world["brand"] / ".conclave" / "local.toml").write_text(text)
    code, out = run_probe(world["brand"], "locate")
    assert code == 1 and expected in out


ORIGIN_FORMS = {
    "plain": "url = {url}",
    "quoted with a comment": 'url = "{url}" ; the OS',
    "continued inside quotes": 'url = "{a}\\\n{b}" # the OS',
    "a comment ending in a backslash before the section": None,
    "escaped characters": 'url = "{url}" # a \\"comment\\"',
}


@pytest.mark.parametrize("form", sorted(ORIGIN_FORMS))
def test_locate_reads_every_origin_form_as_git_does(world, form):
    """The class: whatever git config syntax names the origin, the probe sees exactly what git sees."""
    config = world["os"] / ".git" / "config"
    url = git(world["os"], "config", "--get", "remote.origin.url").strip()
    text = config.read_text()
    if ORIGIN_FORMS[form] is None:
        text = text.replace('[remote "origin"]', '# an old note \\\n[remote "origin"]')
    else:
        line = ORIGIN_FORMS[form].format(url=url, a=url[: len(url) // 2], b=url[len(url) // 2:])
        text = text.replace(f"url = {url}", line)
    config.write_text(text)
    seen_by_git = run_tree(["git", "-C", str(world["os"]), "config", "--local", "--get", "remote.origin.url"],
                           env={**os.environ, **GIT_ENV})
    assert seen_by_git[:2] == (0, url + "\n")  # each fixture is a valid form naming the OS, as git reads it
    assert run_probe(world["brand"], "locate") == (0, str(world["os"]))


def test_locate_refuses_unreadable_settings_and_config(world):
    settings = world["brand"] / ".conclave" / "local.toml"
    settings.parent.mkdir()
    settings.write_text(f'[paths]\nimpossible_os = "{world["os"]}"\n')
    settings.chmod(0)
    try:
        code, out = run_probe(world["brand"], "locate")
    finally:
        settings.chmod(0o644)
    assert code == 1 and "invalid .conclave/local.toml" in out
    config = world["os"] / ".git" / "config"
    config.chmod(0)
    try:
        code, out = run_probe(world["brand"], "locate")
    finally:
        config.chmod(0o644)
    assert code == 1 and "cannot read its git config" in out


def test_a_blocking_read_cannot_hold_the_probe_past_its_deadline(world):
    (world["brand"] / ".conclave").mkdir()
    os.mkfifo(world["brand"] / ".conclave" / "local.toml")  # reading it blocks until a writer comes, which never does
    start = time.monotonic()
    code, out = run_probe(world["brand"], "locate", timeout=20)
    assert code == 1 and "deadline" in out
    assert time.monotonic() - start < 8.6  # the 8-second watchdog plus interpreter start


def test_locate_refuses_a_configured_checkout_of_another_repository(world):
    bare, _ = make_remote(world["tmp"], "someone/other", {})
    other = clone(bare, world["tmp"] / "hidden" / "other")
    (world["brand"] / ".conclave").mkdir()
    (world["brand"] / ".conclave" / "local.toml").write_text(f'[paths]\nimpossible_os = "{other}"\n')
    code, out = run_probe(world["brand"], "locate")
    assert code == 1 and "no origin named rizonesoft/impossible-os" in out


def test_locate_refuses_none_and_two(world, tmp_path):
    shutil.rmtree(world["os"])
    code, out = run_probe(world["brand"], "locate")
    assert code == 1 and "set paths.impossible_os" in out
    clone(world["os_bare"], tmp_path / "projects" / "impossible-os")
    clone(world["os_bare"], tmp_path / "ImpossibleOS" / "os-copy")
    code, out = run_probe(world["brand"], "locate")
    assert code == 1 and "more than one" in out


def test_locate_reads_a_linked_worktree(world, tmp_path):
    shutil.rmtree(world["os"])
    main = clone(world["os_bare"], tmp_path / "hidden" / "x" / "y" / "os-main")
    git(main, "worktree", "add", "-q", "-b", "side", str(tmp_path / "projects" / "impossible-os"))
    assert run_probe(world["brand"], "locate") == (0, str(tmp_path / "projects" / "impossible-os"))


def test_locate_ignores_a_secondary_remote(world, tmp_path):
    shutil.rmtree(world["os"])
    bare, _ = make_remote(tmp_path, "someone/fork", {})
    fork = clone(bare, tmp_path / "projects" / "fork")
    git(fork, "remote", "add", "upstream", str(world["os_bare"]))
    code, out = run_probe(world["brand"], "locate")
    assert code == 1 and "set paths.impossible_os" in out


# contract

def test_contract_reads_origin_main_only(world):
    contract = {"docs/design/brand-contract.json": "{}\n"}
    commit_files(world["os"], contract)  # a local commit on main, and the file in the working tree
    code, out = run_probe(world["brand"], "contract")
    assert code == 1 and "has no docs/design/brand-contract.json" in out
    commit_files(world["os_work"], contract)
    git(world["os_work"], "push", "-q", "origin", "main")
    assert run_probe(world["brand"], "contract")[0] == 1  # remote changed, not fetched yet
    assert run_probe(world["brand"], "fetch")[0] == 0
    code, out = run_probe(world["brand"], "contract")
    assert code == 0 and out.startswith("met:")


def design(world, name, manifest, files=(), commit=True):
    data = {f: "x\n" for f in files}
    data[f"design/{name}.json"] = manifest if isinstance(manifest, str) else json.dumps(manifest)
    if commit:
        commit_files(world["brand"], data)
    else:
        for path, text in data.items():
            (world["brand"] / path).parent.mkdir(parents=True, exist_ok=True)
            (world["brand"] / path).write_text(text)


GOOD = {"set": "apps", "approved": "2026-11-25", "board": "https://claude.ai/artifact/x",
        "files": ["icons/src/app_calc.svg", "icons/src/app_clock.svg"]}


def test_designs_met_when_set_and_files_are_committed(world):
    design(world, "apps", GOOD, GOOD["files"])
    code, out = run_probe(world["brand"], "designs", "apps")
    assert code == 0 and "2 files" in out


@pytest.mark.parametrize("change, expected", [
    ({"set": "system-icons"}, "names set 'system-icons'"),
    ({"approved": ""}, "no approval date"),
    ({"approved": "2026-13-40"}, "no approval date"),
    ({"board": " "}, "names no board"),
    ({"files": []}, "lists no files"),
    ({"files": ["../outside.svg"]}, "not repository-relative"),
    ({"files": ["/abs.svg"]}, "not repository-relative"),
])
def test_designs_refuses_a_bad_manifest(world, change, expected):
    design(world, "apps", {**GOOD, **change}, GOOD["files"])
    code, out = run_probe(world["brand"], "designs", "apps")
    assert code == 1 and expected in out


def test_designs_refuses_missing_malformed_uncommitted_and_folders(world):
    code, out = run_probe(world["brand"], "designs", "apps")
    assert code == 1 and "not committed on HEAD" in out
    design(world, "apps", "{", ())
    assert "not valid JSON" in run_probe(world["brand"], "designs", "apps")[1]
    design(world, "apps", GOOD, GOOD["files"][:1])
    code, out = run_probe(world["brand"], "designs", "apps")
    assert code == 1 and "app_clock.svg" in out
    design(world, "apps", {**GOOD, "files": ["icons/src"]}, GOOD["files"])
    code, out = run_probe(world["brand"], "designs", "apps")
    assert code == 1 and "not committed as files" in out


def test_designs_ignores_the_working_tree(world):
    design(world, "apps", GOOD, GOOD["files"], commit=False)
    assert run_probe(world["brand"], "designs", "apps")[0] == 1


def test_designs_reads_one_commit_even_when_head_moves(world, monkeypatch):
    import os_probe
    design(world, "apps", GOOD, GOOD["files"][:1])  # commit A: approved, one file missing
    real_show = os_probe.show
    moved = []

    def show_then_move(checkout, spec, clock):
        out = real_show(checkout, spec, clock)
        if not moved:
            moved.append(1)  # commit B: the file arrives but approval is withdrawn
            design(world, "apps", {**GOOD, "approved": ""}, GOOD["files"])
        return out

    monkeypatch.setattr(os_probe, "show", show_then_move)
    with pytest.raises(os_probe.NotMet) as caught:
        os_probe.probe_designs(world["brand"], "apps", os_probe.Clock(8))
    assert "app_clock.svg" in str(caught.value)


# deadlines

def fake_git(tmp_path, body):
    bindir = tmp_path / "fakebin"
    bindir.mkdir(exist_ok=True)
    script = bindir / "git"
    script.write_text("#!/bin/sh\n" + body)
    script.chmod(0o755)
    return {"PATH": f"{bindir}:{os.environ['PATH']}"}


def siblings(world, count):
    """Checkouts beside this repository, which the search for the OS reads before it reaches the OS."""
    for i in range(count):
        git(world["brand"].parent, "init", "-q", f"P{i:02d}")


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_a_hanging_git_is_killed_with_its_children(world, tmp_path):
    pidfile = tmp_path / "child.pid"
    env = fake_git(tmp_path, f"sleep 300 &\necho $! > {pidfile}\nsleep 300\n")
    start = time.monotonic()
    code, out = run_probe(world["brand"], "contract", env=env)
    assert code == 1 and "could not be read" in out and "took longer than" in out
    assert time.monotonic() - start < 10
    time.sleep(0.2)
    child = int(pidfile.read_text())
    assert not alive(child)


def test_locate_stops_at_the_deadline(world):
    import os_probe
    with pytest.raises(os_probe.NotMet) as caught:
        os_probe.locate(world["brand"], os_probe.Clock(0))
    assert "deadline" in str(caught.value)


def test_fetch_updates_origin_main_in_a_single_branch_checkout(world, tmp_path):
    git(world["os_work"], "push", "-q", "origin", "main:other")
    shutil.rmtree(world["os"])
    git(tmp_path / "projects", "clone", "-q", "--single-branch", "--branch", "other", str(world["os_bare"]),
        str(world["os"]))
    commit_files(world["os_work"], {"docs/design/brand-contract.json": "{}\n"})
    git(world["os_work"], "push", "-q", "origin", "main")
    assert run_probe(world["brand"], "contract")[0] == 1
    assert run_probe(world["brand"], "fetch")[0] == 0
    assert run_probe(world["brand"], "contract")[0] == 0


def test_the_watchdog_kills_a_git_still_running_when_it_fires(world, tmp_path):
    """A sibling checkout whose git config read hangs near the deadline: the watchdog ends the probe and its git group."""
    real = shutil.which("git")
    pidfile = tmp_path / "late.pid"
    siblings(world, 3)
    body = (f'case "$*" in *P02*get-url*) sleep 300 & echo $! > {pidfile}; wait;; '
            f'*get-url*) sleep 2.4; exec {real} "$@";; *) exec {real} "$@";; esac\n')
    env = fake_git(tmp_path, body)
    start = time.monotonic()
    code, out = run_probe(world["brand"], "locate", env=env, timeout=20)
    assert code == 1 and ("P02" in out or "deadline" in out)
    assert time.monotonic() - start < 8.6
    time.sleep(0.2)
    assert pidfile.exists() and not alive(int(pidfile.read_text()))


@pytest.mark.parametrize("late", [False, True])
def test_the_watchdog_itself_stops_launches_and_reaps_children(world, tmp_path, late):
    """Hold the worker before or after child creation. No launch may survive watchdog cleanup."""
    pidfile = tmp_path / "pid"
    code = r"""
import os, subprocess, sys, time
from pathlib import Path
import os_probe

pidfile = Path(sys.argv[1])
late = sys.argv[2] == "True"
def stalled(root, clock):
    if late:
        # A launch resumes while the watchdog is printing its deadline message.
        while not pidfile.with_suffix(".resume").exists():
            time.sleep(.005)
    proc = subprocess.Popen(["sleep", "10"], start_new_session=True,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pidfile.write_text(str(proc.pid))
    proc.wait()
    return root

def report(*args):
    if late:
        pidfile.with_suffix(".resume").touch()
        time.sleep(.15)
    print(*args)

os_probe.locate = stalled
os_probe.print = report
os_probe.WATCHDOG_SECONDS = .5
sys.exit(os_probe.main(["locate"]))
"""
    try:
        status, out, err = run_tree([sys.executable, "-c", code, str(pidfile), str(late)],
                                    cwd=REPO / "tools", timeout=4)
        assert status == 1 and "deadline" in out, err
        if late:
            assert not pidfile.exists()
        else:
            assert pidfile.exists()
            assert not alive(int(pidfile.read_text()))
    finally:
        if pidfile.exists():
            try:
                os.killpg(int(pidfile.read_text()), signal.SIGKILL)
            except ProcessLookupError:
                pass


def test_many_slow_calls_stop_at_the_whole_probe_deadline(world, tmp_path):
    real = shutil.which("git")
    siblings(world, 12)
    env = fake_git(tmp_path, f"sleep 1\nexec {real} \"$@\"\n")
    start = time.monotonic()
    code, out = run_probe(world["brand"], "locate", env=env)
    assert code == 1 and "deadline" in out
    assert time.monotonic() - start < 10


def test_root_is_accepted_after_the_command(world):
    assert run_probe(world["brand"], "locate", "--root", str(world["brand"])) == (0, str(world["os"]))


def test_help_names_the_setting():
    code, out, _ = run_tree([sys.executable, str(PROBE), "--help"])
    assert code == 0 and "paths.impossible_os" in out


def test_termination_stops_worker_and_git(tmp_path):
    pidfile = tmp_path / "pids"
    code = """
import os, signal, subprocess, sys
from pathlib import Path
import os_probe

parent = os.getpid()
def stalled(root, clock):
    git = subprocess.Popen(["sleep", "10"], start_new_session=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    Path(sys.argv[1]).write_text(f"{os.getpid()} {git.pid}")
    os.kill(parent, signal.SIGTERM)
    git.wait()
    return root

os_probe.locate = stalled
sys.exit(os_probe.main(["locate"]))
"""
    try:
        result, _, _ = run_tree([sys.executable, "-c", code, str(pidfile)], cwd=REPO / "tools", timeout=4)
        assert result in (-signal.SIGTERM, 128 + signal.SIGTERM)
        assert not any(alive(int(pid)) for pid in pidfile.read_text().split())
    finally:
        if pidfile.exists():
            worker, child = map(int, pidfile.read_text().split())
            for kill, pid in ((os.killpg, child), (os.kill, worker)):
                try:
                    kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass


@pytest.mark.parametrize("expected_first", [True, False])
def test_locator_uses_fetch_url_for_multiple_origins(world, expected_first):
    checkout = world["os"]
    expected = str(world["os_bare"])
    other = str(world["tmp"] / "another/repository.git")
    first, second = (expected, other) if expected_first else (other, expected)
    git(checkout, "remote", "set-url", "origin", first)
    git(checkout, "remote", "set-url", "--add", "origin", second)
    assert git(checkout, "remote", "get-url", "origin").strip() == first
    assert run_probe(world["brand"], "locate")[0] == (0 if expected_first else 1)
    assert run_probe(world["brand"], "fetch")[0] == (0 if expected_first else 1)


def test_locator_uses_git_url_rewriting(world):
    checkout = world["os"]
    git(checkout, "remote", "set-url", "origin", "alias:os")
    git(checkout, "config", f"url.{world['os_bare']}.insteadOf", "alias:os")
    assert git(checkout, "remote", "get-url", "origin").strip() == str(world["os_bare"])
    assert run_probe(world["brand"], "locate") == (0, str(checkout))
    assert run_probe(world["brand"], "fetch")[0] == 0


def test_fetch_uses_validated_destination_even_if_origin_moves_at_launch(world, tmp_path):
    other, _ = make_remote(tmp_path, "someone/other", {"wrong": "not the OS"})
    commit_files(world["os_work"], {"docs/design/brand-contract.json": "{}\n"})
    git(world["os_work"], "push", "-q", "origin", "main")
    expected = git(world["os_work"], "rev-parse", "HEAD")
    real = shutil.which("git")
    body = (f'case " $* " in *" fetch "*) {real} -C "{world["os"]}" remote set-url origin "{other}" || exit 1;; esac\n'
            f'exec {real} "$@"\n')
    status, message = run_probe(world["brand"], "fetch", env=fake_git(tmp_path, body))
    assert git(world["os"], "remote", "get-url", "origin").strip() == str(other)
    assert status == 0, message
    assert git(world["os"], "rev-parse", "refs/remotes/origin/main") == expected


def test_fetch_preserves_origin_transport_settings(world):
    git(world["os"], "config", "remote.origin.uploadpack", "false")
    status, message = run_probe(world["brand"], "fetch")
    assert status == 1 and "Impossible OS: git fetch failed" in message


def test_fetch_preserves_non_utf8_destination(world, tmp_path):
    original = world["os_bare"]
    moved = tmp_path / os.fsdecode(b"raw-\xff") / original.parent.name / original.name
    moved.parent.mkdir(parents=True)
    original.rename(moved)
    git(world["os"], "remote", "set-url", "origin", str(moved))
    status, message = run_probe(world["brand"], "fetch")
    assert status == 0, message


def test_fetch_reports_config_io_failure(world, monkeypatch, capsys):
    import errno

    import os_probe

    def fail():
        raise OSError(errno.ENOSPC, "no space")

    monkeypatch.setattr(os_probe.tempfile, "NamedTemporaryFile", fail)
    assert os_probe.fetch(world["brand"]) == 1
    summary = capsys.readouterr().out
    assert "Impossible OS:" in summary and "no space" in summary


def test_probe_does_not_inherit_caller_repository(world):
    brand_git = world["brand"] / ".git"
    env = {"GIT_DIR": str(brand_git), "GIT_COMMON_DIR": str(brand_git),
           "GIT_INDEX_FILE": str(brand_git / "index"), "GIT_WORK_TREE": str(world["brand"]),
           "GIT_OBJECT_DIRECTORY": str(brand_git / "objects"), "GIT_PREFIX": "scripts/"}
    commit_files(world["os_work"], {"docs/design/brand-contract.json": "{}\n"})
    git(world["os_work"], "push", "-q", "origin", "main")
    assert run_probe(world["brand"], "locate", env=env) == (0, str(world["os"]))
    assert run_probe(world["brand"], "fetch", env=env)[0] == 0
    assert run_probe(world["brand"], "contract", env=env)[0] == 0
    assert git(world["os"], "rev-parse", "origin/main") == git(world["os_work"], "rev-parse", "HEAD")


def test_fetch_preserves_process_transport_policy(world):
    env = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "protocol.file.allow", "GIT_CONFIG_VALUE_0": "never"}
    code, out = run_probe(world["brand"], "fetch", env=env)
    assert code == 1 and "Impossible OS: git fetch failed (exit 128)" in out


def test_locator_and_fetch_preserve_process_rewrite(world):
    git(world["os"], "remote", "set-url", "origin", "mirror:os")
    env = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"url.{world['os_bare']}.insteadOf",
           "GIT_CONFIG_VALUE_0": "mirror:os", "GIT_DIR": str(world["brand"] / ".git")}
    assert run_probe(world["brand"], "locate", env=env) == (0, str(world["os"]))
    assert run_probe(world["brand"], "fetch", env=env)[0] == 0


def test_relative_system_policy_is_relative_to_checkout(world):
    policy = 'policy with "quotes".conf'
    (world["os"] / policy).write_text('[protocol "file"]\n    allow = never\n')
    env = {"GIT_CONFIG_NOSYSTEM": "0", "GIT_CONFIG_SYSTEM": policy}
    code, out = run_probe(world["brand"], "fetch", env=env)
    assert code == 1 and "Impossible OS: git fetch failed" in out


@pytest.mark.parametrize("count", ["+1", " 1", "001"])
def test_fetch_appends_after_git_accepted_counts(world, count):
    env = {"GIT_CONFIG_COUNT": count, "GIT_CONFIG_KEY_0": "protocol.file.allow", "GIT_CONFIG_VALUE_0": "always"}
    assert run_probe(world["brand"], "fetch", env=env)[0] == 0


@pytest.mark.parametrize("traverse", [False, True])
def test_configured_checkout_system_policy(world, tmp_path, traverse):
    checkout = world["os"]
    link = tmp_path / "link"
    link.symlink_to(checkout)
    spelling = link / ".." / checkout.name if traverse else checkout
    assert spelling.is_absolute() and spelling.samefile(checkout)
    if traverse:
        assert Path(os.path.abspath(spelling)) != checkout.resolve()
    settings = world["brand"] / ".conclave" / "local.toml"
    settings.parent.mkdir()
    settings.write_text(f'[paths]\nimpossible_os = "{spelling}"\n')
    policy = checkout / "policy.conf"
    policy.write_text('[protocol "file"]\n    allow = never\n')
    allow = checkout / "allow.conf"
    allow.write_text('[protocol "file"]\n    allow = always\n')
    saved = {path: path.read_bytes() for path in (settings, checkout / ".git/config", policy, allow)}
    old = git(checkout, "rev-parse", "refs/remotes/origin/main")
    commit_files(world["os_work"], {"docs/design/brand-contract.json": "{}\n"})
    git(world["os_work"], "push", "-q", "origin", "main")
    new = git(world["os_bare"], "rev-parse", "refs/heads/main")
    assert old != new
    env = {"GIT_CONFIG_NOSYSTEM": "0", "GIT_CONFIG_SYSTEM": policy.name}
    assert run_probe(world["brand"], "locate", env=env) == (0, str(spelling))
    status, out = run_probe(world["brand"], "fetch", env=env)
    assert status == 1 and "Impossible OS: git fetch failed" in out
    assert git(checkout, "rev-parse", "refs/remotes/origin/main") == old
    assert all(path.read_bytes() == data for path, data in saved.items())
    env["GIT_CONFIG_SYSTEM"] = allow.name
    assert run_probe(world["brand"], "fetch", env=env)[0] == 0
    assert git(checkout, "rev-parse", "refs/remotes/origin/main") == new
    assert all(path.read_bytes() == data for path, data in saved.items())


def test_fetch_keeps_selected_checkout_when_link_changes(world, tmp_path):
    first = world["os"]
    second = clone(world["os_bare"], tmp_path / "alternate")
    link = tmp_path / "active"
    link.symlink_to(first)
    settings = world["brand"] / ".conclave" / "local.toml"
    settings.parent.mkdir()
    settings.write_text(f'[paths]\nimpossible_os = "{link}"\n')
    (first / "policy").write_text('[protocol "file"]\n    allow = always\n')
    (second / "policy").write_text('[protocol "file"]\n    allow = never\n')
    old = git(second, "rev-parse", "origin/main")
    commit_files(world["os_work"], {"change": "next"})
    git(world["os_work"], "push", "-q", "origin", "main")
    new = git(world["os_bare"], "rev-parse", "main")
    assert old != new
    body = (f'case " $* " in *" fetch "*) ln -sfn "{second}" "{link}" || exit 1;; esac\n'
            f'exec {shutil.which("git")} "$@"\n')
    env = {**fake_git(tmp_path, body), "GIT_CONFIG_NOSYSTEM": "0", "GIT_CONFIG_SYSTEM": "policy"}
    assert run_probe(world["brand"], "fetch", env=env)[0] == 0
    assert link.samefile(second)
    assert git(second, "rev-parse", "origin/main") == old
    assert git(first, "rev-parse", "origin/main") == new

@pytest.mark.parametrize("error,expected", [
    (b"git@example.invalid: Permission denied (publickey).", "git fetch failed: authentication failed"),
    (b"helper: private error\nConnection closed by UNKNOWN port 65535", "git fetch failed (exit 17)"),
    (b"fatal: bad fetch.recursesubmodules argument: Connection refused", "git fetch failed (exit 17)"),
    (b"fatal: bad argument: returned error: 401", "git fetch failed (exit 17)"),
    (b"Warning: key not available\nConnection closed by UNKNOWN port 65535", "git fetch failed: network error"),
    (b"fatal: '/Authentication failed/private' does not appear to be a git repository",
     "git fetch failed: remote repository unavailable"),
    (b"fatal: unknown setting: Authentication failed", "git fetch failed (exit 17)"),
    (b"fatal: Authentication failed for 'private'", "git fetch failed: authentication failed"),
    (b"fatal: unable to access 'private': Could not resolve host: private", "git fetch failed: network error"),
    (b"fatal: 'private' does not appear to be a git repository", "git fetch failed: remote repository unavailable"),
    (b"fatal: couldn't find remote ref refs/heads/main", "git fetch failed: remote ref unavailable"),
    (b"fatal: bad fetch.recursesubmodules argument: private", "git fetch failed (exit 17)"),
    (b"command-line line 0: invalid time value.", "git fetch failed (exit 17)"),
    (b"private", "git fetch failed (exit 17)"),
])
def test_fetch_failure_classes(error, expected):
    import os_probe
    assert os_probe.fetch_failure(error, 17) == expected


@pytest.mark.parametrize("target", ["normalTarget", "eventTarget", "perfTarget"])
def test_trace_output_does_not_replace_fetch_failure(world, target):
    config = world['tmp'] / 'gitconfig'
    config.write_text(f"[trace2]\n{target} = 1\n")
    world['os_bare'].rename(world['tmp'] / 'offline')
    code, out = run_probe(world['brand'], 'fetch', env={'GIT_TRACE': '1', 'GIT_TRACE2': '1',
                                                        'GIT_CONFIG_GLOBAL': str(config)})
    assert code and 'Impossible OS: git fetch failed: remote repository unavailable' in out.splitlines()[-1]


def test_transport_drain(tmp_path):
    import tracemalloc

    import os_probe

    env = fake_git(tmp_path, f"""exec {sys.executable} - <<'EOF'
import sys
sys.stderr.write("warning: x\\n" * 500000)
sys.stderr.write("ssh: Could not resolve hostname private.invalid")
sys.exit(17)
EOF
""")
    tracemalloc.start()
    try:
        with pytest.raises(os_probe.NotMet, match='git fetch failed: network error'):
            os_probe.run_git(['ls-remote', 'origin'], tmp_path, 12, offline=False, extra_env=env)
        assert tracemalloc.get_traced_memory()[1] < 2 * 1024 * 1024
    finally:
        tracemalloc.stop()


def test_transport_expired_before_fetch(tmp_path):
    import os_probe

    with pytest.raises(os_probe.NotMet, match='git fetch failed: timeout'):
        os_probe.run_git(['fetch', 'origin'], tmp_path, 20, os_probe.Clock(0), offline=False)


