## Plan review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-26T12:59:55Z
- Candidate: 95377257b56db960ab7a9cb26e12fbb976a1e1ca
- Effort: medium
- Lenses: plan
- Lines: 18
- Digest: 9ce5c0f1be2b99ab

1. **P1.** The optional group can disappear while the checks stay green. Lines 332, 344, 350 and 357. Path: a catalogue edit drops a tool or removes a participating set, and every consumer regenerates the same incomplete inventory. Evidence: traced `tests/test_cursor_names.py:22-28` and `docs/cursors.md:10`. The existing contract independently pins the common inventory. Require an independent assertion of the seven drawings, three participating sets and two additional aliases. Test deletion from the catalogue itself, exchanged aliases and incorrect targets. An empty group must cease to pass once the drawings ship.
2. **P1.** The Windows handwriting role and extra files need separate verification. Lines 338 and 352. Path: a visitor installs a coloured Windows archive and handwriting still displays the crosshair, or the archive contains only the pencil among the seven. Evidence: traced `tools/wincursor.py:259`, `tools/colours.py:163-164`, `site/make.js:172-179` and `install/windows/install.ps1:20,238`. The browser currently builds Windows files from the role list alone. Require a separate inventory of application files, verify all seven by filename and content, and read back the installed `NWPen` image and scheme for original and coloured sets. Verify Adwaita retains its crosshair and removal restores the previous role.
3. **P1.** Loading a pointer does not prove that it clicks where it appears. Lines 336, 345, 351 and 352. Path: an artist enters a misplaced hotspot and every exporter faithfully reproduces it, or the dot obscures an adjacent pixel. Evidence: traced `docs/drawing.md:11-17` and `design/SPEC.md:33`. Require independent visual approval of the intended contact pixel at every applicable size on all four grounds, including slider sizes, and compare decoded output against that approval. Add failing cases for a one-pixel displacement and an oversized dot.
4. **P1.** The drawing trial can pass with the wrong pointer or wrong drawing coordinates. Lines 328, 346 and 353. Path: a touch user draws under their finger instead of the displayed tip, or a pen user draws after rotating the sheet on a high-density screen. Evidence: traced `design/SPEC.md:24-25` and `site/cursors.js:165-183,215-217,236-238`. The existing touch handling belongs to the desktop. Require actual pen input, mouse and touchpad operation, touch offset, capture and cancellation, high-density rendering and inverse rotation coordinates. Assert the displayed cursor and resulting pixels at known points for each tool, including after rotation.
5. **P1.** The threat model omits failures during installation and publication. Lines 330, 352 and 354. Path: a full disk, locked file or interrupted upgrade leaves a mixture of old and new cursor files or a selected role pointing at a missing file. Evidence: traced `install/windows/install.ps1:250-277` and `todo/01-cursors/TODO-01-cursors.md:269-272,282-286`. Extend the model to cover these failures, damaged downloads and Linux desktop installation. Require recovery and retry tests involving the seven new files, or explicitly reuse §7's verified cases with the expanded inventory. Resolve the dependency because §7 remains open and §9 depends only on §5.
6. **P2.** The individual pointer pages have no defined treatment for missing sets. Lines 332, 334 and 353. Path: a visitor follows a drawing pointer link, opens a shared address or returns from its detail page. Evidence: traced `tools/website.py:236-245` and `design/SPEC.md:15,23,28`. The generator currently indexes every pointer in every set. Require seven detail pages covering the three available sets, an explicit Adwaita fallback, aliases, hotspot diagrams, original files, large pictures, code samples, licences and preserved return choices. Test direct navigation with and without scripts.
7. **P2.** Colour and bold-edge acceptance is too weak. Lines 340 and 352. Path: a visitor chooses one of the six colours or a bold edge and the paint loses its meaning, the hotspot moves, or a download differs from the preview. Evidence: traced `catalogue.json:9-16`, `design/SPEC.md:9,13` and `site/make.js:172-197`. Require comparisons across all six colours, original and both edge treatments, including the 48-pixel boundary, preserved paint colours, PNG hotspot metadata, recolouring failure and retry, and cancellation when the selection changes. A single coloured archive cannot prove these behaviours.
8. **P2.** The sheet lacks a complete trial and recovery interaction. Lines 346 and 353. Path: a visitor fills the sheet, samples a colour, tries another tool or wants to start again. Evidence: traced `todo/01-cursors/TODO-01-cursors.md:327-329,353`. Specify the initial tool and ink, distinguish brush from pencil, define fill boundaries, show and reuse the sampled colour, define rotation increments and single-pixel placement, and provide undo and reset with appropriate disabled states. Test the resulting drawing after each action, including an empty sheet and switching sets. Microsoft Paint is the strongest direct alternative for this trial. Beat it here through immediate tool previews, visible contact points and one-action recovery without leaving the page.
9. **P2.** Keyboard selection alone leaves the sheet inaccessible. Line 353. Path: a keyboard or screen-reader user selects a tool but cannot position it, apply it or hear the result. Evidence: traced `design/SPEC.md:27` and `todo/01-cursors/TODO-01-cursors.md:353`. Require a focusable sheet, visible keyboard position, movement and application controls, accessible selected-tool state, announced results and keyboard recovery. Exercise an actual drawing operation with each tool using only the keyboard.
10. **P2.** The privacy promise has no proof. Lines 330, 353 and 357. Path: a visitor draws on the public page and drawing information enters a request, browser storage or the shareable address. Evidence: traced `design/SPEC.md:23` and `todo/01-cursors/TODO-01-cursors.md:28-30,330`. Require browser assertions that drawing operations transmit and persist no drawing data and that a fresh visit starts blank while retaining the permitted address choices.
11. **P2.** Release acceptance is ordered before its prerequisites. Lines 347, 351 and 354-355. Path: the new assets exceed the current limits, or the release is verified against an earlier commit. Evidence: traced `tools/check.py:119-120,161-181` and `docs/cursors.md:45-56`. Move justified limit changes before the check that enforces them. Require updated visual approvals, generated manifests and checksums, versioned commit, push and passing checks before tagging. Bind archive read-back and live-site comparison to that exact revision.
12. **P3.** The demand survey can pass without obtaining the requested answers. Line 349. `docs/drawing.md:23-30` already contains all four rows and identifies three as unconfirmed plans. Require dated responses or explicitly accept documented plan evidence with its confirmation status.
13. **P3.** The progress-page checkpoint comes too late. Line 354. `AGENTS.md:19` requires publication after each finished cursor or page, with its commit, newest first, large on light and dark. Require those updates as each deliverable finishes.

