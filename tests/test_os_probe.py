"""tools/os_probe.py against throwaway repositories laid out like this machine: the OS outside the sibling folder,
programs beside this repository, and HEAD, working trees and origin/main that disagree."""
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
    RULE_BRAND,
    RULE_OS,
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


def test_fetch_fails_when_the_head_tree_cannot_be_read(world, monkeypatch, capsys):
    import os_probe
    real = os_probe.run_git

    def broken_tree(args, cwd, limit, clock=None, offline=True, extra_env=None):
        if args[:1] == ["ls-tree"]:
            return 128, b""
        if args[:1] == ["fetch"]:
            return 0, b""
        return real(args, cwd, limit, clock, offline)

    monkeypatch.setattr(os_probe, "run_git", broken_tree)
    assert os_probe.fetch(world["brand"]) == 1
    assert "cannot read this repository's HEAD tree" in capsys.readouterr().out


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


# consumers

def add_consumer(world, name, kind, prompt):
    bare, _ = make_remote(world["tmp"], f"rizonesoft/{name}", {"docs/unattended-prompt.md": prompt})
    clone(bare, world["brand"].parent / name)
    return {"name": name, "remote": f"rizonesoft/{name}", "kind": kind, "requests": "brand.json"}


def write_consumers(world, entries, commit=True):
    (world["brand"] / "consumers.json").write_text(json.dumps({"schema": 1, "consumers": entries}))
    if commit:
        commit_files(world["brand"], {})


def test_app_pulls_needs_a_committed_consumers_json(world):
    code, out = run_probe(world["brand"], "app-pulls")
    assert code == 1 and "consumers.json is not committed" in out
    (world["brand"] / "consumers.json").write_text("[")
    commit_files(world["brand"], {})
    code, out = run_probe(world["brand"], "app-pulls")
    assert code == 1 and "consumers.json is invalid" in out


def test_an_unknown_consumer_kind_makes_the_list_invalid(world):
    entries = [add_consumer(world, "Calc", "program", RULE_BRAND), add_consumer(world, "Clock", "progam", RULE_OS)]
    write_consumers(world, entries)
    code, out = run_probe(world["brand"], "app-pulls")
    assert code == 1 and "consumers.json is invalid: Clock has kind 'progam'" in out


def test_app_pulls_ignores_an_uncommitted_edit_of_consumers_json(world):
    entries = [add_consumer(world, "Calc", "program", RULE_BRAND), add_consumer(world, "Clock", "program", RULE_OS)]
    write_consumers(world, entries)
    write_consumers(world, entries[:1], commit=False)  # a session drops the failing program without committing
    code, out = run_probe(world["brand"], "app-pulls")
    assert code == 1 and "Clock" in out


def test_app_pulls_reads_programs_only(world):
    entries = [add_consumer(world, "Calc", "program", RULE_BRAND), add_consumer(world, "Clock", "program", RULE_BRAND),
               add_consumer(world, "ImpossibleSDK", "sdk", RULE_OS),
               {"name": "impossible-os", "remote": "rizonesoft/impossible-os", "kind": "os", "requests": "x"}]
    write_consumers(world, entries)
    code, out = run_probe(world["brand"], "app-pulls")
    assert code == 0, out
    code, out = run_probe(world["brand"], "sdk-pulls")
    assert code == 1 and "ImpossibleSDK" in out


def test_sdk_pulls_wants_the_operative_rule_line(world):
    mention = RULE_OS + "- Pull requests from impossible-brand/ are planned.\n"
    write_consumers(world, [add_consumer(world, "ImpossibleSDK", "sdk", mention)])
    code, out = run_probe(world["brand"], "sdk-pulls")
    assert code == 1 and "ImpossibleSDK (its pull rule does not name impossible-brand/)" in out


def test_sdk_pulls_met_when_the_sdk_takes_brand_pulls(world):
    write_consumers(world, [add_consumer(world, "ImpossibleSDK", "sdk", RULE_BRAND),
                            add_consumer(world, "Calc", "program", RULE_OS)])
    code, out = run_probe(world["brand"], "sdk-pulls")
    assert code == 0 and out.startswith("met:")
    assert run_probe(world["brand"], "app-pulls")[0] == 1


