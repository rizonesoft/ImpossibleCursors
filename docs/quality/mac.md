# Mac cursors

The [native and enlarged comparisons](mac-corrections.png) show the earlier ten corrections against `11a4576`. Six click targets moved by one pixel on each axis at 96 px. Four shadows now fall down the screen at all five sizes. The aliases bring the total to 30 updated files out of 59. No consumer path, licence or other theme changed.

## December 2026 visual review

I checked every drawing and loop frame against `ef05f6f` at all five sizes on both grounds. Eleven drawings account for sixteen changed exports including aliases. The two text shapes now extend equally on either side of the notch. Help, Alias and Context Menu have white outer edges on dark backgrounds. The revised wait and progress wheels use six curved blades under a stationary highlight and rim. The wait disc spans 20 units on the 32 grid. The smaller wheel sits clear of the pointer stem. Both complete a turn in 720 ms. Watch uses the same frames as wait.

## Windows export review, 2026-12-15

Verdicts cover #FFFFFF, #000000, #F3F3F3 and #202020.

I checked the same 71 stills and animation frames at all five sizes on white and black as well as the two greys. The white pointer outline holds on black and the shadow falls below the pointer on white. The copy badge stays distinct from the busy wheel even at 24 px. Both loops advance one step across the seam.

## Views and coverage

The [780 measurements](mac.csv) cover 32 drawings, including 30 stills and two 24-frame loops, at 24, 32, 48, 64 and 96 px. Each row below applies to every frame, size and ground for that name in the CSV. The CSV pass flag covers visibility and structure. The table records the visual decision. The RGB hashes tie the inspection to the decoded exports on #F3F3F3 and #202020.

CSV SHA-256 `d3dc6032d49da7a9e6fd5e708ba026d383625810ea61f0bf83ffd2c4c5b6ec7c`.

| Drawing | Verdict | Visual evidence on all four backgrounds |
| --- | --- | --- |
| alias | Fixed | The bent arrow clears the right rim. |
| arrow | Pass | White rim separates the black tip from dark. The lower shadow clears the canvas. |
| brush | Pass | The blue tuft is the click point. The shadow falls down and leaves the tip clear. |
| cell | Fixed | Arms meet at the click centre after the 96 px correction. |
| col-resize | Pass | Central bar stands clear of both arrows with the shadow beneath. |
| color-picker | Pass | The collar stands out on both sides of the black tube, also at 24 px. The tip is the click point. |
| context-menu | Fixed | Equal margins surround the menu lines. |
| copy | Pass | White plus reads inside the green badge without touching its edge. |
| crosshair | Fixed | Three-pixel bars at 96 px now intersect over the target. |
| dot | Pass | One pixel in the middle, and everything beside it free. The ring around it is dark with a light edge on both sides, so it is seen on every ground. The middle is the click pixel. |
| eraser | Pass | The pink half is told from the black one on all four grounds. The middle of its lower edge clicks. |
| ew-resize | Fixed | Shadow moved from the left edge to below the shaft. |
| fill | Pass | The black half and the blue paint keep a white line between them. The stream ends below the click point. |
| grab | Fixed | The palm holds the same (13,15) anchor as the closed hand. |
| grabbing | Pass | Compact fist differs from the open hand, with a stable palm anchor. |
| hand | Fixed | The (9,1) click point follows the index finger. |
| help | Fixed | The question mark and its centred dot clear the ring. |
| move | Pass | Four balanced points remain distinct against the lower shadow. |
| nesw-resize | Fixed | The rising arrow is the level arrow turned by 45 degrees. Its shadow falls down. |
| no-drop | Fixed | The white backing isolates the slash from the arrow shadow. |
| not-allowed | Fixed | The diagonal meets the ring without seams. |
| ns-resize | Pass | Tips align with the central shaft and the lower shadow stays clear. |
| nwse-resize | Fixed | The falling arrow mirrors the rising arrow. Its shadow falls down. |
| pencil | Pass | A white tip with a black lead on dark ground and the shadow below it on white. The tip clicks. |
| progress | Fixed | The wheel turns without gaps and the arrow stays still from 23 to 00. |
| rotate | Pass | The white rim holds the ring and its head together on black. The free middle clicks. |
| row-resize | Fixed | Bar and both arrows now cast down together without closing the gaps. |
| text | Fixed | Central notch meets the 96 px hotspot and both ends stay distinct. |
| vertical-text | Fixed | Rotated notch meets the 96 px hotspot on the horizontal stroke. |
| wait | Fixed | Six blades turn evenly through 23 to 00 around a steady centre. |
| zoom-in | Fixed | Click pixel now bisects both three-pixel bars at 96 px. |
| zoom-out | Fixed | Click pixel now bisects the minus bar at 96 px. |