LENS plan: findings
HIGHEST: P1
PLAN: gaps
OVERALL: needs-attention

- Planned: gap 1, the tests name the seven, the three sets and the two older names by hand
- Planned: gap 2, all seven are found by name and content, and `NWPen` is read back in plain and coloured sets
- Planned: gap 3, the pixel that clicks is looked at in every size on four grounds, written down and read back; one pixel beside it is a fault
- Planned: gap 4, the sheet is tried by mouse, touch, pen and keyboard, and pointer and pixels are compared, also turned and with two pixels for one
- Planned: gap 5, the cases of §7 run with the longer list, and §9 depends on §7 now; the line of the threat model stays, because a changed one asks for a new plan review
- Planned: gap 6, each of the seven has the page that the 25 have, with the crosshair for Linux
- Planned: gap 7, all six colours, plain and bold, with the paint and the point that stay
- Planned: gap 8, the sheet says its first tool and ink, sizes, fill, turn, undo and start again
- Planned: gap 9, the sheet takes the focus and every tool works by keys alone
- Planned: gap 10, the browser check looks at requests, storage and address
- Planned: gap 11, the limits come with the drawings and the tag goes on the commit that is green
- Planned: gap 12, each line of the list says whether it is an answer or read from a plan
- Planned: gap 13, the private page is updated with each set that is finished, as `AGENTS.md` says

