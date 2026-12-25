#!/usr/bin/env python3
"""Pin the Impossible OS contract at an OS commit: python3 tools/contract.py <command>

  pull <commit>   copy docs/design/brand-contract.json from that OS commit into contract/os.json, with
                  contract/source.json recording the commit, its sha256, when, the previous pull and what changed
  show            print, from contract/source.json alone, the pinned commit, when it was pulled and what changed

The commit is a full 40-character hash of a commit on the OS origin/main (it may be an older one): never a branch,
a working tree or a commit only on another branch. The OS is found as tools/os_probe.py locate finds it.

The pair is published as one folder: written to contract.tmp/, then contract/ becomes contract.prev/, contract.tmp/
becomes contract/, and contract.prev/ is removed. Renaming contract.tmp/ to contract/ is the commit point, one
atomic rename: a pull stopped before it is undone, and every later command sees the previous pair byte for byte (or,
on a first pull, none); a pull stopped after it has published, and only removing contract.prev/ is left, which the
next command finishes. The commit point survives a host crash once the repository folder is synced after it: a
failed sync is reported as a new pin in place but not confirmed on disk, and a failed removal of contract.prev/ as
a published pull with its cleanup pending (exit 0). Every command takes the checkout contract lock before recovery.
Keep the checkout and its tools directory in place during use. Allow up to 30 seconds for contention. Finish old
callers before upgrading or rolling back. Old tools can create their first build/contract.lock independently.
Existing lock files are still locked read-only. A pin whose two files do not belong together is refused, never silently replaced: `pull --replace-damaged`
replaces it and records why. Other tools read the pin with load(), which returns (contract, source).
"""
import argparse
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import time
from pathlib import Path

try:
    import os_probe  # run as a script, or with tools/ on sys.path
except ModuleNotFoundError:
    from tools import os_probe  # imported as tools.contract from the repository root

ROOT = Path(__file__).resolve().parents[1]
SOURCE_PATH = os_probe.CONTRACT
COMMIT = re.compile(r"[0-9a-f]{40}")
ICON_NAME = re.compile(r"[a-z0-9_]+")
CURSOR_NAME = re.compile(r"[a-z0-9_-]+")
GIT_SECONDS = 15.0
LOCK_SECONDS = 30.0


class ContractError(Exception):
    """A refusal; the message is the one line printed."""


def folders(root):
    root = Path(root)
    return root / "contract", root / "contract.tmp", root / "contract.prev"


def old_folder(root):
    """Left by a development version of this tool (a later commit point), never written now: removed on recovery."""
    return Path(root) / "contract.old"


def _acquire(fd, deadline, message):
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ContractError(message) from None
            time.sleep(min(0.1, remaining))


