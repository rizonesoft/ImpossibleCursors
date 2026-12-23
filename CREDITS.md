# Credits

The art in `cursors/windows-11/` and `cursors/mac/` is original Impossible OS artwork under GPL-3.0-only ([LICENSE](LICENSE)). Third-party art is listed here with its licence.

| What | Where | From | Licence |
| --- | --- | --- | --- |
| Adwaita cursor theme | `cursors/` | GNOME [adwaita-icon-theme](https://gitlab.gnome.org/GNOME/adwaita-icon-theme), by the GNOME Project (<http://www.gnome.org>) | LGPL-3.0 or CC BY-SA 3.0 US, see [cursors/COPYING](cursors/COPYING) |
| Inter Bold digit outlines (the launcher icons' number pill) | `scripts/campaign-icon.py` | [Inter](https://github.com/rsms/inter), Copyright 2020 The Inter Project Authors, by way of Impossible OS's `resources/fonts/` | SIL OFL 1.1, see [scripts/licenses/LICENSE-Inter](scripts/licenses/LICENSE-Inter) |

Impossible Brand, where these files came from, adjusted only the vertical click coordinates in Adwaita `copy` and `no-drop`. The upstream image pixels and licence notice are unchanged.

The cursors arrived in Impossible OS at commit `bc842e37a`; `cursors/COPYING` is upstream's notice, copied verbatim, and travels with every copy of the cursors. The [Linux Windows export](cursors/linux/windows/) converts those Xcursors to CUR and ANI. Its installer copies the notice and GNOME credit alongside the cursors.

The agent kits (`.agents/`, `.claude/`, `.codex/`, `.conclave/`, `scripts/` and the `docs/` files listed in `.conclave/kits.json`) come from the operator's own Conclave-SDK and are not art.

The SVG profile validator in `tools/svg_profile.py` adapts the GPL-3.0-only validator in Impossible OS `scripts/brand_contract.py` at `67eaf06b1b26b04e6faf1709c635d92136beafea`.