## Round 1: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-27T07:18:24Z
- Candidate: 1756479d6fa5d587d3d9e19d77d9b6bab65273e0
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 38
- Digest: 8956910191901b12

## adversarial: needs-attention

1. **P2.** Interrupting a touch stroke can execute the wrong tool or throw an exception. `site/draw.js:106,128-132`. Path: A visitor holds a pencil stroke with one finger and uses another to undo or select a different tool. Both actions end the stroke without releasing its pointer ownership. When the first finger lifts, the handler dispatches the current tool as a single press. Evidence: ran `node` with the candidate's `site/draw.js` and an in-memory canvas harness. Pencil down, Undo, then touch release produced `DOES[tool] is not a function`. Selecting Fill instead causes an unintended fill on release.

## integration: needs-attention

2. **P2.** The Linux catalogue announces 32 pointers while displaying 25. `tools/website.py:232`, `site/index.html:33`, `site/cursors.js:142-143`. Path: A visitor selects Linux or follows `/?set=linux`. Evidence: traced the heading's `count=len(cursors)` through the generated page. `wear()` hides the drawing group but never updates the count. The heading remains “All 32 pointers” above 25 available entries.

## source-defect: needs-attention

3. **P1.** The precise dot obscures neighbouring pixels in every drawn set. `cursors/windows-11/src/dot.svg:1`, `cursors/mac/src/dot.svg:1`, `cursors/desktop/src/dot.svg:1`, `tests/test_cursor_names.py:108-110`. Path: A drawing program loads the supplied dot at the default 32-pixel size. Evidence: ran `python3` with `struct.unpack_from` against each committed `xcursor/dot`, reading the five horizontal alpha values centred on the hotspot. All three returned `[248, 255, 255, 255, 248]`. Both immediate neighbours are completely obscured. The contract explicitly rejects this at `todo/01-cursors/TODO-01-cursors.md:342,363`. The regression test permits a multi-pixel bounding box instead.

4. **P2.** The eraser removes 17 pixels across instead of 16. `site/draw.js:8,30-34,42`. Path: A visitor presses the eraser inside a filled region or draws a horizontal or vertical eraser stroke. Evidence: ran `node` against the candidate's drawing implementation with a 480-pixel in-memory canvas. Filling the sheet, pressing the eraser at `(45,45)` and counting white pixels across that row returned `width 17`. The inclusive radius of eight around a pixel centre erases both endpoints. The required width is 16 at `todo/01-cursors/TODO-01-cursors.md:350`.

## consistency: needs-attention

5. **P3.** The governing design document contradicts the new pointer pages. `design/SPEC.md:16`, `tools/website.py:244-245,277`. The specification still requires all four sets on every pointer page, while the seven drawing pages deliberately render three and explain the Linux fallback. Compare the generated pencil page with the unchanged specification row. The specific §9 contract establishes the intended exception.

## quality: needs-attention

6. **P2.** The browser test bypasses actual touch and pen pointer capture. `tools/browser/draw.mjs:37-40,78-82`. Path: The required browser proof runs the touch and pen cases for every release candidate. Evidence: traced `go()` replacing `setPointerCapture` with an empty function and dispatching events directly on the canvas. Removing production capture or breaking delivery outside the canvas would leave these checks passing. The cancellation case also sends `pointerType: 'pen'` for both input modes.

7. **P2.** The privacy check accepts requests carrying drawing data in their URL paths. `tools/browser/draw.mjs:14-15`. Path: A future change accidentally sends drawing coordinates or colour values through an image request. Evidence: traced the request predicate. A GET to `/draw/45/45/0088FF` passes every condition, including the pathname allowlist. The check also accepts matching paths on another origin. This leaves the required no-transmission guarantee untested for those requests.

8. **P2.** The eraser test misses the actual one-pixel overrun. `tools/browser/draw.mjs:64-65`. Path: The standard browser proof exercises the shipped eraser. Evidence: traced the sampled positions around the stroke at `x=80`. It checks erased pixels through `x=87` and preserved pixels beginning at `x=89`, leaving `x=88` unchecked. The measured 17-pixel implementation therefore satisfies the test.

