"""Offline replay of the gallery artifact handoff across two attempts of one run."""

import hashlib
import json
import re
import shlex
import shutil
import sys
from decimal import Decimal

import pytest
import yaml
from gitfixtures import REPO, run_tree

PAGES = REPO / ".github/workflows/pages.yml"
OLD = REPO / "tests/fixtures/pages/55406e9.yml"
ATTEMPT = "${{ github.run_attempt }}"


def handoff(workflow):
    job = workflow["jobs"]["publish"]
    steps = job["steps"]
    (upload,) = [
        s
        for s in steps
        if s.get("uses", "").startswith("actions/upload-pages-artifact@")
    ]
    (deploy,) = [
        s for s in steps if s.get("uses", "").startswith("actions/deploy-pages@")
    ]
    made = [s for s in steps[: steps.index(upload)] if "tools/showcase.py --out " in s.get("run", "")]
    path = made[0]["run"].split("tools/showcase.py --out ")[1].split()[0] if made else "site"
    assert upload["with"]["path"] == path
    assert steps.index(upload) < steps.index(deploy)
    names = []
    for attempt in ("1", "2"):
        name = upload["with"].get("name", "github-pages").replace(ATTEMPT, attempt)
        target = (
            deploy.get("with", {})
            .get("artifact_name", "github-pages")
            .replace(ATTEMPT, attempt)
        )
        assert name == target
        if name in names:
            raise ValueError(f"repeated artifact name {name}")
        names.append(name)
    (wait,) = steps[steps.index(upload) + 1 : steps.index(deploy)]
    for step in (upload, wait, deploy):
        assert "if" not in step and "continue-on-error" not in step
    permissions = job.get("permissions", workflow.get("permissions", {}))
    assert permissions["actions"] == "read"
    shell = None
    for scope in (workflow, job):
        shell = scope.get("defaults", {}).get("run", {}).get("shell", shell)
    shell = wait.get("shell", shell)
    assert shell in (None, "bash") and job["runs-on"].startswith("ubuntu-")
    options = ["-e"] if shell is None else ["--noprofile", "--norc", "-eo", "pipefail"]
    assert wait["env"]["GH_TOKEN"] == "${{ github.token }}"
    assert 0 < wait["timeout-minutes"] <= 2
    return names, options, wait["run"], wait["timeout-minutes"] * 60


def test_original_collision():
    data = OLD.read_bytes()
    blob = b"blob " + str(len(data)).encode() + b"\0" + data
    assert hashlib.sha1(blob).hexdigest() == "a13ef6d8944f45b6a6f17116149c6233df7ab7b6"
    workflow = yaml.safe_load(data)
    with pytest.raises(ValueError, match="^repeated artifact name github-pages$"):
        handoff(workflow)


# Only the two fixture commands are on PATH. The previous upload stays visible on retry.
GH = """#!/bin/bash
set -eu
read -r MODE UPLOAD < fixture
if [[ $# != 4 || $1 != api || $3 != --jq || $4 != .total_count ]]; then
    echo invalid-invocation >> timeline
    exit 91
fi
echo "$2" >> timeline
[[ $2 == "repos/fixture/Brand/actions/runs/713/artifacts?name=$UPLOAD" ]] || exit 92
case "$MODE" in
    refused) exit 47 ;;
    missing) echo 0 ;;
    duplicate) echo 2 ;;
    transient)
        if [[ ! -e first ]]; then
            : > first
            echo 1
        elif [[ ! -e second ]]; then
            : > second
            echo 0
        else
            if [[ ! -e stable ]]; then
                : > stable
                echo "$UPLOAD" >> ../visible
            fi
            echo 1
        fi ;;
    delayed)
        count=0
        while read -r name; do
            if [[ $name == "$UPLOAD" ]]; then count=$((count+1)); fi
        done < ../visible
        if [[ $count == 0 ]]; then echo "$UPLOAD" >> ../visible; fi
        echo "$count" ;;
esac
"""


SLEEP = """import json, sys
with open("timeline", "a") as log:
    print(json.dumps(sys.argv[1:]), file=log)
"""


def sleep_seconds(args):
    """GNU sleep adds its duration arguments and defaults to seconds."""
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    total = Decimal(0)
    if args[:1] == ["--"]:
        args = args[1:]
    assert args
    for arg in args:
        duration = re.fullmatch(r"([+]?(?:[0-9]+[.]?[0-9]*|[.][0-9]+)(?:[eE][+-]?[0-9]+)?)([smhd]?)", arg)
        assert duration, f"invalid sleep operand {arg!r}"
        total += Decimal(duration[1]) * units.get(duration[2], 1)
    return total


@pytest.mark.parametrize("mode", ["delayed", "missing", "duplicate", "refused", "transient"])
def test_retry(tmp_path, mode):
    names, options, script, deadline = handoff(yaml.safe_load(PAGES.read_bytes()))
    sleep = f"""#!/bin/bash
exec {shlex.quote(sys.executable)} -I - "$@" <<'PYTHON'
{SLEEP}
PYTHON
"""
    for name, body in [("gh", GH), ("sleep", sleep)]:
        tool = tmp_path / name
        tool.write_text(body)
        tool.chmod(0o755)

    visible = tmp_path / "visible"
    visible.touch()
    for attempt, upload in enumerate(names, 1):
        work = tmp_path / str(attempt)
        work.mkdir()
        scenario = "delayed" if attempt == 1 else mode
        (work / "fixture").write_text(f"{scenario} {upload}\n")
        env = {
            "PATH": str(tmp_path),
            "GITHUB_REPOSITORY": "fixture/Brand",
            "GITHUB_RUN_ID": "713",
            "GITHUB_RUN_ATTEMPT": str(attempt),
        }
        status, _, err = run_tree(
            [shutil.which("bash"), *options, "-c", script], cwd=work, env=env, timeout=5
        )
        calls = []
        elapsed = Decimal(0)
        last_poll = None
        polls = []
        for event in (work / "timeline").read_text().splitlines():
            assert event != "invalid-invocation", "unexpected API invocation"
            if event.startswith("["):
                elapsed += sleep_seconds(json.loads(event))
                continue
            assert last_poll is None or elapsed > last_poll, "immediate retry"
            polls.append(elapsed)
            calls.append(event)
            last_poll = elapsed
        assert elapsed < deadline, "step deadline exhausted"
        count = {"delayed": 3, "transient": 4, "refused": 1, "missing": 12, "duplicate": 12}[scenario]
        assert (
            calls
            == [f"repos/fixture/Brand/actions/runs/713/artifacts?name={upload}"] * count
        )
        if scenario in ("delayed", "transient"):
            assert polls[-1] - polls[-2] >= 2
            assert status == 0, err
            assert elapsed == last_poll, "wait after successful listing"
            assert visible.read_text().splitlines() == names[:attempt]
        elif mode == "refused":
            assert status != 0
            assert elapsed == 0, "wait on API refusal"
        else:
            assert status != 0
            assert f"attempt {attempt}" in err


def test_no_workflow_closes_a_pipe_on_its_writer():
    """grep -q leaves at the first match. A writer that is not done then fails, and with pipefail the step does."""
    lines = [line for path in (REPO / '.github/workflows').glob('*.yml') for line in path.read_text().splitlines()]
    assert not [line.strip() for line in lines if re.search(r'\|\s*grep\s+-\w*q', line)]
