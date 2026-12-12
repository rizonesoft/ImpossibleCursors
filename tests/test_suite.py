"""The full command splits long runs without losing a test or hiding a failed batch."""
import os

from gitfixtures import REPO, run_tree


def test_full_suite_batches(tmp_path):
    fake = tmp_path / "python3"
    fake.write_text("""#!/bin/sh
echo "$@"
case "$*" in
    *test_three_pass.py*) exit "${REVIEW_RESULT:-0}" ;;
esac
""")
    fake.chmod(0o755)
    env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}")
    command = ["bash", "scripts/test.sh"]
    code, output, err = run_tree(command, cwd=REPO, env=env)
    assert code == 0, err
    runs = [line.split()[3:] for line in output.splitlines() if line.startswith("-m pytest -q")]
    assert len(runs) > 1
    for path in [*REPO.glob("tests/test_*.py"), *REPO.glob("scripts/tests/test_*.py")]:
        name = str(path.relative_to(REPO))
        assert sum(any(name == arg or name.startswith(arg + "/") for arg in run) for run in runs) == 1, name
    assert run_tree(command, cwd=REPO, env=dict(env, REVIEW_RESULT="143"))[0] == 143