## optimization: needs-attention

9. **P3.** Every coalesced pointer sample repaints the entire sheet. `site/draw.js:12,39,101`. The pointer-move loop calls `mark()` for every sample, and each call submits the complete image. At 480 pixels square that is 921,600 bytes per submission, even when the stroke changes only a few pixels. A batch of ten samples submits 9,216,000 bytes before the browser can display the result. The candidate specifies no frame-time target, so this is an avoidable redraw finding without a demonstrated timing failure.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: findings
LENS consistency: findings
LENS quality: findings
LENS optimization: findings
HIGHEST: P1
OVERALL: needs-attention

- Implemented: finding 1, Undo, Start again and every change of tool or ink end the line that is held and let its pointer go, in 4f6578e at site/draw.js:51; `tools/browser/draw.mjs` in Chromium, Firefox and WebKit -> done, no fault
- Implemented: finding 2, the heading counts the pointers that the chosen set shows, 25 for Linux and 32 for the others, in 4f6578e at site/cursors.js:146; `tools/browser/draw.mjs` in Chromium, Firefox and WebKit -> done, no fault
- Implemented: finding 3, the dot is one pixel of the grid in a ring, and the pixels beside it are free in every size, plain and bold, in 4f6578e at cursors/mac/src/dot.svg:1; `tests/test_cursor_names.py` -> 78 passed
- Implemented: finding 4, the eraser, the brush and the pencil cover 16, 12 and 2 pixels around the point that clicks, in 4f6578e at site/draw.js:43; `tools/browser/draw.mjs` in Chromium, Firefox and WebKit -> done, no fault
- Implemented: finding 5, the design document names the exception, a pointer for drawing has a page with three sets and the crosshair for Linux, in 4f6578e at design/SPEC.md:16; read again -> success
- Implemented: finding 6, touch and pen are sent by the browser itself in Chromium, with the real capture of the pointer, in 4f6578e at tools/browser/draw.mjs:42; `tools/browser/draw.mjs` in Chromium, Firefox and WebKit -> done, no fault
- Implemented: finding 7, only the named pictures of the seven may be asked for while somebody draws, and cookies and stores are compared, in 4f6578e at tools/browser/draw.mjs:14; `tools/browser/draw.mjs` in Chromium, Firefox and WebKit -> done, no fault
- Implemented: finding 8, the test reads the last pixel that the eraser takes and the first that it leaves, on both sides, in 4f6578e at tools/browser/draw.mjs:75; `tools/browser/draw.mjs` in Chromium, Firefox and WebKit -> done, no fault
- Implemented: finding 9, only the rectangle that a step of a line can change is put on the sheet, in 4f6578e at site/draw.js:40; `tools/browser/draw.mjs` in Chromium, Firefox and WebKit -> done, no fault

## Done-when check:

- Candidate: the commit that adds this block; its last change of a drawing or of the website is 4f6578e, and that is the release 1.5.1 at ab27027
1. [PASS] Ask Paint, Icon Editor, Imprint and Impossible OS -> `docs/drawing.md`, read again -> a line for each with its date, Impossible OS as an answer and the three others as read from their plans, and each of the seven is needed by one of them
2. [PASS] Name the group in `catalogue.json` as `more` -> `python3 -m pytest -q tests/test_cursor_names.py` in run 52091470836 -> success; the Linux set has the bytes of 1.4.13, `git diff --stat v1.4.13 v1.5.1 -- cursors/linux` -> empty
3. [PASS] Draw the seven in three sets -> `python3 tools/check.py` in run 52091470836 -> success; each of the seven looked at in all three sets and nine sizes on white, grey, black and a picture, 756 views around the pixel that clicks, and it lies on the tip, the paint, the middle or the edge that it should; the pixels beside the dot are free in every size, plain and bold
4. [PASS] Put them into every archive with `pencil` as `NWPen` -> jobs `person`, `linux`, `install`, `sizes` and `colours` of run 52091470836 -> success on Windows in both PowerShells, in GNOME and in Plasma, with the cases of section 7 and the longer list; `tests/test_colours.py` -> success in six colours, plain and bold
5. [PASS] Show them on the website as "Draw and edit" with a sheet -> `tools/browser/draw.mjs` in Proof run 52103991658 -> success in Chromium, Firefox and WebKit, each of mouse, touch, pen and keyboard at 1280 and 390 in light and in dark, 16 looks with one or two pixels to one
6. [PASS] Give it out -> `sha256sum -c SHA256SUMS` -> OK twelve times, and the twelve archives of the live website are the same bytes; job `proven` of Site run 52094535782 read every file of the built website back from the live one, pages, scripts, styles and pictures, with `tools/drift.py --live-only`; "Impossible Cursors progress" shows the seven in each set on light and dark