@contextlib.contextmanager
def locked(root):
    """Lock tools/ independently of the render lock on the checkout root.

    A detached contract archive without tools uses its own root. Resolve the
    caller's alias once so a wait cannot redirect recovery or publication.
    """
    root = Path(root).resolve(strict=True)
    identity = root.stat()
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    deadline = time.monotonic() + LOCK_SECONDS
    with contextlib.ExitStack() as handles:
        target = root / "tools"
        try:
            guard = os.open(target, flags)
        except FileNotFoundError:
            target = root
            guard = os.open(target, flags)
        handles.callback(os.close, guard)
        _acquire(guard, deadline, "another reader or pull holds the contract lock for this checkout; try again")
        try:
            directory = os.open(root / "build", flags)
            handles.callback(os.close, directory)
            fd = os.open("contract.lock", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        except FileNotFoundError:
            pass
        else:
            handles.callback(os.close, fd)
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ContractError("build/contract.lock must be a regular file")
            _acquire(fd, deadline, "another reader or another contract pull holds build/contract.lock; try again")
        if (not os.path.samestat(identity, root.lstat()) or not os.path.samestat(os.fstat(guard), target.lstat())
                or (target == root and (root / "tools").exists())):
            raise ContractError("checkout changed while waiting for the contract lock, try again")
        yield root


def recover(root):
    """Undo a pull that stopped before its commit point, or finish one that stopped after it, and confirm the
    published pair on disk. Returns notes for what is still pending; never fails a read over leftover cleanup.
    Call under lock."""
    live, tmp, prev = folders(root)
    notes = []
    if prev.exists() and not live.exists():  # stopped before the commit point: the previous pair comes back
        os.rename(prev, live)
    for leftover, why in ((prev, "after the commit point: contract/ is the new pair"),
                          (old_folder(root), "left by an earlier version of this tool"),
                          (tmp, "while writing: the new pair was never published")):
        if leftover.exists():
            try:
                shutil.rmtree(leftover)
            except OSError as error:  # the pin itself is whole: report the leftover, keep reading
                notes.append(f"cleanup pending: {leftover.name}/ ({why}) could not be removed ({error})")
    if live.exists():
        _sync_dir(root)  # every command confirms the commit point on disk, so a failed sync never needs a re-pull
    return notes


def _refuse_constant(name):
    raise ValueError(f"{name} is not JSON")


def _list(value, where):
    if not isinstance(value, list):
        raise ContractError(f"contract: {where} must be a list")
    return value


def _names(value, where):
    items = _list(value, where)
    if not items or not all(isinstance(e, str) and e.strip() == e and e for e in items):
        raise ContractError(f"contract: {where} must be a non-empty list of names")
    return items


def _require(ok, field):
    if not ok:
        raise ContractError(f"contract: invalid or missing {field}")


def _object(value, field):
    _require(isinstance(value, dict) and value, field)
    return value


def _label(value):
    return isinstance(value, str) and value and value == value.strip()


def _positive(mapping, fields, prefix):
    for key in fields:
        value = mapping.get(key)
        _require(type(value) is int and value > 0, f"{prefix}.{key}")


def _profile_and_tokens(data):
    profile = _object(data["profile"], "profile")
    _names(profile.get("drawing_attributes"), "profile.drawing_attributes")
    _names(profile.get("forbidden"), "profile.forbidden")
    _positive(_object(profile.get("limits"), "profile.limits"),
              ("elements", "nesting", "path_commands", "use_depth"), "profile.limits")
    costs = _object(profile.get("geometry_cost"), "profile.geometry_cost")
    _positive(costs, ("circle", "ellipse", "line", "rect", "rect_rounded"), "profile.geometry_cost")
    for name in ("polygon", "polyline", "path"):
        _require(_label(costs.get(name)), f"profile.geometry_cost.{name}")
    paint = _object(profile.get("paint"), "profile.paint")
    for key in ("fill", "stroke", "stop-color"):
        _names(paint.get(key), f"profile.paint.{key}")
    elements = _object(profile.get("elements"), "profile.elements")
    _require("svg" in elements, "profile.elements.svg")
    references = _object(profile.get("references"), "profile.references")
    for key in ("href", "clip-path"):
        field = f"profile.references.{key}"
        targets = _names(_object(references.get(key), field).get("targets"), field + ".targets")
        _require(all(target in elements for target in targets), field + ".targets")
    for name, element in elements.items():
        where = f"profile.elements.{name}"
        _require(_label(name) and isinstance(element, dict), where)
        _require(isinstance(element.get("drawing"), bool), where + ".drawing")
        attributes = _list(element.get("attributes"), where + ".attributes")
        # A group has no element-specific attributes, only the common drawing attributes.
        _require(all(map(_label, attributes)) and len(attributes) == len(set(attributes)), where + ".attributes")
    tokens = _object(data["tokens"], "tokens")
    values = _object(tokens.get("values"), "tokens.values")
    fallback = tokens.get("fallback_theme")
    _require(_label(fallback), "tokens.fallback_theme")
    themes = None
    for name, colors in values.items():
        where = f"tokens.values.{name}"
        _require(_label(name) and isinstance(colors, dict), where)
        _require(fallback in colors, "tokens.fallback_theme")
        if themes is None:
            themes = set(colors)
        _require(set(colors) == themes, where)
        for theme, color in colors.items():
            _require(_label(theme) and isinstance(color, str) and re.fullmatch(r"#[a-fA-F0-9]{6}(?:[a-fA-F0-9]{2})?", color),
                     f"{where}.{theme}")


def _schema_icons(data, limits):
    # OS scripts/brand_contract.py emits one row per provider. A glyph
    # may already serve a name that the spec reserves for a colour icon.
    pairs = set()
    packed = []
    icons = _list(data["icons"], "icons")
    glyphs = [i.get("name") for i in icons if isinstance(i, dict) and i.get("provider") == "glyph"]
    for i, icon in enumerate(icons):
        where = f"icons[{i}]"
        _object(icon, where)
        name, provider = icon.get("name"), icon.get("provider")
        _require(_label(name) and ICON_NAME.fullmatch(name), where + ".name")
        _require(provider in ("glyph", "colour"), where + ".provider")
        _require((name, provider) not in pairs, where + ".name/provider")
        sources = _names(icon.get("sources"), where + ".sources")
        _require(len(set(sources)) == len(sources), where + ".sources")
        if provider == "glyph":
            _require("kernel_table" in sources and set(sources) <= {"kernel_table", "literal"}, where + ".sources")
        else:
            _require(set(sources) <= {"spec", "kernel_table", "literal", "irespack"}, where + ".sources")
            _require(len(name) <= limits["name_bytes"], "limits.name_bytes")
            if "irespack" in sources:
                packed.append(name)
            _require("used_for" in icon and (_label(icon["used_for"]) or
                     (icon["used_for"] is None and "spec" not in sources)), where + ".used_for")
            lookup = "glyph" if name in glyphs else "colour" if "kernel_table" in sources else None
            _require("lookup" in icon and icon["lookup"] == lookup, where + ".lookup")
            _require(icon.get("required") is bool({"kernel_table", "irespack"} & set(sources)), where + ".required")
            missing = [key for key in ("irespack", "kernel_table") if key not in sources]
            if "kernel_table" in sources and lookup != "colour":
                missing.append("lookup")
            _require(icon.get("missing") == missing, where + ".missing")
            _require(icon.get("wired") is (not missing), where + ".wired")
        pairs.add((name, provider))

    # The OS budgets the complete IRES pack, including the aligned header.
    count = len(packed)
    sizes = data["sizes"]
    names = sum(len(name.encode()) + 1 for name in packed)
    header = 16 + 2 * len(sizes) + count * (4 + 8 * len(sizes)) + names
    _require(count <= limits["pack_icons"], "limits.pack_icons")
    _require(names <= limits["name_table"], "limits.name_table")
    _require(((header + 3) & ~3) + count * sum(n*n*4 for n in sizes) <= limits["ires_bytes"], "limits.ires_bytes")
    return pairs


def _schema_cursors(data):
    cursors = _object(data["cursors"], "cursors")
    files = {}
    fold = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
    guest = cursors.get("guest_dir")
    _require(_label(guest) and all(part not in ("", ".", "..") for part in guest.split("/")), "cursors.guest_dir")
    rules = _object(cursors.get("rules"), "cursors.rules")
    _positive(rules, ("target_size", "read_prefix_bytes", "magic", "image_type", "max_nominal",
                      "all_frames_max_axis", "distance_cutoff", "max_axis", "save_under", "frame_pixels"),
              "cursors.rules")
    _require(rules.get("all_frames_hotspot_inside") is True, "cursors.rules.all_frames_hotspot_inside")
    _require(rules.get("selection") == "closest_nominal_first", "cursors.rules.selection")
    for i, item in enumerate(_list(cursors.get("files"), "cursors.files")):
        where = f"cursors.files[{i}]"
        name = _object(item, where).get("name")
        _require(_label(name) and not re.search(r"[\\/\x00-\x1f]", name) and name not in (".", "..")
                 and name.translate(fold) not in files, where + ".name")
        _require(len(name.encode()) <= data["limits"]["guest_name_bytes"], "limits.guest_name_bytes")
        source = item.get("source")
        _require(_label(source) and source.rsplit("/", 1)[-1] == name, where + ".source")
        files[name.translate(fold)] = name
    seen = set()
    for i, item in enumerate(_list(cursors.get("shapes"), "cursors.shapes")):
        where = f"cursors.shapes[{i}]"
        name = _object(item, where).get("name")
        shape = item.get("shape")
        _require(_label(name) and name.translate(fold) in files, where + ".name")
        _require(_label(shape) and shape not in seen, where + ".shape")
        _require(item.get("path") == ("C:/" + guest + "/" + name).replace("/", "\\"), where + ".path")
        seen.add(shape)
    _require(files and seen, "cursors.files or cursors.shapes")
    return set(files.values())


def _schema_one(data):
    _require(type(data["schema"]) is int and data["schema"] == 1, "schema")
    _profile_and_tokens(data)
    limits = _object(data.get("limits"), "limits")
    _positive(limits, ("ires_sizes", "ires_bytes", "name_bytes", "guest_name_bytes", "name_table", "pack_icons"), "limits")
    sizes = _list(data["sizes"], "sizes")
    _require(1 <= len(sizes) <= limits["ires_sizes"] and all(type(n) is int and 1 <= n <= 65535 for n in sizes)
             and sizes == sorted(set(sizes)), "sizes")
    return _schema_icons(data, limits), _schema_cursors(data)


def validate(data):
    """The contract's (icons, cursors) names, or a ContractError naming the first field that is wrong."""
    if not isinstance(data, dict):
        raise ContractError("contract: the file must be a JSON object")
    for key in ("profile", "tokens", "sizes", "icons", "cursors"):
        if key not in data:
            raise ContractError(f"contract: {key} is missing")
    if "schema" in data:
        return _schema_one(data)
    profile = data["profile"]
    if not isinstance(profile, dict):
        raise ContractError("contract: profile must be an object")
    _names(profile.get("elements"), "profile.elements")
    attributes = profile.get("attributes")
    if isinstance(attributes, dict):
        if not attributes:
            raise ContractError("contract: profile.attributes must name attributes")
        for element, names in attributes.items():
            if element not in profile["elements"]:
                raise ContractError(f"contract: profile.attributes names {element!r}, which is not in profile.elements")
            _names(names, f"profile.attributes.{element}")
    else:
        _names(attributes, "profile.attributes")
    tokens = _list(data["tokens"], "tokens")
    if not all(isinstance(t, str) and t for t in tokens) or len(set(tokens)) != len(tokens):
        raise ContractError("contract: tokens must be unique non-empty names")
    sizes = _list(data["sizes"], "sizes")
    if (not sizes or not all(isinstance(s, int) and not isinstance(s, bool) and s > 0 for s in sizes)
            or len(set(sizes)) != len(sizes)):
        raise ContractError("contract: sizes must be a non-empty list of unique positive integers")
    icons = {}
    for i, icon in enumerate(_list(data["icons"], "icons")):
        where = f"icons[{i}]"
        if not isinstance(icon, dict):
            raise ContractError(f"contract: {where} must be an object")
        name = icon.get("name")
        if not isinstance(name, str) or not ICON_NAME.fullmatch(name):
            raise ContractError(f"contract: {where}.name must match [a-z0-9_]+")
        if name in icons:
            raise ContractError(f"contract: {where}.name {name} is listed twice")
        if icon.get("provider") not in ("colour", "glyph"):
            raise ContractError(f"contract: {where}.provider must be colour or glyph ({name})")
        if not isinstance(icon.get("used_for"), str) or not icon["used_for"].strip():
            raise ContractError(f"contract: {where}.used_for must be a non-empty string ({name})")
        icons[name] = icon["provider"]
    cursors = set()
    for i, cursor in enumerate(_list(data["cursors"], "cursors")):
        name = cursor.get("name") if isinstance(cursor, dict) else cursor
        if not isinstance(name, str) or not CURSOR_NAME.fullmatch(name):
            raise ContractError(f"contract: cursors[{i}] must be a name matching [a-z0-9_-]+, or an object with one")
        if name in cursors:
            raise ContractError(f"contract: cursors[{i}] {name} is listed twice")
        cursors.add(name)
    return icons, cursors


def parse(raw):
    """The decoded contract and its (icons, cursors) names; strict JSON only (no NaN or Infinity)."""
    try:
        data = json.loads(raw, parse_constant=_refuse_constant)
    except ValueError as error:
        raise ContractError(f"contract: not valid JSON: {error}") from None
    return data, validate(data)


def _git(checkout, args):
    try:
        return os_probe.run_git(args, checkout, GIT_SECONDS)
    except os_probe.NotMet as error:
        raise ContractError(str(error)) from None


def normalise(commit):
    commit = commit.lower() if isinstance(commit, str) else commit
    if not isinstance(commit, str) or not COMMIT.fullmatch(commit):
        raise ContractError(f"not a full 40-character commit hash: {commit!r}")
    return commit


def read_at(commit, root):
    """The contract bytes at an OS commit, after proving the commit is on the OS origin/main."""
    try:
        checkout = os_probe.locate(root, os_probe.Clock(GIT_SECONDS))
    except os_probe.NotMet as error:
        raise ContractError(str(error)) from None
    code, out = _git(checkout, ["cat-file", "-t", "refs/remotes/origin/main"])
    if code != 0 or out.decode().strip() != "commit":
        raise ContractError(f"the OS checkout has no origin/main: {checkout}")
    code, out = _git(checkout, ["cat-file", "-t", commit])
    if code != 0:
        raise ContractError(f"unknown commit in the OS checkout: {commit}")
    if out.decode().strip() != "commit":
        raise ContractError(f"not a commit but a {out.decode().strip()}: {commit}")
    code, _ = _git(checkout, ["merge-base", "--is-ancestor", commit, "refs/remotes/origin/main"])
    if code != 0:
        raise ContractError(f"not on the OS origin/main: {commit}")
    code, out = _git(checkout, ["show", f"{commit}:{SOURCE_PATH}"])
    if code != 0:
        raise ContractError(f"the OS commit {commit[:12]} has no {SOURCE_PATH}")
    return out


def _changes(old, new):
    (old_icons, old_cursors), (new_icons, new_cursors) = old, new
    old_pairs, new_pairs = (set(items.items()) if isinstance(items, dict) else items for items in (old_icons, new_icons))
    return {
        "icons": {"added": [{"name": n, "provider": p} for n, p in sorted(new_pairs - old_pairs)],
                  "removed": [{"name": n, "provider": p} for n, p in sorted(old_pairs - new_pairs)]},
        "cursors": {"added": sorted(new_cursors - old_cursors), "removed": sorted(old_cursors - new_cursors)},
    }


def _write(path, data):
    with open(path, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _sync_dir(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _read_source(root):
    live, _, _ = folders(root)
    path = live / "source.json"
    if not path.is_file():
        return None
    try:
        source = json.loads(path.read_text(encoding="utf-8"), parse_constant=_refuse_constant)
    except (OSError, ValueError) as error:
        raise ContractError(f"contract/source.json is unreadable: {error}") from None
    if not isinstance(source, dict) or not isinstance(source.get("commit"), str):
        raise ContractError("contract/source.json is not a pull record")
    if not COMMIT.fullmatch(source["commit"]):
        raise ContractError("contract/source.json must name a full commit")
    return source


def _load(root):
    """(contract, source, names) of the pin, or None when nothing was pulled; refuses a damaged pin. Call under lock."""
    live, _, _ = folders(root)
    source = _read_source(root)
    os_json = live / "os.json"
    if source is None and not os_json.exists():
        return None
    if source is None:
        raise ContractError("contract/source.json is missing beside contract/os.json")
    if not os_json.is_file():
        raise ContractError("contract/os.json is missing beside contract/source.json")
    raw = os_json.read_bytes()
    if hashlib.sha256(raw).hexdigest() != source.get("sha256"):
        raise ContractError("contract/os.json and contract/source.json do not belong together")
    data, names = parse(raw)
    return data, source, names


@contextlib.contextmanager
def pinned(root=ROOT):
    """Recover and hold one validated pin for the duration of a consumer operation."""
    with locked(root) as checkout:
        recover(checkout)
        pin = _load(checkout)
        if pin is None:
            raise ContractError("no contract pulled yet")
        yield pin[0], pin[1]


def load(root=ROOT):
    """The pinned (contract, source), after recovery. Refuse a missing or damaged pin."""
    with pinned(root) as pin:
        return pin


def show(root=ROOT, notes=None):
    """The report of the last successful pull, from contract/source.json alone; pending cleanup goes to `notes`."""
    with locked(root) as checkout:
        pending = recover(checkout)
        source = _read_source(checkout)
    if notes is not None:
        notes.extend(pending)
    if source is None:
        raise ContractError("no contract pulled yet")
    return source


def _publish(root, raw, source):
    """Publish the pair; returns the notes of a published pull (cleanup pending). Before the commit point a failure
    is a refusal with the previous pin kept; a failed sync after it is a refusal that says the new pin is in place."""
    live, tmp, prev = folders(root)
    try:
        tmp.mkdir()
        _write(tmp / "os.json", raw)
        _write(tmp / "source.json", (json.dumps(source, indent=2, sort_keys=True) + "\n").encode())
        for other in sorted(live.iterdir()) if live.exists() else ():  # contract/limits.json is ours and stays, as it is
            if other.name in ("os.json", "source.json"):
                continue
            if other.is_symlink():
                os.symlink(os.readlink(other), tmp / other.name)
            elif other.is_dir():
                shutil.copytree(other, tmp / other.name, symlinks=True)
            else:
                _write(tmp / other.name, other.read_bytes())
        _sync_dir(tmp)
        if live.exists():
            os.rename(live, prev)
        os.rename(tmp, live)  # the commit point
    except OSError as error:
        with contextlib.suppress(OSError):  # best effort: recover() on the next command finishes what is left
            recover(root)
        raise ContractError(f"the pull failed before publishing ({error}); the previous pin is unchanged") from None
    try:
        _sync_dir(root)  # from here the commit point survives a host crash
    except OSError as error:
        raise ContractError(f"the new pin is in place but not confirmed on disk ({error}); "
                            "the next command confirms it (run show): do not pull again") from None
    if prev.exists():
        try:
            shutil.rmtree(prev)
        except OSError as error:
            return [f"cleanup pending: contract.prev/ could not be removed ({error}); the next command finishes it"]
    return []


def pull(commit, root=ROOT, now=None, replace_damaged=False, notes=None):
    """Publish the contract at an OS commit; on any refusal before publishing nothing changes. Notes of a published
    pull (a cleanup still pending) are appended to `notes` when a list is given."""
    with locked(root) as checkout:
        recover(checkout)
        commit = normalise(commit)
        raw = read_at(commit, checkout)
        _, names = parse(raw)
        damaged = None
        try:
            previous = _load(checkout)
        except ContractError as error:
            if not replace_damaged:
                raise ContractError(f"the current pin is damaged ({error}); pull --replace-damaged replaces it") from None
            previous, damaged = None, str(error)
        now = now or datetime.datetime.now(datetime.UTC)
        source = {
            "commit": commit,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "pulled": now.astimezone(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "previous": previous[1]["commit"] if previous else None,
            "changes": _changes(previous[2] if previous else ({}, set()), names),
        }
        if damaged:
            source["replaced_damaged"] = damaged
        pending = _publish(checkout, raw, source)
    if notes is not None:
        notes.extend(pending)
    return source


def report(source):
    lines = [f"commit {source['commit']}", f"pulled {source.get('pulled')}",
             f"previous {source.get('previous') or 'none (first pull)'}"]
    if source.get("replaced_damaged"):
        lines.append(f"replaced a damaged pin: {source['replaced_damaged']}")
    header = len(lines)
    changes = source.get("changes", {})
    for sign, key in (("+", "added"), ("-", "removed")):
        for icon in changes.get("icons", {}).get(key, []):
            lines.append(f"{sign} icon {icon['name']} ({icon['provider']})")
        for cursor in changes.get("cursors", {}).get(key, []):
            lines.append(f"{sign} cursor {cursor}")
    if len(lines) == header:
        lines.append("no change")
    return "\n".join(lines)


def main(argv=None):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", type=Path, default=argparse.SUPPRESS,
                        help="this repository (default: the one holding this tool)")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                     parents=[common])
    sub = parser.add_subparsers(dest="command", required=True)
    pull_parser = sub.add_parser("pull", parents=[common])
    pull_parser.add_argument("commit")
    pull_parser.add_argument("--replace-damaged", action="store_true",
                             help="replace a pin whose two files do not belong together, recording why")
    sub.add_parser("show", parents=[common])
    args = parser.parse_args(argv)
    root = getattr(args, "root", ROOT).resolve()
    try:
        if args.command == "pull":
            notes = []
            print(report(pull(args.commit, root, replace_damaged=args.replace_damaged, notes=notes)))
            for note in notes:
                print(note)
        else:
            notes = []
            print(report(show(root, notes)))
            for note in notes:
                print(note)
    except ContractError as error:
        print(error)
        return 1
    except OSError as error:
        print(f"error: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
