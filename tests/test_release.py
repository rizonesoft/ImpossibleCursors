"""A release: the version, the nine archives, and what is refused before and while it is published."""
import hashlib
import io
import json
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import changes  # noqa: E402
import release  # noqa: E402

LOG = "# What changed\n\n## 1.10.0 (2027-02-01)\n\n- Two.\n\n## 1.9.0 (2027-01-01)\n\n- One.\n"


class Versions(unittest.TestCase):
    def test_the_newest_is_on_top(self):
        newest, older = changes.versions(LOG)
        self.assertEqual((newest.name, newest.day, newest.notes, older.name), ("1.10.0", "1 February 2027", "- Two.\n", "1.9.0"))

    def test_what_is_no_version_is_refused(self):
        for wrong, said in ((LOG.replace("1.10.0 ", "1.10 "), "is not"), (LOG.replace("1.10.0 ", "v1.10.0 "), "is not"), (LOG.replace("1.10.0 ", "1.010.0 "), "is not"),
                            (LOG.replace("2027-02-01", "2027-02-30"), "is no date"), (LOG.replace("(2027-02-01)", ""), "is not"), (LOG.replace("- Two.", ""), "what changed"),
                            (LOG.replace("1.10.0", "1.8.0"), "has to be first"), (LOG.replace("1.10.0", "1.9.0"), "has to be first"),
                            (LOG.replace("2027-02-01", "2026-02-01"), "has to be first"), ("# What changed\n", "no version")):
            with self.assertRaisesRegex(ValueError, said, msg=wrong):
                changes.versions(wrong)


class Files(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The command builds beside this process, so nothing is shared between the two.
        cls.place = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.place.cleanup)
        cls.out = Path(cls.place.name) / "out"
        with subprocess.Popen([sys.executable, "tools/release.py", "--out", cls.out], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as command:
            cls.files = release.archives()
            cls.said = command.communicate(timeout=600)[0]
        cls.now = changes.newest()

    def held(self, **other):
        """check() with these archives in place of a second build."""
        return mock.patch.multiple(release, archives=lambda: self.files, **other)

    def test_the_archives_are_those_of_the_list_in_the_repository(self):
        """Red here: an archive changed. It needs a new version in CHANGELOG.md, and then python3 tools/release.py --write."""
        with self.held():
            now, files = release.check("v" + self.now.name)
        self.assertEqual(len(files), 10)
        self.assertEqual({n for n in files if n != "SHA256SUMS"}, {f"impossible-cursors-{now.name}-{s}-{k}" for s in ("windows-11", "mac", "linux") for k in ("windows.zip", "linux.tar.gz", "png.zip")})

    def test_a_second_build_gives_the_same_bytes_and_every_archive_opens(self):
        self.assertIn("11 files of", self.said)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.iterdir()}, self.files | {"notes.md": self.now.notes.encode()})
        for name, data in self.files.items():
            if name.endswith(".zip"):
                self.assertIsNone(zipfile.ZipFile(io.BytesIO(data)).testzip())
            elif name.endswith(".gz"):
                self.assertGreater(len(tarfile.open(fileobj=io.BytesIO(data)).getnames()), 59)

    def test_one_other_byte_is_named(self):
        name = f"impossible-cursors-{self.now.name}-mac-png.zip"
        wrong = {n: d for n, d in self.files.items() if n != "SHA256SUMS"} | {name: self.files[name][:-1] + b"!"}
        wrong["SHA256SUMS"] = changes.sums(wrong)
        with mock.patch.object(release, "archives", lambda: wrong), self.assertRaisesRegex(ValueError, f"says: {name}\\. New"):
            release.check()

    def test_a_published_version_never_changes(self):
        real = release.git
        old = lambda *a: b"0  other\n" if a[0] == "show" else real(*a)
        with self.held(published=lambda: [self.now.number], git=old):
            with self.assertRaisesRegex(ValueError, "published with other archives"):
                release.check()
            with self.assertRaisesRegex(ValueError, "published with other archives"):
                release.write()
        with self.held(published=lambda: [(99, 0, 0)]), self.assertRaisesRegex(ValueError, "older than v99.0.0"):
            release.check()

    def test_another_tag_is_refused(self):
        with self.held(), self.assertRaisesRegex(ValueError, "is not v"):
            release.check("v0.0.1")

    def test_the_folder_is_whole_or_not_there(self):
        with tempfile.TemporaryDirectory() as place:
            out = Path(place) / "release"
            release.put(out, self.files)
            subprocess.run(["sha256sum", "--check", "--strict", "--quiet", "SHA256SUMS"], cwd=out, check=True)
            with self.assertRaisesRegex(ValueError, "there already"):
                release.put(out, self.files)
            with mock.patch.object(Path, "write_bytes", side_effect=OSError("No space left")), self.assertRaises(OSError):
                release.put(Path(place) / "second", self.files)
            self.assertEqual([p.name for p in Path(place).iterdir()], ["release"])