## Completion review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-27T10:58:27Z
- Candidate: a65ee4c0c7c83ec2022598ee545542b1bc911125
- Effort: low
- Lenses: plan-delivery, record, excellence
- Lines: 60
- Digest: 7d3f9434ff6e62a6

## Part 1. Completeness

**Verdict: incomplete.** The candidate delivers the seven drawing tools, but the evidence does not establish every acceptance condition.

1. **present** Consumer requirements and provenance. `docs/drawing.md:23-30` identifies all four consumers, the date, and which requirements came from plans.
2. **present** Catalogue ownership, supported sets, aliases and negative inventory tests. `tests/test_cursor_names.py:29-90,159-176`.
3. **present** Drawing inventory and hotspot checks. `tests/test_cursor_names.py:91-140`.
4. **missing-in-scope (P2)** Visual acceptance of all seven drawings. `docs/reviews/01-cursors/D01-T01-s9.md:110` records inspection of four, omitting the eraser, fill and rotating arrow from the required four-background inspection.
5. **present** Archive integration, Windows handwriting assignment, installation and colour verification are recorded against run 52091470836 in `docs/reviews/01-cursors/D01-T01-s9.md:111`.
6. **present** Seven drawing operations and their defaults. `site/draw.js:5-10,28-88`.
7. **present** Pointer cancellation, keyboard movement, keyboard operation and spoken results. `site/draw.js:107-142`.
8. **present** Twenty-step undo, clearing and disabled states. `site/draw.js:15-24,144-146` and `tools/browser/draw.mjs:81-88`.
9. **present** Ephemeral drawing state, request monitoring and fresh-visit checks. `tools/browser/draw.mjs:13-18,119-120`.
10. **missing-in-scope (P2)** Complete browser acceptance matrix. `tools/browser/draw.mjs:4-9` runs two combinations per input method, leaving half the required width and appearance combinations untested.
11. **missing-in-scope (P2)** Actual touch and pen interaction in Firefox and WebKit. `tools/browser/draw.mjs:41-50` substitutes dispatched events and disables pointer capture on these paths.
12. **present** Linux fallback and explanatory state. `tools/browser/draw.mjs:123-127`.
13. **present** Release identity, archive checksum readback and progress-page publication are recorded in `docs/reviews/01-cursors/releases.md:94-100` and `docs/reviews/01-cursors/D01-T01-s9.md:113`.
14. **missing-in-scope (P2)** Complete live-site byte comparison. The release receipt establishes archive and installer parity, without establishing parity for the drawing page, scripts, styles and pointer resources.

This was a read-only source and evidence review of `a65ee4c`. I did not independently rerun the browser suites, remote Windows installation, release downloads or private progress-page inspection.

## Part 2. Excellence

COMPETITOR: Krita 5.2.6

Krita provides a mature drawing canvas with configurable brush cursors, direct tool shortcuts, undo and redo, and precise painting controls. It is a strong alternative for trying drawing interactions, although it serves a broader purpose than this website.

