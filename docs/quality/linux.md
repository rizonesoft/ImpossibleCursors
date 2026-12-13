# Adwaita cursor inspection

Brand e4b1b9c5207a21578b62323ce4f6e990115799b5 contains 59 loose cursor binaries in 34 byte-identical groups. All match the original OS import bc842e37a. The notice arrived separately in OS d1b4a02a0. Its SHA-256 is `51f83b2b4e9ed2beebc9b8eed2ecad29314a58ed8c5184b22ad8f9df703d3ce5`. CREDITS.md identifies GNOME, and cursors/COPYING retains both upstream licence options. The Linux pack entry names that file. The December 2026 review changed only the vertical click coordinates in two files. All 59 retain the GNOME artwork, names and notice.

## Replay

Run `python3 tools/adwaita_quality.py --check --sheets previews/adwaita-new` with a new directory. At 2bcf4fcf35ab80f70447ca2aecb6bc4f75a2596e, two runs of `time python3 tools/adwaita_quality.py --sheets <fresh-directory> > <run.csv>` took 1.177 and 1.398 seconds including PNG encoding, reopening and tile verification. Compare the directories with `diff -qr` and both CSVs with `cmp`. All 15 PNGs and the CSV matched byte for byte. The [frame measurements](linux.csv) have SHA-256 `c917a782ae6eb00f60c787dbc3a4521ce4f246b4959a8ade983d496bf550e331`. Check the pack with `python3 tools/pack.py check`. Add `--verify-os` to the inspection command to rebuild the guest cursor directory from OS 35688c5f15258083c4db3c31109294e7f51b884b in a temporary directory.

The 32 static groups have a single 50 ms entry at each size. Progress and wait have 60 distinct frames of 16 ms each per size, a 960 ms cycle. I inspected the 760 frames at 24, 32, 48, 64 and 96 px on both #F3F3F3 and #202020. The still sheets follow the table below in reading order excluding the two loops. Loop sheets follow the frame indices, eight pairs per row. Each pair shows light then dark at native size with two pixels of margin. The trailing black cells on the final animation row are empty.

Reviewed indicates no concern. OS identifies measured consumer edge darkening. A fully transparent click point would be marked Upstream. Verification succeeds only when recorded exceptions match their owners. Each decision covers all sizes, grounds, frames and exact aliases in the corresponding CSV rows. The locations are zero-based. Distance is the smallest square radius from the hotspot to alpha at least 128. Border is the maximum perimeter alpha. Bbox is the nonzero alpha extent with exclusive right and bottom. Solid and partial counts measure weight and edge coverage. Peak is the maximum absolute grayscale difference from the ground, visible counts differences of at least 32. Peaks range from 223 to 243 and every view has at least 68 such pixels. Black bodies distinguish the light frames and continuous white rims distinguish the dark ones. The fine shadows reach some edges. Only fleur at 24 touches a boundary above half coverage, with a single top pixel at (12,0) of alpha 163. The apex is still pointed, with no cut flat face.

## Visual decisions

