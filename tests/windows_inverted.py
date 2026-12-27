"""What Windows does with the inverted look of a set: python tests/windows_inverted.py <its archive for Windows>

Each of its files at 32, 48 and 96 pixels, and two pictures of a moving one, on white, on black, on a colour and on a pattern:
each pixel is turned round where the file says so, and stays as it was everywhere else. It runs on Windows and in WSL, and
nobody's own pointer is touched."""
import base64
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
from plain import one_bit
from windows_sizes import ROOT, ask, native

SIZES = (32, 48, 96)


def grounds(size):
    """The four screens of CursorProbe.cs, blue first."""
    y, x = np.mgrid[:size, :size]
    flat = [np.broadcast_to(np.array(c, np.uint8), (size, size, 3)) for c in ((255, 255, 255), (0, 0, 0), (20, 100, 200))]
    return [*flat, np.stack([x*7 + y*13, x*29 + y*3, x*5 + y*31], axis=-1).astype(np.uint8)]


def faults(path, *, turn=lambda mask: mask):
    """TURN changes what is expected, to see that a difference is noticed."""
    data = path.read_bytes()
    steps = [one_bit(icon[4:]) for icon in data.split(b"icon")[1:]] if data[:4] == b"RIFF" else [one_bit(data)]
    wanted = [(size, step) for size in SIZES for step in ((0, 7) if len(steps) > 1 else (0,))]
    said = iter(ask([f"$file={native(path)}", *(f"[CursorProbe]::Turned($file,{size},{step})" for size, step in wanted)]))
    for size, step in wanted:
        (x, y), mask = steps[step][size]
        if (shape := next(said).strip()) != f"{size} {2 * size} {x} {y}":
            yield f"{path.name} at {size}: Windows loads {shape}, not {size} {2 * size} {x} {y}"
        for kind, ground in enumerate(grounds(size)):
            got = np.frombuffer(base64.b64decode(next(said)), np.uint8).reshape(size, size, 4)[..., :3]
            if wrong := int((got != np.where(turn(mask)[..., None], 255 - ground, ground)).any(axis=-1).sum()):
                yield f"{path.name} at {size}, picture {step}, on ground {kind}: {wrong} pixels are others"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ROOT / "build" if (ROOT / "build").is_dir() else ROOT) as place:
        with zipfile.ZipFile(sys.argv[1]) as pack:
            pack.extractall(place)
        files = sorted(p for p in Path(place).iterdir() if p.suffix in (".cur", ".ani"))
        found = [fault for path in files for fault in faults(path)]
        if len(files) != 24:
            found.append(f"{len(files)} pointers, not 24")
        # What this has to notice: a pointer that is turned one pixel beside.
        if len(list(faults(Path(place) / "arrow.cur", turn=lambda mask: np.roll(mask, 1, axis=1)))) != 4 * len(SIZES):
            found.append("a mask that lies one pixel beside was not noticed")
    print("\n".join(found) or f"{sys.argv[1]}: Windows inverts what is behind {len(files)} pointers, on four grounds, pixel by pixel")
    sys.exit(bool(found))
