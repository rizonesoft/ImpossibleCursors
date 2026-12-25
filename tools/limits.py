#!/usr/bin/env python3
"""Hold the pack and its checks to the limits of size and work in contract/limits.json.

That file holds what was measured. The limit follows from it: a tenth more for bytes, not
one more for the renders of a check, and twice the largest reading for processor time and memory. A value equal to its
limit passes. Time and memory depend on the computer, so tests/test_limits.py judges them on GitHub alone.

    python3 tools/limits.py                              name each folder over its limit
    python3 tools/limits.py --measure tools/check.py     what one run of a check costs, as JSON
"""
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import pack_inputs

ROOT = Path(__file__).resolve().parents[1]
FILE = "contract/limits.json"
FOLDERS = ("cursors",)
CHECKS = ("tools/check.py", "tools/pack.py")
ARCHIVES = tuple(f"{theme}-{kind}" for theme in pack_inputs.REVIEWS for kind in ("windows.zip", "linux.tar.gz", "png.zip"))     # tests/test_site.py weighs them
KEYS = {"commit", "run", "shipped", "archives", "renders", "processor", "memory", "raised"}


def whole(value):
    return type(value) is int and value > 0


def text(value):
    return isinstance(value, str) and bool(value.strip())


def parse(data):
    """The limits by name, and the raises that the file explains."""
    try:
        file = json.loads(data)
        if type(file["raised"]) is not list:
            raise ValueError("raised needs a list")
        file.setdefault("archives", {})      # an older version has none, or those of fewer sets. problems() wants them all, unexplained() sees one that goes away
        if set(file) != KEYS or not text(file["commit"]) or not text(file["run"]):
            raise ValueError(f"needs exactly the keys {', '.join(sorted(KEYS))}")
        groups = {"shipped": {*FOLDERS, "all"}, "archives": set(ARCHIVES) & set(file["archives"]), "renders": set(CHECKS), "processor": set(CHECKS), "memory": set(CHECKS)}
        limits = {}
        for name, wanted in groups.items():
            if set(file[name]) != wanted:
                raise ValueError(f"{name} needs exactly {', '.join(sorted(wanted))}")
            for key, value in file[name].items():
                if name in ("processor", "memory"):
                    if type(value) is not list or len(value) != 3 or not all(map(whole, value)):
                        raise ValueError(f"{name}.{key} needs three readings above zero")
                    limits[f"{name}.{key}"] = 2 * max(value)
                elif not whole(value):
                    raise ValueError(f"{name}.{key} needs a whole number above zero")
                else:
                    limits[f"{name}.{key}"] = value if name == "renders" else tenth(value)
        for item in file["raised"]:
            if set(item) != {"limit", "from", "to", "reason", "commit"} or not text(item["reason"]) or not text(item["commit"]):
                raise ValueError("a line of raised needs limit, from, to, reason and commit")
        return limits, file
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        raise ValueError(f"{FILE}: {error}") from error


def tenth(value):
    return (value * 11 + 9) // 10


def unexplained(old, new):
    """Each limit that went up or away between two versions of the file without a new line of its own in raised."""
    (before, was), (after, now) = parse(old), parse(new)
    told = [item for item in now["raised"] if item not in was["raised"]]
    for name in sorted(before.keys() | after.keys()):
        a, b = before.get(name), after.get(name)
        if a is None:
            free = True  # a limit that did not exist holds something back
        elif b is None:
            free = False
        else:
            free = b <= a
        if free:
            continue
        if not any((item["limit"], item["from"], item["to"]) == (name, a, b) for item in told):
            yield f"{FILE}: {name} goes from {a} to {b} and no new line of raised says why"


def committed(root, revision):
    """The limits file of a revision, or None where the revision or the file is not there. Git that cannot tell is an error."""
    def git(*arguments):
        done = subprocess.run(["git", "--no-replace-objects", *arguments], cwd=root, capture_output=True)
        return done.returncode, done.stdout, done.stderr.decode(errors="replace").strip()
    code, _, said = git("rev-parse", "--quiet", "--verify", f"{revision}^{{commit}}")
    if code == 1 and not said:
        return None  # the first commit has no parent, and a new repository no HEAD
    if not code:
        code, listed, said = git("ls-tree", revision, "--", FILE)
        if not code and not listed:
            return None
    if not code:
        code, data, said = git("cat-file", "blob", f"{revision}:{FILE}")
    if code:
        raise ValueError(f"{FILE}: git cannot read it at {revision}: {said}")
    return data


