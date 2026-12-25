# Outside read of the first version

Codex (`gpt-6.3-astra`, read-only, effort medium) read the repository on 2026-12-25 in five reads: A and B at commit d2b0165, C at 01d5f9b, which changed no code, D on the repairs of the first three, and E at ab54389, after the completion review, on what was still unnamed or had changed. Together they name every file of `tools/`, `site/`, `tests/` and `.github/workflows/`. Each finding was then traced in the code by Claude (`claude-opus-5-6`) before it was accepted. Files without a line below had no finding.

- Read A: `tools/website.py`, `tools/readme.py`, `tools/drift.py`, `tools/common/shell.py`, `tools/common/readme.py`, `tools/common/drift.py`, `tools/common/issue.py`, `family.json`, `catalogue.json`, `README.md`, `.github/workflows/cursor-install.yml`, `.github/workflows/drift.yml`, `.github/workflows/kit-tests.yml`, `.github/workflows/pages.yml`, `.github/workflows/pre-commit-commits.yml`, `.github/workflows/tests.yml`.
- Read B: `site/index.html`, `site/cursors.js`, `site/copy.js`, `site/cursors.css`, `tools/browser/product.mjs`, `tools/common/browser/check.mjs`, `tools/xcursor.py`, `tools/wincursor.py`, `tools/check.py`, `tools/limits.py`, `tools/safe_files.py`, `tests/test_site.py`, `tests/test_xcursor.py`, `tests/test_wincursor.py`, `tests/test_check.py`.
- Read C: `tools/adwaita_quality.py`, `tools/contract.py`, `tools/cursor_quality.py`, `tools/cursors.py`, `tools/os_probe.py`, `tools/pack.py`, `tools/pack_inputs.py`, `tools/palette.py`, `tools/preview.py`, `tools/preview_stage.py`, `tools/release.py`, `tools/supervised.py`, `tools/svg_profile.py`, `tools/windows_host.py`, `tests/CursorProbe.cs`, `tests/conftest.py`, `tests/gitfixtures.py`, `tests/test_adwaita_quality.py`, `tests/test_contract.py`, `tests/test_cursor_names.py`, `tests/test_cursor_render.py`, `tests/test_defaults.py`, `tests/test_limits.py`, `tests/test_os_pack.py`, `tests/test_os_probe.py`, `tests/test_pack.py`, `tests/test_palette.py`, `tests/test_preview.py`, `docs/cursors.md`, `docs/drawing.md`, `docs/use.md`, `docs/sets.md`, `AGENTS.md`.
- Read D: `tools/adwaita_host.c`, `tools/common/__init__.py`, `tools/common/test_common.py`, `tools/common/browser/serve.mjs`, `tools/common/browser/install.sh`, `tools/common/browser/package.json`, `tools/common/browser/package-lock.json`, `tools/common/site/page.html`, `tools/common/site/frame.js`, `tools/common/site/style.css`, `tools/common/site/fonts/faces.css`, `tools/common/site/fonts/OFL-inter.txt`, `tools/common/site/fonts/OFL-plus-jakarta-sans.txt`, `tests/allowed-skips.json`, `tests/test-times.json`, `tests/fixtures/check/missing.json`, `tests/fixtures/check/profile.json`.
- Read E: `tools/common/repairs.py`, `tools/common/drift.py`, `tools/common/shell.py`, `tools/common/test_common.py`, `tools/common/browser/all.sh`, `tools/common/browser/check.test.mjs`, `.github/workflows/drift.yml`, `.github/workflows/pages.yml`, `tests/fixtures/check/budget.svg`, `tests/fixtures/check/cycles.svg`, `tests/fixtures/check/geometry-and-paint.svg`, `tests/fixtures/check/multiple.svg`, `tools/common/site/icons/copy.svg`, `tools/common/site/icons/download.svg`, `tools/common/site/icons/menu.svg`, `tools/common/site/icons/moon.svg`, `tools/common/site/icons/search.svg`, `tools/common/site/icons/sun.svg`, and of the binary files the kind and the use: `site/icons/file_document.png`, `site/icons/folder_closed.png`, `site/icons/folder_pictures.png`, `site/icons/recycle_bin_empty.png`, `site/silk-light.jpg`, `site/silk-dark.jpg`, `tools/common/site/fonts/inter.woff2`, `tools/common/site/fonts/plus-jakarta-sans.woff2`.
- The round of §2 (`docs/reviews/01-cursors/D01-T01-s2.md`, on 6ceae69) read the files that section added: `.github/workflows/release.yml`, `tools/changes.py`, `tools/release.py`, `tests/test_release.py`. The first reconciliation of §1 read them again.

