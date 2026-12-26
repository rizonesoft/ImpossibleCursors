"""tools/common/release.py with an invented GitHub: nothing becomes public that is not what was built from the tested
commit. A repository runs these with `from common.test_release import *` in its own tests/test_release.py."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

from . import drift, release
from .shell import Refused, archive, digest

HERE, OTHER, ADDRESS = "a" * 40, "b" * 40, "https://github.com/some/where/releases/tag/v1.0.0"
ARCHIVES = lambda root, version: {f"some-{kind}{version}.zip": archive({"LICENSE.txt": b"free", f"{kind}a": b"a" * 99}) for kind in ("", "small-")}
NOTES = "## 1.10.0 (2027-01-31)\n\nMore.\n\n## 1.9.0 (2027-01-30)\n\nLess.\n\n## 1.0.0 (2026-12-24)\n\nFirst.\n"


class Folder(unittest.TestCase):
    def setUp(self):
        there = tempfile.TemporaryDirectory()
        self.addCleanup(there.cleanup)
        self.root = Path(there.name)

    def say(self, version="1.10.0", notes=NOTES):
        (self.root / "family.json").write_text(json.dumps({"name": "Some Where", "version": version, "repository": "some/where"}))
        (self.root / "CHANGELOG.md").write_text(notes)


class Version(Folder):
    def test_version_notes_and_tag_belong_together(self):
        self.say()
        self.assertEqual(release.current(self.root), ("1.10.0", "2027-01-31", "More."))
        self.assertEqual(release.current(self.root, "v1.10.0")[0], "1.10.0")
        self.assertEqual([e[0] for e in release.entries(NOTES)], ["1.10.0", "1.9.0", "1.0.0"])

    def test_what_does_not_fit_is_named(self):
        for version in (None, 1, "1.0", "1.0.0-rc1", "01.0.0", "1.0.0\n", "../1.0.0", "1.0.0.0", "\u0661.0.0"):
            self.say(version)
            self.assertRaisesRegex(Refused, "is not three numbers", release.current, self.root)
        for tag in ("1.10.0", "v1.9.0", "v1.10.0 ", "V1.10.0", "v1.10"):
            self.say()
            self.assertRaisesRegex(Refused, "the tag .* is not v1.10.0", release.current, self.root, tag)
        cases = (("# Nothing\n", "has no entry"), (NOTES.replace("1.10.0", "1.11.0"), "the newest entry of CHANGELOG.md is 1.11.0"),
                 (NOTES.replace("First.", ""), "1.0.0 says nothing"), (NOTES.replace("2026-12-24", "2026-02-30"), "1.0.0 has no real date"),
                 (NOTES.replace("1.0.0 (", "1.0 ("), "is not of the form"), (NOTES.replace("(2026-12-24)", "2026-12-24"), "is not of the form"),
                 (NOTES.replace("## 1.0.0", "  ## 1.0.0"), "is not of the form"), (NOTES.replace("## 1.0.0", "# 1.0.0"), "is not of the form"),
                 ("# What changed\n\n ## 1.11.0 (2027-02-01)\n\nNew.\n\n" + NOTES, "is not of the form"), (NOTES.replace("## 1.9.0", "##1.9.0"), "is not of the form"),
                 (NOTES.replace("1.0.0", "1.9.0"), "1.9.0 stands below 1.9.0"), (NOTES.replace("1.0.0", "1.9.1"), "1.9.1 stands below 1.9.0"))
        for notes, what in cases:
            self.say(notes=notes)
            self.assertRaisesRegex(Refused, what, release.current, self.root)

    def test_the_command_ends_with_a_sentence(self):
        for name, content in (("family.json", "{"), ("family.json", "[]"), ("CHANGELOG.md", None)):
            self.say()
            (self.root / name).unlink() if content is None else (self.root / name).write_text(content)
            with mock.patch.object(release, "ROOT", self.root), mock.patch.object(sys, "argv", ["release.py", "--check", "v1.10.0"]), mock.patch("sys.stderr", io.StringIO()) as said:
                self.assertEqual(release.main(ARCHIVES), 1)
            self.assertRegex(said.getvalue(), r"\Arelease: .+\n\Z")

class Build(Folder):
    def test_a_folder_is_whole_or_not_there(self):
        self.say()
        before = sorted(self.root.iterdir())
        out, usual = self.root / "out", Path.write_bytes

        def full(path, content):
            if path.name == "SHA256SUMS":
                usual(path, content[:9])
                raise OSError(28, "No space left on device")
            return usual(path, content)

        with mock.patch.object(Path, "write_bytes", full), self.assertRaisesRegex(OSError, "No space left"):
            release.build(self.root, out, ARCHIVES)
        self.assertEqual(sorted(self.root.iterdir()), before)
        release.build(self.root, out, ARCHIVES)
        before = {p: p.read_bytes() for p in out.iterdir()}
        self.assertEqual(sorted(p.name for p in before), ["SHA256SUMS", "notes.md", "some-1.10.0.zip", "some-small-1.10.0.zip"])
        self.assertEqual((out / "SHA256SUMS").read_text(), "".join(f"{digest((out / n).read_bytes())}  {n}\n" for n in ("some-1.10.0.zip", "some-small-1.10.0.zip")))
        self.assertRaisesRegex(Refused, "exists already", release.build, self.root, out, ARCHIVES)
        (self.root / "empty").mkdir()
        self.assertRaisesRegex(Refused, "exists already", release.build, self.root, self.root / "empty", ARCHIVES)
        self.assertEqual({p: p.read_bytes() for p in out.iterdir()}, before)

    def test_a_build_that_is_refused_or_killed_is_in_nobody_s_way(self):
        self.say()
        before, out = sorted(self.root.iterdir()), self.root / "out"
        with mock.patch.object(Path, "rename", side_effect=PermissionError(13, "Permission denied")), self.assertRaises(PermissionError):
            release.build(self.root, out, ARCHIVES)
        self.assertEqual(sorted(self.root.iterdir()), before)
        child = os.fork()
        if not child:
            with mock.patch.object(Path, "rename", lambda *_: os._exit(9)):     # killed with everything written and nothing in its place
                release.build(self.root, out, ARCHIVES)
            os._exit(0)
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]), 9)
        self.assertFalse(out.exists())
        self.assertEqual(len(list(self.root.glob(".release-*"))), 1)
        release.build(self.root, out, ARCHIVES)
        release.build(self.root, self.root / "again", ARCHIVES)
        self.assertEqual(*({p.name: p.read_bytes() for p in f.iterdir()} for f in (out, self.root / "again")))


class Hub:
    """GitHub as far as a release needs it. "fault" changes one thing."""
    def __init__(self, fault=None):
        self.all, self.tags, self.fault, self.opened, self.next = {}, [HERE], fault, 0, 1
        self.stale = 0     # so many answers after the publication are older than it

    def releases(self, tag):
        return [r for r in self.all.values() if r["tag_name"] == tag]

    def commit(self, tag):
        return self.tags.pop(0) if len(self.tags) > 1 else self.tags[0]

    def draft(self, tag, title, notes, login=release.US):
        made = {"id": self.next, "tag_name": tag, "name": title, "body": notes.replace("\n", "\r\n"), "draft": True, "prerelease": False, "author": {"login": login}, "html_url": ADDRESS, "files": []}
        self.all[self.next], self.next = made, self.next + 1
        return made

    def add(self, made, name, content):
        if name == "SHA256SUMS" and self.fault == "upload":
            raise urllib.error.URLError("connection reset")
        if name == "SHA256SUMS" and self.fault == "missing":
            return
        made["files"].append((name, content[:-1] + b"x" if name == "SHA256SUMS" and self.fault == "changed" else content))
        if name == "SHA256SUMS" and self.fault in ("unexpected", "twice"):
            made["files"].append(("other.zip" if self.fault == "unexpected" else name, content))
        if self.fault == "text":
            made["body"] = "Something else"

    def read(self, made, wanted):
        if self.stale:
            self.stale -= 1
            return self.all[made["id"]] | {"draft": True}, self.all[made["id"]]["files"]
        return self.all[made["id"]], self.all[made["id"]]["files"]

    def state(self, made):
        now = self.all[made["id"]]
        return now["id"], now["tag_name"], now["author"]["login"], now["draft"]

    def remove(self, made):
        del self.all[made["id"]]

    def open(self, made):
        if self.fault == "refused":
            raise urllib.error.URLError("the server is busy")
        if self.fault != "ignored":
            self.all[made["id"]]["draft"] = False
            self.opened += 1
            self.stale = 9 if self.fault == "stale" else 2 if self.fault == "late" else 0
        if self.fault == "moved":
            self.tags = [OTHER]
        if self.fault == "early":
            self.all[made["id"]]["prerelease"] = True
        if self.fault == "lost":
            raise urllib.error.URLError("no answer")

    def close(self, made):
        self.all[made["id"]]["draft"] = True


class Publish(Folder):
    def setUp(self):
        super().setUp()
        self.say()
        naps = mock.patch.object(release.time, "sleep")
        naps.start()
        self.addCleanup(naps.stop)
        self.built = self.root / "built"
        self.version, _ = release.build(self.root, self.built, ARCHIVES)
        self.tag = f"v{self.version}"

    def go(self, hub, folder=None):
        return release.publish(self.root, self.tag, folder or self.built, hub, HERE, ARCHIVES)

    def public(self, hub):
        return [r for r in hub.all.values() if not r["draft"]]

    def test_what_was_built_becomes_public_once(self):
        hub = Hub()
        self.assertIn("is public: ", self.go(hub))
        self.assertIn("is public already", self.go(hub))
        self.assertEqual((len(hub.all), hub.opened), (1, 1))
        self.assertEqual(dict(self.public(hub)[0]["files"]), {p.name: p.read_bytes() for p in self.built.iterdir() if p.name != "notes.md"})

    def test_nothing_becomes_public_after_a_fault_and_the_next_run_repairs_it(self):
        for fault, what in (("upload", "connection reset"), ("missing", "SHA256SUMS is missing"), ("unexpected", "other.zip is not a file"), ("twice", "SHA256SUMS is there twice"),
                            ("changed", "SHA256SUMS came back changed"), ("text", "the text came back changed"), ("refused", "the server is busy"), ("ignored", "draft is True and not False")):
            hub = Hub(fault)
            with self.assertRaisesRegex((Refused, OSError), what):
                self.go(hub)
            self.assertEqual((self.public(hub), hub.opened, len(hub.all)), ([], 0, 1), fault)
            hub.fault = None
            self.go(hub)
            self.assertEqual((len(self.public(hub)), hub.opened, len(hub.all)), (1, 1, 1), fault)

    def test_a_lost_answer_leaves_one_release(self):
        hub = Hub("lost")
        self.assertRaises(OSError, self.go, hub)
        hub.fault = None
        self.assertIn("is public already", self.go(hub))
        self.assertEqual((len(hub.all), hub.opened), (1, 1))

    def test_a_tag_that_moved_or_went_away_publishes_nothing(self):
        for tags in ([OTHER], [None], [HERE, OTHER], [HERE, None]):
            hub = Hub()
            hub.tags = tags
            self.assertRaisesRegex(Refused, f"names ({OTHER}|nothing)", self.go, hub)
            self.assertEqual(self.public(hub), [])

    def test_what_goes_wrong_in_the_last_moment_does_not_stay_public(self):
        for fault, what in (("moved", f"names {OTHER}"), ("early", "prerelease is True")):
            hub = Hub(fault)
            self.assertRaisesRegex(Refused, what, self.go, hub)
            self.assertEqual((self.public(hub), len(hub.all)), ([], 1), fault)

    def test_an_answer_that_is_older_than_the_publication_takes_nothing_back(self):
        hub = Hub("late")
        self.assertIn("is public: ", self.go(hub))
        hub = Hub("stale")     # the whole time: it says so, and the release stays what it is
        self.assertRaisesRegex(Refused, "draft is True and not False; it was made public, so run this again", self.go, hub)
        self.assertEqual((len(self.public(hub)), hub.opened), (1, 1))
        hub.fault, hub.stale = None, 0
        self.assertIn("is public already", self.go(hub))

    def test_a_record_of_another_release_is_refused(self):
        for key, wrong in (("id", 99), ("tag_name", "v9.9.9"), ("prerelease", True), ("draft", None), ("draft", 1), ("prerelease", 0)):
            hub = Hub()
            read = hub.read
            hub.read = lambda made, wanted: (read(made, wanted)[0] | {key: wrong}, read(made, wanted)[1])
            self.assertRaisesRegex(Refused, f"GitHub's {key} is", self.go, hub)
            self.assertEqual((self.public(hub), hub.opened), ([], 0))
        hub = Hub()     # a person made an early version of this tag public
        hub.draft(self.tag, "Mine", "Mine", "somebody") | {}
        hub.all[1] |= {"draft": False, "prerelease": True}
        self.assertRaisesRegex(Refused, "prerelease is True", self.go, hub)
        self.assertEqual((len(hub.all), hub.opened), (1, 0))

    def test_a_good_folder_of_another_commit_is_refused(self):
        """Its checksums fit its archives, and its names, notes and version are the same."""
        folder, name = self.root / "folder", f"some-small-{self.version}.zip"
        shutil.copytree(self.built, folder)
        with zipfile.ZipFile(folder / name, "a") as more:
            more.writestr("other", b"other")
        sums = (folder / "SHA256SUMS").read_text().replace(digest((self.built / name).read_bytes()), digest((folder / name).read_bytes()))
        (folder / "SHA256SUMS").write_text(sums)
        hub = Hub()
        self.assertRaisesRegex(Refused, "is not what --out makes of this commit", self.go, hub, folder)
        self.assertEqual(hub.all, {})

    def test_changed_files_are_not_the_commit(self):
        git = lambda *words: subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x", *words], cwd=self.root, check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q")
        (self.root / "sound").write_text("one")
        git("add", "sound")
        git("commit", "-qm", "one")
        (self.root / "build").mkdir()
        self.assertEqual(release.here(self.root), git("rev-parse", "HEAD"))
        (self.root / "sound").write_text("two")
        self.assertRaisesRegex(Refused, "M sound", release.here, self.root)

    def test_the_draft_of_a_person_stays(self):
        hub = Hub()
        hub.draft(self.tag, "Mine", "Mine", "somebody")
        hub.draft(self.tag, "Old", "Old")
        self.assertRaisesRegex(Refused, "somebody has a draft", self.go, hub)
        self.assertEqual(len(hub.all), 2)
        del hub.all[1]     # its owner took it away, as the sentence asks
        self.go(hub)
        self.assertEqual((len(hub.all), hub.opened), (1, 1))
        other = Hub()
        other.draft("v0.9.0", "Another", "Another", "somebody")
        self.go(other)
        self.assertEqual(len(other.all), 2)

    def test_a_list_that_is_not_whole_takes_nothing_away(self):
        for wrong in ({"draft": "false"}, {"draft": None}, {"prerelease": 0}, {"id": "1"}):
            hub = Hub()
            old = hub.draft(self.tag, "Old", "Old")
            hub.releases = lambda tag: [old | wrong]
            self.assertRaisesRegex(Refused, "is not whole", self.go, hub)
            self.assertEqual(len(hub.all), 1)
        hub = Hub()
        old = hub.draft(self.tag, "Old", "Old")
        hub.releases = lambda tag: [old | {}]
        hub.all[1] = old | {"draft": False}     # the list says draft, and it is public
        self.assertRaisesRegex(Refused, "is not the draft", self.go, hub)
        for wrong in ((2, self.tag, release.US, True), (1, self.tag, release.US, 1), (1, "v9.9.9", release.US, True)):
            hub.state = lambda made: wrong
            self.assertRaisesRegex(Refused, "is not the draft", self.go, hub)
        self.assertEqual((len(hub.all), hub.all[1]["draft"]), (1, False))

    def test_a_public_release_that_differs_is_named_and_left(self):
        hub = Hub()
        self.go(hub)
        hub.all[1]["files"][0] = (hub.all[1]["files"][0][0], b"other")
        before = json.dumps(hub.all, default=repr)
        self.assertRaisesRegex(Refused, "came back changed", self.go, hub)
        self.assertEqual(json.dumps(hub.all, default=repr), before)

    def test_a_folder_that_is_not_the_build_is_refused(self):
        for name, change in (("SHA256SUMS", bytes.upper), ("notes.md", lambda b: b + b"x"), (f"some-small-{self.version}.zip", lambda b: b[:-1]), ("SHA256SUMS", None), ("extra.zip", lambda b: b"")):
            folder = self.root / "folder"
            shutil.copytree(self.built, folder)
            (folder / name).unlink() if change is None else (folder / name).write_bytes(change((folder / name).read_bytes() if (folder / name).exists() else b""))
            hub = Hub()
            self.assertRaisesRegex(Refused, "is not what --out makes", self.go, hub, folder)
            self.assertEqual(hub.all, {})
            shutil.rmtree(folder)


class Said(io.BytesIO):
    status = 200


class Calls(unittest.TestCase):
    """What is really sent to GitHub."""
    def hub(self, answers):
        self.sent = []

        def ask(call, timeout):
            self.sent.append((call.method, call.full_url, call.data))
            answer = answers[len(self.sent) - 1]
            if isinstance(answer, int):
                raise urllib.error.HTTPError(call.full_url, answer, "", {}, io.BytesIO())
            return Said(answer if isinstance(answer, bytes) else json.dumps(answer).encode())
        patch = mock.patch("urllib.request.urlopen", ask)
        patch.start()
        self.addCleanup(patch.stop)
        return release.GitHub("some/where", "token")

    def test_a_tag_is_followed_to_its_commit(self):
        self.assertEqual(self.hub([{"object": {"type": "commit", "sha": HERE}}]).commit("v1.0.0"), HERE)
        self.assertEqual(self.hub([{"object": {"type": "tag", "sha": OTHER}}, {"object": {"type": "commit", "sha": HERE}}]).commit("v1.0.0"), HERE)
        self.assertEqual(self.sent[1][1], f"https://api.github.com/repos/some/where/git/tags/{OTHER}")
        self.assertIsNone(self.hub([404]).commit("v1.0.0"))
        with self.assertRaises(urllib.error.HTTPError) as failed:
            self.hub([500]).commit("v1.0.0")
        failed.exception.close()

    def test_long_lists_are_read_to_their_end(self):
        page = [{"tag_name": f"v0.0.{n}"} for n in range(100)]
        self.assertEqual(self.hub([page, [{"tag_name": "v1.0.0"}]]).releases("v1.0.0"), [{"tag_name": "v1.0.0"}])

    def test_a_list_without_an_end_and_a_file_nobody_wants_are_not_taken(self):
        full = [{"tag_name": "v1.0.0"}] * 100
        self.assertRaisesRegex(ValueError, "has no end", self.hub([full] * 60).releases, "v1.0.0")
        self.assertEqual(len(self.sent), 50)
        self.assertRaisesRegex(ValueError, "is no list", self.hub([{"message": "slow down"}]).releases, "v1.0.0")
        there = [{"name": n, "url": "https://api.github.com/x"} for n in ("a.zip", "huge.zip", "b.zip", "b.zip")]
        self.assertEqual(self.hub([{"id": 7}, there, b"PK"]).read({"id": 7}, {"a.zip", "b.zip"})[1], [("a.zip", b"PK"), ("huge.zip", None), ("b.zip", None), ("b.zip", None)])
        self.assertEqual(len(self.sent), 3)
        with mock.patch.object(drift, "LIMIT", 9):
            self.assertRaisesRegex(OSError, "has no end", self.hub([b"0123456789"]).ask, "/x")

    def test_files_go_up_and_come_back_as_bytes(self):
        hub = self.hub([{}, {"id": 7}, [{"name": "a.zip", "url": "https://api.github.com/x"}], b"{}", b""])
        hub.add({"upload_url": "https://uploads.github.com/repos/some/where/releases/7/assets{?name,label}"}, "a.zip", b"PK")
        self.assertEqual(self.sent[0], ("POST", "https://uploads.github.com/repos/some/where/releases/7/assets?name=a.zip", b"PK"))
        self.assertEqual(hub.read({"id": 7}, {"a.zip"}), ({"id": 7}, [("a.zip", b"{}")]))
        hub.open({"id": 7})
        self.assertEqual((self.sent[-1][0], json.loads(self.sent[-1][2])), ("PATCH", {"draft": False, "make_latest": "legacy"}))

    def test_the_token_goes_to_no_other_host(self):
        call = []
        with mock.patch("urllib.request.urlopen", lambda c, timeout: call.append(c) or Said(b"")):
            release.GitHub("some/where", "token").ask("/x")
        self.assertNotIn("Authorization", call[0].headers)
        self.assertEqual(call[0].unredirected_hdrs["Authorization"], "Bearer token")
        for strange in ("https://api.github.com.example.org/x", "https://example.org/x", "http://api.github.com/x", "https://uploads.github.com@example.org/", "file:///etc/hosts", "example"):
            hub = self.hub([{}, {"id": 7}, [{"name": "a.zip", "url": strange}]])
            self.assertRaisesRegex(Refused, "does not get the token", hub.add, {"upload_url": strange + "{?name}"}, "a.zip", b"PK")
            self.assertEqual(self.sent, [])
            hub.ask("/x")
            self.assertRaisesRegex(Refused, "does not get the token", hub.read, {"id": 7}, {"a.zip"})
            self.assertEqual(len(self.sent), 3)     # the two lists, and nothing to the strange place


def said(tag, date="2026-12-24T10:00:00Z", **more):
    return {"tag_name": tag, "draft": False, "prerelease": False, "published_at": date} | more


class Newest(Folder):
    ONE = {"version": "1.0.0", "date": "2026-12-24", "address": ADDRESS}

    def test_the_highest_public_version_is_the_newest(self):
        many = [said("v1.0.0"), said("v0.9.0", "2027-01-01T00:00:00Z"), said("v2.0.0", None, draft=True), said("v3.0.0", prerelease=True), said("nightly")]
        for answer, want in ((many, self.ONE), ([], {}), ([said("v1.9.0"), said("v1.10.0")], None)):
            with mock.patch.object(drift, "get", return_value=json.dumps(answer).encode()):
                got = release.newest("some/where")
            self.assertEqual(got if want is not None else got["version"], want if want is not None else "1.10.0")

    def test_a_long_list_is_read_to_its_end(self):
        pages = [[said(f"v2.0.{n}", prerelease=True) for n in range(100)], [said("v1.0.0")]]
        with mock.patch.object(drift, "get", side_effect=lambda url: json.dumps(pages[int(url.rpartition("=")[2]) - 1]).encode()):
            self.assertEqual(release.newest("some/where"), self.ONE)
        with mock.patch.object(drift, "get", side_effect=[json.dumps(pages[0]).encode(), None]):
            self.assertRaises(drift.Unreachable, release.newest, "some/where")

    def test_a_broken_entry_is_no_answer(self):
        for more in ({"draft": None}, {"draft": "false"}, {"prerelease": 0}, {"date": "2026-12-24garbage"}, {"date": "2026-12-24"}, {"date": None}, {"tag": None}):
            entry = said(more.pop("tag", "v8.0.0"), more.pop("date", "2026-12-24T10:00:00Z"), **more)
            with mock.patch.object(drift, "get", return_value=json.dumps([said("v1.0.0"), entry]).encode()):
                self.assertRaises(drift.Unreachable, release.newest, "some/where")

    def test_a_known_release_is_not_lost_through_a_short_answer(self):
        self.say()
        place = self.root / "release.json"
        with mock.patch("builtins.print"):
            for known, shown, code, want in ((None, ["v1.0.0"], 0, "1.0.0"), ("1.1.0", [], 1, "1.1.0"), ("1.1.0", ["v1.0.0"], 1, "1.1.0"), ("1.9.0", ["v1.0.0", "v1.10.0"], 0, "1.10.0")):
                place.write_text("{}" if known is None else json.dumps(self.ONE | {"version": known}))
                with mock.patch.object(drift, "get", return_value=json.dumps([said(v) for v in shown]).encode()):
                    self.assertEqual((release.renew(self.root, True), json.loads(place.read_text())["version"]), (code, want))

    def test_a_link_is_not_written_through(self):
        self.say()
        (self.root / "other").write_text("mine")
        (self.root / ".release.json.part").symlink_to(self.root / "other")
        with mock.patch.object(drift, "get", return_value=json.dumps([said("v1.0.0")]).encode()):
            self.assertEqual(release.renew(self.root, True), 0)
        self.assertEqual((json.loads((self.root / "release.json").read_text()), (self.root / "other").read_text()), (self.ONE, "mine"))
