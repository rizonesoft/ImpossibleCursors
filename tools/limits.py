#!/usr/bin/env python3
"""Hold the pack and its checks to the limits of size and work in contract/limits.json.

That file holds what was measured. The limit follows from it: a tenth more for bytes, elements, paths and gradients, not
one more for the renders of a check, and twice the largest reading for processor time and memory. A value equal to its
limit passes. Time and memory depend on the computer, so tests/test_limits.py judges them on GitHub alone.

    python3 tools/limits.py                              name each file and drawing over its limit
    python3 tools/limits.py --measure tools/check.py     what one run of a check costs, as JSON
    python3 tools/limits.py --render FILE ...            the processor time of one render of each drawing, as JSON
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
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
FILE = "contract/limits.json"
FOLDERS = ("icons", "cursors", "identity", "wallpapers")
SHIPPED = (*FOLDERS, "contract", "defaults.json", "palette.json", "pack/manifest.json", "LICENSE", "CREDITS.md")  # tools/release.py archives these
WORK = ("bytes", "elements", "paths", "gradients")
CHECKS = ("tools/check.py", "tools/check_icons.py", "tools/consistency.py", "tools/pack.py")
KEYS = {"commit", "run", "shipped", "main", "small", "exceptions", "renders", "processor", "memory", "raised"}


def whole(value):
    return type(value) is int and value > 0


def text(value):
    return isinstance(value, str) and bool(value.strip())


def parse(data):
    """The limits by name, and the raises that the file explains."""
    try:
        file = json.loads(data)
        if set(file) != KEYS or not text(file["commit"]) or not text(file["run"]):
            raise ValueError(f"needs exactly the keys {', '.join(sorted(KEYS))}")
        groups = {"shipped": {*FOLDERS, "all"}, "main": set(WORK), "small": set(WORK), "renders": set(CHECKS),
                  "processor": {*CHECKS, "one render"}, "memory": set(CHECKS)}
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
        for path, item in file["exceptions"].items():
            if set(item) != {*WORK, "reason"} or not text(item["reason"]) or not all(item[key] == 0 and type(item[key]) is int or whole(item[key]) for key in WORK):
                raise ValueError(f"the exception {path} needs a reason, {', '.join(WORK)}")
            limits.update({f"{path}.{key}": tenth(item[key]) for key in WORK})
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
        exception = name.rpartition(".")[0] in {**was["exceptions"], **now["exceptions"]}
        if a is None:
            free = not exception  # a limit that did not exist holds something back, an exception lets something through
        elif b is None:
            free = exception
        else:
            free = b <= a
        if free:
            continue
        if not any((item["limit"], item["from"], item["to"]) == (name, a, b) for item in told):
            yield f"{FILE}: {name} goes from {a} to {b} and no new line of raised says why"


def drawing(path):
    data = path.read_bytes()
    tags = Counter(node.tag.rpartition("}")[2] for node in ElementTree.fromstring(data).iter() if isinstance(node.tag, str))
    return dict(bytes=len(data), elements=sum(tags.values()), paths=tags["path"],
                gradients=tags["linearGradient"] + tags["radialGradient"])


def weight(place):
    return sum(path.lstat().st_size for path in (place.rglob("*") if place.is_dir() else [place]) if not path.is_dir())


def problems(root):
    """Each value over its limit, and whatever hides one."""
    try:
        limits, file = parse((root / FILE).read_bytes())
    except (OSError, ValueError) as error:
        yield str(error) if str(error).startswith(FILE) else f"{FILE}: {error}"
        return
    try:
        sizes = {name: weight(root / name) for name in SHIPPED}
    except OSError as error:
        yield f"limits: {error}"
        return
    for name, value in [*((name, sizes[name]) for name in FOLDERS), ("all", sum(sizes.values()))]:
        if value > limits[f"shipped.{name}"]:
            yield f"limits: shipped.{name}: {value} bytes, where the limit is {limits[f'shipped.{name}']}"
    try:
        strange = {asset["source"].partition("/")[0] for asset in json.loads((root / "pack/manifest.json").read_bytes())["assets"]} - set(FOLDERS)
    except (OSError, ValueError, KeyError) as error:
        yield f"limits: pack/manifest.json: {error}"
        return
    for name in sorted(strange):
        yield f"limits: {name}/ holds assets and has no limit"
    seen = set()
    for path in sorted((root / "icons").glob("*/*.svg")):
        name = path.relative_to(root).as_posix()
        kind = {"": "main", ".16": "small", ".24": "small"}.get(Path(path.stem).suffix)
        if not kind:
            yield f"limits: {name}: a drawing for {Path(path.stem).suffix[1:]} px has no limit"
            continue
        try:
            values = drawing(path)
        except (OSError, ElementTree.ParseError) as error:
            yield f"limits: {name}: {error}"
            continue
        if name in file["exceptions"]:
            seen.add(name)
            if kind != "main" or all(values[key] <= limits[f"{kind}.{key}"] for key in WORK):
                yield f"limits: {name} needs no exception, or may have none"
        for key, value in values.items():
            limit = limits[f"{name if name in file['exceptions'] else kind}.{key}"]
            if value > limit:
                yield f"limits: {name}: {value} {key}, where the limit is {limit}"
    for name in sorted(file["exceptions"].keys() - seen):
        yield f"limits: {name} has an exception and is no drawing"


def spend(command, *, env=None, timeout=900, stdin=None, cwd=ROOT):
    """Processor time in ms and the memory of the largest process in KB, of a command and every child it waited for."""
    with tempfile.TemporaryFile() as output:
        process = subprocess.Popen(command, cwd=cwd, env=env, stdin=stdin or subprocess.DEVNULL, stdout=output,
                                   stderr=subprocess.STDOUT, start_new_session=True)
        late = threading.Event()

        def stop():
            try:
                os.killpg(process.pid, signal.SIGKILL)  # the command and whatever it started
            except ProcessLookupError:
                pass
        timer = threading.Timer(timeout, lambda: (late.set(), stop()))
        timer.start()
        try:
            _, status, used = os.wait4(process.pid, 0)
        finally:
            timer.cancel()
            stop()
        process.returncode = os.waitstatus_to_exitcode(status)
        said = " ".join(map(str, command))
        if late.is_set():
            raise ValueError(f"{said} was stopped after {timeout} s")
        if process.returncode:
            output.seek(0)
            raise ValueError(f"{said} ended with {process.returncode}: {output.read()[-300:].decode(errors='replace').strip()}")
    return dict(processor=max(1, round(1000 * (used.ru_utime + used.ru_stime))), memory=used.ru_maxrss)


def measure(script, timeout=900, root=ROOT):
    """What one run of a check costs. A small program in front of rsvg-convert counts its calls."""
    real = shutil.which("rsvg-convert")
    if not real:
        raise ValueError("Install librsvg2-bin for rsvg-convert")
    with tempfile.TemporaryDirectory(prefix="brand-limits-") as folder:
        calls, front = Path(folder) / "calls", Path(folder) / "rsvg-convert"
        front.write_text(f'#!/bin/sh\necho >> "{calls}" || exit 1\nexec "{real}" "$@"\n')
        front.chmod(0o755)
        calls.touch()
        command = [sys.executable, "-B", script, *(["check"] if script == "tools/pack.py" else [])]
        used = spend(command, env={**os.environ, "PATH": f"{folder}:{os.environ['PATH']}"}, timeout=timeout, cwd=root)
        return dict(renders=len(calls.read_bytes()), **used)


def one_render(path, limit=None):
    """The least of up to three readings, so that one busy moment of the computer accuses no drawing."""
    readings = []
    while not readings or limit is not None and readings[-1] > limit and len(readings) < 3:
        readings.append(spend(["rsvg-convert", "-w", "256", "-h", "256", path], timeout=60)["processor"])
    return min(readings)


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--measure", metavar="CHECK")
    parser.add_argument("--render", nargs="+", metavar="FILE", type=Path)
    args = parser.parse_args(arguments)
    try:
        if args.measure:
            print(json.dumps(measure(args.measure)))
        elif args.render:
            limit = parse((ROOT / FILE).read_bytes())[0]["processor.one render"]
            print(json.dumps({path.as_posix(): one_render(path.resolve(), limit) for path in args.render}))
        elif found := list(problems(ROOT)):
            print("\n".join(found), file=sys.stderr)
            return 1
        else:
            print("limits: the pack and its drawings stay within contract/limits.json")
    except (OSError, ValueError) as error:
        print(f"limits: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
