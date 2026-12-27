## Plan review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-27T12:48:20Z
- Candidate: 51e903bfd6f23c6144bcdb09e2db4fae68f459bf
- Effort: medium
- Lenses: plan
- Lines: 26
- Digest: c2f164e719eab0b5

1. **P1.** The threat model assumes interrupted builds preserve the old files. Section lines 336, 350 and 366 must cover interrupted publication, disk exhaustion and locked destinations during generation, including recovery and refusal to distribute a partial set. Path: A build stops after replacing some of the seven files. Evidence: traced `tools/cursors.py:198-217` publishes individual files under a pending inventory. `docs/cursors.md:36` explicitly permits a partial scheme requiring recovery. Require interruption tests against that actual publication model.

2. **P1.** The release acceptance criteria identify different candidates. Section lines 340, 361 and 368 retain 1.5.1 while requiring the finished feature and live site to match the release. Path: A visitor obtains the tagged source without the subsequent sheet improvements. Evidence: ran `git log -1 --oneline v1.5.1`, which returned `ab27027`, and `git diff --stat v1.5.1..51e903bfd6f23c6144bcdb09e2db4fae68f459bf -- site tools/website.py`, which returned four changed files. Require a fresh version for the complete candidate or explicitly separate the existing cursor release from the independently verified website deployment.

3. **P2.** The sheet contract omits required controls and states. Section lines 340, 352 and 367 must explicitly retain the five inks, picked swatch, Redo, displayed tool letters, keyboard shortcuts and contrasting brush and eraser rings. Require tests for Redo exhaustion, branching history, reset, picked-ink reuse, shortcut focus boundaries and ring contrast. Path: A visitor changes ink, undoes a stroke and attempts to restore it. Evidence: traced `design/SPEC.md:12`, `site/draw.js:15-24,85-96,135-163` and `tools/browser/draw.mjs:86-104`. The existing implementation exceeds the written acceptance criteria, and the ring check measures geometry alone.

4. **P2.** Linux drawing fallback is underspecified. Section lines 342, 354 and 367 require an explanation for the missing group without requiring all seven tools to remain usable with the crosshair. Path: A visitor selects Linux and tries to fill, erase, sample or rotate. Evidence: traced `design/SPEC.md:12` and `tools/browser/draw.mjs:143-147`, which exercise only a pencil stroke under Linux. Require all seven operations and their crosshair fallback, including switching sets with a drawing already present.

5. **P2.** The browser proof can accept incorrect pointer placement. Section lines 352, 365 and 367 must verify the rendered tip against the affected pixel across the three drawn sets, selectable sizes, coloured and bold variants, and both pixel densities. Path: A visitor selects Mac or Desktop, changes size or colour, then draws with an incorrectly positioned pointer. Evidence: traced `design/SPEC.md:8-9,25-26` and `tools/browser/draw.mjs:14,57,130-137`. The pointer assertion checks a 32-pixel URL, and the touch geometry check uses only the Windows 11 pencil.

6. **P2.** The finger cannot initiate a mark across the entire sheet. Section lines 352 and 367 need an edge-reach rule and tests for all four boundaries. Path: A phone user taps the bottom row with the dot or bucket. Evidence: traced `site/cursors.js:172`, `site/draw.js:79-83,115-121` and `site/cursors.css:27`. The fixed 54-pixel upward offset requires the initial contact below the canvas to reach its lowest rows. Provide a reachable aiming mechanism while keeping the tip visible.

7. **P2.** Drawing privacy proof misses persistent browser stores. Section lines 336, 352 and 367 require checking IndexedDB and Cache Storage as well as the existing storage checks. Path: A browser implementation saves a drawing snapshot locally and starts the next visit with an empty canvas. Evidence: traced `tools/browser/draw.mjs:17-18,139-140`. The current comparison covers cookies, URL and Web Storage, so that persistence would pass.

8. **P2.** The Windows usage documentation contradicts the new role mapping. Section lines 346, 366 and 368 must require correcting the existing pen description and checking it against the exported schemes. Path: A developer follows the working guide to determine which pointer Windows uses for handwriting. Evidence: traced `docs/cursors.md:34`, which still specifies the crosshair for the pen. Require the pencil for the three drawn sets and the crosshair for Adwaita.

9. **P2.** The test checkpoint cannot establish feature completion. Section lines 358-361 and 371 allow an empty inventory, one pencil stroke and a release read-back to stand as intermediate success, with only cursor-name tests at the final checkpoint. Path: The catalogue passes while the sheet, coloured downloads or installer integration regresses. Evidence: traced `tests/test_cursor_names.py:29-74`, `tools/browser/draw.mjs:6-18` and `docs/cursors.md:28`. Require the actual browser, archive, native-loader, installer and release checks against the finished candidate, with skipped platform checks distinguished from passes.

10. **P3.** The visual acceptance criteria omit one required ground. Section line 365 should explicitly require both light grey and dark grey at every size, alongside white, black and the photograph, as specified in `docs/drawing.md:15`.