1. **P3.** Tool switching requires navigating the controls. Krita offers direct keyboard shortcuts, including B for the brush and E for eraser mode. Target one keystroke for each of the seven tools while the sheet has focus. `site/draw.js:125-139`. **out-of-scope**, website interaction design.
2. **P3.** An accidental Undo cannot be reversed. Krita supports redo. Target restoration of all 20 available undo steps with one shortcut per step. `site/draw.js:144-146`. **out-of-scope**, website interaction design.
3. **P3.** The brush preview gives no indication of its actual painting footprint. Krita can display a brush outline. Target an optional outline matching the 12-pixel brush and 16-pixel eraser to within one sheet pixel, while preserving the designed cursor. `site/draw.js:8,92-97`. **out-of-scope**, drawing-sheet design.

Speed, render latency and comparative visual polish could not be judged reliably from source alone. File recovery and persistent artwork are outside the sheet's explicitly ephemeral purpose. The available evidence does not establish comparative screen-reader performance.

## Gap list

1. **P2.** Visual acceptance is recorded for only four of seven drawings. `missing-in-scope`
   Class: incomplete-drawing-inspection
   Path: A release ships the eraser, fill and rotate pointers at every supported size.
   Evidence: traced `todo/01-cursors/TODO-01-cursors.md:363` requires inspection of every drawing, while `docs/reviews/01-cursors/D01-T01-s9.md:110` records only four. Complete and record the remaining inspections across all three sets, nine sizes and four backgrounds.
2. **P2.** Browser coverage omits required width and appearance combinations. `missing-in-scope`
   Class: drawing-browser-matrix
   Path: Visitors use any of the four input methods at either supported width in either appearance.
   Evidence: traced `tools/browser/draw.mjs:4-9` pairs each method with only two configurations. Exercise all four width and appearance combinations per method in each browser.
3. **P2.** Synthetic touch and pen tests bypass pointer capture. `missing-in-scope`
   Class: drawing-pointer-capture-proof
   Path: Firefox and WebKit visitors draw with a finger or pen and move beyond the sheet.
   Evidence: traced `tools/browser/draw.mjs:41-50` replaces `setPointerCapture` with an empty function and dispatches events directly. Establish native interaction evidence for both engines or record the specific outstanding platform limitation.
4. **P2.** Release readback does not establish complete live-site parity. `missing-in-scope`
   Class: drawing-live-site-parity
   Path: A visitor receives a stale drawing script or page alongside current downloadable archives.
   Evidence: traced `todo/01-cursors/TODO-01-cursors.md:366` requires live-site parity, while `docs/reviews/01-cursors/releases.md:98-100` records twelve archives and the installer. Compare the deployed website payload against the tagged build.
5. **P3.** Direct keyboard tool selection is absent. `out-of-scope`, website interaction design. Target one keystroke per tool.
6. **P3.** Undo has no redo counterpart. `out-of-scope`, website interaction design. Target 20 reversible steps.
7. **P3.** Brush and eraser footprints cannot be previewed. `out-of-scope`, drawing-sheet design. Target optional outlines accurate to one sheet pixel.

LENS plan-delivery: findings  
LENS record: findings  
LENS excellence: findings  
HIGHEST: P2  
COMPLETION: gaps

- Implemented: gap 1, the record says that each of the seven was looked at in three sets, nine sizes and on four grounds, in 3a08a95 at docs/reviews/01-cursors/D01-T01-s9.md:110; 756 views read around the pixel that clicks -> success
- Implemented: gap 2, each of the four ways to draw runs at 1280 and 390 in light and in dark, 16 looks in each browser, in eccf609 at tools/browser/draw.mjs:4; Proof run 52102137289 in Chromium, Firefox and WebKit -> success
- Implemented: gap 3, a real finger of the browser presses in Firefox and WebKit, the real mouse proves the capture beside the sheet there, and the comment names the limit that Playwright has no finger that moves and no pen for these two, in eccf609 at tools/browser/draw.mjs:50; Proof run 52102137289 -> success
- Implemented: gap 4, the record names the job that reads every file of the built website back from the live one, in 3a08a95 at docs/reviews/01-cursors/D01-T01-s9.md:113; job `proven` of Site run 52094535782 -> success
- Implemented: gap 5, a letter takes each tool while the sheet has the focus and stands on the tool, in 9f48e1c at site/draw.js:137; Proof run 52103991658 in Chromium, Firefox and WebKit -> success
- Implemented: gap 6, Redo by button, Ctrl+Y and Ctrl+Shift+Z for the 20 steps that Undo keeps, in 9f48e1c at site/draw.js:157; Proof run 52103991658 -> success
- Implemented: gap 7, a ring as wide as the brush and the eraser around what they would cover, right to a pixel of the sheet, in 9f48e1c at site/draw.js:93; Proof run 52103991658 -> success

