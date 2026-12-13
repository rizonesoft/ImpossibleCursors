#!/usr/bin/env python3
"""Prove the cross-repository Needs in todo/plan.json from committed refs, offline: python3 tools/os_probe.py <command>

  locate              print the Impossible OS checkout
  contract            met when the OS origin/main holds docs/design/brand-contract.json
  app-pulls           met when every program in the committed consumers.json takes impossible-brand/ pull requests
  sdk-pulls           met when Impossible SDK takes impossible-brand/ pull requests
  designs <set>       met when design/<set>.json and every file it lists are committed on this repository's HEAD
  fetch               refresh origin/main of the OS and every consumer checkout (network, bounded)

Each probe prints one line and exits 0 when met, 1 when not (or when it cannot tell). Probes read committed objects
only (`origin/main`, `HEAD`, and consumers.json as committed on HEAD), never a working tree another session may be
editing, and never fetch: a partial clone's missing object is a refusal, not a download. A remote change is seen
after the next `fetch`, which D01 T01 §7 runs before every unattended run.

Where is the OS? `paths.impossible_os` in `.conclave/local.toml` (ignored by git, one per machine) wins. Without it,
`../*` and `../../*/*` are searched for a checkout whose `origin` names rizonesoft/impossible-os.

A probe ends within an 8-second deadline (the graph allows 10), the search included, each git call within the lesser
of 3 seconds and the time left, and every git call runs in its own process group, killed with its children on a
timeout.
"""
import argparse
import datetime
import errno
import functools
import json
import os
import re
import signal
import subprocess
import sys
import ctypes
import multiprocessing
import time
import tempfile
import tomllib
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).parents[1]  # resolved inside the watchdog, never at import
OS_REMOTE = "rizonesoft/impossible-os"
CONTRACT = "docs/design/brand-contract.json"
PROMPT = "docs/unattended-prompt.md"
RULE = "Take only branches named"
BRAND_PREFIX = "impossible-brand/"
DEADLINE_SECONDS = 7.5  # the probe's own clock; the watchdog in main() ends the process at WATCHDOG_SECONDS
WATCHDOG_SECONDS = 8.0
CALL_SECONDS = 3.0
FETCH_SECONDS = 20.0
# Forget the calling checkout and object store. Keep command-scoped Git configuration
# intact because it also carries transport restrictions, remote settings and mirror rules.
LOCAL_GIT_ENV = frozenset("""
    GIT_ALTERNATE_OBJECT_DIRECTORIES
    GIT_OBJECT_DIRECTORY GIT_DIR GIT_WORK_TREE GIT_IMPLICIT_WORK_TREE GIT_GRAFT_FILE
    GIT_INDEX_FILE GIT_NO_REPLACE_OBJECTS GIT_REPLACE_REF_BASE GIT_PREFIX GIT_SHALLOW_FILE
    GIT_COMMON_DIR GIT_QUARANTINE_PATH GIT_NAMESPACE
""".split())
MAIN_REFSPEC = "+refs/heads/main:refs/remotes/origin/main"
KINDS = ("os", "sdk", "program")
SET_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class NotMet(Exception):
    """The Need is not met, or cannot be established; the message is the one line printed."""


class NotCommitted(NotMet):
    """The file is absent from the commit (as opposed to present but unreadable)."""


class Clock:
    def __init__(self, seconds):
        self.end = time.monotonic() + seconds

    def left(self):
        return self.end - time.monotonic()

    def check(self):
        if self.left() <= 0:
            raise NotMet("deadline: the probe ran out of time")