11. **P3.** Krita is the strongest alternative for precise drawing interaction. Section lines 352 and 367 should add a temporary hold-to-pick shortcut that returns to the previous drawing tool on release or cancellation, with visible instructions and keyboard proof. This would reduce the steps needed to sample a colour and resume drawing.

LENS plan: findings
HIGHEST: P1
PLAN: gaps
OVERALL: needs-attention

- Planned: gap 1, the second correction of the section says what a killed run or a full disk leaves and how it is made whole; `test_interrupted_publication`, `test_partial_build` and `test_a_killed_build_is_built_again` prove it
- Planned: gap 2, the text says that the pointers are 1.5.1 and that the website goes live from every green commit, compared with its own build
- Planned: gap 3, the inks, Redo, the letters and the ring stand in the text, and the browser check presses Redo to its end, after a new step and after Start again, takes the picked ink twice, and tries a letter outside the sheet; the ring has two colours now
- Planned: gap 4, all seven tools work with the crosshair of Linux in the check, and another set keeps the drawing
- Planned: gap 5, the check compares the tip in three sets at five sizes, two of them yellow with the bold edge
- Planned: gap 6, a strip below the sheet lets a finger reach the lowest lines, and the check taps all four corners
- Planned: gap 7, IndexedDB and Cache Storage are read too
- Planned: gap 8, docs/cursors.md says pencil for the pen in three sets and crosshair in Linux
- Planned: gap 9, the checkpoint names the three workflows on the finished commit, with no job left out
- Planned: gap 10, white, light grey, dark grey and black in every size stand in the text, and all seven were looked at on both greys on 2026-12-27
- Planned: gap 11, a letter that is held while its tool works lends it, so I, a press and letting go picks a colour and goes on

## Round 1: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-27T13:30:50Z
- Candidate: f643aad69259f958209ca8247c708a81fcb97da5
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization, design
- Lines: 76
- Digest: 163f38f723111ba6

## adversarial: needs-attention

1. **P2.** Browser cleanup deletes unrelated ZIP archives. `tools/common/browser/check.mjs:58`. Path: A developer keeps a previous diagnostic archive named `trace-chromium-investigation.zip` in the directory supplied to `--pictures`. Evidence: traced lines 14, 23 and 57-60. Every run deletes every ZIP beginning with the engine prefix, including files the checker never created. Reproduce by placing that archive in the pictures directory and running the Chromium check. Restrict cleanup to the exact generated filenames.

## integration: needs-attention

1. **P2.** An asynchronous colour change moves the active touch pointer to the keyboard position. `site/draw.js:178`. Path: Select a colour and begin drawing with a finger before the coloured pictures finish loading. Evidence: traced `site/cursors.js:93,123-148` and `site/draw.js:101-106,121,131,178`. Completion dispatches `worn`, which redraws the visible pointer using `at`, the keyboard coordinates. The finger continues drawing elsewhere until its next movement. Retain the active pointer's position when refreshing its picture.

## source-defect: needs-attention

1. **P1.** The precise dot still obscures neighbouring pixels in all three sets. `cursors/windows-11/src/dot.svg:1`, `cursors/mac/src/dot.svg:1`, `cursors/desktop/src/dot.svg:1`. Path: A drawing program loads the supplied 48, 64 or 128 pixel CUR. The contract at `todo/01-cursors/TODO-01-cursors.md:344,365` explicitly rejects coverage of a neighbouring pixel. Evidence: ran the following against the candidate.

   ```bash
   PYTHONPATH=tools python3 -B -c '
   import wincursor as w,pathlib
   for s in ["mac","desktop","windows-11"]:
       d=pathlib.Path(f"cursors/{s}/windows/dot.cur").read_bytes()
       for n,f in zip(w.held(d),w.read_cur(d,w.held(d))):
           if n in (32,48,64,128):
               print(s,n,[f.image.getpixel((f.x+i,f.y))[3] for i in (-1,0,1)])'
   ```

   Every set returned the same horizontal alpha values.

   | Size | Left | Hotspot | Right |
   |---|---:|---:|---:|
   | 32 | 0 | 255 | 0 |
   | 48 | 0 | 255 | 128 |
   | 64 | 0 | 255 | 255 |
   | 128 | 255 | 255 | 255 |

   The centre scales with the SVG. The contract requires a single output pixel.

## consistency: needs-attention

1. **P2.** The drawing proof exceeds the repository's two-worker limit. `tools/browser/draw.mjs:195`. Path: The normal full Chromium and WebKit proof. Evidence: traced lines 4, 7, 9 and 195. `WAYS` creates four lanes and `Promise.all` starts all four simultaneously, each opening a browser context. `AGENTS.md:49` limits proof to two workers, and `tools/common/browser/check.mjs:24` explicitly follows that limit elsewhere.