## Reconciliation review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-27T12:00:08Z
- Candidate: 7513cc61e97f50b4b1f17d89b127aec5f1b4de14
- Effort: low
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 32
- Digest: 7a48e1c507489f9e

1. **closed.** All seven drawings have recorded visual inspection across three sets, nine sizes and four backgrounds. The 756-view result is recorded at `docs/reviews/01-cursors/D01-T01-s9.md:110` and attributed to `3a08a95` at `docs/reviews/01-cursors/D01-T01-s9.md:187`.
   Class: incomplete-drawing-inspection

2. **closed.** The browser matrix now exercises all 16 input, width and appearance combinations per engine. `tools/browser/draw.mjs:4-9` and `tools/browser/draw.mjs:148` establish the coverage. The passing proof is recorded at `docs/reviews/01-cursors/D01-T01-s9.md:188`.
   Class: drawing-browser-matrix

3. **open, P2.** Synthetic strokes still disable native pointer capture for subsequent real touch interactions. (recurring: completion, reconciliation 1)
   Class: drawing-pointer-capture-proof
   Path: Firefox and WebKit run the initial pencil stroke before the native bucket, picker and dot taps.
   Evidence: traced `tools/browser/draw.mjs:48` permanently replaces the sheet's `setPointerCapture` method. The pencil stroke at `tools/browser/draw.mjs:61` installs that replacement before the native tap at `tools/browser/draw.mjs:46` is exercised by the bucket at `tools/browser/draw.mjs:65`. Consequently, even supported native taps bypass capture at `site/draw.js:119`. The documented platform limitation at `docs/reviews/01-cursors/D01-T01-s9.md:189` does not account for this avoidable bypass.

4. **closed.** The tagged release's live-site comparison is recorded at `docs/reviews/01-cursors/D01-T01-s9.md:113` and `docs/reviews/01-cursors/D01-T01-s9.md:190`. The workflow invokes the comparison at `.github/workflows/pages.yml:124`, using the built manifest and byte digests at `tools/common/drift.py:503-506`.
   Class: drawing-live-site-parity

5. **open, P3.** Direct keyboard selection was implemented, but the required out-of-scope filing is absent. `docs/reviews/01-cursors/D01-T01-s9.md:177` and `docs/reviews/01-cursors/D01-T01-s9.md:191`.
   Class: drawing-shortcut-filing

6. **open, P3.** Redo was implemented, but the required out-of-scope filing is absent. `docs/reviews/01-cursors/D01-T01-s9.md:178` and `docs/reviews/01-cursors/D01-T01-s9.md:192`.
   Class: drawing-redo-filing

7. **open, P3.** Drawing footprints were implemented, but the required out-of-scope filing is absent. `docs/reviews/01-cursors/D01-T01-s9.md:179` and `docs/reviews/01-cursors/D01-T01-s9.md:193`.
   Class: drawing-footprint-filing

The TODO contract is unchanged between the two candidates. The review was read-only. Browser and release results were assessed from the supplied evidence and source.

LENS adversarial: findings
LENS integration: findings
LENS plan-delivery: findings
LENS record: findings
HIGHEST: P2
RECURRING: 2
RECONCILIATION: gaps