| Drawing | State | Click geometry and native detail |
| --- | --- | --- |
| alias | Reviewed | Hotspot follows the upper right point within one pixel. Open curve remains clear. |
| all-scroll | Reviewed | Centre dot stays distinct inside the four directions. |
| arrow | OS | Tip follows the leading column within two pixels. Tail gap remains open. |
| bd_double_arrow | OS | Hotspot on the diagonal shaft. Both ends retain equal weight. |
| bottom_left_corner | Reviewed | Lower left elbow aligns with the point and both margins remain open. |
| bottom_right_corner | Reviewed | Lower right elbow mirrors the left with a clear inner diagonal. |
| bottom_side | Reviewed | Lower stop meets the vertical axis. Cap stays separate from the head. |
| cell | Reviewed | Open centre between four bars is intentional. The horizontal and vertical gaps match. |
| col-resize | Reviewed | Vertical divider sits between opposed heads with a thin gap. |
| context-menu | Reviewed | Tip tracks arrow. Menu lines stay distinct at 24 px. |
| copy | Reviewed | Click point is on the visible arrow tip. The plus stays separated. |
| cross | OS | Solid intersection on both axes. Arms remain balanced. |
| e-resize | Reviewed | Right stop aligns with shaft. Clear separation around the right point. |
| ew-resize | OS | Horizontal centre shaft spans symmetric heads. |
| fd_double_arrow | OS | Hotspot on rising diagonal. No break between head and shaft. |
| fleur | OS | Centre junction holds four openings. Top apex reaches the border at 24 px. |
| grab | Reviewed | Upper fingers define the grip. Finger lengths remain distinct. |
| grabbing | Reviewed | Folded knuckles sit just below the point. Compact silhouette stays legible. |
| hand2 | OS | Index tip within one pixel. Lower fingertips stay distinct. |
| help | Reviewed | Dot below the question hook contains the hotspot. Clear vertical gap. |
| left_side | Reviewed | Left stop on the horizontal axis. Even outline around the point. |
| n-resize | Reviewed | Upper stop aligns with the upright stem. |
| ne-resize | Reviewed | Upper right corner tracks the angled point. Inner elbow stays open. |
| no-drop | Reviewed | Click point is on the visible arrow tip. The slash stays distinct. |
| not-allowed | OS | Centre of the slash. Both counters remain open. |
| ns-resize | OS | Vertical centre shaft with matched heads. |
| nw-resize | Reviewed | Upper left elbow on the diagonal axis. Both legs stay even. |
| progress | OS | Fixed arrow point and circular badge. Highlight advances without moving the tip. |
| row-resize | Reviewed | Horizontal divider stays clear of the opposing arrowheads. |
| text | OS | Centre stem with balanced serifs and clear side space. |
| vertical-text | Reviewed | Horizontal stem has equal ends. The active point is on the stem. |
| wait | Reviewed | Centred hub, stable outer ring and rotating gradient through the wrap. |
| zoom-in | Reviewed | Plus remains inside the lens. Click point follows the cross. |
| zoom-out | Reviewed | Minus remains centred with clear space above and below. |

At `ef05f6f` Copy and No Drop clicked 2, 3, 4, 5 and 6 pixels above their visible tips. The approved Brand correction sets the first pixel with at least half coverage as the click point. At 24, 32, 48, 64 and 96 px the coordinates are (3,3), (4,4), (6,5), (8,7) and (12,10). The distance is now zero at all sizes. All 1,520 composite hashes match the original inspection. The pinned OS comparison allows just those vertical coordinates to differ. Neither file is among the eleven installed by that guest.

## Consumer findings

The pinned Makefile lines 1126 to 1134 and 1183 to 1189 install default, pointer, text, fleur, sb_v_double_arrow, sb_h_double_arrow, bd_double_arrow, fd_double_arrow, progress, crosshair and not-allowed at Impossible/System/Cursors. The scratch sysroot contained all eleven unchanged binaries and omitted COPYING. The OS inputs matched the original 59 Brand files and the notice before the two hotspot corrections. This is a comparison with existing OS resources, not proof of an automatic Brand import.

The driver at src/kernel/drivers/cursor.c lines 354 to 451 and 476 to 525 reads at most 512 KiB, takes the first closest nominal size to 24 and loads one image. For these eleven it takes the first 24 px frame. Progress therefore shows a static arrow and disc. The other sizes and animation frames remain available in the pack. With progress truncated to 100 bytes, its table no longer fits. The pinned driver retains the built-in 11 x 16 fb_wait sprite at (5,8) and the other ten selections. The replay needs make and cc. A host harness compiles the pinned driver against a scratch filesystem and framebuffer. It compares the selection model, both rendered grounds and all eleven fallback sizes and hotspots with the driver, including the fallback table at line 271. The isolated Make invocation has no inherited build settings. No live OS was modified or booted.

The independent reference adds each stored channel to the integer part of background times remaining opacity. The guest multiplies the premultiplied channel a second time at cursor.c lines 645 to 647. At default (3,1), BGRA (65,65,65,73) gives 238 versus 192 on light and 87 versus 41 on dark. On black it gives 65 versus 18. The CSV edge_delta field gives the largest channel difference for each installed frame and ground, from 45 to 61. Other rows have no guest comparison. Unlike a format check alone, this exposes darkening even when the input alpha is valid. Heliograph finding 1797116345912989-447b6a reports the guest notice and blend issues to impossible/main.
