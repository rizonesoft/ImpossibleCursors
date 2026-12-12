# Windows 11 cursors

The exported family at `7fb01f6` passes inspection without artwork changes. All 59 aliases keep their input mapping. The Windows 11, Mac and loose Linux files compare byte for byte with that commit. The 25 Windows drawings give 23 stills and 24 animation frames at each of 24, 32, 48, 64 and 96 px.

## Reproduce the inspection

From the commit containing this report run `python3 tools/cursor_quality.py windows-11 --check --sheets /tmp/brand-win-cursors` and open each PNG at 100%. The left and right halves show identical frames on #F3F3F3 and #202020. Use `python3 -m pytest -q tests/test_os_pack.py::test_import` to compare the archived pixels independently with the numbered source frames. Use `git diff 7fb01f6 HEAD -- cursors` to check mappings and other themes at the reviewed revision.

[All 470 views](windows-11.csv) record clearance in pixels, hotspot, delay, count of opaque and partly covered pixels, maximum absolute luminance-channel difference on an 8-bit scale and the RGB digest. The result column records visible output after header, alias, frame and cadence checks. It does not rate artistry. The visual findings below apply to every view unless called out.

CSV SHA-256 `37d0fc1d716c3f6ece51155db37669494d7be307da5258c7f8b782758a42e7e7`.

## Findings

- On both grounds, pointer outlines and the white core remain readable. Badge strokes stay separate from the click tip. The hand tip, grip centres, magnifier centres and all arrow tips agree with the 32-grid hotspots scaled half up. Grab and grabbing use distinct palm anchors as drawn.
- Resize diagonals match their named corners. The move and resize arrowheads balance across the centre. The text bars, crosshair gap, cell and row and column marks stay distinct. The 32 px one-unit shafts are crisp. At 24 and 48 px fractional edges soften, with no missing stroke, closed gap or uneven repeated line visible.
- The least peak separation was 154 on light (24 px not-allowed) and 168 on dark (24 px crosshair). Every frame had at least 23 solid pixels. These are extrema for inspection, not contrast ratios. The dual outlines retained the silhouette on each ground.
- At 24 px, alias, arrow, context-menu, copy, hand, help, no-drop and progress touch the first pixel. To distinguish coverage from clipping, expand each source viewBox from `0 0 32 32` to `-4 -4 40 40` in memory and render at 5/4 of the inspected size with rsvg-convert. All 235 alpha bounds fit inside the original square after subtracting the size/8 margin. No art extends beyond the canvas.
- Wait and progress each have 12 distinct frames of 60 ms at every size. The blue arc advances 30 degrees per frame including 330 back to zero. Both rings clear the canvas edges. Wait centres on (16,16) and the progress tip stays at (1,1) throughout the 720 ms cycle on the source grid. No repair or before/after pair was needed.

## Timing

On this WSL checkout, the native-size sheet render took 0.36 s. The full source check took 3.44 s. A cold pack build took 3.52 s and an unchanged build 0.28 s. Measure with `/usr/bin/time -f %e` before each command. The build caches rendered frames by source bytes, size, encoder, Pillow and renderer versions. Verification renders independently. The changed-frame regression exercises a single edit and expects five renders, one per size.
