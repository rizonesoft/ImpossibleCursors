# Releases: what was proven

## 1.0.0, on 2026-12-25

[The release](https://github.com/rizonesoft/ImpossibleCursors/releases/tag/v1.0.0) is commit 98771f3, made by `.github/workflows/release.yml` as `github-actions[bot]`: nine archives and `SHA256SUMS`.

| Run | What happened |
| --- | --- |
| [51781425247](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51781425247) | Failed before anything was written |
| [51783063008](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51783063008) | Failed before anything was written |
| [51784603722](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51784603722) | Published, read back, opened on three systems |

- The first run missed `markdown-it-py`, which the check of the approvals needs: `requirements.txt` did not name it, and the tests have a longer list of their own that hid it. Repaired in 5cbee82; `test_what_the_tools_import_is_installed_where_they_run` fails on the old list. The workflow now takes the list of its own commit, so that a start by hand finishes a tag whose list was wrong, and the tag did not have to move.
- The second run had the `gh` 2.46 of Ubuntu 26.04, which does not know `--slurp`. Repaired in adb7226 with `gh` 2.108.0 and its checksum; `test_the_release_is_made_with_a_gh_that_knows_what_is_asked_of_it`. Before the third run the whole way up to the first call that writes was rehearsed here with the same tool, packages and `gh`.
- Both stopped while they only read, and GitHub had no draft and no release after them. That is what the tool promises about a run that fails.
- Downloaded here without signing in: `sha256sum -c SHA256SUMS` says OK nine times, and the list is that of the tag.
- Each of the nine archives of <https://cursors.impossibleos.co/> equals the one of the release byte by byte.
- The job `opens` downloaded, checked and opened every archive on Windows, Mac and Linux with the commands of `docs/use.md`.
- Impossible OS was asked to adopt it with `python3 tools/release.py v1.0.0 ...`: request 1798201656151384-3ebd45 to impossible/main.

## 1.1.0, on 2026-12-25

[The release](https://github.com/rizonesoft/ImpossibleCursors/releases/tag/v1.1.0) is commit 079a567, made in the first run, [51796128985](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51796128985), and opened by it on Windows, Mac and Linux.

- Downloaded here without signing in: `sha256sum -c SHA256SUMS` says OK nine times, and the list is that of the tag.
- Each of the nine archives of <https://cursors.impossibleos.co/> equals the one of the release byte by byte, and `VERSION.txt` inside says 1.1.0.
- Impossible OS was asked to adopt it: request 1798208262966080-207343 to impossible/main.

## 1.2.1, on 2026-12-25

[The release](https://github.com/rizonesoft/ImpossibleCursors/releases/tag/v1.2.1) is commit d476511, made by run [51839305013](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51839305013): twelve archives and `SHA256SUMS`, opened on Windows, Mac and Linux.

- 1.2.0 was never given out: its commit e885335 failed the tests, so the website did not take it, and it has no tag. The set was drawn again after that, which needs a new number.
- Downloaded here with `gh release download`: `sha256sum -c SHA256SUMS` says OK twelve times, and the list is that of the tag.
- Each of the twelve archives of <https://cursors.impossibleos.co/> equals the one of the release byte by byte.
- GitHub's Windows installed the Desktop archive and found its 17 roles (job `windows / install (desktop)` of run [51837824568](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51837824568)).
- Impossible OS was asked to adopt it: request 1798228626314185-1aef90 to impossible/main.
- The set was offered to Impossible OS at d476511 as a possible default: request 1798228636948198-25ca26, answered in 1798228650474989-f2b2e9. It became no section of its own there: it comes with the import of the release, D08 T01 section 13 of that project, and `windows-11` stays the default.

## 1.3.0, on 2026-12-26

[The release](https://github.com/rizonesoft/ImpossibleCursors/releases/tag/v1.3.0) is commit 9648863, made by run [51901352877](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51901352877): twelve archives and `SHA256SUMS`, opened on Windows, Mac and Linux.

- Downloaded here with `gh release download`: `sha256sum -c SHA256SUMS` says OK twelve times, and the list is that of the tag.
- Each of the twelve archives of <https://cursors.impossibleos.co/> equals the one of the release byte by byte, and the parts of the colours there are those that are built here.
- GitHub's Windows installed Mac beside Mac in yellow with a bold edge and Mac in white, with 17 roles each, and removed one without the others noticing (job `windows / colours` of run [51898467267](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51898467267)).
- Impossible OS was asked to adopt it: request 1798262297693652-5f1587 to impossible/main.

## 1.4.1, on 2026-12-26

[The release](https://github.com/rizonesoft/ImpossibleCursors/releases/tag/v1.4.1) is commit f696edf, made by run [51954602622](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51954602622): twelve archives and `SHA256SUMS`, opened on Windows, Mac and Linux. There is no 1.4.0: that number stands in a commit with other archives and was never given out.

- Downloaded here with `gh release download`: `sha256sum -c SHA256SUMS` says OK twelve times, and the list is that of the tag.
- Each of the twelve archives of <https://cursors.impossibleos.co/> equals the one of the release byte by byte, and `install.sh` there is that of the repository.
- The command that stands on the live website was run in a clean Fedora with GNOME for all four names: each set was fetched, compared and selected, and after all four removals the theme was `Adwaita` again and no file was left.
- GitHub's Windows installed and removed every set as a person without the rights of an administrator, in both PowerShells, with 210 checks each and five planted faults refused (run [51946018055](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/51946018055)).

## 1.4.5, on 2026-12-26

[The release](https://github.com/rizonesoft/ImpossibleCursors/releases/tag/v1.4.5) is commit b0c67ba, whose tests are green in run [52001942109](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/52001942109). 1.4.2 was on the website from 142fd80 until this one and has no tag. 1.4.3 and 1.4.4 were never given out.

- Downloaded here with `gh release download`: `sha256sum -c SHA256SUMS` says OK twelve times, and the list is that of the tag.
- Each of the twelve archives of <https://cursors.impossibleos.co/> equals the one of the release byte by byte, and `install.sh` there is that of the repository.

## 1.4.6, on 2026-12-27

[The release](https://github.com/rizonesoft/ImpossibleCursors/releases/tag/v1.4.6) is commit 96d69f5, whose tests are green in run [52010615688](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/52010615688).

- Downloaded here with `gh release download`: `sha256sum -c SHA256SUMS` says OK twelve times, and the list is that of the tag.
- Each of the twelve archives of <https://cursors.impossibleos.co/> equals the one of the release byte by byte, and `install.sh` there is that of the repository.

## 1.4.8, on 2026-12-27

[The release](https://github.com/rizonesoft/ImpossibleCursors/releases/tag/v1.4.8) is commit 6c967e8, whose tests are green in run [52043625256](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/52043625256). 1.4.7 was never given out.

- Downloaded here with `gh release download`: `sha256sum -c SHA256SUMS` says OK twelve times, and the list is that of the tag.
- `install.sh` and `SHA256SUMS` of <https://cursors.impossibleos.co/> were those of the repository.

## 1.4.12, on 2026-12-27

[The release](https://github.com/rizonesoft/ImpossibleCursors/releases/tag/v1.4.12) is commit 9382f66, whose tests are green in run [52068509281](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/52068509281). 1.4.9, 1.4.10 and 1.4.11 were never given out.

- Downloaded here with `gh release download`: `sha256sum -c SHA256SUMS` says OK twelve times, and the list is that of the tag.
- `install.sh` and `SHA256SUMS` of <https://cursors.impossibleos.co/> were those of the repository.

## 1.4.13, on 2026-12-27

[The release](https://github.com/rizonesoft/ImpossibleCursors/releases/tag/v1.4.13) is commit c53c51a, whose tests are green in run [52072391268](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/52072391268).

- Downloaded here with `gh release download`: `sha256sum -c SHA256SUMS` says OK twelve times, and the list is that of the tag.
- Each of the twelve archives of <https://cursors.impossibleos.co/> equals the one of the release byte by byte, and `install.sh` there is that of the repository.
- GitHub's Windows installed and removed every set as a person without the rights of an administrator, in both PowerShells, in the same run.

## 1.5.1, on 2026-12-27

[The release](https://github.com/rizonesoft/ImpossibleCursors/releases/tag/v1.5.1) is commit ab27027, whose tests are green in run [52091470836](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/52091470836). 1.5.0 was named in the list of changes and never given out, because the dot changed after it.

- Downloaded here with `gh release download`: `sha256sum -c SHA256SUMS` says OK twelve times, and the list is that of the tag.
- Each of the twelve archives of <https://cursors.impossibleos.co/> equals the one of the release byte by byte, and `install.sh` there is that of the repository.
- Clean Windows, macOS and Ubuntu downloaded, checked and opened all twelve in run [52094993612](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/52094993612). Ubuntu could not reach github.com for two minutes at first, and its second try is green. The step tries five times since then.

## 1.6.0, on 2026-12-27

[The release](https://github.com/rizonesoft/ImpossibleCursors/releases/tag/v1.6.0) is commit 003c723, whose tests are green in run [52156471040](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/52156471040).

- Downloaded here with `gh release download`: `sha256sum -c SHA256SUMS` says OK twelve times, and the list is that of the tag.
- Each of the twelve archives of <https://cursors.impossibleos.co/> equals the one of the release byte by byte, and `install.sh` there is that of the repository.
- Clean Windows, macOS and Ubuntu downloaded, checked and opened all twelve in run [52158534532](https://github.com/rizonesoft/ImpossibleCursors/actions/runs/52158534532).
- The live page `/make/` made the Mac set in `#7A2BE2` with an extra bold edge in `#FFFFFF`, for Windows, for Linux and as pictures. Node made the same three from the tag. All 88 files of the one for Linux are the same bytes. In the other two each picture, point and time is the same, and every other file is the same byte by byte, but for the list of sums: a browser and Node pack a PNG differently, and the list follows from that.
