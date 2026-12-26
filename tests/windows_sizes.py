"""What Windows loads from the files of a set at each of their sizes: python tests/windows_sizes.py mac

In each of the 17 roles: the width, the point that clicks and the pixels of a still pointer, and those of every picture of a
moving one with their order and times, against the files, whose pixels tools/check.py compares with the drawings. It runs on
Windows and in WSL."""
import base64
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import wincursor  # noqa: E402
from gitfixtures import run_tree  # noqa: E402

SCALES = (100, 125, 150, 200, 300)
ENLARGED = {40: 32, 256: 96}

# What each file has to hold, in the words of this file: not from catalogue.json or tools/xcursor.py, which could be wrong.
FIVE = (24, 32, 48, 64, 96)
EVERY = (24, 32, 40, 48, 64, 80, 96, 112, 128, 144, 160, 176, 192, 208, 224, 240, 256)     # each step of the slider of Windows, and 24 and 40
STILL = ("arrow", "help", "crosshair", "text", "pen", "unavailable", "vertical", "horizontal", "nwse", "nesw", "move", "alternate", "hand", "pin", "person")
# The largest step of the slider that is still drawn in a pointer that moves: Windows scales the ones above it that are not
# 128, 192 or 256, because it loads no animation with more in front of its last size (docs/cursors.md).
MOVING = {"desktop": {"working": 240, "busy": 224}, "windows-11": {"working": 208, "busy": 160}, "mac": {"working": 176, "busy": 112}}


def expected(theme, role):
    """The sizes in the file of a role, and how many pictures it has."""
    if theme == "linux":
        return FIVE, 1 if role in STILL else 60
    if role in STILL:
        return EVERY, 1
    return tuple(n for n in EVERY if n in (*FIVE, 40, 128, 192, 256) or n <= MOVING[theme][role]), 24


def inventory(path, sizes, count):
    """What the file has too much or too little. Read here by itself, because tools/wincursor.py also wrote it."""
    data, pictures = path.read_bytes(), []
    if data[:4] == b"RIFF":
        at = data.index(b"framicon") + 4
        while data[at:at + 4] == b"icon":
            length = struct.unpack_from("<I", data, at + 4)[0]
            pictures.append(data[at + 8:at + 8 + length])
            at += 8 + length + length % 2
        if data[at:]:
            yield f"{path.name}: something stands behind its pictures"
    else:
        pictures.append(data)
    if len(pictures) != count:
        yield f"{path.name}: {len(pictures)} pictures, not {count}"
    for step, picture in enumerate(pictures):
        found = sorted({picture[6 + 16*i] or 256 for i in range(struct.unpack_from("<H", picture, 4)[0])})
        if found != list(sizes):
            yield f"{path.name}, picture {step}: the sizes {found}, not {list(sizes)}"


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


def incomplete(theme, folder):
    """What is missing or too much in the files of the 17 roles."""
    return [fault for role in (*STILL, "working", "busy")
            for fault in inventory(folder / f"{role}{'.cur' if role in STILL else '.ani'}", *expected(theme, role))]


def still(path, sizes, wanted):
    """Each size at which Windows loads something else from PATH than the pictures WANTED."""
    said = ask([f"$file={native(path)}", *(f"[CursorProbe]::Pixels($file,{size})" for size in sizes)])
    for size, line, frame in zip(sizes, said[:-1], wanted, strict=True):
        width, x, y, pixels = line.split()
        if (int(width), int(x), int(y)) != (size, frame.x, frame.y):
            yield f"{path.name} at {size}: Windows loads {width} pixels with the point {x}, {y}, not {frame.x}, {frame.y}"
        elif differs(pixels, frame.image):
            yield f"{path.name} at {size}: Windows shows another picture"


def moving(path, sizes, frames, ticks):
    """The same for each picture of a pointer that moves, and for how long it stands."""
    for i, size in enumerate(sizes):
        said = ask([f"[CursorProbe]::Frames({native(path)},{size})"])
        for step, (line, frame, tick) in enumerate(zip(said[:-1], frames, ticks, strict=True)):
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
    folder = ROOT / f"cursors/{theme}/windows"
    asked = [int(n) for n in ask([f"[CursorProbe]::Asked({scale})" for scale in SCALES])[:len(SCALES)]]
    yield from (f"Windows asks for {n} at {scale} percent" for n, scale in zip(asked, SCALES) if n not in expected(theme, "arrow")[0])
    if wrong := incomplete(theme, folder):
        yield from wrong
        return
    for role in STILL:
        path, sizes = folder / f"{role}.cur", expected(theme, role)[0]
        yield from still(path, sizes, wincursor.read_cur(path.read_bytes(), sizes))
    if theme == "linux":        # the probe reads 24 pictures of a moving pointer; the 60 of this set are not drawn here
        return
    for role in ("working", "busy"):
        path, sizes = folder / f"{role}.ani", expected(theme, role)[0]
        yield from moving(path, sizes, *wincursor.read_ani(path.read_bytes(), sizes))
    sizes = expected(theme, "arrow")[0]
    arrow = wincursor.read_cur((folder / "arrow.cur").read_bytes(), sizes)
    frames, ticks = wincursor.read_ani((folder / "busy.ani").read_bytes(), expected(theme, "busy")[0])
    # And what this has to notice: a size that is only a smaller one, enlarged.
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
    print("\n".join(found) or f"{sys.argv[1]}: Windows loads {', '.join(map(str, expected(sys.argv[1], 'arrow')[0]))} pixels as they are drawn")
    sys.exit(bool(found))