Every file that `git ls-files tools site tests .github/workflows` names at e98ddf6 stands in one of these lists.

## Faults of this repository

All of them were true. "Test" names what fails without the repair; `product.mjs` is `tools/browser/product.mjs`. The findings of reads A to D were repaired in commit 2b7143e, the one of the second plan review in 0cc381e, and those of read E and of the completion review in 9f8b1ef, and the two of the first reconciliation in e98ddf6.

- A4 P1: A set was published before Windows had installed it, and the installed files were not the archive. Repaired: `tests.yml` calls `cursor-install.yml`, which installs the archives.
- A5 B2 P1: At two pixels to one the click was beside the drawn point. Repaired: `site/cursors.js` `css()`; product.mjs `hotspots(2)`.
- A6 P1: Single Linux files came without the notice of the GNOME Project. Repaired: `licence/`; `test_one_file_comes_with_its_notice_too`.
- B1 C1 P1: A contract pull deleted `contract/limits.json`. Repaired: `tools/contract.py`; `test_a_pull_keeps_what_is_ours_in_the_folder`.
- A10 B3 P1: The copied line of code had the point of 32 for a picture of any size. Repaired: names carry the size; `test_the_page_says_the_point_...`.
- A9 C6 P2: Adwaita's own pictures for 18 names were not shown. Repaired: `adwaita()`; `test_a_name_with_a_picture_of_its_own_shows_it`.
- A11 P2: Busy and Working were given as one still picture. Repaired: `test_a_pointer_that_moves_is_given_whole`.
- A12 B7 B8 B9 P2: The pointer ahead of a finger stayed, stood still and dropped elsewhere. Repaired: `tip()` and `draw()`; product.mjs, "a finger gets".
- A13 B14 P2: Tiles were not sharp at two pixels to one. Repaired: `put()`; product.mjs, "a tile shows".
- A14 B15 P2: A pointer in a mistyped group vanished without a word. Repaired: `test_a_pointer_in_no_group_stops_the_build`.
- B10 P2: On a page made narrow the window could be out of reach. Repaired: `ResizeObserver`; product.mjs, "on a narrow page".
- B11 P2: A small window hid what had the focus. Repaired: `.body` scrolls; product.mjs, "hides".
- B12 P2: The keyboard met few pointers and was told nothing. Repaired: buttons, `focusin`, `aloud()`; product.mjs, "Enter on Aim".
- B13 P2: The choice was lost on the way to a pointer and back. Repaired: `.keep`; product.mjs, "back from the page".
- B16 P2: The test of the click points never looked at what the page wears. Repaired: `hotspots()` in product.mjs.
- C2 P2: A killed build left a file that every later build refused. Repaired: `sweep()`; `test_a_killed_build_is_built_again`.
- C3 P2: A release could lack a name that Impossible OS asks for. Repaired: `outputs()`; `test_a_name_that_the_system_asks_for_...`.
- C4 P2: A release was told, not asked, so nobody was woken. Repaired: `helio ask`; `test_os_pack.py`.
- C5 P2: The test drew a palette role unresolved. Repaired: `resolved.svg` in `test_os_pack.py`.
- C7 P2: The example in the guide did not fit the Linux set. Repaired: `docs/use.md`.
- B18 P3: Nobody saw whether a line was copied. Repaired: `tell()`; product.mjs, "nobody sees".
- B19 B20 P3: A dead button without scripts; a zoom that moves for who asked for calm. Repaired: `site/cursors.css`; product.mjs, "does nothing".
- A18 A19 C8 C9 P3: Four wrong sentences and two commits that do not exist here. Repaired: README, `docs/sets.md`, `docs/cursors.md`, comments.
- D5 P1: A person could publish by hand a commit whose tests, and so its installation, had failed. Repaired: `pages.yml` asks GitHub for a passed `Tests` run of that commit; proven by the runs below.
- D6 P1: At two pixels to one the pointer ahead of a finger was drawn with the point of the smaller picture. Repaired: `point()` for both; product.mjs, "the fingertip of the Linux hand".
- D10 P2: A second finger dropped what the first one held. Repaired: `other()`; product.mjs, "a finger gets".
- D11 P2: A window made small with the keyboard could leave the desktop. Repaired: `site/cursors.js`; product.mjs, "made small with the keyboard".
- D12 P2: A tile went on moving after the mouse had left it. Repaired: `pointerleave` of the grid; product.mjs, "goes on moving".
- Second plan review, gap 10, P2: Without scripts the page of a pointer showed a copy button that does nothing. Repaired: `site/cursors.css`; product.mjs, "a copy button that does nothing".
- E3 P2: The way back through the logo or the menu lost the set, the size and the ground. Repaired: `site/copy.js`; product.mjs, "back from the page of a pointer through".
- E4 P2: A letter let go over the window landed in the folder behind it. Repaired: `under()`; product.mjs, "a folder behind the window".
- E5 P2: The window could be pulled wider than the desktop, with both edges out of reach. Repaired: `site/cursors.js`; product.mjs, "made wide with".
- E6 P2: At 360 pixels and less the bin was cut off at the side of the desktop. Repaired: `--step` in `site/cursors.css`; product.mjs, "do not fit on the desktop".
- Completion review, gap 3, P2: product.mjs let every browser cut half a pixel off the point that clicks. Repaired: it asks first what the browser does with a half, and where the half is kept the point has to be exact.
- First reconciliation, 10, P1: a draft that a person had made with our notes and names would have been deleted. Repaired: `publish()` in `tools/release.py` takes only a draft whose author is `github-actions[bot]`; `test_the_draft_of_a_person_is_left_alone`.
- First reconciliation, 11, P1: on Linux and macOS a list with one archive twice and one missing passed. Repaired: `.github/workflows/release.yml`; `test_one_that_is_missing_twice_or_different_ends_it` runs that step.
- Second reconciliation, 11 and 12, P1: nine names of the right pattern passed when one was of another version, and a line that is no checksum was only a warning. Repaired in 7f1fb39: the list has to hold exactly the nine names of this version, each with 64 digits, on all three systems; `test_one_that_is_missing_twice_or_different_ends_it` has both cases, and each fails it when its line of the workflow is taken out. The step for Windows was run here in PowerShell 7 with a good list (exit 0, nine archives) and with another version, one twice, one missing and a bad checksum (exit 1 each).
- Third reconciliation, 10, P2: a second start still deleted a draft of the workflow, also when a person had given it another title or put another archive under one of its names. Repaired in 9b1efc3: `publish()` deletes nothing and writes over nothing. It reads the draft back, goes on only when the title, the notes and every file that is there are its own, and adds the files that are missing. `test_a_run_that_was_cut_off_goes_on` and `test_the_draft_that_a_person_touched_is_left_alone` fail on the tool before it.
- Fourth reconciliation, 10, P2: with nothing deleted any more, a second start would have filled and published a draft that a person had begun under the same title and notes. Repaired in d27c100: it goes on only with a draft that the workflow made, in which the workflow put every file, and in which nothing that a person can set differs: title, notes, files byte by byte, their labels and the mark of a trial version. Each of the four new checks taken out makes `test_the_draft_that_a_person_touched_is_left_alone` fail.
- Fifth reconciliation, 10, P2: the notes were compared without the space around them, and four spaces in front make another text of a list in Markdown. Repaired in 1b633e7: title, notes and files are compared byte by byte, nothing is trimmed or exchanged first. GitHub gives the notes back as they were sent (read on releases of other projects that a workflow made: the last line break is there, and `\r` only where a person saved them on its page). The test has four more drafts: indented, saved on the page, without the last line break and empty; it fails on the tool before it.

