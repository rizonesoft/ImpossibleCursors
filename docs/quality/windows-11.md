# Windows 11 cursors

The earlier hotspot review started from `7fb01f6`. Six drawings needed a 96 px click-target correction. All 59 aliases keep their input mapping. The Mac and loose Linux files compare byte for byte with that commit. That review changed only metadata. The 25 Windows drawings give 23 stills and 48 animation frames at each of 24, 32, 48, 64 and 96 px.

## December 2026 visual review

I checked each drawing and both loops against `ef05f6f` at all five sizes on both grounds. The shortcut arrow has space before the right border. The three menu bars have equal vertical margins. Help has a separate dot and a continuous light outline. The red slashes join their rings. The small prohibition badge has a white backing and the full slash has a light edge. The index finger meets the hotspot at 96 px with alpha 244 instead of 110. Closing the hand no longer shifts the wrist. Seven still drawings account for ten changed exports including aliases. With wait, watch and progress, the batch changes thirteen exports from nine drawings.

## Reproduce the inspection

From the commit containing this report run `sheets=$(mktemp -d) && python3 tools/cursor_quality.py windows-11 --check --sheets "$sheets"` and open each PNG at 100%. The left and right halves show identical frames on #F3F3F3 and #202020. Use `python3 -m pytest -q tests/test_os_pack.py::test_import` to compare the archived pixels independently with the numbered source frames. Use `git diff ef05f6f HEAD -- cursors/windows-11` to check mappings and other themes at the reviewed revision.

[All 780 views](windows-11.csv) record clearance in pixels, hotspot, delay, count of opaque and partly covered pixels, maximum absolute luminance-channel difference on an 8-bit scale and the RGB digest. The result column records visible output after header, alias, frame and cadence checks. It does not rate artistry. The visual findings below apply to every view unless called out.

CSV SHA-256 `9f5d054f19c7d112f026ae758ca6dc11bc1d531a398c04ed0c819465fa9ad2b8`.

## Findings

- On both grounds, pointer outlines and the white core remain readable. Badge strokes stay separate from the click tip. The hand, grip and arrow anchors agree with the 32-grid hotspot table scaled half up. Grab and grabbing now share the palm anchor (13,15). The pointing finger uses (9,1).
- Resize diagonals match their named corners. The move and resize arrowheads balance across the centre. The text bars, crosshair gap, cell and row and column marks stay distinct. The 32 px one-unit shafts are crisp. At 24 and 48 px fractional edges soften, with no missing stroke, closed gap or uneven repeated line visible.
- The least peak separation was 154 on light (24 px not-allowed) and 168 on dark (24 px crosshair). Every frame had at least 23 solid pixels. These are extrema for inspection, not contrast ratios. The dual outlines retained the silhouette on each ground.
- At 24 px, alias, arrow, context-menu, copy, hand, help, no-drop and progress touch the first pixel. To distinguish coverage from clipping, expand each source viewBox from `0 0 32 32` to `-4 -4 40 40` in memory and render at 5/4 of the inspected size with rsvg-convert. All 355 alpha bounds fit inside the original square after subtracting the size/8 margin. No art extends beyond the canvas.
- Wait and progress each have 24 distinct frames of 30 ms at every size. The blue arc advances 15 degrees per frame including 345 back to zero. Both rings have a transparent centre, a pale tail and a rounded cyan tip. The progress ring has a white edge beside the pointer. Watch uses the same frames as wait. Wait centres on (16,16) and the progress tip stays at (1,1) throughout the 720 ms cycle on the source grid.

## Pixel-centred targets

[Before and after at 96 px](windows-11-hotspots.png). Pink marks the actual click pixel. The first row uses `7fb01f6` and the second uses the corrected exports in this revision. The initial report at `4e49381` measured table agreement but missed the drawing’s half-unit translation.

At 96 px the magnifiers clicked at (36,36) instead of the centre pixel (37,37) of their three-pixel bars. Cell, crosshair, text and vertical-text likewise clicked at (48,48) instead of (49,49). Their source centres are 12.5 or 16.5 units on both axes. The `pixel_centres` entries in `hotspots.json` scale the centre of the designated pixel, taking the lower pixel for an exact tie. Only the two hotspot fields in the 96 px chunks changed, covering 11 names with aliases. At 24, 32, 48 and 64 px the old and new values coincide.

