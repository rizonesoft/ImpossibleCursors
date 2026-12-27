---
schema_version: 1
id: cursors
domain: 01-cursors
status: active
title: "TODO-01 -- Impossible Cursors"
---

# TODO-01 -- Impossible Cursors

> **Goal:** The pointer of Impossible OS is easy to find, exact to the pixel and sharp on every screen, and anyone may have it on Windows, Linux, a website or in a program.

> **Current state:** Measured 2026-12-23. Three sets of 25 pointers under 59 names at 24, 32, 48, 64 and 96 pixels: Windows 11 and Mac drawn here (`cursors/windows-11/`, `cursors/mac/`), and Adwaita of the GNOME Project (`cursors/linux/` and the files in `cursors/`). Tools render them, write CUR, ANI and Xcursor files and read the points that click back; a workflow installs each set on a clean Windows machine. The website (`site/`, `tools/website.py`), the guides, the README, the drift check and its workflows are there. The history came with them from Impossible Brand, which still holds its copy until every importer has switched. Impossible OS takes the pointers from Impossible Brand today.

## Inputs

- Operator, 2026-12-23: a public repository for the cursors with the treatment of the other repositories, an interactive website, drift protection, and imports by Impossible OS and every program.
- `design/SPEC.md`: the page and when a pointer is ready.
- `docs/cursors.md`: the commands, limits and release rules.
- `cursors/COPYING`: what the GNOME Project asks for the Linux set.

## Outcome

- A person finds the pointer at once and clicks where they look, at every scale of the screen.
- Anyone tries the sets on `cursors.impossibleos.co` and installs one in one step, or goes back in one step.
- What Impossible OS, the programs and the websites show is the file that is here.

**Adjacency:** all=not-applicable (pictures, installers and a website; nobody keeps records in it)

**Adjacency rationale:** No user data is kept here. The choice of a pointer is a setting of the system it is installed on; for Impossible OS it is planned there.

## Implementation Order

| Order | Section | Deliverable | Depends On | Status |
| ----- | ------- | ----------- | ---------- | ------ |
| 1 | §1 | Outside review of the first version | -- | [x] |
| 2 | §2 | Releases with a version and checksums | §1 | [x] |
| 3 | §3 | Rows of the family list and proof of every importer | §1 | [ ] |
| 4 | §4 | Rest of the sizes of Windows | §2 | [x] |
| 5 | §5 | Linux set drawn here | §4 | [x] |
| 6 | §6 | Pointers for people who lose sight of them | §4 | [x] |
| 7 | §7 | Installer that asks once and can be undone | §2 | [x] |
| 8 | §8 | Pointer of your own colour, made on the page | §6 | [ ] |
| 9 | §9 | Pointers for a pen, a touch pad and drawing | §5, §7 | [x] |
| 10 | §10 | Picture for shared links on GitHub | -- | [ ] |
| 11 | §11 | Install a set in Plasma with the mouse alone | §7 | [ ] |
| 12 | §12 | Sheet with widths and a precise cross | §9 | [ ] |

## 1. Outside review of the first version

> **Started:** 2026-12-25T03:28Z

**Corrected 2026-12-25:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-25T02:39:57Z; its review chain is kept as `docs/reviews/01-cursors/D01-T01-s1-chain1.md`. The first plan review asked for Windows in the threat model, and a wider model needs its own plan review; every other gap it named is in the items below. The reads became four, because three left the page frame, the preview server and a few data files unnamed.

The first version (2026-12-23) was built in one go: the website, the guides, the drift check, the workflows and the copy of the site kit in `tools/common/`. This section has it read by the pinned reviewer and repairs what it finds, before anything is built on it. Codex read all four new repositories once on 2026-12-23 (40 findings); the true ones about the code were repaired the same day and those about the plan are in the sections below, so this section reads the state after that.

**Corrected 2026-12-25:** `tools/common/` (the shell, the drift check, the README maker, the browser check and the page frame) is a copy that Impossible Icons owns, so a true fault in it is reported to Icons with `helio ask impossible/icons` and never repaired here; its repair arrives through the row `site kit` of `family.json`. `tools/drift.py` and `tools/readme.py` here are only the callers of that copy. The section said before that every fault is repaired here. The read of the whole code is recorded in `docs/reviews/01-cursors/first-version.md`, because the section's own findings file takes one round, and that round reads the repairs.

**Corrected 2026-12-25 (plan review):** a repair that Icons makes needs no step here: `drift.yml` copies it within six hours, tests it and publishes it, so a reported fault is closed here by the number of its request. The evidence of each item names its commit, its command and what came out, and what a later repair touches is proven again on the last commit.

**Corrected 2026-12-25 (second plan review):** the browser item now asks for the three sets, five sizes and 25 pointers by number, the click points at every size and at two pixels to one, a real finger where the browser allows one, what is on the clipboard, and the page of a pointer without scripts; the nine archives are opened and compared with their sources in `tests/test_site.py`; each drift is planted alone; the workflow item follows the issue and the branch that a refused repair leaves. Not taken: a repair of Impossible Icons is not waited for (its own project proves it, and `drift.yml` copies it only through these tests), and a timed comparison with another cursor set belongs to the installer of §7.