# Recognize diagnostic fields, never arbitrary substrings of a URL, path or hostname.
# Git adds a generic failure after a transport error. Keep that as a last resort.
SYSTEM_ERRORS = {os.strerror(number).lower() for number in errno.errorcode}
TRANSPORT_CAUSES = {
    "bad port": "invalid SSH port",
    "bad owner or permissions": "invalid SSH file ownership or permissions",
    "option requires an argument": "invalid SSH command option",
    "hostname contains invalid characters": "invalid SSH hostname",
    "no matching cipher found": "no compatible SSH cipher",
    "no matching mac found": "no compatible SSH MAC",
    "unable to negotiate": "SSH negotiation failed",
    "transport not allowed": "transport prohibited by Git policy",
    "bad object": "invalid local Git object",
    "bad config line": "invalid Git configuration",
    "could not lock config file": "cannot lock Git configuration",
    "early eof": "incomplete transfer",
    "the remote end hung up unexpectedly": "remote disconnected",
    "unexpected disconnect": "remote disconnected",
    "no matching host key type found": "no compatible SSH host key type",
    "no matching key exchange method found": "no compatible SSH key exchange",
    "too many authentication failures": "too many authentication failures",
    "host key verification failed": "host key verification failed",
    "remote host identification has changed": "remote host identification changed",
    "authentication failed": "authentication failed",
    "could not read username": "authentication failed",
    "could not read password": "authentication failed",
    "permission denied": "access denied",
    "access denied": "access denied",
    "repository not found": "remote repository unavailable",
    "does not appear to be a git repository": "remote repository unavailable",
    "couldn't find remote ref": "remote branch main missing",
    "could not resolve proxy": "proxy lookup failed",
    "could not resolve host": "host lookup failed",
    "could not resolve hostname": "host lookup failed",
    "name or service not known": "host lookup failed",
    "temporary failure in name resolution": "host lookup failed",
    "certificate has expired": "certificate expired",
    "certificate is not yet valid": "certificate not yet valid",
    "self-signed certificate": "self-signed certificate",
    "unable to get local issuer certificate": "missing certificate issuer",
    "certificate verification failed": "certificate verification failed",
    "connection timed out": "connection timed out",
    "operation timed out": "connection timed out",
    "timeout was reached": "connection timed out",
    "no route to host": "no route to host",
    "network is unreachable": "network unreachable",
    "connection refused": "connection refused",
    "connection reset": "connection reset",
    "connection closed": "connection closed",
    "broken pipe": "broken pipe",
    "read-only file system": "read-only file system",
    "no space left": "no disk space",
    "disk quota exceeded": "disk quota exceeded",
}
TRANSPORT_SUMMARIES = {
    "cannot lock ref": "cannot lock local reference",
    "ssl certificate": "certificate verification failed",
    "server certificate": "certificate verification failed",
    "failed to connect": "connection failed",
    "couldn't connect": "connection failed",
    "unable to fork": "cannot start transport process",
    "could not read from remote repository": "cannot read remote repository",
}


def operation_context(line):
    """Identify the operation and object type without including its operand."""
    if line.startswith(('identity file ', 'warning: identity file ')):
        return 'SSH identity file'
    if line.startswith(('load key ', 'load pubkey ', 'sign_and_send_pubkey:')):
        return 'SSH key'
    match = re.match(r"(?:cannot|can't|could not|unable to|failed to) "
                     r"(exec|spawn|run|fork|open|read|write|create|lock|rename|remove|access)\b\s*(.*)", line)
    if not match:
        return None
    verb, operand = match.groups()
    if verb in ('exec', 'spawn', 'run', 'fork'):
        return 'cannot execute transport'
    for prefix, role in (
        ('user config file', 'SSH user config'), ('system config file', 'SSH system config'),
        ('config file', 'Git config'), ('config lock', 'Git config lock'),
        ('ref ', 'Git reference'), ('object ', 'Git object'), ('directory ', 'directory'),
        ('username', 'username'), ('password', 'password'),
    ):
        if operand.startswith(prefix):
            return f'cannot {verb} {role}'
    return f'cannot {verb} file'


