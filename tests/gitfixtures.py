"""Git fixtures for the tool tests: throwaway remotes and checkouts laid out like this machine, and a runner that
stops a command's whole process tree on timeout."""
import os
import signal
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PROBE = REPO / "tools" / "os_probe.py"
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}


# A hang guard for any command that builds, checks or syncs a pack, never a speed limit. One check needs about 42 s
# of CPU. It took 155 s at a load average of 33 on 6 cores, and over 600 s when other runs left it 4 percent of a
# CPU (2026-12-22), so the bound is an hour: long enough that only a real hang meets it.
PACK_TIMEOUT = 3600


def git(cwd, *args):
    # Fixture commits can run the full staged pack check.
    timeout = PACK_TIMEOUT if args[:1] == ("commit",) else 60
    code, out, err = run_tree(["git", "-C", str(cwd), *args], env={**os.environ, **GIT_ENV}, timeout=timeout)
    assert code == 0, f"git {' '.join(args)}: {err}"
    return out


def run_tree(argv, cwd=None, env=None, timeout=30, text=True, input_data=None):
    """Run a command in its own process group and kill the whole group if it outlives the timeout."""
    proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.PIPE if input_data is not None else None, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=text,
                            start_new_session=True)
    try:
        out, err = proc.communicate(input=input_data, timeout=timeout)
    except BaseException:
        if sys.platform == "win32":     # it has no process groups: taskkill /T ends the command and all it started
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        else:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        proc.communicate()
        raise
    return proc.returncode, out, err


def run_probe(root, *args, env=None, timeout=30):
    full = {**os.environ, **GIT_ENV, **(env or {})}
    full.pop("CONCLAVE_HAVE", None)
    code, out, _ = run_tree([sys.executable, str(root / "tools" / "os_probe.py"), *args], env=full, timeout=timeout)
    return code, out.strip()


def commit_files(work, files, message="c"):
    for name, text in files.items():
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", message)


def make_remote(base, remote, files):
    """A bare remote at <base>/remotes/<remote>.git seeded with files, and a work clone that pushes to it."""
    bare = base / "fx" / "deep" / "remotes" / f"{remote}.git"
    bare.parent.mkdir(parents=True, exist_ok=True)
    git(base, "init", "-q", "--bare", "-b", "main", str(bare))
    work = base / "fx" / "deep" / "work" / remote.replace("/", "_")
    git(base, "clone", "-q", str(bare), str(work))
    git(work, "checkout", "-q", "-b", "main")
    commit_files(work, files or {"README.md": "seed\n"})
    git(work, "push", "-q", "origin", "main")
    return bare, work


def clone(bare, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    git(dest.parent, "clone", "-q", str(bare), str(dest))
    return dest