The failures before each repair, all run again on 2026-12-25:

- The tests of 2b7143e on the code of 01d5f9b: `python3 -m pytest -q tests/test_site.py tests/test_contract.py tests/test_pack.py tests/test_os_pack.py` ended with 9 failed, 190 passed. The nine: `test_a_name_with_a_picture_of_its_own_shows_it`, `test_a_pointer_in_no_group_stops_the_build`, `test_a_pointer_that_moves_is_given_whole`, `test_one_file_comes_with_its_notice_too`, `test_the_page_says_the_point_that_clicks_of_the_file_it_gives`, `test_a_pull_keeps_what_is_ours_in_the_folder`, `test_a_killed_build_is_built_again`, `test_a_name_that_the_system_asks_for_and_nobody_draws_stops_the_pack` and `test_release` of `test_os_pack.py`.
- The product.mjs of 2b7143e on the build of 01d5f9b, in Chromium: 13 faults, "on a narrow page the window stands at 716,1296", "with the focus on Aim it says Busy", "Enter on Aim says", "after a key the window says", "a window made small with the keyboard has -36 pixels on the desktop", "a tile goes on moving after the mouse has left", "nobody sees whether the line was copied", "back from the page of a pointer", "at two pixels to one linux/hand wears 10,7, not 10,6", "at two pixels to one a tile shows", "a finger gets", "the fingertip of the Linux hand is off" and "without scripts there is a button that does nothing".
- The product.mjs of 0cc381e on the build of 2b7143e, in Chromium: 1 fault, "without scripts the page of a pointer has a copy button that does nothing".
- The product.mjs of read E on the build of 9dafbbd, in Chromium and in Firefox: eight faults each, two for E3 (logo, menu), two for E4, two for E5 (mouse, keyboard) and two for E6 (360 and 320 pixels). On the repaired files: none.
- For gap 3 the point in `site/cursors.js` was cut to whole pixels: Firefox named `windows-11/grab wears 10,11, not 10,11.5` and others at 24, 32 and 48 pixels, 3 faults. Without the cut: none.
- The two tests of e98ddf6 on the files before it: `python3 -m pytest -q tests/test_release.py -k "Opened or Publishing"` ended with 2 failed, 8 passed, exactly the two; with the repair 10 passed.