**Phase:** 0
**Needs:** none
**Surface:** no
**Threat model:** Linux (WSL and GitHub's runner), Python 3.13 or newer, and Windows on GitHub's runner, where PowerShell and the registry install each set for one user. One run writes at a time; a run killed at any point leaves the old files whole. Files of other repositories and answers of GitHub are input from outside and are checked before use. People who may push here are trusted, but slip.

**Build order:**

1. Review `tools/`, `site/`, `tests/` and `.github/workflows/` with `scripts/review-dispatch.py`. Done when: the findings stand in `docs/reviews/01-cursors/first-version.md`.
2. Repair each true finding at its source. Done when: every blocking finding about code of this repository has a test that failed first, and every one about `tools/common/` has the number of its request to Impossible Icons.

- [x] Give the reviewer, in four reads that together name every file of `tools/`, `site/`, `tests/` and `.github/workflows/`, the whole of `tools/website.py`, `tools/readme.py` and `tools/drift.py` and what they call in `tools/common/`, the build tools of the pointers (`tools/xcursor.py`, `tools/wincursor.py`, `tools/check.py`) and `.github/workflows/`, with this repository's promises from `README.md`. Done when: each finding stands in `docs/reviews/01-cursors/first-version.md` as true or false with its evidence, and each true one with the commit that repaired it or the request that reported it, and the files of each read are listed there, also those without a finding. Cheaper substitute: a review of the last diff alone.
- [x] Do the same for `site/` and, on a fresh build of `python3 tools/website.py --out build/site`, in a browser at 390 and 1280 pixels, light and dark, with `node tools/common/browser/check.mjs build/site --every --pictures build/pictures`; add to `tools/browser/product.mjs`, which runs in three browsers, what it does not prove yet: an address opened again wears its set, size and ground, every set is worn at every size, a finger has the pointer ahead of it and a real one can drag, the point that clicks is that of the file at every size and density, a copied line is on the clipboard and a refused one says so, and every page without scripts still offers its downloads and shows no dead button. Done when: the check exits 0, the pictures of all pages are looked at in sheets of one kind, width and light, and each visible fault is a finding in the same file. Cheaper substitute: the check alone, without looking.
- [x] Break each promise of `family.json` on purpose, each in a scratch clone of its own: a changed copy, a deleted one, a changed colour, an old README, another description, a missing member of the family, a dead link and a page that differs from the live one. Done when: `tools/drift.py` names each, exits other than 0, repairs what it may, leaves the colour and the description to a person, and a second look has every other row in step and none unreachable, and the output stands in `docs/reviews/01-cursors/first-version.md`. Cheaper substitute: reading the code.
- [x] Prove the workflows of `.github/workflows/` on GitHub: one commit on `main` with a red test and a changed copy stays the newest until its `Site` run has ended without a build and a `Drift` run has proposed the repair, failed its tests and neither landed nor published it; the next push takes both back and publishes, the issue is closed by the next `Drift` run, and the branch `drift-repair` is gone or belongs to a newer repair. A drift, planted or real, that is repaired, tested, landed and published by `drift.yml` is named beside it, and `cursor-install.yml` is green for all three sets on the last commit that changed what it installs. Done when: the runs are named in the record with their links and the result of each of their jobs, the live website served the older commit during it, and `main` is green after it. Cheaper substitute: a run on this computer.
- [x] Commit: `review: faults of the first version repaired`

**Test checkpoint:** `python3 -m pytest -q tests` and `node tools/common/browser/check.mjs build/site --all` on a fresh build exit 0, and the new tests fail when their production change is reverted.

> **Verified:** 2026-12-25 | §1 | 1b633e737798b6b351608c93c62f2c2b4c2dd58e
> **Review:** `docs/reviews/d01-t01-s1.json`

## 2. Releases with a version and checksums

> **Started:** 2026-12-25T03:55Z

Who installs or imports the cursors by hand needs one file with a version. A release on GitHub holds the archives, `SHA256SUMS` and the notes; the website offers the newest one. Importers go on naming a commit.

**Corrected 2026-12-25:** `tools/release.py` exists already: it verifies a tag against the reviewed pointers and announces it to Impossible OS. It is extended, not written. The nine archives are made by `tools/website.py`, the same bytes on this computer and on GitHub's runner (compared with the live website on 2026-12-25), so a release takes them from there and nothing builds them a second time. `SHA256SUMS` stands in the repository: a commit that changes an archive without a new version is a red test, and so the website, which is built from `main`, always offers the files of the version it names. Impossible OS waits for this release for its import (its D08 T01 §12 and §13), and goes on naming a commit.

**Corrected 2026-12-25 (plan review):** the website gives `SHA256SUMS` and the notes itself and links to the list of releases, so a version that is on `main` and not yet tagged breaks no link. A download is saved under its name in the release, at the address it had. The tag goes on a commit that is pushed and whose tests passed, so the tool is committed and pushed before the release, and the commit of the last item holds what GitHub answered.

**Phase:** 1
**Needs:** none
**Surface:** no
**Threat model:** Linux (WSL and GitHub's runner), Python 3.13 or newer. One run writes at a time; a run killed at any point leaves the old files whole. Files of other repositories and answers of GitHub are input from outside and are checked before use. People who may push here are trusted, but slip.

**Build order:**

1. Build the archives with `tools/release.py`. Done when: two builds give the same bytes.
2. Publish with `.github/workflows/release.yml` on a version tag. Done when: the release and the website offer the same files.

- [x] Extend `tools/release.py` with `--write` and `--check`: the nine archives of `tools/website.py`, named `impossible-cursors-<version>-<set>-<windows.zip|linux.tar.gz|png.zip>`, and their digests in `SHA256SUMS`, written whole or not at all. `--out <folder>` puts the archives, `SHA256SUMS` and the notes of the version into a new folder. Done when: two builds of one commit are equal byte by byte, `sha256sum -c SHA256SUMS` passes in the folder, `--check` names each archive that differs, a version whose tag holds other checksums is refused, a full disk leaves no folder behind, and after the release every archive is downloaded, checked and opened on Windows, Mac and Linux by the job `opens` with the commands of `docs/use.md`. Cheaper substitute: an archive GitHub makes of the whole repository.
- [x] Keep the version and its date in `CHANGELOG.md` alone, newest first, with what changed for the people who use the pointers; a version that is not `<number>.<number>.<number>`, a date that is none, no notes, the same version twice, an older version on top, and a tag other than `v<version>` are refused. Done when: each refusal has a test that fails without it. Cheaper substitute: a version typed by hand in three places.
- [x] Publish from `.github/workflows/release.yml` with `tools/release.py --publish <tag>`, on a tag `v*` of a commit that is on `main`, whose last `Tests` passed and whose drawings have their approval: make the release as a draft with every file, read the names, the notes and each file back against this checkout, look at the tag again, and only then publish it and read it back as the public; a published release is never touched. Done when: `tests/test_release.py` proves each refusal, a missing and a changed file, a run that was cut off and a second start, and the digests of the published files equal `SHA256SUMS`. Cheaper substitute: an upload that is not read back.
- [x] Show version, date and the notes on the front page beside the downloads, and the version in `README.md` through `tools/readme.py`. Done when: both name the version of `CHANGELOG.md`, the page shows its date and notes and gives `SHA256SUMS` and the list of releases, `docs/use.md` says how to check one download on each system, and a README with an older version is a fault of `tools/drift.py` (the row `readme`). Cheaper substitute: a link to the list of releases.
- [x] Once the tool is pushed and its tests passed, publish 1.0.0 and ask Impossible OS to adopt it with `tools/release.py`. Done when: it can be downloaded without signing in, `sha256sum -c SHA256SUMS` passes on it, the live website offers the same bytes, and the request has its number in the record. Cheaper substitute: a draft.
- [x] Commit: `release: archives with a version and checksums`

**Test checkpoint:** `python3 -m unittest tests.test_release` exits 0 and fails when one byte of an archive is changed.

> **Verified:** 2026-12-25 | §2 | 27169d33140fd0e2e7ddb9250c9c4505891d40e7
> **Review:** `docs/reviews/d01-t01-s2.json`

## 3. Rows of the family list and proof of every importer

Impossible SDK keeps the list of what every repository of the family takes from the others (`tools/family_sync.py`, `site/family.json`). This repository has its rows there, and here the website says who uses it and at which commit. It waits until Impossible OS and the programs have switched their imports from Impossible Brand to this repository.

**Phase:** 1
**Needs:** third-party
**Surface:** no
**Threat model:** Linux (WSL and GitHub's runner), Python 3.13 or newer. One run writes at a time; a run killed at any point leaves the old files whole. Files of other repositories and answers of GitHub are input from outside and are checked before use. People who may push here are trusted, but slip.

**Build order:**

1. Read the rows of this repository in Impossible SDK's `site/family.json`. Done when: each row is answered here.
2. Show the importers on the website. Done when: the page names each with its commit.

- [ ] Compare the rows of `../SDK/site/family.json` about this repository with `family.json` here. Done when: a row that names a file which is not here is a fault of `tools/drift.py`. Cheaper substitute: a list kept twice by hand.
- [ ] Read in each importer which commit of the cursors it has, and compare its files with that commit in `tools/drift.py`. Done when: a changed copy in an importer is found in a test and sent to its owner with `helio ask`. Cheaper substitute: trusting the commit it names.
- [ ] Write the page `docs/who-uses-them.md` with the importers, made by `tools/readme.py`. Done when: each stands there with its commit and how far it is behind. Cheaper substitute: a list written once.
- [ ] Ask Impossible Brand with `helio ask impossible/brand` whether its old copy is gone. Done when: the cursors are in one place only and `docs/who-uses-them.md` says so. Cheaper substitute: two places that may differ.
- [ ] Commit: `family: every importer named and proven`

**Test checkpoint:** `python3 tools/drift.py` exits 0 and names each importer; a planted change in a copy makes it fail.

## 4. Rest of the sizes of Windows

> **Started:** 2026-12-25T08:26Z

Windows lets people make the pointer larger in fifteen steps, up to 256 pixels, and at 125 and 150 percent it asks for 40 and 48. Today it enlarges the 96.

**Corrected 2026-12-25:** the code says three things that the plan did not. First, the committed Xcursor files hold raw pixels, and the 59 names of a set are 59 whole files: 40, 128, 192 and 256 in them would make `cursors/` (91 MB) about eight times as large. So the committed Xcursor files, which Impossible OS reads, keep their five sizes; the committed Windows files hold all nine, from 128 on as PNG; and `tools/website.py` writes the Xcursor files of the Linux archive with all nine from the Windows files, each alias as a link. Second, 48, 64 and 96 stand twice in a CUR file, as PNG and as a bitmap, because `LoadImageW` may enlarge the bitmap of 32 instead of taking a PNG; whether 128 and more need the same is measured on Windows and not assumed. Third, an archive that changes needs a new version (§2), so this is 1.1.0. The Linux set stays as it is, and so do its three archives but for the version in their names.

**Corrected 2026-12-25 (plan review):** the steps of the slider of Windows are 32, 48, 64 and on by 16 up to 256, fifteen of them. Nine drawn sizes are exact at seven of them, and between two sizes Windows takes one of them and scales it; the page and the notes say it that way and no longer promise every step. What Windows asks for at a scale is read with `GetSystemMetricsForDpi`, because GitHub's Windows stands at 100 percent and its scale cannot be changed. Not taken: a restatement of the threat model, because a killed run, a full disk and a file that is held open are the promises of `tools/safe_files.py` and have their tests, and the release is proven by §2; and a button back to the ordinary size, because the choice 32 is one click.

**Corrected 2026-12-25 (measured on Windows 11 while it was built):** two things about Windows were not known. Where a file holds a bitmap at all, `LoadImageW` takes the nearest bitmap and scales it, and never a PNG; and it loads no ANI whose single steps have more than about 100 KB (99.9 KB loads, 106 KB does not), while a bitmap of 256 alone has 270 KB. So a file of nine sizes holds PNGs alone, at every size, and Windows loads each as it is drawn; the files of the Linux set keep PNG and bitmap as they are. And "under twice its size of 1.0.0" cannot hold: nine sizes have about nine times the pixels of five, and losslessly packed they weigh 2.0 to 4.3 times as much, 1.7 to 3.7 MB for an archive, about what the three archives of the Linux set weigh. The picture is not made worse, so the limit moves: each archive under its measured size plus a tenth.

**Phase:** 1
**Needs:** none
**Surface:** no
**Threat model:** Linux with Python 3.13, Pillow and `rsvg-convert`; Windows PowerShell where a Windows file is loaded. Drawings are read from this repository only and pass the SVG profile before they are rendered. One run writes at a time and a killed run leaves the old files. Nobody's own pointer is changed by a test.

**Build order:**

1. Render 40, 128, 192 and 256. Done when: each is sharp and its point that clicks is exact.
2. Put them into CUR and ANI, and from there into the Xcursor files of the archive. Done when: Windows and `libXcursor` load each at its own size.

- [x] Add 40, 128, 192 and 256 to the Windows files of our two sets in `tools/wincursor.py`, 256 written as 0 in the directory of a CUR as the format wants it. Each set names its sizes in `catalogue.json`, and every tool that has a list of sizes of its own reads them there, because the Linux set keeps the five it has until it is drawn here. Done when: `python3 tools/check.py` renders each size from the drawing again and compares its pixels and its point that clicks in every CUR and every picture of an ANI; Pillow, which is not our reader, opens the same sizes; a test holds the nine and the five sizes in its own words, and a missing, a doubled and an unnamed size are faults; the committed Xcursor files are byte for byte those of before; and each new size is looked at on white, light grey, dark grey and black, moving ones too, with what was seen in the record. Cheaper substitute: the 96 enlarged.
- [x] Write the Xcursor files of the Linux archive of our two sets with all nine sizes: the pixels from their Windows files, premultiplied, the delays from the committed Xcursor files, because an ANI counts in sixtieths of a second and 30 milliseconds are none, one file for each drawing and a link for each other name. Done when: a test compares every picture, point and delay at all nine sizes with the drawing and every link with the committed names, and `libXcursor` loads all 59 names at all nine sizes from the unpacked archive alone, each at the size that was asked for. Cheaper substitute: an archive with five sizes.
- [x] Keep each archive as small as lossless pictures allow, with PNG alone inside the files of nine sizes. In 1.0.0 they had, in bytes: `windows-11` 955774 for Windows, 614789 for Linux and 597608 of pictures; `mac` 1284734, 1058483 and 704103. Done when: the six new sizes stand in `contract/limits.json`, a test fails when an archive grows by more than a tenth, and the record has both rows and says why twice was too little. Cheaper substitute: files of 20 MB.
- [x] Give `tests/CursorProbe.cs` the size to load and draw (its `Draw` and `Frames` are fixed at 32 today), and load every size with it on Windows. Done when: for each size the width, the point that clicks and the pixels that Windows loads are those of the drawing at that size and not of an enlarged smaller one, on GitHub's Windows, in both sets, for one still pointer and for the pictures, the order and the times of a moving one; a file whose 40 or 256 is an enlarged smaller picture fails it; and the sizes that Windows asks for at 100, 125, 150, 200 and 300 percent are among the nine. Cheaper substitute: a look at the file alone.
- [x] Offer the new sizes on the website: the pictures, the points and the archive of pictures of our two sets come from their Windows files, and 128 is the largest that the page wears, because a browser refuses more. Done when: `tools/browser/product.mjs` chooses each size with the mouse and with the keyboard and finds the page, the tiles and the points in it, also at two pixels to one, where 40 takes the picture of 96 or says plainly that it is not sharper; a set without the chosen size, an old address and the way back end at the nearest size it has, in the choice, the address and the pointer alike; the pictures of 192 and 256 stand on the page of each pointer, named as for programs, and in the archive. Cheaper substitute: a choice that the browser ignores.
- [x] Say it everywhere: `CHANGELOG.md` has 1.1.0 with a line for people, `SHA256SUMS` its nine archives, and `README.md`, `docs/use.md`, `docs/sets.md`, `docs/drawing.md`, `docs/cursors.md`, `design/SPEC.md` and the description of the repository name the sizes of each set, and which of them a browser, a program and Impossible OS use. The commit is pushed and its tests have passed before the tag. Done when: `python3 tools/release.py --check` and `python3 tools/drift.py` exit 0, and the release 1.1.0 is on GitHub, read back, and what the live website offers is the same. Cheaper substitute: the new files under the old version.
- [x] Name the version inside each archive, so that a folder that somebody unpacked long ago still says what it is: a file `VERSION.txt` with the name of the set, the version, its date and the address of the releases. Done when: `tests/test_site.py` reads it from all nine archives and it is the version of `CHANGELOG.md`. (Found by the completion review of §2.) Cheaper substitute: the version in the name of the archive alone.
- [x] Commit: `cursors: nine sizes, sharp up to 256`

**Test checkpoint:** `python3 tools/check.py` exits 0 and fails when a 256 is replaced by an enlarged 96, when a point that clicks is moved by one pixel and when a committed Xcursor file changes.

> **Verified:** 2026-12-25 | §4 | dce963595ef7b62160303c526e948ede3104367a
> **Review:** `docs/reviews/d01-t01-s4.json`

## 5. Linux set drawn here

> **Started:** 2026-12-25T16:34Z

**Corrected 2026-12-25:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-25T13:35Z; its review chain is kept as `docs/reviews/01-cursors/D01-T01-s5-chain1.md`.

The Linux set is Adwaita under its own licence. A set of our own, black with a white edge in the manner of that desktop, can be given under MIT and drawn at every size. Adwaita stays beside it, as the GNOME Project made it.

**Corrected 2026-12-25 (plan review):** a set that is only listed is not yet proven, because many checks name the two drawn sets by hand. So the set is registered first, in every list that a drawn set stands in, and only then drawn on. Its name is `desktop`, shown as "Desktop", so that nobody takes it for Adwaita, which stays "Linux". It has the nine sizes of §4, so this section waits for §4, and it is version 1.2.1. The promise about a killed run is that of `tools/cursors.py`: it replaces one file after the other, marks the set as pending, and no check, archive or release takes a pending set; the same command again finishes it, and a file that is not its own is left alone.

**Corrected 2026-12-25 (while it was built):** Adwaita is here as finished pictures, and its project gives no drawing of its pointers that could be laid beside ours. So the comparison is measured in the pictures: each pair is laid over the other where both cover each other best, and the record names the part that both cover. The release workflow counted nine archives by hand and counts those of the list of sets now, and `contract/limits.json` holds the three new archives. The threat model is the one that the first plan review asked for.

**Corrected 2026-12-25 (second plan review):** the builder of the website makes every archive and every checksum, so it refuses a set whose build has not ended or whose files are not as it left them. The verdicts cover all nine sizes, the library of Linux programs is compared in every picture of the loops, and two exchanged files are a fault also while all names stay. Looking at the set beside Adwaita at 24 and 32 pixels showed an edge that was too grey on dark and an arrow that was too small, so both were drawn again. The version is 1.2.1, because 1.2.0 stands in a commit that failed its tests and was never given out.

**Phase:** 2
**Needs:** none
**Surface:** no
**Threat model:** Linux with Python 3.13, Pillow and `rsvg-convert`; Windows PowerShell where a Windows file is loaded, and a disposable Windows of GitHub where the set is installed. Drawings are read from this repository only and pass the SVG profile before they are rendered. One run writes at a time. A run that is killed, finds the disk full or a file held open leaves the set marked as pending, which every check refuses, and the same command finishes it. Nobody's own pointer is changed by a test on a computer that somebody uses.

**Build order:**

1. Register the set and draw the arrow, the hand, the text bar and the busy ring. Done when: they stand beside Adwaita and are clearly another drawing.
2. Draw the rest and approve all of them. Done when: all 25 are there, each with its verdict.
3. Offer it. Done when: the website, twelve archives and the release have it, and Impossible OS is asked.

- [x] Register `desktop` in `cursors/themes.json`, `catalogue.json` and wherever a drawn set is named: `REVIEWS` in `tools/pack_inputs.py`, `tools/pack.py`, `tools/cursor_quality.py`, `tools/website.py`, the tests and both matrices of the workflows; what can be read from `cursors/themes.json` is read there instead of listed again. Done when: a search for `windows-11` in `tools/`, `tests/` and `.github/` finds no list of drawn sets without `desktop`, and `python3 tools/check.py` refuses the set as long as a drawing, a point or an approval is missing. Cheaper substitute: a set beside the checks.
- [x] Draw the first four in `cursors/desktop/src/`, every line from this project's own drawings, none from Adwaita. Done when: they are looked at beside Adwaita at 24, 32 and 96 pixels, and the record has the measured part that each pair of pictures shares, none of them the same shape. Cheaper substitute: a traced Adwaita.
- [x] Draw the other 21 with their points that click in `hotspots.json`, and 24 pictures of 30 milliseconds each for busy and working. Done when: each of the 25 is recognised at 24 pixels on white, light grey, dark grey and black, its point sits on the tip, the finger or the middle at all nine sizes, both rings close without a jump and with a still point, and `docs/quality/desktop.md` has a verdict for each. Cheaper substitute: fewer names.
- [x] Write its Xcursor and Windows files with the commands of `docs/cursors.md`. Done when: `python3 tools/check.py` exits 0 and names the fault when a picture, a point or a step is changed; a missing name, two names exchanged and a point one pixel beside fail `tests/test_cursor_names.py`; and Windows and `libXcursor` load each size as it is drawn. Cheaper substitute: a set for one system.
- [x] Offer it on the website and in the archives. Done when: `tools/browser/product.mjs` finds the fourth set in the choice, by mouse, keyboard and touch, in the address, on the page of each pointer and in light and dark, also for people who want no movement; `tests/test_site.py` compares its three archives with their sources, `SHA256SUMS` has twelve lines, and GitHub's Windows installs its archive and finds all 17 roles, and refuses one that is wrong. Cheaper substitute: a set that only the repository has.
- [x] Say it everywhere: `AGENTS.md`, `design/SPEC.md`, `README.md`, the guides and the description of the repository name four sets, which one is drawn here under MIT and which is Adwaita under its own licence, and `CHANGELOG.md` has 1.2.1. Done when: `python3 tools/drift.py` exits 0 and the release 1.2.1 is on GitHub, read back, with the bytes of the live website. Cheaper substitute: a word in one place.
- [x] Show every finished pointer on the page "Impossible Cursors progress" in light and dark with its commit, and then offer that commit to Impossible OS with `helio ask impossible/watcher`, with a word on which set should be its default there. Done when: the page shows all 25, and the request has its number and the plan section it became in the record. Cheaper substitute: changing the default here.
- [x] Commit: `cursors: a Linux set of our own`

**Test checkpoint:** `python3 tools/check.py` exits 0 with the new set and 1 when one of its pictures, points or approvals is changed, and `python3 -m pytest -q tests/test_cursor_names.py` fails when one of its 59 names is missing or two are exchanged.

> **Verified:** 2026-12-25 | §5 | f5dbf5598ffe6356b07cb3d70c803d2f0eb6c907
> **Review:** `docs/reviews/d01-t01-s5.json`

## 6. Pointers for people who lose sight of them

> **Started:** 2026-12-25T21:06Z

Many people cannot find a thin pointer on a bright page. Windows has black, inverted and coloured pointers for them; our sets have one look only.

**Corrected 2026-12-25 (before it is built):** three sets are drawn here now, and each gets the colours. Kept as finished files, six colours with and without a bold edge would be 33 more sets: about 500 MB in the repository or 66 more archives in every release, and the same drawings rendered again for each colour. Measured instead: a picture is the sum of its fill, its edge and the rest, so two renders of a drawing give any colour within 2 of 255 steps. The website therefore carries these parts once, and `site/make.js` writes the archive of the chosen colour in the browser; Python writes the same archive from the same parts and is what the script is compared with. So §8 finds the writer of the files ready and adds the free choice of a colour. No edge can pass 3:1 on every ground, black on black least of all: what is asked is that on every ground the fill or the edge passes 3:1, and the two pass 3:1 beside each other. Windows, asked on 2026-12-25, loads an ANI whose steps have 86 KB and refuses one with 94 KB. All seventeen sizes of a step have 79 KB in Desktop, 119 in Windows 11 and 184 in Mac, so still pointers get every step of the slider and a moving one as many as fit.

**Corrected 2026-12-25 (plan review):** a coloured set stands beside the original, so its scheme, its folder in Windows and its theme in Linux carry the set, the colour and the edge, as in `Impossible-mac-yellow-bold`. The nine sizes stay those of a set for Linux, the pictures and the page; the added steps are a list of their own for the Windows files, and what a moving pointer holds is read from its file. Two writers that agree can both be wrong, so the reference is the drawing itself, rendered in that colour, with the points, times and names of the originals. The bold edge is defined and not judged by eye alone: the drawing is rendered on a field of 34 units for 32, the shape grows by one unit, and a point `p` becomes `(p + 1) * 32 / 34` before it is rounded for its size. Nothing of the colours is stored in the repository, so there is nothing half written: the website makes the parts from sets whose build has ended. The page of a pointer stays the page of the original look and says so.

**Corrected 2026-12-26 (while it is built):** the limit of 80 KB a step was wrong: Windows refused Desktop's busy pointer with 79.7 KB. Asked with 45 files, it refuses an animation in which the last picture of a step begins behind byte 65535 of that step, whatever the size of the step: 105 KB is shown when the last picture begins at 62663, and 76 KB is refused with 66112. The builder and the script keep to that rule. The website renders now, so each job that builds it runs in the distribution whose librsvg drew the pointers (`.github/drawn.sh`), and another version is refused, because its bytes would differ. The contrast in the finished pictures is 3:1 from 32 px on and 2:1 at 24, and for the ring around the wheel of Mac at 32: a line there is thinner than a pixel and mixes with its ground, in the original sets too. No second writer in Python is needed: the drawing rendered in the colour is the reference, and the script is compared with it alone.

**Phase:** 2
**Needs:** none
**Surface:** no
**Threat model:** Linux with Python 3.13, Pillow and `rsvg-convert`; Windows PowerShell where a Windows file is loaded, and a disposable Windows of GitHub where a coloured set is installed. Drawings are read from this repository only and pass the SVG profile before they are rendered. One run writes at a time; a run that is stopped leaves its set marked as pending, and the same command finishes it. The script on the page reads only the parts that this website gives out, sends nothing and writes nothing but the archive that the visitor asks for; an address can name only a colour of the list. Nobody's own pointer is changed by a test on a computer that somebody uses.

**Build order:**

1. Make the colour a part of the drawing. Done when: one drawing gives any colour, and the default files are the same bytes.
2. Draw the missing steps of the slider. Done when: Windows shows each as it is drawn.
3. Make the parts, the bold edge and the writer. Done when: the script and Python write the same archive.
4. Offer it. Done when: a colour can be chosen, seen, taken and installed.

- [x] Name the fill and the edge in the drawings of the three sets as `palette:cursor.fill` and `palette:cursor.edge`, with the colours of each set in its `hotspots.json` and the drawings whose two are exchanged there (the white hands of Mac); shadows, badges and the blue and the six-coloured ring keep their own. Done when: against 8150c00, before this item, every file under `cursors/*/xcursor`, `cursors/*/windows` and every picture of the website is equal byte by byte, and only the sources and their records differ, and `tests/test_colours.py` finds no body or line of a pointer that keeps its old colour in a coloured set. Cheaper substitute: a second set of drawings.
- [x] Draw the eight steps of the slider of Windows that are still scaled (80, 112, 144, 160, 176, 208, 224 and 240): in every still pointer of the three sets, and in a moving one from the smallest up as long as Windows loads it beside its nine sizes. Done when: `python3 tests/windows_sizes.py <set>` names the sizes it expects in its own words, finds each of them as it is drawn in every one of the 17 roles, all 24 pictures of a moving one, and exits 1 for a file without one step, for an animation that is cut short and for a picture too many, `docs/cursors.md` has the measured rule by which Windows refuses, and the page names the steps of a moving pointer that Windows scales. (Found by the completion review of §4.) Cheaper substitute: scaled steps that nobody measured.
- [x] Name black, white, yellow, green, pink and orange in `catalogue.json`, each with its edge, and make the parts of every picture in `tools/colours.py`: fill, edge, rest and alpha. Done when: `python3 tools/check.py` exits 1 for a colour whose fill and edge are under 3:1 beside each other or, on any grey ground from black to white, both under 3:1; `tests/test_colours.py` measures the same in the finished pictures of every pointer, colour and size on white, black and mid grey; each picture put together from its parts is within 2 steps of its drawing rendered in that colour; and every colour of the three sets, plain and bold, has been looked at on white, black, grey and a busy wallpaper, all 25 at 32 and 96 and Desktop in white in nine sizes (found by the completion review of §5), with the hands of Mac, the badges and the rings named in the record. Cheaper substitute: a colour without an edge.
- [x] Add the thicker edge as the variant `bold`: at 48 pixels and more the edge of every pointer is one of the 32 units wider, drawn around its shape, and the whole is drawn smaller by as much, so nothing is cut off and the point that clicks stays on the tip. Done when: `tests/test_colours.py` measures the wider edge in every pointer from 48 up, the plain picture below 48, nothing cut off at the border and each point by the rule above, and fails for an edge that did not grow and a point one pixel beside; and the arrow is found on a busy wallpaper in the pictures of `docs/quality/`, where it fails when its outline cannot be followed all round. Cheaper substitute: the same edge enlarged.
- [x] Write `site/make.js`, one script for the browser and for Node, that makes the three archives of a set in a colour (Windows, Linux, pictures) from the parts, with the same names, points, times, installer, licence and `VERSION.txt` as the ready ones and a scheme, a folder and a theme of its own. Done when: `tests/test_colours.py` compares the archives of all three sets in all six colours, plain and bold, with the drawings rendered in that colour and with the names, points, number of pictures and times of the originals, by Pillow and `libXcursor`, and fails for a wrong picture, a missing one, a point beside and another time; no ANI has a picture that begins behind byte 65535 of its step; and `.github/workflows/cursor-install.yml` installs two coloured ones beside the original on Windows, finds the 17 roles of all three, removes one and finds the others whole. Cheaper substitute: pictures alone.
- [x] Let the visitor choose the colour and the bold edge on the website, see them on the whole page at once, and take the set in them: colours with their names, one named as the easiest to see, one press back to the original, and an address that brings all of it back on the page, after a reload and from the page of a pointer. An unknown colour in the address is the original. Linux has no colours and says so. While an archive is made the button says so and cannot be pressed twice, a choice made meanwhile drops it, a part that does not come or is not whole is said in words with a way to try again, and what was made is shown with its name, its size and its SHA-256; without the script the originals can be taken as before. `design/SPEC.md` says all of this. Done when: `tools/browser/product.mjs` does each of these by mouse, keyboard and touch in the three engines, reads the colour in the pointer, in every tile and in busy and working, also with less motion and at two pixels to one, measures the point under a finger, downloads the coloured set and reads its colour back, and has a part fail and come back. Cheaper substitute: a page that only tells about it.
- [x] Show 192 and 256 at their real size on the page of each pointer with one click, for the three sets that have them, clearly told from the browser's own pointer, which ends at 128. Done when: `tools/browser/product.mjs` chooses both by mouse and keyboard and compares the pixels with the picture of that size, sees the point that clicks and the way back, and measures it on a phone and on a wide page, without a line that runs over the edge. (Found by the completion review of §4.) Cheaper substitute: a download to look at them.
- [x] Say it everywhere and give out 1.3.0: `README.md`, the guides, `CHANGELOG.md`, `contract/limits.json` with the reason for each raised value. Done when: `python3 tools/drift.py` exits 0, the release is on GitHub and read back, the live website has the same bytes, and the finished colours are on the page "Impossible Cursors progress" with their commit. Cheaper substitute: a word in one place.
- [x] Commit: `cursors: colours and bold edges for people who need them`

**Test checkpoint:** `python3 tools/check.py` exits 0 for every colour of the list and 1 when an edge falls under 3:1, and `python3 -m pytest -q tests/test_colours.py` fails when one picture of a coloured archive is another.

> **Verified:** 2026-12-26 | §6 | 3abbe6e8e782dcaf643a0bd962f07fa65ca961a7
> **Review:** `docs/reviews/d01-t01-s6.json`


## 7. Installer that asks once and can be undone

Extracting a folder, finding Install and choosing a scheme are four steps too many. One file should do it and undo it.

**Phase:** 2
**Needs:** none
**Surface:** no
**Threat model:** Windows 11 with PowerShell 5.1 or newer, GNOME 45 and Plasma 6; no administrator rights. The pointers the user has now are remembered and can come back. A name or a file that is already there is never overwritten without a word.

**Corrected 2026-12-26 (before it is built):** the archives have `install.inf`, which copies into `%windir%\Cursors` and needs an administrator, and nothing for Linux. PowerShell does not run a downloaded script by a double click, so Windows gets `Install.cmd` and `Remove.cmd` that start `install.ps1` beside them. A coloured set is packed by `site/make.js` from the same papers, so one installer serves every set and takes its names from what lies beside it. `install.inf` stays for administrators. New archives are version 1.4.0.

**Corrected 2026-12-26 (plan review):** the rules below are exact now, the archives are packed before they are proven, and the release follows the green commit.

**Corrected 2026-12-26 (while it was built):** the record goes with the last installed set of ours, not when no role points at one: a set that is installed and not chosen still needs it for its scheme. GNOME Shell without a screen reads a theme when it starts, so its proof starts it anew after each change, as after signing in; KWin is asked while it runs.

**Corrected 2026-12-26 (after round 1):** a folder of our name without a list is refused when anything lies in it, also files with the same bytes as ours; an empty one holds nothing of anybody and is what a run that was cut off leaves. A file that is being written ends in `.impossible-new`, a name that nobody else gives. On Linux a removal asks both desktops, the one that runs and the other, and removes nothing while one of them uses the set and cannot be told otherwise. The command saves the script under `~/.cache`, where it writes over nothing of the person. The archives are version 1.4.1, because 1.4.0 stands in a commit with other archives.

**What is remembered:** one record a user, kept beside the installed sets. It holds for each of the 17 roles, for the name of the scheme and for its source the value and its kind, or that it was not there; on Linux the theme of each desktop, or that it was never set. When a set is selected, a role that points at none of our sets goes into the record, and one that points at one of ours keeps what the record has. When a set is removed, each role that still points at it gets back what the record has, and every other role stays as the person chose it. The record goes with the last installed set of ours. So a set of the person's own that was chosen between two of ours comes back, and a single pointer that was exchanged is kept.

**What is ours:** a folder with our list of files, `files.sha256`, and every file in it that has the sum of the list. An install over it replaces those. A file that is not in the list or was changed is never replaced or deleted: the install names it and stops, and the removal leaves it and says so. A folder of our name without the list, a link in the place of a folder, a list with a path or a name outside the set, a link in a theme that leads out of its folder and an archive with a file too few or changed are refused before anything is written. A scheme of our name that `install.inf` made is named, kept in the record and brought back. The list finds damage; that an archive is ours is said by `SHA256SUMS`.

**The order of the steps:** copy into a folder beside, compare, write the record, put the folder in its place, register, select, read back. A removal brings back first and deletes last, and the record goes only after all is read back. Every step can be done again, so a run that was cut off, a full disk or a locked file is repaired by the same command, for the install as for the removal, and the pointers never point at a file that is gone. One lock a user: a second run says that the first is still at work and exits 1.

**What the person sees:** `Install.cmd` says which pointers are used now and which come, and asks once; Enter is yes, N changes nothing. The window stays until a key is pressed, with the result and the way back, in words and not in colour alone. Removal is also in "Installed apps" of Windows, and on Linux in the installed theme itself, so nobody has to keep the download. Extracting stays a step in Windows, because Explorer hands a program out of an opened archive no other file: started there, `Install.cmd` says so. On Linux the command names the set and is the consent, so it does not ask.

**Build order:**

1. Write the two installers. Done when: each installs, selects and removes.
2. Pack them, and prove the packed archives on clean machines. Done when: GitHub does it on every push.
3. Give out the commit that was proven. Done when: 1.4.1 is read back.

- [x] Write `install/windows/install.ps1` with `Install.cmd` and `Remove.cmd`: the set goes into `%LOCALAPPDATA%\Impossible Cursors\<set>`, the scheme and "Installed apps" are registered for this user, and Windows is told at once. Done when: in PowerShell 5.1 and 7, as a user without administrator rights, all 17 roles and the scheme name the installed files, the pointer that Windows draws is the arrow of the set without signing out, and the removal brings back every value and its kind for a user with no scheme, with one of Windows and with one of their own; and each rule above has a case: two sets in both orders, another set chosen between two of ours, one pointer exchanged, no at the question, a second run beside the first, a foreign file, a changed file, a locked file, a stop after each step with the same command again, and a removal twice and after the download is gone. Cheaper substitute: an INF that needs an administrator.
- [x] Write `install/linux/install.sh` for GNOME and Plasma with the same rules and `--remove`: without a name it installs the theme that it lies in, into `${XDG_DATA_HOME:-~/.local/share}/icons`, and selects it with the tools of the desktop that runs. Where no desktop runs, the tool is missing, the setting is locked or does not read back, it says which, leaves the selection as it was and names the line or the place to choose it; an unknown desktop gets the same words. Done when: in containers a running GNOME Shell and a running KWin each open the files of the set after the install and those of the theme before after `--remove`, a setting that was never made is unset again, every name of the set is there and loads, and the cases above hold here too, with a folder in `XDG_DATA_HOME`. Cheaper substitute: a line to copy.
- [x] Put them and `files.sha256` into the archives of `tools/website.py` and into those that `site/make.js` packs. Done when: `tests/test_site.py` and `tests/test_colours.py` find them in every archive with the right sums, and `install.inf` still installs all of its files. Cheaper substitute: installers beside the archives.
- [x] Prove the packed archives in `.github/workflows/cursor-install.yml` on clean machines, for all four sets and one coloured one, on Windows and on both desktops: every role and name, the scheme, the selection, what came back. Done when: a wrong file, two roles exchanged, a missing name, a record that is not brought back and a set that is not selected each make it red. Cheaper substitute: a run on this computer.
- [x] Give Linux one command that fetches a set, compares it with its checksum, installs it and selects it, as packages of other sets do: `curl -fsSL --create-dirs -o ~/.cache/impossible-cursors.sh https://cursors.impossibleos.co/install.sh && sh ~/.cache/impossible-cursors.sh desktop`. It is the same script; a name of one of the four sets means to fetch, and it takes the archive and its line of `SHA256SUMS` from the website. A coloured set comes from the page and has the script inside. Done when: the command, pasted into a clean container, makes Desktop the chosen theme, and every one of the four names works; a website that does not answer, an archive that does not fit, a download that breaks off, a script cut in half, a path or a link out of the folder and an unknown name change nothing and exit 1; and `--remove desktop` needs no network. (Found by the completion review of §5.) Cheaper substitute: a download, a folder and an extraction by hand.
- [x] Rewrite `docs/use.md`, the website and `README.md` around them, with the way for administrators and the way by hand below. Done when: each step was followed once as written, and `tools/browser/product.mjs` finds the way to install and the command at both widths, light and dark, by keyboard and without the script, copies the command and says so. Cheaper substitute: old steps beside new ones.
- [x] Give out 1.4.1 after its commit is green: `CHANGELOG.md`, `SHA256SUMS`, the limits with their reasons. Done when: the release is on GitHub and read back, the live website has the same bytes, and the page "Impossible Cursors progress" shows the way to install. Cheaper substitute: files that nobody gets.
- [x] Commit: `install: one step on, one step back`

**Test checkpoint:** `.github/workflows/cursor-install.yml` is green for all sets on Windows and Linux and red when one file is changed.

> **Verified:** 2026-12-27 | §7 | bb6ebaae22e72f04c884d6abf92059278b096e40
> **Review:** `docs/reviews/d01-t01-s7.json`

## 8. Pointer of your own colour, made on the page

> **Started:** 2026-12-27T10:15Z

With the colour in the drawing, a visitor can have any colour, not only the ready ones.

**Phase:** 3
**Needs:** none
**Surface:** yes
**Fidelity:** `design/SPEC.md`
**Job:** make the pointers in a colour and size of their own and take the whole set.
**Treatment:** the pointer itself is the picture, the page stays quiet around it, light and dark ground
**Chrome:** family header, choice, desktop, all pointers, take a set
**Threat model:** Everything runs in the visitor's browser; nothing is sent. The files are built from this website's own drawings only.

**Corrected 2026-12-27 (plan review), the thickness:** the edge has three widths, as drawn (0), bold (1) and extra bold (2), each one of the 32 units of the drawing wider all round. A width between two of them is less than a pixel at the sizes that people use. The drawing stands on a field of 32, 34 or 36 units, so nothing is cut off, and its point that clicks moves with its tip. Widths 1 and 2 begin at 48 pixels, because a smaller pointer has no room, and the page says so. `tools/colours.py` draws them, and the builder and the tests know each width by its number.

**What an address may ask for:** an address is written by anybody. `/make/` takes a set, a size and a ground from its own lists, a fill and an edge of exactly six hexadecimal digits, a width of 0, 1 or 2 and the word `invert`. Anything else counts as not said, and nothing of an address reaches the page, a file name or an installer as text. The name of a made set is built from the checked values, as `mac-ffe500-000000-1` or `mac-inverted-0`, so two different choices never share a folder, a theme or a scheme, and none has the name of a ready colour.

**The rule for a colour that is hard to see** is the one of §6: fill and edge have 3 to 1 beside each other, and on each of the 256 greys one of the two has 3 to 1. When the choice fails it, the page says which of the two is the reason and offers the nearest pair that passes: both colours may move toward black or white in 64 steps, the pair with the smallest sum of the squared changes of red, green and blue wins, and in a tie the one that keeps the fill. One press takes it, and Undo brings back what was there. The visitor may keep the choice all the same.

**The inverted look** is for Windows alone. All 17 roles and the seven for drawing come as pictures of one bit in all 17 sizes, and the ones that move in as many of the largest as Windows loads, the same limit that `docs/cursors.md` gives for every set (corrected on 2026-12-27 after the round of reviews): what is fill, sign or paint turns round what is behind it, the edge and the shadow are see-through, so the parts of a drawing stay apart. The colours have no meaning in it and are off, the width stays. The buttons for Linux and for pictures are off and say why. A browser cannot turn its own pointer round, so the page keeps the original one, and the small desktop and the tiles draw the inverted one over what is behind it.

**The way there and back:** the start page has "Your own colour" beside its colours, which takes the set, the size, the ground and the colour along. `/make/` stands in the header of no other website. It has the three sets that are drawn here and says in one sentence that the Linux set keeps its look. The way back takes the set, the size and the ground along, and the way forward again finds the choice in the address. Without a script the page says that it needs one and leads to the ready colours.

**Build order:**

1. Draw the page in `design/SPEC.md`. Done when: both widths and lights are there.
2. Build it. Done when: a set made there installs in Windows.

- [ ] Draw the edge in widths 0, 1 and 2 in `tools/colours.py`, and let `site/make.js` take any fill, any edge and each width. Done when: in `tests/test_colours.py` each width of each pointer is a unit wider all round and not cut off, its point is on its tip in every size, and archives for Windows, for Linux and as pictures in two colours that are on no list equal the drawings rendered in them, picture by picture, with points, steps and times. Cheaper substitute: the two widths of §6.
- [ ] Build `/make/` with the set, the size, fill and edge as a colour field and as six digits, the width, the six ready colours as a start, Undo and Original, on the small desktop and the 32 pointers at once. Done when: `tools/browser/make.mjs` does it by mouse, finger and keyboard alone at 1280 and 390, light and dark, in three browsers, and compares the pixels and the points of the pointer that is worn, also with two pixels for one; a choice that fails the rule for colours is named, and one press takes the nearest one that passes; Python and the page agree on that rule for 500 pairs; a choice that was changed while it was made is dropped, a part that did not come is said and can be tried again, and a second press makes no second file. Cheaper substitute: a colour picker without a warning.
- [ ] Keep the choice in the address and lead there and back. Done when: the same address in a fresh browser shows the same pixels, reload and Back keep them; an address with a wrong colour, a width of 9, a set that is not there, markup or 10,000 characters shows the plain page and no such text; two choices never have the same name; and the addresses of the start page mean what they meant. Cheaper substitute: a page that forgets.
- [ ] Give Windows the pointer that inverts what is behind it, a CUR of one bit made in `site/make.js`. Done when: the workflow of clean machines draws all roles at 32, 48 and 96 on white, black, a colour and a pattern, and each pixel is either turned round or as it was, by the mask that Python reads from the file; the points are those of the drawing; it is installed, chosen and removed as the others; another look chosen after it draws as before; and the page says that it is for Windows alone and has hard edges. (Found by the completion review of §6.) Cheaper substitute: a sentence that Windows has one in its settings.
- [ ] Prove what a visitor gets. Done when: the archives that a browser downloads from `/make/` hold the same files as those that Node makes; one for each system, in a colour that is on no list and extra bold, is installed beside another, chosen and removed on the clean Windows and in GNOME and Plasma by its own installer; and a displaced point, a width that is not used, a preview that is late, a lost address and a wrong archive each make a check red. Cheaper substitute: the page without its files.
- [ ] Give it out as the next version, with `README.md`, `docs/use.md`, `docs/cursors.md`, `design/SPEC.md` and `CHANGELOG.md`. Done when: the live page makes a set whose files equal those of the tag, and "Impossible Cursors progress" shows it in light and dark. Cheaper substitute: a page that nobody finds.
- [ ] Commit: `site: pointers in your own colour`

**Test checkpoint:** `node tools/common/browser/check.mjs build/site --all` exits 0 and runs `tools/browser/make.mjs`, which fails when a made CUR loses its point that clicks.

## 9. Pointers for a pen, a touch pad and drawing

> **Started:** 2026-12-27T16:03Z

**Corrected 2026-12-27:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-27T07:06Z; its review chain is kept as `docs/reviews/01-cursors/D01-T01-s9-chain2.md`. That chain ended complete, but it was begun by hand and without this command, so the stamp could not see that its plan review came before what it judged. Nothing of the build is new since then.

Programs of the family that draw and edit need more than the 25. Their answers and plans, read on 2026-12-26, name seven: a pencil (Impossible OS calls it a pen), a brush, an eraser, a bucket for the fill, a colour picker, a rotating arrow and a precise dot. Nobody asks for a hand with a note.

**Phase:** 3
**Needs:** none
**Surface:** yes
**Fidelity:** `design/SPEC.md`
**Job:** try the seven pointers for drawing and take them with the set.
**Treatment:** a sheet of paper to draw on beside the tools, each tool wearing its own pointer, light and dark ground
**Chrome:** family header, choice, desktop, all pointers, the sheet, take a set
**Threat model:** Linux with Python 3.13, Pillow and `rsvg-convert`; Windows PowerShell where a Windows file is loaded, and a disposable Windows of GitHub where a set is installed. Drawings are read from this repository only and pass the SVG profile before they are rendered. One run writes at a time and a killed run leaves the old files. What a visitor draws stays on the page: it is sent nowhere and kept nowhere. Nobody's own pointer is changed by a test on a computer that somebody uses.

**Corrected 2026-12-26 (before it is built):** the count of 25 stands in the checks, the archives, the website and the documents, so a second group needs one place that says who has it. `catalogue.json` gets `more`: the seven names and the sets that have them, `windows-11`, `mac` and `desktop`. Everything else reads that list and no tool counts for itself. The 25 and their 59 names stay the ones that every set has, so one set still takes the place of another.

**Corrected 2026-12-27 (second chain of reviews):** the section has a surface, and its first round was asked without the look at the design. The seven pointers, the sheet and the release 1.5.1 stand, and the letters, Redo and the ring came after them. The first record is `docs/reviews/01-cursors/D01-T01-s9-chain1.md`, and this chain looks at the whole section again, the design included. Two things are given out apart: the pointers in the archives, which are 1.5.1 and stay so, and the website, which goes live from every green commit of `main`. What came to the sheet after 1.5.1 changes no archive, so it needs no new version, and the live website is compared with the build of its own commit. And the old files that a killed run leaves are whole one by one, not as a set: a run that is killed or finds no room may have put some of the new files in place: `windows/outputs.json` then says `pending`, every check and every archive refuses the set, and the same command makes it whole again.

**Corrected 2026-12-27 (third plan review):** Start again can be taken back, because a press beside Undo must not cost a drawing. A question before it was weighed and left: Undo is quicker and stands in no way. A finger that moves and a pen are real in Chromium alone, because the program that drives the browsers has none for Firefox and WebKit. There the lines are made of events, a real finger proves the hold with a tap and the mouse proves the hold of a line, and nothing here says more than that.

**Names:** `pencil`, `brush`, `eraser`, `fill`, `color-picker`, `rotate` and `dot`. For Linux they also answer to the older names of the same thing: `draft` for the pencil, as KDE asks for it, and `exchange` for the rotating arrow, as X does. A program that asks a set without them, as Linux, has to name the crosshair as its second choice, and `docs/use.md` shows how.

**The points that click:** the tip of the pencil, the brush and the picker, the lowest point of the paint that leaves the bucket, the middle of the eraser's edge, the middle of the rotating arrow and of the dot. The dot is one that can be seen on every ground: a fill, an edge of the other colour, and nothing over the pixel beside it. A pixel is here one of the 32 that a drawing is wide: 64 is the picture for a screen at 200 percent, where a pixel of a program is two wide, and the middle is as wide. One pixel of the screen at every size was weighed and left, because nobody would see it at 128 and more.

**Windows:** a scheme has 17 roles and none for these, so they lie in the archive as seven more `.cur` files that a program loads itself. The role for handwriting, `NWPen`, gets the pencil in our sets. `install.inf`, the installer and `files.sha256` take the new files along.

**Colours:** the seven name their fill and edge as the others do, so all six colours and the bold edge have them. The paint in the bucket, on the brush and in the picker keeps its own colour, because it says something by it.

**Corrected 2026-12-26 (plan review):** the inventory is written twice on purpose, once in `catalogue.json` for the tools and once in the tests by hand, so an entry that is lost makes a check red. The list of who needs what stands on their answer or on their plan, and says which. The installers are those of §7, whose cases (a full disk, a locked file, a cut after each step, a damaged download) run with the longer list of files, so §7 comes first. The limits are raised with the drawings and not after them.

**The sheet:** it starts white and empty with the pencil and a dark ink. The pencil draws a hard line of 2 pixels, the brush a soft one of 12, the eraser rubs out to white over 16. The bucket fills the area of one colour that touches the point, the picker takes the colour under its tip as the ink and shows it, a press with the rotating arrow turns the sheet by a quarter, and the dot sets one square of 1 pixel. There are five inks, and a colour that was picked becomes the sixth. Undo takes back the last step, up to 20, Redo brings it back until something new is drawn, and "Start again" empties the sheet, which Undo takes back like any other step, and on an empty sheet it forgets the steps of both lists; each is off when it has nothing to do. A letter on each tool takes it while the sheet has the focus, and a letter that is held while its tool works only lends it, also when the focus leaves the sheet before the letter is let go. A ring, white inside and dark outside, shows how wide the brush and the eraser are. The contact point is where the tip is seen: under a finger the pointer stands above it, as on the desktop of the page, and a strip below the sheet is there for a finger to start in, so it reaches every line. A pen, a mouse, a touch pad and a finger work, a stroke that the browser cancels is ended, and a sheet that is turned or has two pixels for one still draws at the tip. With the keyboard the sheet takes the focus, the arrow keys move the pointer by 8 pixels and with Shift by 1, Enter presses and lets go, and each result is said in words. Nothing of the drawing goes into the address, a request or the storage of the browser, and a new visit starts empty. That holds while the visitor leaves too, through a link or by loading the page again.

**The page of each of the seven** has what the 25 have: its sets, names, the point that clicks, files, large pictures, sample code with the crosshair as the second choice, and licence. For Linux it says that Adwaita has none and leads to the crosshair.

**Build order:**

1. The list of who needs what, and one place that says which set has it. Done when: every check passes with an empty group, and items 1 and 2 of the checklist hold once the seven are in it.
2. The seven drawings in three sets. Done when: every file is made and read back, as the items for the drawings and the archives say.
3. The sheet of paper on the website. Done when: a line is drawn with the pencil in three browsers, and then all that the item for the website says.
4. A release. Done when: 1.5.1 is read back from GitHub with its archives. What came to the website later is read back there and is no part of an archive.

- [x] Ask Paint, Icon Editor, Imprint and Impossible OS which pointers they draw themselves today. Done when: `docs/drawing.md` has a line for each with its date and whether it is an answer or read from a plan, and each of the seven is needed by one of them. Cheaper substitute: a guess.
- [x] Name the group in `catalogue.json` as `more`, and let the tools, the checks, the archives, the preview and the website ask only those sets for it. Done when: the Linux set passes without them and has the same bytes as before; a set of the list that lacks one drawing or one name, a drawing that no list names, and a name that leads to nothing are each a fault in `tests/test_cursor_names.py`, which names the seven, the three sets and the two older names itself, so a tool or a set that is lost from the catalogue is a fault too. Cheaper substitute: a changed Adwaita.
- [x] Draw the seven in Windows 11, Mac and Desktop, in all nine sizes and the eight steps of the slider, with their points that click. Done when: `python3 tools/check.py` exits 0; each looks like its set beside the arrow and the hand on white, light grey, dark grey and black in every size; a pencil, a brush and a picker are told apart at 24; the pixel that clicks was looked at in every size on white, grey, black and a photo, is written down and is read back from every file, and one pixel beside it or a dot that covers more than its own of the 32 pixels is a fault; and the 25 have the same bytes as before. Cheaper substitute: one set alone.
- [x] Put them into every archive, also into those of `site/make.js`, with `pencil` as `NWPen`. Done when: libXcursor and Windows load each of them in every size, all seven are found by name and content in every archive, plain and coloured; Windows reads `NWPen` and the scheme back as the pencil, Adwaita keeps its crosshair there, and the removal brings back what was there; the cases of §7 pass with the longer list; and in all six colours, plain and bold, the paint keeps its colour and the point its place. Cheaper substitute: single files to download.
- [x] Show them on the website as a group of their own, "Draw and edit", with a sheet to draw on: pencil, brush and eraser draw, the bucket fills, the picker takes a colour, the arrow turns the sheet and the dot sets one point. Done when: the browser check does each of the seven by mouse, by touch, by pen and by keyboard alone at 1280 and 390, light and dark, in three browsers, and compares the pointer that is worn and the pixels at known points, also on a turned sheet and with two pixels for one; undo, redo and "Start again" work and are off when they should be; a new line takes Redo away and a picked ink does not; Tab alone leads from the tools to the sheet and out on both sides, with a focus that is seen; each letter, a held letter, also one whose focus went away, the picked ink and the ring do what is said above; a finger reaches all four corners; the tip stands where it draws, on the pixel that a mouse would have, in three sets, plain and coloured, small and large; all seven work with the crosshair of the Linux set, and another set keeps the drawing; no request, no address and no store of the browser, IndexedDB and Cache Storage included, has anything of a drawing, also while the visitor leaves; a page with the Linux set says in one sentence why the group is not there; and without a script the seven are shown with their downloads. Cheaper substitute: pictures without a use.
- [x] Say it in `README.md`, `docs/sets.md`, `docs/use.md`, `docs/cursors.md`, with the pencil as the pen of Windows, and `CHANGELOG.md`, and give it out as the next version. Done when: the tag is on the commit whose checks are green, the release is on GitHub and read back, the live website has the bytes of its commit, and the page "Impossible Cursors progress" shows the seven in each set. Cheaper substitute: files that nobody gets.
- [x] Commit: `cursors: pointers for programs that draw`

**Test checkpoint:** `python3 -m pytest -q tests/test_cursor_names.py` exits 0 and fails when a set lacks the drawing of a pointer it names. On the finished commit the workflows Proof (`tools/browser/draw.mjs` in three browsers), Tests (archives, colours, Windows, GNOME and Plasma) and Site (read back) are green, with no job left out.

> **Verified:** 2026-12-27 | §9 | 5c1d696055482e83a274929ba9a839d27e144b80
> **Review:** `docs/reviews/d01-t01-s9.json`

## 10. Picture for shared links on GitHub

GitHub has no way for a program to set the picture that is shown when somebody shares the repository. The operator uploads it once.

**Phase:** 99
**Needs:** operator
**Surface:** no
**Threat model:** Linux (WSL and GitHub's runner), Python 3.13 or newer. One run writes at a time; a run killed at any point leaves the old files whole. Files of other repositories and answers of GitHub are input from outside and are checked before use. People who may push here are trusted, but slip.

**Build order:**

1. Open Settings, General, Social preview of the repository on GitHub and upload `identity/social-preview.png`. Done when: a shared link shows it.

- [ ] Upload `identity/social-preview.png` under Settings, General, Social preview. Done when: `https://github.com/rizonesoft/ImpossibleCursors` shows it as `og:image`.
- [ ] Commit: `notes: picture for shared links set`

**Test checkpoint:** `curl -s https://github.com/rizonesoft/ImpossibleCursors | grep -c 'repository-images'` prints 1 or more.

## 11. Install a set in Plasma with the mouse alone

> **Started:** 2026-12-27T14:40Z

The command of §7 needs a terminal. Plasma has "Install from File..." in its settings for cursors, and its guide says that it takes a theme that was downloaded, but nobody has tried it with our archive.

**Phase:** 3
**Needs:** none
**Surface:** no
**Threat model:** Plasma 6 in a container that is thrown away. The archive is one that this repository made, and Plasma extracts it with its own rules. Nobody's own pointer is changed by the test.

**Corrected 2026-12-27 (plan review), what is tried:** tried first in Plasma 6.7.6. The page is called "Pointers" and stands under "Colors & Themes". The test takes its words from the guide, so what a person reads is what is clicked. What can go wrong is a part of it: a second installation, a download that was cut off, a full disk, a cancelled choice and settings that cannot be written. Everything runs as a person without rights of an administrator. Plasma says "Theme installed successfully" on a full disk, and nothing at all when it cannot write its settings: we cannot repair that, so the guide says how to see it and what to do. Its preview had two empty places for our sets, because it asks for two pointers by older names. The archives got 15 of those names in 1.6.0.

**Build order:**

1. Try it in a running Plasma. Done when: the theme is chosen and shown.
2. Say it in the guide. Done when: the guide and the website name the way.

- [ ] Install the archive "For Linux" through "Install from File…" of the page "Pointers" in a running Plasma 6, with clicks alone, and choose it. Done when: `tests/desktops/plasma_mouse.py` does it for Desktop and for a set in a colour that `tests/make_own.sh` made as the website does. The files are those of the archive, nothing changes before "Apply", then the setting has the set and the screen shows its arrow pixel by pixel, also in a new session. Without "Apply" the test fails. Cheaper substitute: a sentence that nobody tried. (Found by the completion review of §7.)
- [ ] Go back with the mouse. Done when: the same test chooses the set from before, the standard one and one that was chosen earlier, removes ours with the bin, and finds the setting, the screen and every other set as they were, also in a new session. Cheaper substitute: a deleted folder.
- [ ] Try what can go wrong. Done when: the test cancels the choice of a file, installs twice with "Cancel" and with "Overwrite", takes half an archive, a disk that is full and settings that cannot be written, and each time the pointer from before stays and the guide says what Plasma shows. Cheaper substitute: the way that works.
- [ ] Say it in `docs/use.md` and beside the command on both pages of the website, with no word of a terminal. Done when: the words in bold are those that the test clicks, `tests/test_site.py` finds the same ones on the pages, and the browser check finds them at 1280 and 390, in light and dark, with the name that Plasma shows for a plain and a coloured set, and without scripts. Cheaper substitute: a link to the guide of KDE.
- [ ] Measure both ways of Plasma from the first click to the new pointer, on the same machine, three times each, from the same beginning to the same end. Done when: `docs/quality/install.md` has the six times, the steps that were done and what is still worse than the other way, in the place of the row with 0.6 to 0.7 seconds, which had no window in it. Cheaper substitute: steps that were counted in a guide.
- [ ] Fill the preview of Plasma. Done when: every archive for Linux answers to the names that Plasma and Qt ask for, and `tests/test_site.py` names them. Cheaper substitute: two empty places.
- [ ] Commit: `docs: a set in Plasma without a terminal`

**Test checkpoint:** `bash tests/make_own.sh build/site && bash tests/install_linux_all.sh build/site mouse` exits 0, and `ENGINES=chromium node tools/common/browser/check.mjs build/site` exits 0.

## 12. Sheet with widths and a precise cross

The sheet shows what the seven pointers are for. Two wishes of the review of §9 make more of a paint program of it: other widths for the brush and the eraser, and a plain cross in the place of the drawn pointer. The operator decides whether the sheet shall grow, because it was planned as a small trial and not as a program.

**Phase:** 99
**Needs:** operator
**Surface:** yes
**Fidelity:** `design/SPEC.md`
**Job:** try a pointer beside a thin, a middle and a wide stroke, and change to a cross for exact work.
**Treatment:** three widths beside the inks for the tools that have one, and one switch for the cross
**Chrome:** the tools, the inks, the widths, the switch, the sheet
**Threat model:** What a visitor draws stays on the page: it is sent nowhere and kept nowhere. A choice that is made on the sheet leaves the drawing as it is.

**Build order:**

1. The operator says yes or no. Done when: the answer stands here.
2. Change `design/SPEC.md`, then the sheet. Done when: the ring has the width that is drawn.

- [ ] Ask the operator whether the sheet gets widths and a cross. Done when: the answer stands in this section with its date. Cheaper substitute: a guess.
- [ ] Give the brush and the eraser three widths with a ring of the same width, and one switch that shows the crosshair of the set in the place of the drawn pointer. Done when: `tools/browser/draw.mjs` draws with each width by mouse, touch, pen and keyboard and compares the ring and the pixels, and the switch changes the pointer with one press and leaves the drawing. Cheaper substitute: one more width.
- [ ] Commit: `site: widths and a cross for the sheet`

**Test checkpoint:** `ENGINES=chromium node tools/common/browser/check.mjs build/site` exits 0.

## Verification

- Every pointer of `catalogue.json` can be tried and taken on the live website in every set and size.
- The live website equals a build of `main`, file by file (`python3 tools/drift.py --built build/site --live-only`).
- `python3 scripts/todo-graph.py validate` and `python3 scripts/todo-graph.py plan --check` pass.