def verdict(limits, script, used, timed):
    """Each limit of a check that one run of it went over. Time and memory count only where TIMED says so."""
    for name, unit in (("renders", "calls of rsvg-convert"), ("processor", "ms of processor time"), ("memory", "KB of memory")):
        if used[name] > limits[f"{name}.{script}"] and (timed or name == "renders"):
            yield f"limits: {name}.{script}: {used[name]} {unit}, where the limit is {limits[f'{name}.{script}']}"


def weight(place):
    """The bytes of a file, or of every file below a folder. A folder that cannot be read is an error."""
    def refuse(error):
        raise error
    if not place.is_dir():
        return place.lstat().st_size
    return sum(os.lstat(os.path.join(folder, name)).st_size for folder, _, names in os.walk(place, onerror=refuse) for name in names)


def problems(root):
    """Each value over its limit, and whatever hides one."""
    try:
        limits, file = parse((root / FILE).read_bytes())
    except (OSError, ValueError) as error:
        yield str(error) if str(error).startswith(FILE) else f"{FILE}: {error}"
        return
    if missing := sorted(set(ARCHIVES) - set(file["archives"])):
        yield f"{FILE}: archives has no {', '.join(missing)}"
        return
    try:
        sizes = {name: weight(root / name) for name in pack_inputs.shipped() if (root / name).exists()}  # tools/release.py misses a file, not this
    except OSError as error:
        yield f"limits: {error}"
        return
    for name, value in [*((name, sizes.get(name, 0)) for name in FOLDERS), ("all", sum(sizes.values()))]:
        if value > limits[f"shipped.{name}"]:
            yield f"limits: shipped.{name}: {value} bytes, where the limit is {limits[f'shipped.{name}']}"
    try:
        strange = {asset["source"].partition("/")[0] for asset in json.loads((root / "pack/manifest.json").read_bytes())["assets"]} - set(FOLDERS)
    except (OSError, ValueError, KeyError) as error:
        yield f"limits: pack/manifest.json: {error}"
        return
    for name in sorted(strange):
        yield f"limits: {name}/ holds assets and has no limit"


def spend(command, *, env=None, timeout=900, cwd=ROOT):
    """Processor time in ms and the memory of the largest process in KB, of a command and every child it waited for."""
    process = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    late, last = threading.Event(), [b""]

    def read():  # only the end is kept, however much it says
        while data := process.stdout.read1(65536):
            last[0] = (last[0] + data)[-300:]

    def stop():
        try:
            os.killpg(process.pid, signal.SIGKILL)  # the command and whatever it started
        except ProcessLookupError:
            pass
    timer = threading.Timer(timeout, lambda: (late.set(), stop()))
    timer.start()
    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    try:
        _, status, used = os.wait4(process.pid, 0)
    finally:
        timer.cancel()
        stop()
        reader.join(10)
        process.stdout.close()
    process.returncode = os.waitstatus_to_exitcode(status)
    said = " ".join(map(str, command))
    if late.is_set():
        raise ValueError(f"{said} was stopped after {timeout} s")
    if process.returncode:
        raise ValueError(f"{said} ended with {process.returncode}: {last[0].decode(errors='replace').strip()}")
    return dict(processor=max(1, round(1000 * (used.ru_utime + used.ru_stime))), memory=used.ru_maxrss)


def measure(script, timeout=900, root=ROOT):
    """What one run of a check costs. A small program in front of rsvg-convert counts its calls."""
    real = shutil.which("rsvg-convert")
    if not real:
        raise ValueError("Install librsvg2-bin for rsvg-convert")
    with tempfile.TemporaryDirectory(prefix="cursors-limits-") as folder:
        calls, front = Path(folder) / "calls", Path(folder) / "rsvg-convert"
        front.write_text(f'#!/bin/sh\necho >> "{calls}" || exit 1\nexec "{real}" "$@"\n')
        front.chmod(0o755)
        calls.touch()
        command = [sys.executable, "-B", script, *(["check"] if script == "tools/pack.py" else [])]
        used = spend(command, env={**os.environ, "PATH": f"{folder}:{os.environ['PATH']}"}, timeout=timeout, cwd=root)
        return dict(renders=len(calls.read_bytes()), **used)


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--measure", metavar="CHECK")
    args = parser.parse_args(arguments)
    for number in (signal.SIGTERM, signal.SIGHUP):  # so that a stop ends what is being measured too
        signal.signal(number, lambda number, _: sys.exit(128 + number))
    try:
        if args.measure:
            print(json.dumps(measure(args.measure)))
        elif found := list(problems(ROOT)):
            print("\n".join(found), file=sys.stderr)
            return 1
        else:
            print("limits: the pack stays within contract/limits.json")
    except (OSError, ValueError) as error:
        print(f"limits: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