def test_a_partial_clone_is_never_fetched_by_a_probe(world):
    bare, work = make_remote(world["tmp"], "rizonesoft/Lazy", {"README.md": "x\n"})
    git(bare, "config", "uploadpack.allowFilter", "true")
    checkout = world["brand"].parent / "Lazy"
    git(checkout.parent, "clone", "-q", "--filter=blob:none", f"file://{bare}", str(checkout))
    commit_files(work, {"docs/unattended-prompt.md": RULE_BRAND})
    git(work, "push", "-q", "origin", "main")
    git(checkout, "fetch", "-q", "origin")  # the new tree arrives, its blobs do not
    write_consumers(world, [{"name": "Lazy", "remote": "rizonesoft/Lazy", "kind": "program", "requests": "b"}])
    code, out = run_probe(world["brand"], "app-pulls")
    assert code == 1 and "Lazy" in out
    missing = run_tree(["git", "-C", str(checkout), "cat-file", "-e", "origin/main:docs/unattended-prompt.md"],
                       env={**os.environ, **GIT_ENV, "GIT_NO_LAZY_FETCH": "1"})[0]
    assert missing != 0  # the probe did not download the blob


def test_app_pulls_wants_the_operative_rule_line(world):
    mention = RULE_OS + "- Pull requests from impossible-brand/ are planned.\n"
    entries = [add_consumer(world, "Calc", "program", RULE_BRAND), add_consumer(world, "Clock", "program", mention)]
    write_consumers(world, entries)
    code, out = run_probe(world["brand"], "app-pulls")
    assert code == 1 and "Clock (its pull rule does not name impossible-brand/)" in out and "Calc" not in out


def test_app_pulls_names_a_missing_checkout_and_a_wrong_origin(world):
    entries = [add_consumer(world, "Calc", "program", RULE_BRAND),
               {"name": "Ghost", "remote": "rizonesoft/Ghost", "kind": "program", "requests": "brand.json"}]
    entries[0]["remote"] = "rizonesoft/NotCalc"
    write_consumers(world, entries)
    code, out = run_probe(world["brand"], "app-pulls")
    assert code == 1 and "Ghost (no checkout)" in out and "Calc (origin is not rizonesoft/NotCalc)" in out


def test_pull_probes_read_origin_main_not_the_working_tree(world):
    entries = [add_consumer(world, "Calc", "program", RULE_OS), add_consumer(world, "ImpossibleSDK", "sdk", RULE_OS)]
    write_consumers(world, entries)
    for name in ("Calc", "ImpossibleSDK"):
        (world["brand"].parent / name / "docs" / "unattended-prompt.md").write_text(RULE_BRAND)
    assert run_probe(world["brand"], "app-pulls")[0] == 1
    assert run_probe(world["brand"], "sdk-pulls")[0] == 1


def test_lists_with_no_program_or_sdk_are_not_met(world):
    write_consumers(world, [])
    assert run_probe(world["brand"], "app-pulls") == (1, "consumers.json lists no program")
    assert run_probe(world["brand"], "sdk-pulls") == (1, "consumers.json lists no sdk")


# designs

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


def test_fetch_skips_a_checkout_of_another_repository(world):
    entries = [add_consumer(world, "Calc", "program", RULE_BRAND)]
    entries[0]["remote"] = "rizonesoft/NotCalc"
    write_consumers(world, entries)
    code, out = run_probe(world["brand"], "fetch")
    assert code == 1 and "Calc: origin is not rizonesoft/NotCalc, not fetched" in out


def test_fetch_fails_when_the_committed_list_cannot_be_read(world, tmp_path):
    write_consumers(world, [add_consumer(world, "Calc", "program", RULE_BRAND)])
    bare = tmp_path / "fx" / "deep" / "brand.git"
    git(tmp_path, "clone", "-q", "--bare", str(world["brand"]), str(bare))
    git(bare, "config", "uploadpack.allowFilter", "true")
    lazy = world["brand"].parent / "BrandLazy"
    git(lazy.parent, "clone", "-q", "--no-checkout", "--filter=blob:none", f"file://{bare}", str(lazy))
    (lazy / "tools").mkdir()
    shutil.copy2(PROBE, lazy / "tools" / "os_probe.py")
    code, out = run_probe(lazy, "fetch")
    assert code == 1 and "consumers.json is committed but its content cannot be read" in out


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
    """A consumer whose git config read hangs near the deadline: the watchdog ends the probe and its git group."""
    real = shutil.which("git")
    pidfile = tmp_path / "late.pid"
    entries = [add_consumer(world, f"P{i:02d}", "program", RULE_BRAND) for i in range(3)]
    write_consumers(world, entries)
    body = (f'case "$*" in *P02*get-url*) sleep 300 & echo $! > {pidfile}; wait;; '
            f'*get-url*) sleep 2.4; exec {real} "$@";; *) exec {real} "$@";; esac\n')
    env = fake_git(tmp_path, body)
    start = time.monotonic()
    code, out = run_probe(world["brand"], "app-pulls", env=env, timeout=20)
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
    entries = [add_consumer(world, f"P{i:02d}", "program", RULE_BRAND) for i in range(12)]
    write_consumers(world, entries)
    env = fake_git(tmp_path, f"sleep 1\nexec {real} \"$@\"\n")
    start = time.monotonic()
    code, out = run_probe(world["brand"], "app-pulls", env=env)
    assert code == 1 and "deadline" in out
    assert time.monotonic() - start < 10