## Faults of the shared site kit

Impossible Icons owns `tools/common/`. Reported on 2026-12-25 as Heliograph request 1798167686431946-e38e7b; `drift.yml` copies the repair.

- A1 B5: a folder with `site.json` is replaced whole, whatever else is in it. True, small.
- A2: `--repair` deletes a file in a copied folder that the owner never had. True.
- A3 B4: `family.json` and `README.md` are written in place. True.
- A7 B6: killed between two renames, the built website is gone from its place. True.
- A8: a file left by a killed repair stops the next one. True.
- A15: `--live-only` without `--built` compares nothing and passes. True.
- A16: a file that was right once is not asked for again. True.
- B17: the shared check has no touch. True, small; `product.mjs` has it for this website.
- D13: the preview server answers `/docs` with the 404 page, where GitHub Pages goes on to `/docs/`. True, small. Added to the same request.
- D1 to D4 and D7 to D9 say again what A1, A2, A3, A7, A8, A15 and A16 say.
- E1 E2: a repair by hand can overwrite a file that git does not know and delete one with edits that are not committed. True. E7: the browser test never ends when an engine does not start. True. E8 E9: `ENGINES=firefox` runs Chromium, and a silent address is not told beside a dead one. True, small. Reported as request 1798177394538198-baa2bb.
- A17: a member that Impossible SDK takes off its list goes here too. **False:** the SDK owns that list, and a list without this repository is not taken.

## Broken on purpose

On 2026-12-25 each fault was planted alone, in a fresh clone of commit ab54389, where all nine rows were in step before it, and again of e98ddf6, the last commit that changed code, with the same results, and `python3 tools/drift.py`, `python3 tools/drift.py --repair` and `python3 tools/drift.py` ran in it one after the other. In every look every other row was in step and none unreachable:

- One byte added to `site/icons/file_document.png`: `icons: changed`, exit 1; repaired, exit 0; all in step, exit 0.
- `site/silk-dark.jpg` deleted: `wallpapers: changed`, exit 1; repaired, exit 0; all in step, exit 0.
- `accent.amber` changed in `palette.json`: `colours: changed` with both values, exit 1; left to a person, exit 1; still named, exit 1.
- 58 names in place of 59 in `README.md`: `readme: changed`, exit 1; repaired, exit 0; all in step, exit 0.
- Another description in `family.json`: `about: changed` with both texts, exit 1; left to a person, exit 1; still named, exit 1.
- The last member taken off the family in `family.json`: `family: changed`, "Heliograph: only there", exit 1; repaired, exit 0; all in step, exit 0.
- The repository of Impossible OS changed to one that does not exist: `family: changed` and `links: changed`, "not found", exit 1; the list of the family repaired and the dead link with it, exit 0; all in step, exit 0.
- A website that is not the built one: `python3 tools/drift.py --built build/site --live-only` with the build of 9dafbbd, while ab54389 was live, said `website: changed`, 33 of 1694 files are not the built ones, and named them, exit 1. The repair is a publication: [Site 51736390836](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51736390836) published 9f8b1ef, and the same command with a build of 9f8b1ef in a clone of its own said `website: in step`, exit 0.
- The same with a proxy that refuses every connection said `website: unreachable`, exit 1.

## Seen in the browser

Every page was looked at again after the repairs, at 1280 and 390 pixels, light and dark. That showed one more fault, made by the repair of A11: a card of a pointer that moves was cut off at its side (430 pixels in 382). Repaired in `site/cursors.css`; product.mjs now looks for it on the page of every pointer, at both widths, and failed on the build before.

On commit 9dafbbd `node tools/common/browser/check.mjs build/site --every --pictures build/pictures` ended with "31 pages, chromium: all right", exit 0, and its 124 pictures of pages were looked at in sheets of one kind, width and light: no further fault. After the repairs of read E the same command on a build of 0c067a2, whose website is that of 9f8b1ef but for the commit it names, ended with the same line, exit 0. The front page, the only one whose look had changed, was looked at in its four looks again, and at 320 and 360 pixels: the letter, the folders and the bin stand whole on the desktop. `product.mjs` ended with 0 faults in Chromium and Firefox on this computer, and in all three browsers in Site 51736390836.

Chromium cuts half a pixel off the point that clicks. At two pixels to one a Linux pointer with an odd point is therefore one pixel of the screen beside it there. The page asks for the right point, and Firefox uses it.

## Refused on GitHub

Commit 1faa59d put a test that always fails and one changed byte in `site/icons/file_document.png` on `main`. It stayed the newest commit until each workflow had answered.