The least peak luminance-channel differences were 132 on light and 162 on dark (both 24 px wait). Every frame retained at least 24 solid pixels. Small fractional diagonals soften without losing an edge. Rendering each SVG with a padded viewBox of `-4 -4 40 40` at 5/4 size left the outer margin empty on all 355 renders. At 24 px the progress pointer touches the first pixel but its disc is inset. Each loop has 24 distinct frames of 30 ms, advancing 15 degrees per frame through the wrap. Wait holds the 32-grid centre at (16,16). Progress keeps the arrow anchor at (1,1).

## Corrections

The translated lens centres are 12.5 grid units and the cross centres are 16.5. Reading the click pixel containing each centre, choosing the lower pixel for exact ties, gives 9, 12, 18, 24, 37 and 12, 16, 24, 32, 49 respectively on both axes in ascending size order. The 96 px old values were 36 and 48. In the comparison the pink dot and cyan target coincide after correction. The bottom crops show how putting the 1.5-unit shadow offset outside the rotation keeps the light directly above all four resize drawings.

## Replay

The inspected exports and CSV first landed in `4538b3976e82b47040b2e58aca4a89c383890dae` (tree `3c780461ddf5f1a9da51d3f53e1406f14c792381`). The [family review](../reviews/06-art/D06-T02-s2.md) records the original corrections. For the ten-sheet replay use release tag `brand-2026.12.15.3` (commit `7c25d56aa62276d1fb289209d36baf3a9f23420a`) with Pillow, rsvg-convert, pytest and markdown-it-py installed. In a clean checkout with the index matching HEAD, run `python3 tools/pack.py check` and `python3 -m pytest -q tests/test_os_pack.py`. Run the following in Bash to keep both sets of sheets together.

```bash
sheets=$(mktemp -d) &&
python3 tools/cursor_quality.py mac --check --sheets "$sheets/greys" &&
python3 tools/cursor_quality.py mac --check --extremes --sheets "$sheets/extremes" &&
printf 'Sheets in %s\n' "$sheets" &&
ls "$sheets"/{greys,extremes}/mac-*.png
```

Open all ten PNGs at native scale. Both folders contain `mac-24.png`, `mac-32.png`, `mac-48.png`, `mac-64.png` and `mac-96.png`. Inspect 780 views on light and dark grey in `greys` and the same 780 on white and black in `extremes`. Check frame 23 against frame 00 for each loop. Compare `git diff 11a4576 HEAD -- cursors` with the ten corrections and alias names. The archive test compares pixels to each numbered SVG independently.

With the new tests on the old exports, `python3 -m pytest -q tests/test_os_pack.py -k 'mac_target_centres or mac_shadow_below'` returned 10 failed, 17 deselected in 0.13s. With corrected sources and exports it returned 10 passed, 17 deselected in 0.02s. The six target failures were coordinate mismatches. The other four put the shadow translation inside the rotation.

On WSL, using the encoder at `11a4576` and the corrected art in this report, `/usr/bin/time -f %e` measured 0.47 s for the incremental build with the previous frame cache, 0.29 s for the unchanged build and 0.38 s for native sheets. The independent check always renders from source.

At clean revision `28b49afba3c06a574185f6a80cf1983c1cdcb49c`, `/usr/bin/time -f %e python3 tools/pack.py check` took 5.27 s with no cache reads. The same checkout passed 29 pack tests in 13.89 s and verified the 470 views in 0.080 s.

## The seven for drawing, 2026-12-26

Pencil, brush, eraser, fill, colour picker, rotating arrow and dot were looked at beside the arrow at 24, 32, 48, 64 and 96 px on #F3F3F3, #202020, #FFFFFF and #000000, and the click pixel of each, twelve times enlarged, at 24, 32, 48, 64 and 256 px. The first drawing put the click pixel of the pencil on a corner that it covers by a sixteenth at 24 px and not at all at 256. The seven now click in the middle of their field of the grid, as the crosshair does, so the tip is the same point at every size. `tests/test_cursor_names.py` reads it from every file in all 17 sizes.

On 2026-12-27 the dot was drawn again, because its edge covered the pixels beside the click pixel. Now they are free in all 17 sizes, and with a bold edge too. It was looked at on the four grounds and on #808080 at 24, 32, 48 and 96 px, plain and in yellow with a bold edge.
