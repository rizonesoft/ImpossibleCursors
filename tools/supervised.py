"""Run a converter with bounded process lifetime."""
import os
from pathlib import Path
import select
import signal
import subprocess
import tempfile


def supervised(command, source, timeout, *, env=None):
    """A Linux group leader watches both the caller and the converter, even on SIGKILL."""
    with (tempfile.TemporaryFile() as stream, tempfile.TemporaryFile() as output,
          tempfile.TemporaryFile() as result):
        stream.write(source)
        stream.seek(0)
        parent = os.pidfd_open(os.getpid())
        try:
            leader = os.fork()
        finally:
            if 'leader' not in locals() or leader:
                os.close(parent)
        if leader == 0:
            outcome = b'failed'
            try:
                os.setsid()
                child = subprocess.Popen(command, stdin=stream, stdout=output, env=env)
                poll = select.poll()
                poll.register(parent, select.POLLIN)
                done = os.pidfd_open(child.pid)
                poll.register(done, select.POLLIN)
                if (done, select.POLLIN) not in poll.poll(int(timeout * 1000)):
                    os.killpg(os.getpid(), signal.SIGKILL)
                if child.wait() == 0:
                    outcome = b'ok'
            finally:
                # The supervisor is in the group too. Send the exit result first.
                try:
                    os.write(result.fileno(), outcome)
                finally:
                    if os.getpgrp() == os.getpid():
                        os.killpg(os.getpid(), signal.SIGKILL)
                    os._exit(1)
        try:
            _, status = os.waitpid(leader, 0)
        except BaseException:
            try:
                os.killpg(leader, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.waitpid(leader, 0)
            raise
        result.seek(0)
        outcome = result.read()
        if not outcome and os.WIFSIGNALED(status):
            raise subprocess.TimeoutExpired(command, timeout)
        if outcome != b'ok':
            raise ValueError(f'{Path(command[0]).name} failed')
        output.seek(0)
        return output.read()