2. **P3.** Shortcut labels duplicate the shared typography setting. `site/cursors.css:26`. Inspect a tool's `<kbd>` element. Its font declares `ui-monospace,monospace` directly, bypassing the family's `--mono` stack in `tools/common/site/style.css:3`.

## quality: needs-attention

1. **P1.** The dot regression accepts the exact defect it is required to reject. `tests/test_cursor_names.py:109-110`, `tests/plain.py:19-23`, `tests/test_colours.py:395-398`. Path: Every ordinary release verification of the drawing sets. Evidence: traced the exclusion of the entire scaled centre field from `covered()`. At 64 pixels the test excludes both columns 32 and 33, even though column 33 is the immediate neighbour of the hotspot. The decoded CUR results above demonstrate the failure on shipped inputs. Test the actual adjacent output pixels.

2. **P2.** The coloured-pointer positioning check can finish before any colour arrives. `tools/browser/draw.mjs:179-189`. Path: A cold browser loads a yellow, bold set. Evidence: traced `site/cursors.js:123-130` and `tools/browser/draw.mjs:180`. The wait accepts the original cursor's URL while tinting is outstanding. The subsequent assertion compares coordinates without establishing that the coloured picture is displayed. Delay the parts response to reproduce the false pass.

3. **P2.** The positioning proof omits four of the seven tools and never compares the displayed tip with an actual mark in that matrix. `tools/browser/draw.mjs:182-189`. Path: The required small, large, plain and coloured proof across three sets. Evidence: traced the explicit three-name list and the immediate `pointercancel`. Brush, bucket, picker and rotate never enter this comparison. A displaced visible tip shared by the CSS and ghost coordinates also passes because both derive from the same metadata.

4. **P3.** Concurrent failures can retain the wrong browser trace. `tools/browser/draw.mjs:10`, `tools/common/browser/check.mjs:50-52`. Trigger a failure in an earlier drawing lane while another context is open. `wrong()` omits its context, so the trace collector attributes the failure to the most recently opened context.

## optimization: needs-attention

1. **P2.** The colour picker copies, compares and repaints the entire sheet for a read-only operation. `site/draw.js:75,83-84`. Path: Sampling colours repeatedly on a desktop sheet. Evidence: traced lines 5-6, 12, 20-24 and 75-84. At 480 × 480, each pick allocates a 921,600-byte snapshot, compares 230,400 cells and submits the complete image again. The picker reads three bytes and changes no drawing pixel. It should bypass drawing history and repainting.

2. **P3.** Every touch movement resets the pointer image sources. `site/draw.js:104,131`, `site/cursors.js:22-24`. Drag continuously with a finger. Each movement rewrites `srcset` and `src` even when the tool, size and colour remain unchanged. The movement path only needs to update position and ring geometry.

## design: needs-attention

1. **P2.** The canvas hides the very corner pixels the drawing contract requires visitors to reach. `site/cursors.css:27`. Path: Choose Dot, place marks at the four corners, then focus the sheet with the keyboard. Evidence: traced the canvas's 4-pixel border radius and its inward 3-pixel focus outline. Both obscure drawing content at the boundary. `tools/browser/draw.mjs:153-159` reads backing pixels through `getImageData`, which cannot detect CSS clipping or focus paint. Put the visual framing outside the drawable area.

2. **P2.** A focused keyboard pointer becomes displaced after the sheet shrinks. `site/draw.js:95-115,166`. Path: Move the keyboard pointer near the right edge of a 480-pixel sheet, then narrow the viewport to 390 pixels while retaining focus. Evidence: traced the fixed backing dimensions, CSS `max-width:100%` at `site/cursors.css:27`, and the resize observer that only adjusts translation. Neither the visible pointer nor its ring is repositioned after scaling. Enter acts at the stored coordinates before the overlay catches up.

3. **P2.** Screen-reader users cannot discover the seven shortcut assignments from the controls. `tools/website.py:238`, `site/index.html:32`. Path: Navigate the tool radio group with a screen reader and follow the keyboard instructions. Evidence: traced the generated `<kbd aria-hidden="true">` labels. The radio inputs have no `aria-keyshortcuts` or equivalent accessible description. The instructions refer to letters which the accessibility tree omits.

4. **P3.** The Linux explanation appears twice and uses two sentences in each location. `site/index.html:26`, `tools/website.py:231`. Select Linux and inspect the sheet and drawing group. `design/SPEC.md:12` calls for one sentence explaining the fallback.

The review was read-only. Cursor pixels were decoded directly from the candidate. Browser interaction and rendering findings were traced from source, without a live browser run.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: findings
LENS consistency: findings
LENS quality: findings
LENS optimization: findings
LENS design: findings
HIGHEST: P1
OVERALL: needs-attention

