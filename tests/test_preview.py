"""The preview's converter: it is bounded, leaves no process behind and is known by its libraries."""
import os
import sys
from pathlib import Path

import pytest
from gitfixtures import REPO



def test_timeout_stops_converter_group(tmp_path):
    import subprocess
    import time
    import preview

    child = tmp_path / 'child'
    fake = tmp_path / 'slow'
    fake.write_text(f"""#!{sys.executable}
import os, time
from pathlib import Path
if not os.fork():
    Path({str(child)!r}).write_text(str(os.getpid()))
time.sleep(3)
""")
    fake.chmod(0o755)
    start = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        preview.convert(fake, b'', 16, timeout=0.75)
    assert time.monotonic() - start < 2.5
    import select
    try:
        fd = os.pidfd_open(int(child.read_text()))
    except ProcessLookupError:
        return  # Already reaped.
    try:
        exited = select.poll()
        exited.register(fd, select.POLLIN)
        assert exited.poll(500), 'converter descendant still running'
    finally:
        os.close(fd)


def test_renderer_cancellation(tmp_path):
    import signal
    import subprocess
    import time
    fake = tmp_path / 'slow'
    started = tmp_path / 'started'
    escaped = tmp_path / 'escaped'
    fake.write_text(f"""#!{sys.executable}
import os, time
from pathlib import Path
if not os.fork():
    Path({str(started)!r}).write_text(str(os.getpgrp()))
    time.sleep(1)
    Path({str(escaped)!r}).touch()
time.sleep(3)
""")
    fake.chmod(0o755)
    with subprocess.Popen([sys.executable, '-B', '-c',
                           "import preview,sys;preview.convert(sys.argv[1],b'',16)", str(fake)],
                          cwd=REPO / 'tools', start_new_session=True) as proc:
        try:
            end = time.monotonic() + 5
            while not started.exists() and time.monotonic() < end:
                time.sleep(0.02)
            assert started.exists()
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=3)
            time.sleep(1.2)
            assert not escaped.exists()
        finally:
            for group in {proc.pid, int(started.read_text()) if started.exists() else proc.pid}:
                try:
                    os.killpg(group, signal.SIGKILL)
                except ProcessLookupError:
                    pass


def test_renderer_identity_includes_linked_libraries(tmp_path, monkeypatch):
    import preview
    library = tmp_path / 'library.so'
    converter = tmp_path / 'rsvg-convert'
    converter.write_bytes(b'\x7fELF')
    monkeypatch.setattr(preview, 'supervised',
                        lambda *args: f'library.so => {library} (0x1)\n'.encode())
    library.write_bytes(b'first')
    read = Path.read_bytes
    reads = []

    def track(path):
        if path == converter:
            reads.append(path)
        return read(path)

    monkeypatch.setattr(Path, 'read_bytes', track)
    initial = preview.renderer_key(converter)
    assert reads == [converter]
    library.write_bytes(b'second')
    assert preview.renderer_key(converter) != initial


@pytest.mark.parametrize('status', [0, 1])
def test_helper_after_launcher_exit(tmp_path, status):
    import time
    import signal
    import supervised

    escaped = tmp_path / 'escaped'
    started = tmp_path / 'group'
    script = f"""
import os, time
from pathlib import Path
Path({str(started)!r}).write_text(str(os.getpgrp()))
if os.fork():
    os._exit({status})
time.sleep(0.4)
Path({str(escaped)!r}).touch()
"""
    try:
        if status:
            with pytest.raises(ValueError):
                supervised.supervised([sys.executable, '-c', script], b'', 3)
        else:
            supervised.supervised([sys.executable, '-c', script], b'', 3)
        time.sleep(0.6)
        assert not escaped.exists()
    finally:
        if started.exists():
            try:
                os.killpg(int(started.read_text()), signal.SIGKILL)
            except ProcessLookupError:
                pass