[See the six changes at 9×](windows-11-detail.png). Each crop shows 17 by 17 source pixels enlarged with nearest-neighbour sampling. The pink dot marks the decoded click pixel. The cyan square follows the stroke centre or symmetry axis from the drawing. They coincide in the corrected column.

## Regression and archive replay

Before the fix, `python3 -m pytest -q tests/test_os_pack.py -k 'pixel_centres or hashed_snapshot or without_history'` reported 3 failed, 14 deselected in 0.13s. The zoom-in assertion got (36, 36) and expected (37, 37). After the fix, `python3 -m pytest -q tests/test_os_pack.py` reported 17 passed in 10.77s. The [original test record](../reviews/06-art/D06-T02-s1.md) also records the later timing run.

To replay separately, use the same corrected test and tools for both sets of exports. Run from the repository root with both Git revisions available.

```sh
(
    set -eu
    scratch=$(mktemp -d)
    trap 'rm -rf -- "$scratch"' EXIT
    mkdir -p "$scratch/tests" "$scratch/cursors/windows-11/xcursor"
    for file in tests/test_os_pack.py tests/gitfixtures.py
    do
        git show "8499f1d:$file" > "$scratch/$file"
    done
    for rev in 4e49381 8499f1d
    do
        for name in zoom-in zoom-out crosshair text vertical-text cell
        do
            file="cursors/windows-11/xcursor/$name"
            git show "$rev:$file" > "$scratch/$file"
        done
        status=0
        (cd "$scratch" && python3 -m pytest --color=no -q tests/test_os_pack.py::test_windows_pixel_centres) > "$scratch/result" 2>&1 || status=$?
        cat "$scratch/result"
        if [ "$rev" = 4e49381 ]; then
            test "$status" = 1
            grep -Fq 'assert (36, 36) == (37, 37)' "$scratch/result"
        else
            test "$status" = 0
            grep -Fq '1 passed' "$scratch/result"
        fi
    done
)
```

The archived 4e49381 run exited 1 with the same zoom-in mismatch (1 failed in 0.05s). The 8499f1d run exited 0 (1 passed in 0.05s). The first failure ends the test loop, so I also read the fifth image offset at byte 72 in each file and decoded the two little-endian 32-bit coordinates at that offset plus 24. All twelve image headers specified 96 by 96 pixels.

| Drawing | 4e49381 | 8499f1d |
| --- | --- | --- |
| cell | 48, 48 | 49, 49 |
| crosshair | 48, 48 | 49, 49 |
| text | 48, 48 | 49, 49 |
| vertical-text | 48, 48 | 49, 49 |
| zoom-in | 36, 36 | 37, 37 |
| zoom-out | 36, 36 | 37, 37 |

## Timing

Elapsed seconds on WSL, measured once per operation. The original checkout used the implementation recorded in 4e49381. The corrected run used a fresh archive of 8499f1d. These are observations, not performance thresholds.

| Operation | Cache state | 4e49381 | 8499f1d |
| --- | --- | ---: | ---: |
| Render all five sheets | Decode exported files directly | 0.36 | 0.37 |
| Build pack | Cold, empty frame cache | 3.52 | 4.45 |
| Rebuild pack | Warm, no changes | 0.28 | 0.38 |
| Check pack | Bypass cache | 3.44 | 3.80 |

Use `/usr/bin/time -f %e` before the sheet command above, `python3 tools/pack.py build` twice in sequence and `python3 tools/pack.py check`. For 4e49381 use a fresh checkout with history including 7fb01f6, which its inspector reads via Git. For 8499f1d use a fresh archive. Start with an empty build cache in each, create a private sheet directory for each run and remove it after inspection. The cache keys include the SVG bytes, size, encoder, Pillow and renderer versions.

## Native inspection for the Windows export