# the graph's own detect, with the project's probes

def test_detect_lists_needs_only_when_met(world):
    brand = world["brand"]
    shutil.copytree(REPO / "scripts", brand / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(REPO / "todo", brand / "todo")
    commit_files(brand, {})

    def detected():
        env = {**os.environ, **GIT_ENV}
        env.pop("CONCLAVE_HAVE", None)
        code, out, err = run_tree([sys.executable, "scripts/todo-graph.py", "detect"], cwd=brand, env=env, timeout=120)
        assert code == 0, err
        return {n for n in out.replace(",", " ").split() if n}

    have = detected()
    assert "os-contract" not in have and not any(n.startswith("designs-") for n in have)
    commit_files(world["os_work"], {"docs/design/brand-contract.json": "{}\n"})
    git(world["os_work"], "push", "-q", "origin", "main")
    assert "os-contract" not in detected()
    git(world["os"], "fetch", "-q", "origin", "main")
    design(world, "apps", GOOD, GOOD["files"])
    have = detected()
    assert "os-contract" in have and "designs-apps" in have
    others = ["system-icons", "cursors-windows-11", "cursors-mac", "wallpapers"]
    assert not {f"designs-{s}" for s in others} & have
    ready = {"designs-apps"}
    for name in others:  # one set at a time: a swapped binding would light the wrong Need
        design(world, name, {**GOOD, "set": name, "files": [f"{name}/one.svg"]}, [f"{name}/one.svg"])
        ready.add(f"designs-{name}")
        assert {n for n in detected() if n.startswith("designs-")} == ready
    assert not {"app-pulls-brand", "sdk-pulls-brand"} & detected()
    entries = [add_consumer(world, "Calc", "program", RULE_BRAND), add_consumer(world, "ImpossibleSDK", "sdk", RULE_OS)]
    write_consumers(world, entries)
    have = detected()
    assert "app-pulls-brand" in have and "sdk-pulls-brand" not in have
    write_consumers(world, [entries[0], add_consumer(world, "Sdk2", "sdk", RULE_BRAND)])
    have = detected()
    assert "sdk-pulls-brand" in have and "app-pulls-brand" in have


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


def test_fetch_reports_config_io_failure_and_continues(world, monkeypatch, capsys):
    import errno
    import os_probe

    write_consumers(world, [add_consumer(world, "Calc", "program", RULE_BRAND)])
    consumer = world["brand"].parent / "Calc"
    expected = git(consumer, "rev-parse", "origin/main")
    git(consumer, "update-ref", "-d", "refs/remotes/origin/main")
    create = os_probe.tempfile.NamedTemporaryFile
    attempts = []

    def fail_first():
        attempts.append(True)
        if len(attempts) == 1:
            raise OSError(errno.ENOSPC, "no space")
        return create()

    monkeypatch.setattr(os_probe.tempfile, "NamedTemporaryFile", fail_first)
    assert os_probe.fetch(world["brand"]) == 1
    summary = capsys.readouterr().out
    assert "Impossible OS:" in summary and "no space" in summary
    assert "fetched 1 of 2 checkouts" in summary
    assert git(consumer, "rev-parse", "origin/main") == expected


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
    assert code == 1 and "Impossible OS: git fetch failed: transport prohibited by Git policy" in out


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


@pytest.mark.parametrize("message,reason", [
    ("The requested URL returned error: 503", "HTTP 503"),
    ("The requested URL returned error: 403", "HTTP 403"),
    ("RPC failed; HTTP 429 curl 22 The requested URL returned error: 429", "HTTP 429"),
    ("Failed to connect to host: Connection timed out", "connection timed out"),
    ("Failed to connect to host: Connection refused", "connection refused"),
    ("Failed to connect to host: No route to host", "no route to host"),
    ("Failed to connect to host", "connection failed"),
    ("RPC failed; curl 92 HTTP/2 stream was not closed cleanly", "curl 92"),
])
def test_transport_cause(message, reason):
    import os_probe
    diagnostic = f"fatal: unable to access 'private-fixture-marker': {message}"
    assert os_probe.fetch_reason(diagnostic.encode(), 128) == reason


@pytest.mark.parametrize("cause,reason", [
    ("Host key verification failed.", "host key verification failed"),
    ("ssh: Could not resolve hostname certificate.example: Temporary failure in name resolution", "host lookup failed"),
    ("ssh: connect to host certificate.example port 22: Connection timed out", "connection timed out"),
    ("ssh: connect to host certificate.example port 22: Network is unreachable", "network unreachable"),
    ("git@certificate.example: Permission denied (publickey).", "access denied"),
    ("fatal: unable to access 'https://certificate.example/path': Failed to connect to certificate.example port 443: Connection timed out", "connection timed out"),
    ("fatal: unable to access 'https://certificate.example/path': SSL certificate problem: certificate has expired", "certificate expired"),
    ("fatal: unable to access 'https://certificate.example/path': Could not resolve proxy: private", "proxy lookup failed"),
    ("fatal: unable to access 'https://certificate.example/path': Recv failure: Connection reset by peer", "connection reset"),
    ("fatal: 'private certificate' does not appear to be a git repository", "remote repository unavailable"),
    ("error: cannot lock ref 'refs/remotes/origin/main': Read-only file system", "cannot lock Git reference: read-only file system"),
    ("fatal: unable to create 'private': No space left on device", "cannot create file: no space left on device"),
])
@pytest.mark.parametrize("summary_first", [True, False])
def test_transport_diagnosis_uses_cause_not_context(cause, reason, summary_first):
    import os_probe
    summary = "fatal: Could not read from remote repository."
    records = [summary, cause] if summary_first else [cause, summary]
    assert os_probe.fetch_reason("\n".join(records).encode(), 128) == reason


def test_unrecognized_transport_never_quotes_private_fields():
    import os_probe
    message = b"fatal: unable to access 'https://certificate.example/HTTP 503': private-fixture-marker"
    assert os_probe.fetch_reason(message, 128) == 'unrecognized transport error (Git exit 128)'


def test_system_causes_do_not_require_a_transport_specific_list():
    import errno
    import os_probe
    for value in errno.errorcode:
        cause = os.strerror(value)
        diagnostic = f"error: cannot exec '/private/path': {cause}\nfatal: unable to fork"
        reason = os_probe.fetch_reason(diagnostic.encode(), 128)
        assert 'private' not in reason and cause.lower() in reason, (cause, reason)


def test_missing_transport_executable(tmp_path):
    import os_probe
    env = dict(os.environ, **GIT_ENV, GIT_SSH_COMMAND=str(tmp_path / 'missing-ssh'), LC_ALL='C')
    code, _, err = run_tree(['git', 'ls-remote', 'ssh://example.invalid/owner/repo'], cwd=tmp_path, env=env)
    assert code and 'No such file or directory' in err
    assert os_probe.fetch_reason(err.encode(), code) == 'cannot execute transport: no such file or directory'


@pytest.mark.parametrize("prefix,context", [
    ("Can't open user config file", "cannot open SSH user config"),
    ("Could not open system config file", "cannot open SSH system config"),
    ("Could not lock config file", "cannot lock Git config"),
    ("Warning: Identity file", "SSH identity file"),
    ("Load key", "SSH key"),
    ("cannot run", "cannot execute transport"),
    ("cannot spawn", "cannot execute transport"),
    ("cannot open", "cannot open file"),
])
@pytest.mark.parametrize("cause", ["No such file or directory", "Permission denied", "Too many open files"])
def test_operation_and_system_cause(prefix, context, cause):
    import os_probe
    diagnostic = f"{prefix} '/private/path': {cause}\nfatal: Could not read from remote repository."
    assert os_probe.fetch_reason(diagnostic.encode(), 128) == f"{context}: {cause.lower()}"


def test_missing_ssh_config(tmp_path):
    import os_probe
    env = dict(os.environ, **GIT_ENV, GIT_SSH_COMMAND=f'ssh -F {tmp_path}/private-config', LC_ALL='C')
    code, _, err = run_tree(['git', 'ls-remote', 'ssh://example.invalid/owner/repo'], cwd=tmp_path, env=env)
    assert code and 'user config file' in err
    assert os_probe.fetch_reason(err.encode(), code) == 'cannot open SSH user config: no such file or directory'


@pytest.mark.parametrize("message,expected", [
    ("command-line: line 0: Bad configuration option: privateoption", "invalid SSH configuration option"),
    ("command-line line 0: no argument after keyword \"privateoption\"", "invalid SSH configuration"),
    ("/private/config: line 7: Bad configuration option: privateoption", "invalid SSH configuration option"),
    ("/private/config line 2: Bad yes/no argument.", "invalid SSH configuration"),
    ("Bad port 'private'", "invalid SSH port"),
    ("Bad owner or permissions on /private/config", "invalid SSH file ownership or permissions"),
    ("ssh: illegal option -- private", "invalid SSH command option"),
    ("ssh: option requires an argument -- private", "invalid SSH command option"),
    ("Connection closed by UNKNOWN port 65535", "connection closed"),
    ("kex_exchange_identification: read: Connection reset by peer", "connection reset"),
    ("Host key verification failed.", "host key verification failed"),
    ("fatal: unable to access 'private': The requested URL returned error: 503", "HTTP 503"),
    ("fatal: unable to access 'private': Failed to connect to private", "connection failed"),
])
@pytest.mark.parametrize("warning_first", [True, False])
def test_specific_failure_beats_warning_and_summary(message, expected, warning_first):
    import os_probe
    warning = "Warning: Identity file /private/key not accessible: No such file or directory."
    summary = "fatal: Could not read from remote repository."
    records = [warning, message, summary] if warning_first else [summary, message, warning]
    assert os_probe.fetch_reason("\n".join(records).encode(), 128) == expected
    assert os_probe.fetch_reason(f"{warning}\n{summary}".encode(), 128) == 'SSH identity file: no such file or directory'


@pytest.mark.parametrize("source", ["/bin/bash: line 1", "sh: 1", "/private/wrapper: line 42", "zsh:1"])
@pytest.mark.parametrize("message,cause", [
    ("/private/helper: No such file or directory", "no such file or directory"),
    ("exec: /private/helper: Permission denied", "permission denied"),
    ("helper: command not found", "command not found"),
    ("exec: helper: not found", "command not found"),
    ("helper: Exec format error", "exec format error"),
    ("syntax error near unexpected token 'private'", "shell syntax error"),
])
def test_helper_failure_beats_ssh_disconnect(source, message, cause):
    import os_probe
    error = f"{source}: {message}"
    disconnect = "kex_exchange_identification: Connection closed by remote host"
    for records in ((error, disconnect), (disconnect, error)):
        assert os_probe.fetch_reason("\n".join(records).encode(), 128) == f'cannot execute transport helper: {cause}'


def test_line_number_does_not_identify_ssh():
    import os_probe
    message = b"private-script: line 2: private text"
    assert os_probe.fetch_reason(message, 128) == "unrecognized transport error (Git exit 128)"


@pytest.mark.parametrize('source', ['command-line line 0', 'command-line: line 0', '/private/config line 9'])
@pytest.mark.parametrize('detail', ['invalid time value.', 'integer expected.', 'private unknown setting.',
                                    'invalid format', 'Bad yes/no argument.'])
def test_ssh_source_preserves_config_context_without_message_allowlist(source, detail):
    import os_probe
    message = f"{source}: {detail}\nfatal: Could not read from remote repository."
    assert os_probe.fetch_reason(message.encode(), 128) == 'invalid SSH configuration'


@pytest.mark.parametrize("key", ["protocol.version", "fetch.parallel", "fetch.prune", "protocol.allow"])
def test_preflight_names_the_git_setting_without_its_value(world, key):
    env = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": key, "GIT_CONFIG_VALUE_0": "private-bad-value"}
    code, out = run_probe(world["brand"], "fetch", env=env)
    assert code == 1 and key in out.splitlines()[-1] and 'private-bad-value' not in out, out


@pytest.mark.parametrize("message,key", [
    ("unknown value for config 'protocol.version': private", "protocol.version"),
    ("bad numeric config value 'private' for 'http.postbuffer': invalid unit", "http.postBuffer"),
    ("bad boolean config value 'private' for 'remote.private.prune'", "remote.<name>.prune"),
    ("unknown fetch negotiation algorithm 'private'", "fetch.negotiationAlgorithm"),
    ("bad config line 3 in file /private/file", "invalid Git configuration"),
])
def test_config_diagnosis_uses_public_names(message, key):
    import os_probe
    reason = os_probe.fetch_reason(f"fatal: {message}".encode(), 128)
    assert key in reason and 'private' not in reason, reason