- [Tests 51717209874](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51717209874), failure: `tests` and `pointers 2` failed, both by `test_red_on_purpose` alone (79 others passed beside it); `pointers 0`, `1`, `3`, `4`, `5`, `windows / archives` and `windows / install` for `windows-11`, `mac` and `linux` succeeded.
- [Site 51717825516](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51717825516), skipped: started by those tests, and nothing was built.
- [Drift 51717211224](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51717211224), failure: `look` and `propose` succeeded (branch `drift-repair` at 6675105), `tests / tests` and `tests / pointers 2` failed, `tests / pointers 0`, `1`, `3`, `4` and `5`, `tests / windows / archives` and `tests / windows / install` for `windows-11`, `mac` and `linux` succeeded, `land` and `site` were skipped, `issue` succeeded and opened [issue 2](https://github.com/rizonesoft/ImpossibleCursors/issues/2).
- [Site 51718330942](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51718330942), failure: started by hand on the same commit; `which` said "The tests of 1faa59d... have not passed", and `build`, `deploy` and `proven` were skipped.
- `https://cursors.impossibleos.co/site.json` named d2b0165 before and after all of this.

A drift that was real: [Drift 51697707992](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51697707992) of 2026-12-25 repaired, tested, landed (b524606) and published by itself; every job succeeded.

After it:

- [Tests 51718689572](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51718689572) on 89be292, which took the red test and the changed copy back, failed for a fault of its own (a new test forgot the two notices of the Linux set for Windows), so again nothing was published.
- [Tests 51720420665](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51720420665) on cc37f21, success in all eleven jobs, `windows / install` for the three sets among them, and [Site 51720884124](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51720884124), success: `which`, `build`, `deploy` and `proven`. Until then the live website served d2b0165.
- [Drift 51720944825](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51720944825) on d34c948, success in every job: it found the new site kit of Impossible Icons, proposed it, tested it (all eleven jobs), landed it as b70d762, published it and read it back. It closed issue 2, and the branch `drift-repair` is gone.
- The kit asked for two changes of the workflows (request 1798171554214143-017023 of Impossible Icons): `pages.yml` says when the live website was proven and starts by hand only when the last tests of the commit passed, and `drift.yml` asks `tools/common/repairs.py` of the commit it started from which paths a repair may touch.

- [Drift 51727364610](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51727364610) on c940db9, with the workflows as they are since 9dafbbd, success in every job: `look`, `propose`, `tests / tests`, `tests / pointers 0` to `5`, `tests / windows / archives`, `tests / windows / install` for the three sets, `land` (ab54389), `site / which`, `site / build`, `site / deploy`, `site / proven` and `issue`. It took the next site kit of Impossible Icons.
- [Tests 51722646966](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51722646966) and [Site 51723233318](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51723233318) on 9dafbbd, success in all eleven and all four jobs.

- [Tests 51735733146](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51735733146) on 9f8b1ef, the repairs of read E, success in all eleven jobs: `tests`, `pointers 0` to `5`, `windows / archives` and `windows / install` for the three sets; and [Site 51736390836](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51736390836), success: `which`, `build`, `deploy` and `proven`.

## Proof on the last commit

1b633e7 is the last commit that changed a tool (`tools/release.py`, which only a release runs) and its test, d27c100 and 9b1efc3 before it changed the same two, 7f1fb39 the last that changed a workflow, ea8b453 before it changed one test, and e98ddf6 is the last that changed a page or what a file of the sets holds. The checkpoint of the section on them, in a clone of its own on this computer (WSL, Ubuntu 26.04):

- `python3 -m pytest -q -p no:cacheprovider tests` on 1b633e7, all in one call: 666 passed in 1739.28s (0:28:59), exit 0.
- [Tests 51774611963](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51774611963) and [Site 51775277526](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51775277526) on 1b633e7: success.
- The same call on d27c100: 666 passed in 1799.44s (0:29:59), exit 0.
- [Tests 51769380145](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51769380145) and [Site 51769970125](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51769970125) on d27c100: success.
- The same call on 9b1efc3: 666 passed in 26 minutes, exit 0.
- [Tests 51765329376](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51765329376) and [Site 51765835557](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51765835557) on 9b1efc3: success.
- The same call on 7f1fb39: 666 passed in 31 minutes, exit 0.
- [Tests 51755629146](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51755629146) and [Site 51756257784](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51756257784) on 7f1fb39: success.
- Before that, the same call on e98ddf6: 665 passed, 1 failed. `test_a_check_that_says_much_keeps_only_the_end` measured its program with `ru_maxrss`, which begins with the peak of the process that starts it, here 138 MB of pytest. With a pytest of 180 MB the old test fails alone too and the new one, which reads `VmHWM`, passes; a `spend()` that keeps everything fails it with 601 MB. Repaired in ea8b453.
- The same files on ea8b453, in two halves side by side: 338 passed; and 327 passed, 1 failed. `test_single_pin` found the lock of the checkout held by the other half, because both ran in one clone; alone it passed.
- [Tests 51749913893](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51749913893) on ea8b453, where every shard has a computer of its own: success in `tests`, `pointers 0` to `5`, `windows / archives` and `windows / install` for `windows-11`, `mac` and `linux`.
- `node tools/common/browser/check.mjs build/site --every --pictures build/pictures` on a fresh build of e98ddf6: "31 pages, chromium: all right", exit 0. Its pictures are those that were looked at but for the seven signs of the commit in the footer (compared pixel by pixel).
- `node tools/common/browser/check.mjs build/site --all` needs WebKit, which does not start on this computer. It runs in the job `build` of every `Site` run on a fresh build: [Site 51750534985](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51750534985) on ea8b453, success in `which`, `build`, `deploy` and `proven`.
- [Drift 51741583327](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51741583327) on e98ddf6 with nothing planted: `look` and `issue` succeeded, and `propose`, `tests`, `land` and `site` were skipped, because nothing had to be repaired.

## The Linux archives in use

The three `linux.tar.gz` of a build were unpacked into an empty folder, and `libXcursor`, which Linux programs use, was pointed at that folder alone (`XCURSOR_PATH`). It loaded all 59 names at 24, 32, 48, 64 and 96 pixels from `Impossible-Windows-11`, `Impossible-Mac` and `Impossible-Linux`, each at the size that was asked for.
