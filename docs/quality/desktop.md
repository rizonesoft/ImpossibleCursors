# Desktop cursors

A set of our own in the manner of a Linux desktop: a black, round arrow without a stem, black hands, chevrons for the sizes, round badges and a black ring with a white arc. It is drawn here and given under [MIT](../../LICENSE). Adwaita, the set of the GNOME Project, stays beside it as `linux`.

Verdicts cover #FFFFFF, #000000, #F3F3F3 and #202020.

## Views and coverage

The [780 measurements](desktop.csv) cover 32 drawings, 30 stills and two loops of 24 pictures, at 24, 32, 48, 64 and 96 px. Each row below holds for every picture, size and ground of that name in the CSV. The files for Windows and the archives also have 40, 128, 192 and 256 px, which `python3 tools/check.py` renders from the drawing again and compares.

CSV SHA-256 `a598cca33b1829f5127e144f50b7b98456e9cfb398500bd68dd359995033af61`

| Drawing | Verdict | What was seen |
| --- | --- | --- |
| alias | Pass | The blue badge with a rising arrow is told from the green plus and the red bar at 24 px by colour and by shape. |
| arrow | Pass | Round corners and no stem. The tip is the click pixel at every size, and the white edge is closed on black. |
| brush | Pass | Black handle and blue tuft in one round edge. The end of the tuft is the click pixel. |
| cell | Pass | Heavy plus with the click pixel in its middle. Its arms are thicker than those of the crosshair. |
| col-resize | Pass | Bar with a chevron on each side. The gaps stay open at 24 px. |
| color-picker | Pass | The broad head and the short collar tell it from the brush at 24 px. The tip is the click pixel. |
| context-menu | Pass | Card with three lines, the last one shorter. At 24 px the lines are still apart from the edge. |
| copy | Pass | Green badge with a white plus, clear of the arrow at every size. |
| crosshair | Pass | Thin ring with four lines and a dot. The click pixel is the dot, and the ring keeps the middle free. |
| dot | Pass | One pixel in the middle, and everything beside it free. The ring around it is dark with a light edge on both sides, so it is seen on every ground. The middle is the click pixel. |
| eraser | Pass | A pink and a black half in one white edge. The middle of the lower side is the click pixel. |
| ew-resize | Pass | Level shaft with chevron ends, the click pixel in its middle. |
| fill | Pass | The handle stays open at 24 px and the stream of paint ends below the click pixel. |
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
| pencil | Pass | The white triangle of the wood shows from 32 px on. The tip is the click pixel. |
| progress | Pass | The arrow stands still while the small ring turns, also from 23 to 00. |
| rotate | Pass | One round ring with one gap and one head, its free middle is the click pixel. |
| row-resize | Pass | The column pointer turned by a quarter, both gaps open at 24 px. |
| text | Pass | Thin bar with two feet and a mark in the middle, which is the click pixel. One pixel wide at 32. |
| vertical-text | Pass | The text bar turned by a quarter, its mark still in the middle. |
| wait | Pass | The white arc moves on by 15 degrees a picture, the same from 23 to 00, and the middle stays still. |
| zoom-in | Pass | White plus in a black lens. The click pixel is where its lines cross. |
| zoom-out | Pass | White minus in the same lens, the click pixel in the middle of the line. |

## The four sizes that the CSV does not have

All 284 pictures at 40, 128, 192 and 256 px, 23 stills and both loops of 24 at each size, were looked at on 2026-12-25 on white, light grey, dark grey and black, taken from the Windows files. Each of the 25 passes at each of the four sizes: the shape is that of the smaller ones, the edge is closed, the signs in the badges stay apart from their rim, and nothing is cut off at a side. In both loops only the arc moves.

## Beside Adwaita

Every drawing was made for this set, from circles, lines and a few corners on a grid of 32. All 25 were looked at beside their counterparts of Adwaita at 24, 32 and 96 px on the four grounds. The arrow has no stem, help and the shortcut keep the arrow with a badge where Adwaita shows a sign alone, the sizes have open chevrons and not filled heads, the hands have open fingers, and the ring turns an arc and not a shine.

Adwaita is here as finished pictures and not as drawings, so its outlines were measured in those. Of each pair, the pixels that are at least half covered were laid over each other and moved by up to a third of the size until they covered each other best. The part that both cover is 36 to 89 percent of what either covers. The same shape gives 100.

| Pair | 24 px | 32 px | 96 px |
| --- | --- | --- | --- |
| arrow | 72 | 71 | 71 |
| hand | 84 | 81 | 83 |
| text | 68 | 60 | 66 |
| wait, its first picture beside the closest of Adwaita's | 77 | 78 | 80 |

At 96 px the closest are move with 89, nwse-resize with 83 and hand with 83, and the furthest are help with 36, alias with 44 and crosshair with 52. Move is closest because four arrows on a cross leave little to choose: its heads are open here and filled there. A hand that points is a hand that points: here the index finger is longer and thinner, the fingers end round and are parted by white lines, and the wrist is round and not cut.

Looking at both also showed a weakness. On dark the edge of the first drawings was greyer than that of Adwaita, and the arrow was smaller. The edge went from 1 to 1.35 units, which is a whole pixel at 24, and the arrow grew by 16 percent. The brightness of the edge on #202020, as a mean over the 25 where 255 is white:

| Size | First drawings | These | Adwaita |
| --- | --- | --- | --- |
| 24 px | 180 | 206 | 198 |
| 32 px | 205 | 228 | 184 |

## Does a check notice a fault?

| Fault put into a copy on 2026-12-25 | What `python3 tools/check.py` said |
| --- | --- |
| The 256 of the arrow is an enlarged 96 | exit 1, `windows/default.cur` |
| The point of the hand is one pixel beside | exit 1, `windows/hand1.cur` |
| A step of the busy ring stands twice | exit 1, `windows/wait.ani` |
| One drawing is not in the approval | exit 1, `src/zoom-out.svg` |
| The set is taken out of `cursors/themes.json` | exit 1, unregistered set `desktop` |

Windows loads each of the nine sizes as it is drawn (`python3 tests/windows_sizes.py desktop`), and `libXcursor` loads all 59 names of the archive at each size, with every picture, point and delay of the loops (`tests/test_site.py`).

## The seven for drawing, 2026-12-26

Pencil, brush, eraser, fill, colour picker, rotating arrow and dot were looked at beside the arrow at 24, 32, 48, 64 and 96 px on #F3F3F3, #202020, #FFFFFF and #000000, and the click pixel of each, twelve times enlarged, at 24, 32, 48, 64 and 256 px. The first drawing put the click pixel of the pencil on a corner that it covers by a sixteenth at 24 px and not at all at 256. The seven now click in the middle of their field of the grid, as the crosshair does, so the tip is the same point at every size. `tests/test_cursor_names.py` reads it from every file in all 17 sizes.

On 2026-12-27 the dot was drawn again, because its edge covered the pixels beside the click pixel. Now they are free in all 17 sizes, and with a bold edge too. It was looked at on the four grounds and on #808080 at 24, 32, 48 and 96 px, plain and in yellow with a bold edge.