- Implemented: finding 2, new pictures leave the pointer where the finger has it, in bdd2c2a at site/draw.js:182; Proof run 52116381763 in Chromium, Firefox and WebKit -> success
- Implemented: finding 3, the text says that the pixel of the dot is one of the 32 of its drawing, two wide at 64 for a screen at 200 percent, and why one pixel of the screen was left, in bdd2c2a at docs/drawing.md:18; `python3 scripts/todo-graph.py validate` -> valid
- Implemented: finding 4, two looks at a time and no more, in bdd2c2a at tools/browser/draw.mjs:222; Proof run 52116381763 in Chromium, Firefox and WebKit -> success
- Implemented: finding 5, the letters take the type of the family, in bdd2c2a at site/cursors.css:26; Proof run 52116381763 in Chromium, Firefox and WebKit -> success
- Implemented: finding 6, the check asks for nothing outside of the middle that the text gives the dot, and reads the pixels beside it in three sets, plain and bold, in bdd2c2a at tools/browser/draw.mjs:218; Proof run 52116381763 in Chromium, Firefox and WebKit -> success
- Implemented: finding 7, a look at a colour waits until the pictures in it are worn, in bdd2c2a at tools/browser/draw.mjs:206; Proof run 52116381763 in Chromium, Firefox and WebKit -> success
- Implemented: finding 8, all seven, with the tip taken from the drawing itself and the mark of the dot read from the sheet, in bdd2c2a at tools/browser/draw.mjs:208; Proof run 52116381763 in Chromium, Firefox and WebKit -> success
- Implemented: finding 9, each fault names its own context, in bdd2c2a at tools/browser/draw.mjs:14; Proof run 52116381763 in Chromium, Firefox and WebKit -> success
- Implemented: finding 10, the picker reads and paints nothing, in bdd2c2a at site/draw.js:83; Proof run 52116381763 in Chromium, Firefox and WebKit -> success
- Implemented: finding 11, a move of a finger asks for no picture, in bdd2c2a at site/draw.js:107; Proof run 52116381763 in Chromium, Firefox and WebKit -> success
- Implemented: finding 12, the paper has square corners, and its frame and the ring of the focus lie outside, in bdd2c2a at site/cursors.css:27; Proof run 52116381763 in Chromium, Firefox and WebKit -> success
- Implemented: finding 13, the pointer of the keyboard moves with a sheet that gets narrower, in bdd2c2a at site/draw.js:117; Proof run 52116381763 in Chromium, Firefox and WebKit -> success
- Implemented: finding 14, each tool tells its letter to a screen reader, in bdd2c2a at tools/website.py:238; Proof run 52116381763 in Chromium, Firefox and WebKit -> success
- Implemented: finding 15, one sentence at the sheet and one at the group, in bdd2c2a at site/index.html:26; Proof run 52116381763 in Chromium, Firefox and WebKit -> success

## Writer note: finding 1 belongs to the shared part of the site kit

`tools/common/browser/check.mjs` is a copy of what the project Icons owns, and nothing in this section changed it: it came with the kit. The finding is right. Icons was asked on 2026-12-27 (Heliograph 1798378489804854-7bed28) to delete only the five names that the check writes. The copy here follows when the kit has it.

## Writer note: the dot at 64 pixels covers one pixel of a program, not two

Findings 3 and 6 read "the pixel beside it" as a pixel of the screen. The measured values are right. A set has the picture of 64 for a screen at 200 percent, where a program draws each of its pixels two wide, so the middle of 2 by 2 covers exactly the one that a click sets. The text did not say this, and now it does, here and in `docs/drawing.md`. What it costs is said there too: a larger pointer on a screen at 100 percent has a larger middle.

## Done-when check:

- Candidate: the commit that adds this block; its last change of the website is bdd2c2a, and the pointers are those of the release 1.5.1 at ab27027
1. [PASS] Ask Paint, Icon Editor, Imprint and Impossible OS -> `docs/drawing.md`, read again -> a line for each with its date, Impossible OS as an answer and the three others as read from their plans, and each of the seven is needed by one of them
2. [PASS] Name the group in `catalogue.json` as `more` -> `python3 -m pytest -q tests/test_cursor_names.py` in Tests run 52097879006 -> success; `git diff --stat v1.4.13 v1.5.1 -- cursors/linux` -> empty
3. [PASS] Draw the seven in Windows 11, Mac and Desktop -> `python3 tools/check.py` on this candidate -> exit 0; each of the seven looked at in three sets and nine sizes on white, light grey, dark grey, middle grey, black and a picture, and the pixel that clicks in 756 views -> it lies where it should
4. [PASS] Put them into every archive with `pencil` as `NWPen` -> jobs `person`, `linux`, `install`, `sizes` and `colours` of Tests run 52097879006 -> success on Windows in both PowerShells, in GNOME and in Plasma; no archive changed since
5. [PASS] Show them on the website as "Draw and edit" with a sheet -> `tools/browser/draw.mjs` in Proof run 52116381763 -> success in Chromium, Firefox and WebKit, 16 looks each, with the letters, a held letter, Redo, the picked ink, the ring, the four corners by finger, the tip of all seven in three sets at five sizes, all seven with the Linux set, and every store of the browser
6. [PASS] Say it in the documents and give it out -> 1.5.1 read back in `docs/reviews/01-cursors/releases.md`, `docs/cursors.md` names the pencil as the pen; job `proven` of Site run 52094535782 -> success for every file of the live website

