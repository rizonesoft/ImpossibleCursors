# Cursor themes

The default is `windows-11` in [defaults.json](../defaults.json). [The catalogue](../cursors/themes.json) registers the source, Xcursor folder and licence for each theme. Consumers read [the manifest](../pack/manifest.json) and open the requested name directly under its theme folder. To change the default, select a registered name in defaults.json and regenerate the pack with `python3 tools/pack.py build`. Run `python3 tools/check.py` before publishing.

## Which drawing serves a name?

[The alias map](../cursors/names.json) covers 59 names. The Windows and Mac sets each have 25 drawings. For example, default, left_ptr, arrow and top_left_arrow use arrow. Pointer, hand1 and hand2 use hand. The two diagonal resize directions must remain distinct. The 11 names in the pinned contract are a subset. Linux keeps the 59 shipped files, with 34 distinct byte sequences.

Use `python3 -m pytest tests/test_cursor_names.py -q` to check the contract, independent alias fingerprint, drawn inventories, catalogue and click positions. A changed map needs design review of both themes before the approved digest in tools/pack_inputs.py and the catalogue digest change. Check the two approval records and every alias of a changed drawing. A new drawn theme needs its own directory with src/hotspots.json, a 32-unit source grid and one source per drawing. Animations have numbered SVG frames and frames.json delays in milliseconds. Only the corresponding cursors/&lt;theme&gt;/xcursor directory may receive that theme's Xcursors. The loose directory is reserved for Linux. Keep the notice with every distribution.

## What passes at actual size?

- Decode all frames at 24, 32, 48, 64 and 96 px. At one image pixel per display pixel on pure white and black, identify the outline, direction and any badge without zooming. Compare opposed diagonals, grab versus grabbing, and horizontal versus vertical text. Check that motion leaves the click point still. Record the size, ground, source commit, drawing and verdict on any failure. The two grey desktop proofs in docs/quality provide an additional repeatable comparison.
- Read the click position from the approved theme's src/hotspots.json. For a coordinate v and size s use floor((v × s + 16) / 32). For drawings in pixel_centres use floor(((2v + 1) × s - 1) / 64). Check both Xcursor header coordinates in every frame. The arrow tip, pointing fingertip or centre of the resize shaft must indicate that pixel. Even one pixel of displacement fails. For Linux compare the shipped headers and hashes to the approved Adwaita record.
- For new colours choose named roles in [the palette](../palette.json) and record the role beside each resolved SVG value in the design approval. Compare values with the palette at review. The standalone cursor renderer reads SVG paint directly. The approved sets at e1b2c55 use literal paints. Preserve them, including the black and white pointers. Keep upstream Adwaita colours intact.
- For original themes compare the source inventory and design board with the signed-off drawing. Never trace or copy Microsoft or Apple artwork. Record an exception with the rule, approved source revision, visual impact and decision in the section review. Preserve approved art for owner review if a rule fails.

## What distinguishes the themes?

- [Windows 11](../design/cursors-windows-11.json) uses a white pointer with a narrow dark edge. Check the point and tail against white and the body against black. Preserve soft shadows only where the design supplies them. The arrow has no shadow. Distinguish the blue busy ring from the pointer with a progress badge. Run `python3 tools/cursor_quality.py windows-11 --check`.
- [Mac](../design/cursors-mac.json) uses a black pointer with a white edge and a dropped shadow. Check the edge against black and confirm the shadow stays below the body. The white hand has rounded fingers. The copy badge is green and the busy disc has six coloured blades. Check these exceptions with `python3 tools/cursor_quality.py mac --check` and the approved board.
- Linux uses GNOME Adwaita under [the supplied licence](../cursors/COPYING), credited in [CREDITS.md](../CREDITS.md). Retain the approved vertical click corrections for copy and no-drop. Run `python3 tools/adwaita_quality.py --check` to verify every shipped file, the notice, credit, frame data and recorded views.
