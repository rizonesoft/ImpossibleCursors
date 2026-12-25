"""What Windows loads from the files of a set at each of its sizes: python tests/windows_sizes.py mac

The width, the point that clicks and the pixels of a still pointer, and those of every picture of a moving one with their
order and times, against the files, whose pixels tools/check.py compares with the drawings. It runs on Windows and in WSL."""
import base64
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import wincursor  # noqa: E402
import xcursor  # noqa: E402
from gitfixtures import run_tree  # noqa: E402

SCALES = (100, 125, 150, 200, 300)
ENLARGED = {40: 32, 256: 96}


def native(path):
    if sys.platform != "win32":
        code, path, said = run_tree(["wslpath", "-w", str(path)], timeout=600)
        assert not code, said
    return "'" + str(path).strip().replace("'", "''") + "'"


def ask(lines):
    shell = shutil.which("pwsh.exe") or shutil.which("powershell.exe")
    script = "; ".join(["$ErrorActionPreference='Stop'", f"Add-Type -Path {native(ROOT / 'tests/CursorProbe.cs')}", *lines])
    code, out, said = run_tree([shell, "-NoProfile", "-NonInteractive", "-Command", script], timeout=600)
    assert not code, said
    return out.split("\n")


def differs(pixels, image):
    """Windows and Pillow can round a colour times its alpha differently, by one."""
    want = image.convert("RGBa").tobytes("raw", "BGRa")
    return max(map(abs, map(int.__sub__, base64.b64decode(pixels, validate=True), want))) > 1


def still(path, sizes, wanted):
    """Each size at which Windows loads something else from PATH than the pictures WANTED."""
    said = ask([f"[CursorProbe]::Pixels({native(path)},{size})" for size in sizes])
    for size, line, frame in zip(sizes, said, wanted):
        width, x, y, pixels = line.split()
        if (int(width), int(x), int(y)) != (size, frame.x, frame.y):
            yield f"{path.name} at {size}: Windows loads {width} pixels with the point {x}, {y}, not {frame.x}, {frame.y}"
        elif differs(pixels, frame.image):
            yield f"{path.name} at {size}: Windows shows another picture"


def moving(path, sizes, frames, ticks):
    """The same for each picture of a pointer that moves, and for how long it stands."""
    for i, size in enumerate(sizes):
        said = ask([f"[CursorProbe]::Frames({native(path)},{size})"])
        for step, (line, frame, tick) in enumerate(zip(said, frames, ticks)):
            rate, width, x, y, pixels = line.split()
            want = frame[i]
            if (int(rate), int(width), int(x), int(y)) != (tick, size, want.x, want.y):
                yield f"{path.name} at {size}, picture {step}: {rate} ticks, {width} pixels and the point {x}, {y}, not {tick}, {size} and {want.x}, {want.y}"
            elif differs(pixels, want.image):
                yield f"{path.name} at {size}, picture {step}: Windows shows another one"


def leftovers():
    """Whether a command that is stopped for its time takes what it started with it, on Windows itself."""
    try:
        run_tree([shutil.which("cmd.exe"), "/c", "cmd /c ping -n 97 127.0.0.1"], timeout=5)
        yield "a command of 96 seconds was not stopped after 5"
    except subprocess.TimeoutExpired:
        if "PING" in subprocess.run(["tasklist", "/FI", "IMAGENAME eq PING.EXE"], capture_output=True, text=True, timeout=60).stdout.upper():
            yield "a command that was stopped left its child running"


def faults(theme):
    folder, sizes = ROOT / f"cursors/{theme}/windows", xcursor.sizes(ROOT, theme)
    asked = [int(n) for n in ask([f"[CursorProbe]::Asked({scale})" for scale in SCALES])[:len(SCALES)]]
    yield from (f"Windows asks for {n} at {scale} percent" for n, scale in zip(asked, SCALES) if n not in sizes)
    arrow = wincursor.read_cur((folder / "arrow.cur").read_bytes(), sizes)
    yield from still(folder / "arrow.cur", sizes, arrow)
    frames, ticks = wincursor.read_ani((folder / "busy.ani").read_bytes(), sizes)
    if len(frames) == 24:       # what the probe reads; the 60 of the Linux set are not drawn here
        yield from moving(folder / "busy.ani", sizes, frames, ticks)
    # And what this has to notice: a size that is only a smaller one, enlarged.
    if set(ENLARGED) <= set(sizes):
        with tempfile.TemporaryDirectory(dir=ROOT / "build" if (ROOT / "build").is_dir() else ROOT) as place:
            soft = {s: arrow[sizes.index(small)].image.resize((s, s)) for s, small in ENLARGED.items()}
            wrong = Path(place) / "arrow.cur"
            wrong.write_bytes(wincursor.cur([f._replace(image=soft.get(s, f.image)) for s, f in zip(sizes, arrow)]))
            if len(list(still(wrong, sizes, arrow))) != len(ENLARGED):
                yield "a picture that is only enlarged was not noticed"
            # Its pictures are right, and the point of one of them is one pixel beside.
            steps = [[f._replace(x=f.x + (n == 5)) for f in step] for n, step in enumerate(frames)]
            wrong = Path(place) / "busy.ani"
            wrong.write_bytes(wincursor.ani([wincursor.cur(step) for step in steps], [30] * len(steps)))
            if len(list(moving(wrong, sizes[:1], frames, ticks))) != 1:
                yield "a point beside the right one in a pointer that moves was not noticed"


if __name__ == "__main__":
    found = [*faults(sys.argv[1]), *(leftovers() if sys.platform == "win32" else ())]
    print("\n".join(found) or f"{sys.argv[1]}: Windows loads {', '.join(map(str, xcursor.sizes(ROOT, sys.argv[1])))} pixels as they are drawn")
    sys.exit(bool(found))