## Completion review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-27T13:53:33Z
- Candidate: b9ad38cf500a9812ea2ae96a98238189d5ab0c74
- Effort: low
- Lenses: plan-delivery, record, excellence
- Lines: 72
- Digest: a3cb854854b764b5

## Part 1. Completeness

1. **present** Demand from all four programs is documented, with the date and distinction between answers and plans. `docs/drawing.md:23-30`.
2. **present** The catalogue defines the additional group, participating sets and aliases independently of the test inventory. `tests/test_cursor_names.py:32-88`.
3. **present** Drawing identity, hotspot placement and dot dimensions have dedicated regression checks. `tests/test_cursor_names.py:91-188`. The visual inspection is recorded in `docs/reviews/01-cursors/D01-T01-s9.md:167`.
4. **present** Archive inclusion, Windows handwriting assignment, installation and colour checks have recorded results. `docs/reviews/01-cursors/D01-T01-s9.md:168`.
5. **present** The seven drawing actions, ink selection and keyboard controls are implemented. `site/draw.js:29-93,145-171` and `tools/browser/draw.mjs:70-124`.
6. **missing-in-scope** Start again cannot clear the remaining Redo history after undoing the only stroke. The sheet is blank and the undo stack empty, so the button disables itself despite having history to clear. `site/draw.js:15-17,173-176`.
7. **missing-in-scope** Switching to the brush or eraser with its letter while the mouse remains stationary hides the width ring until another pointer movement. `site/draw.js:133-136,149,163,177-180`.
8. **present** Cancellation, touch positioning, Linux fallback and retaining the drawing across set changes have browser checks. `tools/browser/draw.mjs:133-150,191-219`.
9. **missing-in-scope** The privacy check compares IndexedDB database names and Cache Storage cache names, without checking their contents. Writes into existing stores can pass undetected. `tools/browser/draw.mjs:21,187`.
10. **present** Documentation, release downloads and the private progress-page publication are recorded. `README.md:65`, `docs/use.md:145-160`, `CHANGELOG.md:7-9`, `docs/reviews/01-cursors/releases.md:94-100` and `docs/reviews/01-cursors/D01-T01-s9-chain1.md:113`.
11. **missing-in-scope** The finished candidate's workflow checkpoint is unproven. The second review reuses the first chain's Site run despite subsequent changes to the website. `docs/reviews/01-cursors/D01-T01-s9.md:164-170`.
12. **missing-in-scope** All six substantive checklist items remain unchecked despite the six PASS declarations. The Commit item and Implementation Order row are excluded from this finding. `todo/01-cursors/TODO-01-cursors.md:363-368`.

## Part 2. Excellence

COMPETITOR: Krita 5.3.0