class GitHub:
    """What gh and git answer, and what was asked of them."""
    COMMIT = "a" * 40

    def __init__(self, files, tests=("failure", "success"), held=None, spoil=lambda n, d: d, tag=COMMIT, drop=()):
        self.files, self.tests, self.release, self.spoil, self.tag, self.drop, self.asked = files, tests, held, spoil, tag, drop, []

    def git(self, *args):
        if args[0] == "ls-remote":
            return f"{self.tag}\trefs/tags/v1.0.0\n".encode()
        return self.COMMIT.encode() if args[0] == "rev-parse" else b""

    def gh(self, *args):
        self.asked.append(args[:2] if args[0] == "release" else "delete" if "-X" in args else "read")
        if args[0] == "api" and "-X" in args:
            self.release = None
        elif args[0] == "run":
            return json.dumps([{"conclusion": c, "updatedAt": f"2027-01-0{i}T00:00:00Z"} for i, c in enumerate(self.tests, 1)]).encode()
        elif args[0] == "api":
            return json.dumps([[self.release] if self.release else []]).encode()
        elif args[1] == "create":
            files = [Path(a) for a in args[args.index("--notes-file") + 2:]]
            self.release = {"id": 1, "tag_name": "v1.0.0", "draft": True, "body": Path(args[args.index("--notes-file") + 1]).read_text(),
                            "assets": [{"name": f.name} for f in files if f.name not in self.drop]}
        elif args[1] == "download":
            for asset in self.release["assets"]:
                (Path(args[-1]) / asset["name"]).write_bytes(self.spoil(asset["name"], self.files[asset["name"]]))
        elif args[1] == "edit":
            self.release["draft"] = False
        return b""


class Publishing(unittest.TestCase):
    FILES = {"a.zip": b"one", "b.zip": b"two"}
    FILES["SHA256SUMS"] = changes.sums(FILES)
    NOW = changes.Version("1.0.0", None, "- One.\n")

    def publish(self, hub, verify=lambda commit: None):
        public = lambda address, timeout: io.BytesIO(self.FILES[address.rsplit("/", 1)[1]])
        with mock.patch.multiple(release, git=hub.git, gh=hub.gh, check=lambda tag: (self.NOW, self.FILES), verify_archive=verify), \
                mock.patch("urllib.request.urlopen", public), mock.patch("builtins.print"):
            release.publish("v1.0.0")

    def published(self, **other):
        return {"id": 1, "tag_name": "v1.0.0", "draft": False, "body": "- One.\r\n", "assets": [{"name": n} for n in self.FILES]} | other

    def test_a_draft_is_read_back_before_it_is_published(self):
        hub = GitHub(self.FILES)
        self.publish(hub)
        done = [a for a in hub.asked if a != "read"]
        self.assertEqual(done, [("release", "create"), ("release", "download"), ("release", "edit")])
        self.assertFalse(hub.release["draft"])

    def test_nothing_is_made_for_a_commit_that_may_not_be_published(self):
        def unseen(commit):
            raise ValueError("no approval")
        for hub, verify, said in ((GitHub(self.FILES, tests=()), None, "have not passed"), (GitHub(self.FILES, tests=("success", "failure")), None, "have not passed"), (GitHub(self.FILES, tests=("",)), None, "have not passed"),
                                  (GitHub(self.FILES, tag="b" * 40), None, "is checked out"), (GitHub(self.FILES), unseen, "no approval")):
            with self.assertRaisesRegex(ValueError, said):
                self.publish(hub, verify or (lambda commit: None))
            self.assertIsNone(hub.release)

    def test_what_comes_back_different_stays_a_draft(self):
        for hub in (GitHub(self.FILES, spoil=lambda n, d: d + b"!" if n == "b.zip" else d), GitHub(self.FILES, drop=("a.zip",)), GitHub(self.FILES, drop=("SHA256SUMS",))):
            with self.assertRaises(ValueError):
                self.publish(hub)
            self.assertTrue(hub.release["draft"])

    def test_a_run_that_was_cut_off_goes_on(self):
        hub = GitHub(self.FILES, held=self.published(draft=True, assets=[]))
        self.publish(hub)
        self.assertIn("delete", hub.asked)
        self.assertFalse(hub.release["draft"])

    def test_a_published_release_is_never_touched(self):
        hub = GitHub(self.FILES, held=self.published())
        self.publish(hub)
        for other in ({"assets": []}, {"body": "- Two."}):
            hub = GitHub(self.FILES, held=self.published(**other))
            with self.assertRaises(ValueError):
                self.publish(hub)
            self.assertEqual([a for a in hub.asked if a not in ("read", ("release", "download"))], [])


class Shown(unittest.TestCase):
    def test_the_readme_names_the_version(self):
        self.assertIn(f"Version-{changes.newest().name}-", (ROOT / "README.md").read_text())


if __name__ == "__main__":
    unittest.main()