- Implemented: gap 3, the made up way to hold a pointer goes away after each made up stroke, and every real tap first looks that it is gone and then that the sheet holds the finger, in 94c9c64 at tools/browser/draw.mjs:46; Proof run 52109561921 in three browsers -> success, and run 52109562158 without the repair names it in Firefox and WebKit
- Implemented: gap 5, nothing is left to file because the letters are built in this section and stand in the design, in 9f48e1c at design/SPEC.md:12; Proof run 52109561921 -> success
- Implemented: gap 6, nothing is left to file because Redo is built in this section and stands in the design, in 9f48e1c at design/SPEC.md:12; Proof run 52109561921 -> success
- Implemented: gap 7, nothing is left to file because the ring is built in this section and stands in the design, in 9f48e1c at design/SPEC.md:12; Proof run 52109561921 -> success

## Reconciliation review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-27T12:45:45Z
- Candidate: d6641996b75a79239c94e418b7d5c2c9b9f15647
- Effort: low
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 30
- Digest: f267aca6ab6887e8

1. **closed.** All seven drawings have recorded inspection across three sets, nine sizes and four backgrounds, totalling 756 views. `docs/reviews/01-cursors/D01-T01-s9.md:110` and `docs/reviews/01-cursors/D01-T01-s9.md:187`.
   Class: incomplete-drawing-inspection

2. **closed.** All 16 input, width and appearance combinations run per browser. `tools/browser/draw.mjs:4-8`, `tools/browser/draw.mjs:151` and `docs/reviews/01-cursors/D01-T01-s9.md:188`.
   Class: drawing-browser-matrix

3. **closed.** Synthetic strokes remove their capture override. Subsequent native taps check that the override is absent and observe `gotpointercapture`. The remaining platform limitation is documented. `tools/browser/draw.mjs:45-54` and `docs/reviews/01-cursors/D01-T01-s9.md:239` record the repair and passing three-browser proof.
   Class: drawing-pointer-capture-proof

4. **closed.** The tagged release has recorded full-site readback through the successful `proven` job. `docs/reviews/01-cursors/D01-T01-s9.md:113` and `docs/reviews/01-cursors/D01-T01-s9.md:190`.
   Class: drawing-live-site-parity

5. **open, P3.** Direct keyboard selection is implemented, but the required out-of-scope filing remains absent. The writer substitutes an implementation statement for the required filing at `docs/reviews/01-cursors/D01-T01-s9.md:240`. The original classification remains at `docs/reviews/01-cursors/D01-T01-s9.md:177`.
   Class: drawing-shortcut-filing

6. **open, P3.** Redo is implemented, but the required out-of-scope filing remains absent. `docs/reviews/01-cursors/D01-T01-s9.md:178` and `docs/reviews/01-cursors/D01-T01-s9.md:241`.
   Class: drawing-redo-filing

7. **open, P3.** Drawing footprints are implemented, but the required out-of-scope filing remains absent. `docs/reviews/01-cursors/D01-T01-s9.md:179` and `docs/reviews/01-cursors/D01-T01-s9.md:242`.
   Class: drawing-footprint-filing

The section contract is unchanged across all three candidates. I found no additional regression in the repair. The three remaining gaps concern the mandatory filing rule. Browser and release results were assessed from the supplied evidence and source. No files were modified.

LENS adversarial: clean
LENS integration: clean
LENS plan-delivery: clean
LENS record: findings
HIGHEST: P3
RECURRING: none
RECONCILIATION: gaps

- Implemented: gap 5, the run file says why the letters were built here and has no section of its own, in 8d4ae68 at docs/phase-runs/2026-12-27-phase-3.md:35; `python3 scripts/todo-graph.py validate` -> valid, 11 sections
- Implemented: gap 6, the run file says why Redo was built here and has no section of its own, in 8d4ae68 at docs/phase-runs/2026-12-27-phase-3.md:35; `python3 scripts/todo-graph.py validate` -> valid, 11 sections
- Implemented: gap 7, the run file says why the ring was built here and has no section of its own, in 8d4ae68 at docs/phase-runs/2026-12-27-phase-3.md:35; `python3 scripts/todo-graph.py validate` -> valid, 11 sections