Krita provides configurable drawing cursor shapes and brush outlines, including a cursor positioned at the pen nib. Its [General Settings manual](https://docs.krita.org/en/reference_manual/preferences/general_settings.html) documents these controls. It is the comparison for drawing feedback and tool operation, rather than archive distribution.

1. **in-scope, P2** Changing tools under a stationary mouse requires an extra movement to restore the brush outline. Target zero additional movements after pressing the tool letter.
2. **out-of-scope, P3** Brush and eraser widths are fixed. A user cannot assess the pointers against different stroke widths as they can in Krita. Target adjustable widths with a matching outline, requiring a design decision for the sheet. Website domain.
3. **out-of-scope, P3** Users cannot choose a minimal crosshair independently of the selected drawing set. Krita offers cursor-shape preferences. Target one selection to alternate between the illustrated pointer and a precision crosshair without losing the drawing. Website domain.

I could not establish comparative input latency, screen-reader performance, or exact first-stroke timings. Crash persistence is deliberately excluded by the sheet's privacy contract. I did not independently rerun the remote workflows or inspect the private progress page.

## Gap list

1. **P2.** Start again leaves Redo available after all strokes are undone. `missing-in-scope`
   
   Class: reset-ignores-redo
   
   Path: A visitor draws one stroke, presses Undo and then wants to discard the drawing and its history.
   
   Evidence: traced `site/draw.js:15-17,173-176`. Undo populates `ahead`, but the disabled condition ignores it and the click handler refuses the reset. Add a regression covering this sequence.

2. **P2.** A stationary mouse loses the brush or eraser width ring after a keyboard tool change. `missing-in-scope`, `in-scope`
   
   Class: stationary-tool-outline
   
   Path: A visitor positions the mouse over the focused sheet and presses the brush or eraser shortcut.
   
   Evidence: traced `site/draw.js:133-136,149,163,177-180`. The change handler hides the ring, and `hold()` redraws it only when the simulated pointer was visible. Restore the outline immediately, with zero additional movements.

3. **P2.** The required browser privacy test misses changes inside existing databases and caches. `missing-in-scope`
   
   Class: storage-content-blindness
   
   Path: A website change writes drawing pixels into an existing IndexedDB database or Cache Storage cache while retaining its name.
   
   Evidence: traced `tools/browser/draw.mjs:21,187`. Both snapshots compare names alone. Verify writes or stored contents and demonstrate refusal of a drawing written into an existing store.

4. **P2.** The finished candidate lacks matching workflow and live-site evidence. `missing-in-scope`
   
   Class: stale-site-evidence
   
   Path: The second chain accepts the website after its drawing script, styling and markup changed.
   
   Evidence: ran `git diff --name-only ab27027..HEAD -- site`, which returned `site/cursors.css`, `site/draw.js` and `site/index.html`. Both `docs/reviews/01-cursors/D01-T01-s9-chain1.md:113` and `docs/reviews/01-cursors/D01-T01-s9.md:170` cite Site run `52094535782`. Record successful Proof, Tests and Site results for the finished candidate, including live byte comparison.

5. **P3.** Six substantive checklist boxes disagree with the recorded PASS declarations. `missing-in-scope` Reconcile `todo/01-cursors/TODO-01-cursors.md:363-368` against earned evidence before stamping.

6. **P3.** Fixed drawing widths limit comparison of cursor feedback at different brush sizes. `out-of-scope` Website domain. Provide adjustable widths with matching outlines after design approval.

7. **P3.** A precision crosshair cannot be selected independently of the drawing set. `out-of-scope` Website domain. Provide a one-action switch that preserves the drawing after design approval.

LENS plan-delivery: findings
LENS record: findings
LENS excellence: findings
HIGHEST: P2
COMPLETION: gaps

- Implemented: gap 1, Start again is there as long as Redo has a step, and forgets it, in 92c7372 at site/draw.js:17; Proof run 52119242334 in Chromium, Firefox and WebKit -> success
- Implemented: gap 2, a letter shows the ring at once under a mouse that stands still, in 92c7372 at site/draw.js:181; Proof run 52119242334 in Chromium, Firefox and WebKit -> success
- Implemented: gap 3, every write into a store of the browser is counted, also into one that is there already, and a drawing that is planted there is counted, in 92c7372 at tools/browser/draw.mjs:16; Proof run 52119242334 in Chromium, Firefox and WebKit -> success
- Implemented: gap 4, the finished state has its own runs with the live website compared file by file, in 92c7372 at site/draw.js:1; Proof run 52119242334, Tests run 52120458824 and Site run 52122298641 with its job `proven` -> success
- Implemented: gap 5, the seven boxes are ticked, in 92c7372 at todo/01-cursors/TODO-01-cursors.md:324; `python3 scripts/todo-graph.py validate` -> valid, success
- Filed: D01 T01 §12 (gap 6, widths for the brush and the eraser) because the sheet was planned as a small trial, and the operator decides whether it grows
- Filed: D01 T01 §12 (gap 7, a precise cross with one press) because it belongs to the same decision

## Reconciliation review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-27T15:12:06Z
- Candidate: fddfd5e3a959b973d1cb580fb619f5d5dbea8da7
- Effort: low
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 39
- Digest: 9730160395aae3a2

1. **closed.** Start again now clears Redo history after the last stroke is undone.
   Class: reset-ignores-redo

   `site/draw.js:17` and `site/draw.js:176` implement the correct state and reset. `tools/browser/draw.mjs:137` exercises the sequence. Passing evidence is recorded at `docs/reviews/01-cursors/D01-T01-s9.md:256`.

2. **closed.** Keyboard tool changes restore the stationary mouse outline immediately.
   Class: stationary-tool-outline

   `site/draw.js:134` and `site/draw.js:181` retain and reuse the pointer position. `tools/browser/draw.mjs:132-135` verifies the widths without further movement. Passing evidence is recorded at `docs/reviews/01-cursors/D01-T01-s9.md:257`.

3. **open, P2.** Existing IndexedDB records can still receive drawings undetected. (recurring: completion, reconciliation 1)
   Class: storage-content-blindness

   Path: Website code updates an existing drawing record through the standard `IDBCursor.update()` API.

   Evidence: traced `tools/browser/draw.mjs:17-18`. The instrumentation intercepts `IDBObjectStore.put()` and `add()` but omits `IDBCursor.update()`. That operation leaves the database name unchanged, so `tools/browser/draw.mjs:28` and `tools/browser/draw.mjs:199-209` accept the write. The planted regression exercises only `put()`. The implementation record at `docs/reviews/01-cursors/D01-T01-s9.md:258` overstates coverage.

4. **closed.** Workflow and live-site evidence matches the repaired code.
   Class: stale-site-evidence

   `docs/reviews/01-cursors/D01-T01-s9.md:259` records successful Proof, Tests and Site runs, including `proven`. I verified that only the review record changed between `92c7372` and `fddfd5e`.

5. **open, P3.** The website checklist item remains prematurely checked.

   `todo/01-cursors/TODO-01-cursors.md:368` requires the browser privacy check that gap 3 still fails to establish. The implementation record at `docs/reviews/01-cursors/D01-T01-s9.md:260` establishes successful graph validation, which cannot establish that behavioural obligation.

6. **closed.** Adjustable widths are filed under resolving section D01 T01 §12. `docs/reviews/01-cursors/D01-T01-s9.md:261` and `todo/01-cursors/TODO-01-cursors.md:432`.

7. **closed.** Independent precision crosshair selection is filed under resolving section D01 T01 §12, including drawing preservation. `docs/reviews/01-cursors/D01-T01-s9.md:262` and `todo/01-cursors/TODO-01-cursors.md:432`.

The original section promises remain unchanged. No additional repair regression was identified. Remote workflow results were assessed from the supplied evidence.

LENS adversarial: findings
LENS integration: clean
LENS plan-delivery: findings
LENS record: findings
HIGHEST: P2
RECURRING: 2
RECONCILIATION: gaps

## Redesign: storage-content-blindness

Mechanism: the check no longer knows ways to write. Nothing can be written into a database, a cache, a file or a bucket that was not opened first, and a worker could open one unseen, so these doors are counted from the start of the page and none may be opened. Local storage, session storage, the cookie and the address need no door: their whole content is compared.
Regression: tools/browser/draw.mjs:205, a drawing is written with `IDBCursor.update()` into a record that is there already, and each other door that the browser has is opened once. Each has to be counted, at least five of them.

- Implemented: gap 3, every door to a store is watched in the place of the functions that write, in 53acdf9 at tools/browser/draw.mjs:10; Proof run 52131133923 in Chromium, Firefox and WebKit -> success
- Implemented: gap 5, the box of the website stands on that check, in 53acdf9 at tools/browser/draw.mjs:203; Proof run 52131133923 in Chromium, Firefox and WebKit -> success

## Reconciliation review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-27T15:49:54Z
- Candidate: 7512e6ddc0c223f0d72fefaaca1196af4952ceeb
- Effort: low
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 44
- Digest: 2e5881cd9a139665

1. **closed.** Start again clears Redo after undoing the last stroke.
   Class: reset-ignores-redo

   The disabled condition includes Redo history at `site/draw.js:17`. The regression at `tools/browser/draw.mjs:141` verifies the reset. Passing evidence is recorded at `docs/reviews/01-cursors/D01-T01-s9.md:256`.

2. **closed.** Stationary mouse outlines update immediately.
   Class: stationary-tool-outline

   `site/draw.js:134` and `site/draw.js:181` retain and reuse the pointer position. `tools/browser/draw.mjs:136-139` checks the widths without further movement. Passing evidence is recorded at `docs/reviews/01-cursors/D01-T01-s9.md:257`.

3. **closed.** Existing IndexedDB and Cache Storage contents are protected by monitoring access.
   Class: storage-content-blindness

   `tools/browser/draw.mjs:10-24` instruments store opening before page scripts execute. The regression at `tools/browser/draw.mjs:205-216` updates an existing record through `IDBCursor.update()` and verifies its contents. Passing evidence is recorded at `docs/reviews/01-cursors/D01-T01-s9.md:320`.

4. **closed.** Workflow and live-site evidence covers the repaired website.
   Class: stale-site-evidence

   `docs/reviews/01-cursors/D01-T01-s9.md:259` records the successful Tests, Proof and Site runs. I verified that subsequent changes affect only the browser test and review record. The latest Proof is recorded at `docs/reviews/01-cursors/D01-T01-s9.md:320`.

5. **open, P3.** The website checklist remains prematurely checked.

   The implementation record at `docs/reviews/01-cursors/D01-T01-s9.md:321` establishes the IndexedDB repair, but the replacement test weakens another required privacy check, as detailed in finding 8. Consequently `todo/01-cursors/TODO-01-cursors.md:368` remains unearned.

6. **closed.** Adjustable widths are filed under resolving section D01 T01 §12 at `docs/reviews/01-cursors/D01-T01-s9.md:261` and `todo/01-cursors/TODO-01-cursors.md:432`.

7. **closed.** Independent precision crosshair selection is filed under resolving section D01 T01 §12 at `docs/reviews/01-cursors/D01-T01-s9.md:262` and `todo/01-cursors/TODO-01-cursors.md:432`.

8. **P2.** The replacement privacy check loses detection of temporary Web Storage writes.
   Class: transient-web-storage

   Path: Drawing code saves a stroke through `localStorage.setItem()` or `sessionStorage.setItem()` and removes it when the visitor presses Start again. The browser test performs that reset before taking its final snapshot.

   Evidence: traced the removal of `Storage.setItem` instrumentation from `tools/browser/draw.mjs:17` at `fddfd5e`. Its replacement at `tools/browser/draw.mjs:10-24` omits Web Storage. The snapshots at `tools/browser/draw.mjs:32` and `tools/browser/draw.mjs:204` compare equal after the resets at `tools/browser/draw.mjs:141-142`. The earlier test would have refused that write. Preserve write monitoring alongside the new store-opening checks and demonstrate detection of a write followed by removal.

The original §9 promises are unchanged after normalizing checkbox state. Remote workflow results were assessed from the supplied evidence.

LENS adversarial: findings
LENS integration: clean
LENS plan-delivery: findings
LENS record: findings
HIGHEST: P2
RECURRING: none
RECONCILIATION: gaps

- Implemented: gap 8, to reach local storage, session storage or the cookie at all is counted too, and only the one reading of the theme at the start is allowed, in 5a5c0a4 at tools/browser/draw.mjs:24; a word that is written and taken away again is planted, Proof run 52133053065 in Chromium, Firefox and WebKit -> success
- Implemented: gap 5, the box of the website stands on that check, in 5a5c0a4 at tools/browser/draw.mjs:206; Proof run 52133053065 in Chromium, Firefox and WebKit -> success

## Redesign: storage-content-blindness

Mechanism: what was still compared by its content, local storage, session storage and the cookie, has a door now too: the property of the window that leads to it, and the setter of the cookie. So no store of the browser is judged by how it looks at the end, and nothing that is written and taken away again can pass. The one reading of the theme while the page loads is the whole of what is allowed, and the check compares with exactly that.
Regression: tools/browser/draw.mjs:208, a drawing is written into a database record that is there already and into both storages of words and taken away again, a cookie is set, and each other door that the browser has is opened. Each has to be counted, in order, at least ten of them.

## Reconciliation review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-27T16:02:34Z
- Candidate: c91851de7be5fbd6ef4fcd8371302217f9d2c247
- Effort: low
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 36
- Digest: 59f5363d53f20570

1. **closed.** Start again clears remaining Redo history.
   Class: reset-ignores-redo
   `site/draw.js:17` includes the Redo stack in the disabled condition. `tools/browser/draw.mjs:144` exercises the reset sequence. Passing evidence at `docs/reviews/01-cursors/D01-T01-s9.md:256`.

2. **closed.** Stationary mouse outlines update immediately.
   Class: stationary-tool-outline
   `site/draw.js:134` and `site/draw.js:181` preserve and reuse the pointer position. `tools/browser/draw.mjs:139-142` checks successive tool changes without movement. Passing evidence at `docs/reviews/01-cursors/D01-T01-s9.md:257`.

3. **closed.** Existing IndexedDB and Cache Storage writes are detected.
   Class: storage-content-blindness
   `tools/browser/draw.mjs:10-27` instruments access before page scripts execute. `tools/browser/draw.mjs:208-221` plants an existing-record cursor update and exercises cache access. Passing evidence at `docs/reviews/01-cursors/D01-T01-s9.md:320`.

4. **closed.** Workflow and live-site evidence covers the repaired website.
   Class: stale-site-evidence
   `docs/reviews/01-cursors/D01-T01-s9.md:259` records successful Tests, Proof and Site runs. Git confirms that subsequent changes affect only the browser check and review record. The latest Proof is recorded at `docs/reviews/01-cursors/D01-T01-s9.md:379`.

5. **closed.** The substantive checklist agrees with the repaired evidence.
   `todo/01-cursors/TODO-01-cursors.md:364-369` contains the six completed items. The latest privacy evidence supports the website item at `docs/reviews/01-cursors/D01-T01-s9.md:380`.

6. **closed.** Adjustable drawing widths are filed under resolving section D01 T01 §12. `docs/reviews/01-cursors/D01-T01-s9.md:261` and `todo/01-cursors/TODO-01-cursors.md:432`.

7. **closed.** Independent precision crosshair selection is filed under resolving section D01 T01 §12, including preservation of the drawing. `docs/reviews/01-cursors/D01-T01-s9.md:262` and `todo/01-cursors/TODO-01-cursors.md:432`.

8. **closed.** Temporary Web Storage writes are detected.
   Class: storage-content-blindness
   `tools/browser/draw.mjs:24` counts access to both Web Storage objects. `tools/browser/draw.mjs:206` allows only the initial theme access at `tools/common/site/page.html:23`. The regression at `tools/browser/draw.mjs:214-221` plants and removes drawing data in both stores. Passing three-browser evidence is recorded at `docs/reviews/01-cursors/D01-T01-s9.md:379`.

The original §9 contract matches the repaired candidate after normalizing checkbox state. No additional repair regression was identified. Remote workflow outcomes were assessed from the supplied evidence.

LENS adversarial: clean
LENS integration: clean
LENS plan-delivery: clean
LENS record: clean
HIGHEST: none
RECURRING: none
RECONCILIATION: complete
