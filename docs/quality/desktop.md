# Desktop cursors

A set of our own in the manner of a Linux desktop: a black, round arrow without a stem, black hands, chevrons for the sizes, round badges and a black ring with a white arc. It is drawn here and given under [MIT](../../LICENSE). Adwaita, the set of the GNOME Project, stays beside it as `linux`.

Verdicts cover #FFFFFF, #000000, #F3F3F3 and #202020.

## Views and coverage

The [710 measurements](desktop.csv) cover 25 drawings, 23 stills and two loops of 24 pictures, at 24, 32, 48, 64 and 96 px. Each row below holds for every picture, size and ground of that name in the CSV. The files for Windows and the archives also have 40, 128, 192 and 256 px, which `python3 tools/check.py` renders from the drawing again and compares.

CSV SHA-256 `8c2b6ea72c5a7677884bf223252f6ee2539ee2f98fc729d097ef2f8f873d5c54`

| Drawing | Verdict | What was seen |
| --- | --- | --- |
| alias | Pass | The blue badge with a rising arrow is told from the green plus and the red bar at 24 px by colour and by shape. |
| arrow | Pass | Round corners and no stem. The tip is the click pixel at every size, and the white edge is closed on black. |
| cell | Pass | Heavy plus with the click pixel in its middle. Its arms are thicker than those of the crosshair. |
| col-resize | Pass | Bar with a chevron on each side. The gaps stay open at 24 px. |
| context-menu | Pass | Card with three lines, the last one shorter. At 24 px the lines are still apart from the edge. |
| copy | Pass | Green badge with a white plus, clear of the arrow at every size. |
| crosshair | Pass | Thin ring with four lines and a dot. The click pixel is the dot, and the ring keeps the middle free. |
| ew-resize | Pass | Level shaft with chevron ends, the click pixel in its middle. |
| grab | Pass | Five fingers apart. The palm holds the same (13,12) point as the closed hand. |
| grabbing | Pass | The same palm with the fingers drawn in, told from the open hand at 24 px by its height. |
| hand | Pass | The click point is the tip of the index finger, on its axis at every size. |
| help | Pass | Question mark in a black badge, its dot apart from the hook from 32 px on and still read as a question mark at 24. |
| move | Pass | Four chevrons on a cross, equal on all sides around the click pixel. |
| nesw-resize | Pass | The same arrow turned to rise, on its point at every size. |
| no-drop | Pass | Red badge with a white bar beside the arrow, told from the large sign of not-allowed by the arrow. |
| not-allowed | Pass | Red sign with a white bar, no arrow. Its middle is the click pixel. |
| ns-resize | Pass | The upright arrow, from which the other three are turned. |
| nwse-resize | Pass | The same arrow turned to fall, the mirror of the rising one. |
| progress | Pass | The arrow stands still while the small ring turns, also from 23 to 00. |
| row-resize | Pass | The column pointer turned by a quarter, both gaps open at 24 px. |
| text | Pass | Thin bar with two feet and a mark in the middle, which is the click pixel. One pixel wide at 32. |
| vertical-text | Pass | The text bar turned by a quarter, its mark still in the middle. |
| wait | Pass | The white arc moves on by 15 degrees a picture, the same from 23 to 00, and the middle stays still. |
| zoom-in | Pass | White plus in a black lens. The click pixel is where its lines cross. |
| zoom-out | Pass | White minus in the same lens, the click pixel in the middle of the line. |

## Beside Adwaita

Every drawing was made for this set, from circles, lines and a few corners on a grid of 32. All 25 were looked at beside their counterparts of Adwaita at 96 px, and beside themselves at 24, 32 and 40 on white, light grey, dark grey and black. The arrow has no stem, help and the shortcut keep the arrow with a badge where Adwaita shows a sign alone, the sizes have open chevrons and not filled heads, the hands have open fingers, and the ring turns an arc and not a shine. Adwaita is here as finished pictures and not as drawings, so its outlines were measured in those. Each pair at 96 px was laid over the other and moved until they covered each other best. The part that both cover is 32 to 80 percent of what either covers. The same shape gives 100.

| Closest | Percent | Furthest | Percent |
| --- | --- | --- | --- |
| hand | 80 | alias | 32 |
| move | 79 | help | 39 |
| grab | 76 | crosshair | 45 |
| ns-resize | 75 | progress | 48 |
| wait | 74 | row-resize | 55 |

The hands are closest, because a hand that points is a hand that points: here the index finger is longer and thinner, the fingers end round and are parted by white lines, and the wrist is round and not cut.

## Does a check notice a fault?

| Fault put into a copy on 2026-12-25 | What `python3 tools/check.py` said |
| --- | --- |
| The 256 of the arrow is an enlarged 96 | exit 1, `windows/default.cur` |
| The point of the hand is one pixel beside | exit 1, `windows/hand1.cur` |
| A step of the busy ring stands twice | exit 1, `windows/wait.ani` |
| One drawing is not in the approval | exit 1, `src/zoom-out.svg` |
| The set is taken out of `cursors/themes.json` | exit 1, unregistered set `desktop` |

Windows loads each of the nine sizes as it is drawn (`python3 tests/windows_sizes.py desktop`), and `libXcursor` loads all 59 names of the archive at each size (`tests/test_site.py`).
