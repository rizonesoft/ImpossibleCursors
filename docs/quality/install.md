# How long is the way from choosing a set to seeing it?

Counted and measured on 2026-12-26. A person's own time was not measured, only what they do and what the computer needs.

| Way | What a person does | What the computer needs |
| --- | --- | --- |
| Impossible Cursors in GNOME or Plasma | 3: press the copy button, open a terminal, paste with Enter | 1.1 to 2.0 seconds |
| Impossible Cursors in Windows | 5: press "For Windows", extract, open the folder, double-click Install, press Enter | not measured |
| Plasma 6, "Install from File..." | 7: download, System Settings, the page, the button, the file, the theme, Apply | not measured |
| Windows 11 by `install.inf` | 7: download, extract, "Show more options", Install, `main.cpl`, the scheme, Apply | not measured |

- The time is that of the command of the website for Desktop, three times one after the other in a clean Fedora 43 with GNOME, from the live website: 1982, 1062 and 1109 milliseconds, until the setting had the new theme.
- The steps of Plasma are those of [KDE's own guide](https://docs.kde.org/stable_kf6/en/plasma-workspace/kcontrol/cursortheme/index.html), read on the same day. They were counted and not carried out.
- To do it again: run the command of <https://cursors.impossibleos.co/#install> with `time` in front of `sh` on a machine that has no set.
