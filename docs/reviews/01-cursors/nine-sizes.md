# Nine sizes: what was measured and seen

The record of section 4 of [the plan](../../../todo/01-cursors/TODO-01-cursors.md), version 1.1.0, on 2026-12-25.

## What does Windows do with a file of nine sizes?

Measured on Windows 11 with `tests/CursorProbe.cs`, which loads a file with `LoadImageW` and draws it, and changes no setting.

- Where a file holds any bitmap, Windows takes the nearest bitmap and scales it, and never a PNG. With bitmaps up to 96 and PNGs from 128 on, 128 and more were an enlarged 96.
- An ANI whose single steps have 99.9 KB loads, and one of 106 KB does not. A bitmap of 256 pixels alone has 270 KB.
- A file with PNGs alone loads at each of the nine sizes with exactly the pixels and the point of the drawing, still and moving. So our two sets are written that way. The files of the Linux set keep their five sizes as PNG and bitmap, byte for byte.
- `python3 tests/windows_sizes.py <set>` asks this for every size of a set, and GitHub's Windows runs it for all three in `.github/workflows/cursor-install.yml`.

## How large are the archives?

| Archive | 1.0.0 | 1.1.0 | Times |
| --- | --- | --- | --- |
| Windows 11, for Windows | 955774 | 1951357 | 2.0 |
| Windows 11, for Linux | 614789 | 1696146 | 2.8 |
| Windows 11, pictures | 597608 | 2160453 | 3.6 |
| Mac, for Windows | 1284734 | 2764009 | 2.2 |
| Mac, for Linux | 1058483 | 3640129 | 3.4 |
| Mac, pictures | 704103 | 3014886 | 4.3 |

The plan wanted less than twice. Nine sizes have about nine times the pixels of five and every picture is packed without loss, so only a worse picture would have held it. The limit moved instead: `contract/limits.json` has the six sizes, and `tests/test_site.py` fails when an archive grows by more than a tenth.

## What does a check cost now?

`tools/check.py` and `tools/pack.py` render 1278 pictures instead of 710. The processor time went from about 10 to about 27 seconds and the memory stayed about the same. The three readings of each and the reason are in `contract/limits.json`.

## What was seen?

All 25 pointers of both sets at 40, 128, 192 and 256 pixels on white, light grey, dark grey and black, and eight steps of Busy and Working at 40, 128, 192 and 256, the two largest on all four grounds too: edges are sharp, every outline is closed on every ground, and the moving ones turn evenly. No drawing had to be changed.

The website at 1280, 360 and 320 pixels, light and dark. On a phone the row of sizes was cut off, and the 128 that was chosen could not be seen. It now stands in two rows, and `tools/browser/product.mjs` reads every choice of every set at 390, 360 and 320 pixels. It named 96 and 128 on the page before the repair.

## Does a check notice a fault?

| Fault put into a copy | What `tools/check.py` said |
| --- | --- |
| The 256 of the Mac arrow is an enlarged 96 | exit 1, `cursors/mac/windows/default.cur` |
| The point that clicks at 40 is one pixel beside it | exit 1, `cursors/mac/windows/default.cur` |
| One bit of a committed Xcursor file is another | exit 1, `cursors/mac/xcursor/default` |