def transport_fields(line):
    """Separate quoted operands, transport headers and nested system errors."""
    if line.startswith("unable to access '"):
        _, separator, line = line.rpartition("': ")
        if not separator:
            return
    elif line.startswith("'"):
        _, separator, line = line.rpartition("' ")
        if not separator:
            return
    # A system error can contain its own colon. Match the complete suffix before splitting.
    system_error = next((reason for reason in SYSTEM_ERRORS if line.endswith(": " + reason)), None)
    if system_error:
        yield operation_context(line), system_error
    if re.fullmatch(r"transport '[^']+' not allowed", line):
        yield None, "transport not allowed"
        return
    # Work from the innermost cause out, keeping paths and endpoint names out of the result.
    line = line.replace("the requested url returned error: ", "the requested url returned error ")
    for field in reversed(line.split(': ')):
        yield None, field.strip(' .!@')


@functools.lru_cache(maxsize=1)
def public_git_settings():
    """Use Git's built-in setting names only. Never enumerate configured keys or values."""
    try:
        code, output = run_git(['help', '--config'], Path(__file__).parent, CALL_SECONDS)
    except NotMet:
        return {}
    if code:
        return {}
    return {name.lower(): name for name in output.decode('ascii', 'ignore').splitlines()
            if re.fullmatch(r'[\w-]+\.(?:<\w+>\.)?[\w-]+', name)}


def configuration_failure(line):
    if line.startswith('unknown fetch negotiation algorithm'):
        return 'invalid Git setting fetch.negotiationAlgorithm'
    match = re.match(r"(?:bad .*?config value .* for |(?:invalid|unknown|bad) value for (?:config )?)'([^']+)'", line)
    if not match:
        return None
    settings = public_git_settings()
    key = match[1]
    name = settings.get(key)
    if not name and key.count('.') >= 2:
        section, option = key.partition('.')[0], key.rpartition('.')[2]
        name = settings.get(f'{section}.<name>.{option}') or settings.get(f'{section}.<url>.{option}')
    return f'invalid Git setting {name}' if name else 'invalid Git configuration value'


def transport_diagnosis(line):
    """Rank a single record by specificity. Never copy unknown text or operand values."""
    line = re.sub(r'^(?:fatal|error|remote|ssh):\s*', '', line).rstrip('.')
    setting = configuration_failure(line)
    if setting:
        return 5, setting
    # OpenSSH reports "command-line line N" or "file line N".
    # Shell wrappers delimit the source with a colon ("bash: line N", "sh: N").
    config = re.fullmatch(r"(?:command-line:?|.+?[^:])\s+line [0-9]+:\s*(.*)", line)
    location = re.fullmatch(r".+?:\s*(?:line )?[0-9]+:\s*(.*)", line)
    if config or location:
        detail = (config or location)[1]
        if detail.startswith('bad configuration option'):
            return 5, 'invalid SSH configuration option'
        if config:
            return 5, 'invalid SSH configuration'
        if detail.startswith(('syntax error', 'unexpected eof', 'parse error')):
            return 5, 'cannot execute transport helper: shell syntax error'
        if detail.endswith((': not found', ': command not found')) or detail.startswith('command not found:'):
            return 5, 'cannot execute transport helper: command not found'
        for reason in SYSTEM_ERRORS:
            if detail.endswith(': ' + reason):
                return 5, 'cannot execute transport helper: ' + reason
        if detail.startswith(('bad ', 'invalid ', 'unsupported ', 'no argument after keyword',
                              'garbage at end of line', 'missing argument', 'keyword ')):
            return 5, 'invalid SSH configuration'
        line = detail
    if re.match(r"^(?:bad|invalid|unsupported|unknown|illegal|unrecognized) .*(?:option|argument|configuration|algorithm|specification)", line):
        return 4, 'invalid SSH command option'
    for operation, field in transport_fields(line):
        if operation:
            return 5, f"{operation}: {field}"
        status = re.match(r"(?:the requested url returned error|(?:rpc failed; )?http(?:/[0-9.]+)?)\s+([1-5][0-9]{2})\b", field)
        if status:
            return 4, f"HTTP {int(status[1])}"
        curl = re.match(r"(?:rpc failed; )?curl \(?([0-9]{1,3})\b", field)
        if curl:
            return 4, f"curl {int(curl[1])}"
        for prefix, cause in TRANSPORT_CAUSES.items():
            if field == prefix or field.startswith(prefix + ' '):
                return 4, cause
        if field in SYSTEM_ERRORS:
            return 4, field
        for prefix, cause in TRANSPORT_SUMMARIES.items():
            if field == prefix or field.startswith(prefix + ' '):
                return (1 if prefix == "could not read from remote repository" else 3), cause
    return 0, None