Run `sheets=$(mktemp -d) && python3 tools/cursor_quality.py windows-11 --check --extremes --sheets "$sheets"` and open the five PNGs at 100%. The left half is pure white and the right half pure black. The command still verifies the grey CSV and changes only the backgrounds on the sheets.

At 66fffbe I checked all five sizes on pure white and black as well as the two grey grounds above. Each ground showed 355 images at one screen pixel per image pixel. The verdicts cover the full range from 24 to 96 px. Both animations use all 24 frames.

| Drawing | Verdict | Observation |
| --- | --- | --- |
| alias | Pass | The bent arrow fits inside its badge and points right even at 24 px. |
| arrow | Pass | The dark contour defines the tip on white and the white tail stays clear on black. |
| brush | Pass | The blue tuft ends in the click point and the ferrule parts it from the thin handle, also at 24 px. |
| cell | Pass | The broad arms meet at the click point and read as one cross. |
| col-resize | Pass | Side arrows stay separate from both upright bars. |
| color-picker | Pass | The collar and the blue tip tell it from the brush at 24 px. The tip is the click point. |
| context-menu | Pass | Three lines remain visible inside the menu square. |
| copy | Pass | The plus has four clear arms and leaves the tip free. |
| crosshair | Pass | Four fine lines stop short of the open target. |
| dot | Pass | One pixel in the middle, and everything beside it free. The ring around it is dark with a light edge on both sides, so it is seen on every ground. The middle is the click pixel. |
| eraser | Pass | The pink half touches the click point with the middle of its lower edge. |
| ew-resize | Pass | Both horizontal points align with the shaft through the click. |
| fill | Pass | The bucket tips to the left and the stream of paint ends below the click point. |
| grab | Pass | Four extended fingers and the thumb form an open palm. |
| grabbing | Pass | Short knuckles signal a closed grip without moving the palm anchor. |
| hand | Pass | The long index finger reaches the click point above the other fingers. |
| help | Pass | The question mark keeps a separate dot against both backgrounds. |
| move | Pass | All four heads remain distinct around the centre. |
| nesw-resize | Pass | The rising arrow is the level arrow turned by 45 degrees. Both heads stay whole. |
| no-drop | Pass | The small red slash stays legible beside the pointer. |
| not-allowed | Pass | The full red ring has a continuous slash and a light edge on black. |
| ns-resize | Pass | The upper and lower points share a vertical axis. |
| nwse-resize | Pass | The falling arrow mirrors the rising arrow. Both heads stay whole. |
| pencil | Pass | The dark lead is the click point. The line before the end stays open at 24 px. |
| progress | Pass | The tip stays at (1,1) as the blue arc advances 15 degrees from frame 23 to 00. |
| rotate | Pass | The ring has one gap and one head. The click pixel is its free middle. |
| row-resize | Pass | Two horizontal lines separate the up and down arrows. |
| text | Pass | The upright I-beam keeps both caps and a centred stem. |
| vertical-text | Pass | Both upright caps remain visible on the horizontal stem. |
| wait | Pass | The ring stays centred at (16,16) through the 15 degree step from frame 23 to 00. |
| zoom-in | Pass | The plus sits at the lens centre and clears the rim. |
| zoom-out | Pass | A single horizontal stroke identifies minus at the same lens centre. |

## The seven for drawing, 2026-12-26

Pencil, brush, eraser, fill, colour picker, rotating arrow and dot were looked at beside the arrow at 24, 32, 48, 64 and 96 px on #F3F3F3, #202020, #FFFFFF and #000000, and the click pixel of each, twelve times enlarged, at 24, 32, 48, 64 and 256 px. The first drawing put the click pixel of the pencil on a corner that it covers by a sixteenth at 24 px and not at all at 256. The seven now click in the middle of their field of the grid, as the crosshair does, so the tip is the same point at every size. `tests/test_cursor_names.py` reads it from every file in all 17 sizes.

On 2026-12-27 the dot was drawn again, because its edge covered the pixels beside the click pixel. Now they are free in all 17 sizes, and with a bold edge too. It was looked at on the four grounds and on #808080 at 24, 32, 48 and 96 px, plain and in yellow with a bold edge.