def fetch_reason(stderr, code):
    """Prefer specific failures, then transport summaries, warnings and Git's generic footer."""
    best = 0
    reason = f"unrecognized transport error (Git exit {code})"
    for raw in stderr.decode('utf-8', 'replace').lower().splitlines():
        line = raw.strip()
        warning = re.match(r'^(?:(?:remote|ssh):\s*)?warning:\s*', line)
        rank, cause = transport_diagnosis(line[warning.end():] if warning else line)
        if warning:
            rank = min(rank, 2)
        if rank > best:
            best, reason = rank, cause
    return reason


def run_git(args, cwd, limit, clock=None, offline=True, extra_env=None):
    """Run git in its own process group; on a timeout kill the whole group. Returns (returncode, stdout bytes).
    A commit id always means its own object (GIT_NO_REPLACE_OBJECTS: `git replace` never substitutes another), and
    offline calls may not fetch a missing object of a partial clone (GIT_NO_LAZY_FETCH)."""
    if clock is not None:
        clock.check()
        limit = min(limit, clock.left())
    env = {key: value for key, value in os.environ.items() if key not in LOCAL_GIT_ENV}
    env["GIT_NO_REPLACE_OBJECTS"] = "1"
    if extra_env:
        env.update(extra_env)
    if offline:
        env["GIT_NO_LAZY_FETCH"] = "1"
    try:
        proc = subprocess.Popen(["git", "-C", str(cwd), *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, start_new_session=True, env=env)
    except OSError as error:
        raise NotMet(f"git could not start: {error}") from None
    try:
        out, err = proc.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        kill_group(proc.pid)
        proc.communicate()
        raise NotMet(f"deadline: git {' '.join(args[:2])} in {cwd} took longer than {limit:.1f} s") from None
    if proc.returncode and args[0] == "fetch":
        raise NotMet(f"git fetch failed: {fetch_reason(err, proc.returncode)}")
    return proc.returncode, out


def kill_group(pid):
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:  # the group ended before the kill: nothing is left to stop
        pass


def reap_descendants():
    """The single-threaded Linux supervisor owns every orphan after the launcher exits."""
    children = Path(f"/proc/self/task/{os.getpid()}/children")
    while True:
        try:
            pid, _ = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return
        if pid:
            continue
        for child in map(int, children.read_text().split()):
            # A child may still be between fork and setsid. Kill its group and the child.
            kill_group(child)
            try:
                os.kill(child, signal.SIGKILL)
            except ProcessLookupError:
                pass
        time.sleep(.005)


class Unreadable(Exception):
    """A checkout's git config could not be read; the message says why."""


def origin_url(checkout, clock=None):
    """Ask Git for the effective fetch URL, including the first URL rule and insteadOf rewriting."""
    try:
        code, out = run_git(["remote", "get-url", "origin"], checkout, CALL_SECONDS, clock)
    except NotMet as error:
        if clock is not None and clock.left() <= 0:
            raise  # the probe's time is spent: say so, never "not found"
        raise Unreadable(str(error)) from None
    if code == 0:
        return os.fsdecode(out.removesuffix(b"\n"))
    if code == 2:
        return None  # origin is absent
    raise Unreadable(f"git remote get-url exited {code}")



def names_remote(url, remote):
    """Whether a remote URL (https, ssh or a local path) ends in owner/repo, with or without .git."""
    if not url:
        return False
    tail = re.sub(r"(\.git)?/*$", "", url.strip())
    return tail.lower().replace(":", "/").endswith("/" + remote.lower())


def is_checkout(path):
    return Path(path).is_dir() and (Path(path) / ".git").exists()


def local_settings(root):
    path = Path(root) / ".conclave" / "local.toml"
    if not path.exists():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise NotMet(f"invalid .conclave/local.toml: {error}") from None


def locate(root, clock=None):
    return os_target(root, clock)[0]


def os_target(root, clock=None, *, bind=False):
    """The Impossible OS checkout: the configured path, or the one discoverable checkout of rizonesoft/impossible-os."""
    clock = clock or Clock(DEADLINE_SECONDS)
    root = Path(root).resolve()
    paths = local_settings(root).get("paths", {})
    if not isinstance(paths, dict):
        raise NotMet("invalid .conclave/local.toml: [paths] is not a table")
    configured = paths.get("impossible_os")
    if configured not in (None, ""):
        if not isinstance(configured, str):
            raise NotMet("invalid .conclave/local.toml: paths.impossible_os is not a string")
        path = Path(os.path.expanduser(configured))
        if not path.is_absolute():
            path = (root / path).resolve()
        if not is_checkout(path):
            raise NotMet(f"paths.impossible_os is not a git checkout: {path}")
        if bind:
            path = path.resolve(strict=True)
        try:
            url = origin_url(path, clock)
        except Unreadable as error:
            raise NotMet(f"paths.impossible_os: cannot read its git config: {error}") from None
        if not names_remote(url, OS_REMOTE):
            raise NotMet(f"paths.impossible_os has no origin named {OS_REMOTE}: {path}")
        return path, url
    seen, found, unreadable = set(), [], []
    candidates = []
    for pattern_root, pattern in ((root.parent, "*"), (root.parent.parent, "*/*")):
        for candidate in pattern_root.glob(pattern):
            clock.check()
            candidates.append(candidate)
    for candidate in sorted(candidates):
        clock.check()
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if resolved in seen or resolved == root or not is_checkout(resolved):
            continue
        seen.add(resolved)
        try:
            url = origin_url(resolved, clock)
        except Unreadable as error:
            unreadable.append(f"{resolved} ({error})")
            continue
        if names_remote(url, OS_REMOTE):
            found.append((resolved, url))
    if not found:
        detail = f"; {len(unreadable)} candidate(s) could not be read: {', '.join(unreadable[:3])}" if unreadable else ""
        raise NotMet(f"no Impossible OS checkout found{detail}: set paths.impossible_os in .conclave/local.toml")
    if len(found) > 1:
        raise NotMet("more than one Impossible OS checkout (" + ", ".join(str(path) for path, _ in found)
                     + "): set paths.impossible_os in .conclave/local.toml")
    return found[0]


def object_type(checkout, spec, clock):
    code, out = run_git(["cat-file", "-t", spec], checkout, CALL_SECONDS, clock)
    return out.decode().strip() if code == 0 else None


def show(checkout, spec, clock):
    code, out = run_git(["show", spec], checkout, CALL_SECONDS, clock)
    return out if code == 0 else None


def head_commit(root, clock):
    """This repository's HEAD as one commit id, so every read of one probe sees the same commit."""
    code, out = run_git(["rev-parse", "--verify", "HEAD^{commit}"], root, CALL_SECONDS, clock)
    if code != 0:
        raise NotMet("this repository has no HEAD commit")
    return out.decode().strip()


def probe_contract(root, clock):
    checkout = locate(root, clock)
    if object_type(checkout, "refs/remotes/origin/main", clock) != "commit":
        raise NotMet(f"the OS checkout has no origin/main: {checkout}")
    if object_type(checkout, f"refs/remotes/origin/main:{CONTRACT}", clock) != "blob":
        raise NotMet(f"the OS origin/main has no {CONTRACT}")
    return f"met: the OS origin/main holds {CONTRACT}"


def parse_consumers(raw):
    try:
        data = json.loads(raw)
    except ValueError as error:
        raise NotMet(f"consumers.json is invalid: {error}") from None
    entries = data.get("consumers") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        raise NotMet("consumers.json is invalid: it needs a \"consumers\" list")
    for entry in entries:
        if not (isinstance(entry, dict) and isinstance(entry.get("name"), str) and entry["name"]
                and isinstance(entry.get("remote"), str) and isinstance(entry.get("kind"), str)):
            raise NotMet(f"consumers.json is invalid: an entry lacks name, remote or kind: {entry!r}")
        if not re.fullmatch(r"[A-Za-z0-9._-]+", entry["name"]) or entry["name"] in (".", ".."):
            raise NotMet(f"consumers.json is invalid: not a folder name: {entry['name']!r}")
        if entry["kind"] not in KINDS:
            raise NotMet(f"consumers.json is invalid: {entry['name']} has kind {entry['kind']!r}, not one of {KINDS}")
    return entries


def committed_consumers(root, clock):
    """consumers.json as committed on HEAD (D04 T01 §1), never the working copy another session may be editing."""
    commit = head_commit(root, clock)
    code, out = run_git(["ls-tree", "-z", commit, "--", "consumers.json"], root, CALL_SECONDS, clock)
    if code != 0:
        raise NotMet("cannot read this repository's HEAD tree to find consumers.json")
    if not out.strip(b"\0"):  # the tree entry, read without needing the blob
        raise NotCommitted("consumers.json is not committed (D04 T01 §1)")
    raw = show(root, f"{commit}:consumers.json", clock)
    if raw is None:
        raise NotMet("consumers.json is committed but its content cannot be read here (a partial clone?)")
    return parse_consumers(raw)


def consumer_checkout(root, entry, clock=None):
    """The consumer's checkout beside this repository, or the reason it cannot be used."""
    checkout = Path(root).resolve().parent / entry["name"]
    if not is_checkout(checkout):
        return None, "no checkout"
    try:
        checkout = checkout.resolve(strict=True)
        url = origin_url(checkout, clock)
    except Unreadable as error:
        return None, f"its git config cannot be read ({error})"
    if not names_remote(url, entry["remote"]):
        return None, f"origin is not {entry['remote']}"
    return (checkout, url), None


def takes_brand_pulls(entry, root, clock):
    """None when the consumer's committed prompt takes impossible-brand/ pull requests, else the reason."""
    target, reason = consumer_checkout(root, entry, clock)
    if reason:
        return reason
    checkout, _ = target
    text = show(checkout, f"refs/remotes/origin/main:{PROMPT}", clock)
    if text is None:
        return f"origin/main has no {PROMPT}"
    for line in text.decode("utf-8", errors="replace").splitlines():
        if RULE in line and BRAND_PREFIX in line:
            return None
    return "its pull rule does not name impossible-brand/"


def probe_pulls(root, kind, clock):
    chosen = [e for e in committed_consumers(root, clock) if e["kind"] == kind]
    if not chosen:
        raise NotMet(f"consumers.json lists no {kind}")
    missing = []
    for entry in chosen:
        reason = takes_brand_pulls(entry, root, clock)
        if reason:
            missing.append(f"{entry['name']} ({reason})")
    if missing:
        raise NotMet(f"not met: {len(missing)} of {len(chosen)}: " + ", ".join(missing))
    return f"met: all {len(chosen)} {kind} consumers take impossible-brand/ pull requests"


def safe_relative(name):
    if not isinstance(name, str) or not name or "\\" in name:
        return False
    path = PurePosixPath(name)
    return not path.is_absolute() and ".." not in path.parts and "." not in path.parts and name == str(path)


def probe_designs(root, name, clock):
    if not SET_NAME.fullmatch(name or ""):
        raise NotMet(f"not a design set name: {name!r}")
    manifest = f"design/{name}.json"
    commit = head_commit(root, clock)
    raw = show(root, f"{commit}:{manifest}", clock)
    if raw is None:
        raise NotMet(f"{manifest} is not committed on HEAD")
    try:
        data = json.loads(raw)
    except ValueError as error:
        raise NotMet(f"{manifest} is not valid JSON: {error}") from None
    if not isinstance(data, dict):
        raise NotMet(f"{manifest} is not an object")
    if data.get("set") != name:
        raise NotMet(f"{manifest} names set {data.get('set')!r}, not {name!r}")
    approved = data.get("approved")
    try:
        valid_date = isinstance(approved, str) and bool(DATE.fullmatch(approved)) and datetime.date.fromisoformat(approved)
    except ValueError:
        valid_date = False
    if not valid_date:
        raise NotMet(f"{manifest} has no approval date (YYYY-MM-DD): {approved!r}")
    if not isinstance(data.get("board"), str) or not data["board"].strip():
        raise NotMet(f"{manifest} names no board")
    files = data.get("files")
    if not isinstance(files, list) or not files:
        raise NotMet(f"{manifest} lists no files")
    bad = [f for f in files if not safe_relative(f)]
    if bad:
        raise NotMet(f"{manifest} lists paths that are not repository-relative: {bad[:3]}")
    code, out = run_git(["ls-tree", "-r", "-z", commit], root, CALL_SECONDS, clock)
    if code != 0:
        raise NotMet("cannot list HEAD")
    blobs = set()
    for record in out.split(b"\0"):
        if not record:
            continue
        meta, _, path = record.partition(b"\t")
        if meta.split()[1] == b"blob":
            blobs.add(path.decode("utf-8", errors="replace"))
    absent = [f for f in files if f not in blobs]
    if absent:
        raise NotMet(f"{manifest} lists {len(absent)} file(s) not committed as files on HEAD: {absent[:3]}")
    return f"met: design set {name} approved {approved}, {len(files)} files committed"


def fetch_origin(checkout, url):
    """Prepend a pinned first origin URL for this process. Git retains origin's transport settings."""
    clock = Clock(FETCH_SECONDS)
    code, system = run_git(["var", "GIT_CONFIG_SYSTEM"], checkout, CALL_SECONDS, clock)
    if code not in (0, 1):
        raise NotMet("cannot determine Git system configuration")
    # The first URL wins, so a command-line override (which appends) cannot pin it.
    # Only a random placeholder goes on disk. Git expands it once to the already resolved URL.
    alias = "brand-" + os.urandom(16).hex()
    # Git has already read the caller's numbered entries above. Keep its decimal spellings.
    try:
        index = int(os.environ.get("GIT_CONFIG_COUNT") or "0", 10)
    except ValueError:
        raise NotMet("invalid GIT_CONFIG_COUNT") from None
    with tempfile.NamedTemporaryFile() as config:
        config.write(f'[remote "origin"]\n    url = {alias}\n'.encode())
        if code == 0:
            # Git resolves this setting from -C, but includes from the including file.
            path = os.path.join(os.fsencode(checkout), system.removesuffix(b"\n"))
            path = path.replace(b'\\', b'\\\\').replace(b'"', b'\\"').replace(b'\n', b'\\n')
            config.write(b'[include]\n    path = "' + path + b'"\n')
        config.flush()
        env = {"GIT_CONFIG_SYSTEM": config.name, "GIT_CONFIG_NOSYSTEM": "0",
               f"GIT_CONFIG_KEY_{index}": f"url.{url}.insteadOf", f"GIT_CONFIG_VALUE_{index}": alias,
               "GIT_CONFIG_COUNT": str(index + 1)}
        env["LC_ALL"] = "C"
        run_git(["fetch", "--quiet", "origin", MAIN_REFSPEC], checkout, FETCH_SECONDS,
                clock, offline=False, extra_env=env)


def fetch(root):
    """Refresh refs/remotes/origin/main of the OS and every committed consumer whose checkout's origin is the listed
    remote; summarize failures and skipped checkouts, exit 1 if any."""
    root = Path(root).resolve()
    targets, failures = [], []
    try:
        targets.append(("Impossible OS", os_target(root, Clock(FETCH_SECONDS), bind=True)))
    except (NotMet, OSError) as error:
        failures.append(f"Impossible OS: {error}")
    try:
        entries = committed_consumers(root, Clock(FETCH_SECONDS))
    except NotCommitted:
        entries = []  # before D04 T01 §1 there is no list: only the OS is fetched
    except (NotMet, OSError) as error:
        entries = []
        failures.append(str(error))
    for entry in entries:
        if entry["kind"] == "os":
            continue
        try:
            target, reason = consumer_checkout(root, entry)
        except OSError as error:
            failures.append(f"{entry['name']}: {error}, not fetched")
            continue
        if reason:
            failures.append(f"{entry['name']}: {reason}, not fetched")
        else:
            targets.append((entry["name"], target))
    fetched = 0
    for name, (checkout, url) in targets:
        try:
            fetch_origin(checkout, url)
        except (NotMet, OSError) as error:
            failures.append(f"{name}: {error}")
            continue
        fetched += 1
    summary = f"fetched {fetched} of {len(targets)} checkouts"
    # Unattended preflight reports only the last line.
    for failure in failures:
        print(failure)
    if failures:
        first = " ".join(failures[0].splitlines())
        summary += f", {len(failures)} failed: {first}"
        if len(summary) > 200:
            summary = summary[:197] + "..."
    print(summary)
    return 1 if failures else 0


def main(argv=None):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", type=Path, default=argparse.SUPPRESS,
                        help="this repository (default: the one holding this tool)")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                     parents=[common])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("locate", "contract", "app-pulls", "sdk-pulls", "fetch"):
        sub.add_parser(name, parents=[common])
    sub.add_parser("designs", parents=[common]).add_argument("set")
    args = parser.parse_args(argv)
    if args.command == "fetch":
        return fetch(getattr(args, "root", ROOT).resolve())
    clock = Clock(DEADLINE_SECONDS)

    cancelled = None

    def cancel(signum, frame):
        nonlocal cancelled
        cancelled = signum

    def probe():
        for sig in signals:
            signal.signal(sig, signal.SIG_DFL)
        result = {}
        try:
            root = getattr(args, "root", ROOT).resolve()  # even resolving the path runs under the watchdog
            if args.command == "locate":
                result["line"] = str(locate(root, clock))
            elif args.command == "contract":
                result["line"] = probe_contract(root, clock)
            elif args.command == "app-pulls":
                result["line"] = probe_pulls(root, "program", clock)
            elif args.command == "sdk-pulls":
                result["line"] = probe_pulls(root, "sdk", clock)
            else:
                result["line"] = probe_designs(root, args.set, clock)
            result["code"] = 0
        except NotMet as error:
            result["line"], result["code"] = str(error), 1
        except OSError as error:
            result["line"], result["code"] = f"cannot read: {error}", 1

        print(result["line"], flush=True)
        sys.exit(result["code"])

    # A thread can launch another git between cleanup and exit. Stop the launcher first.
    # Linux PR_SET_CHILD_SUBREAPER adopts even a git that has not returned from Popen.
    if ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) != 0:
        print("cannot supervise probe children")
        return 1
    started = time.monotonic()
    worker = multiprocessing.get_context("fork").Process(target=probe)
    signals = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
    previous = {sig: signal.signal(sig, cancel) for sig in signals}
    try:
        worker.start()
        while not cancelled and worker.is_alive():
            remaining = WATCHDOG_SECONDS - (time.monotonic() - started)
            if remaining <= 0:
                break
            worker.join(min(.05, remaining))
        expired = worker.is_alive()
    finally:
        if worker.pid is not None:
            if worker.is_alive():
                worker.kill()
            worker.join()
            reap_descendants()
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    if cancelled:
        return 128 + cancelled
    if expired:
        print("deadline: the probe ran out of time")
        return 1
    return worker.exitcode


if __name__ == "__main__":
    sys.exit(main())
