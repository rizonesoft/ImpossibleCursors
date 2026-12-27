# How long is the way from choosing a set to seeing it?

Counted and measured on 2026-12-26 and 27. A person's own time was not measured, only what they do and what the computer needs.

| Way | What a person does | What the computer needs |
| --- | --- | --- |
| Impossible Cursors in GNOME or Plasma | 3: press the copy button, open a terminal, paste with Enter | GNOME 1.1 to 2.0 seconds, Plasma 1.6 to 3.3 seconds |
| Impossible Cursors in Windows | 5: press "For Windows", extract, open the folder, double-click Install, press Enter | not measured |
| Plasma 6, "Install from File…", with the mouse | 9 clicks: "For Linux", "Colors & Themes", "Pointers", "Install from File…", the folder, the file, "Open", the set, "Apply" | 8.8 to 9.2 seconds, with a program as the hand |
| Windows 11 by `install.inf` | 7: download, extract, "Show more options", Install, `main.cpl`, the scheme, Apply | not measured |

- The time is that of the command of the website for Desktop, three times one after the other in a clean Fedora 43 with GNOME, from the live website: 1982, 1062 and 1109 milliseconds, until the setting had the new theme.
- The two times of Plasma are from 2026-12-27. They were taken in turn, three times each, each in a new container of Fedora 43 with Plasma 6.7.6, on the same computer, for Desktop from the live website: 9183, 8791 and 8759 milliseconds with the mouse, 3326, 1853 and 1596 for our command. Both begin with System Settings open and nothing fetched, and both end when the screen shows the arrow of the set. The mouse is moved by a program that rests a third of a second after each click, so a person needs longer. For the command the time of opening a terminal and pasting is not in it.
- What remains: the way with the mouse has six clicks more than the command has steps. It needs no terminal, and it shows the set before it is chosen. The command is quicker, and it remembers what was chosen before.
- To do it again: run the command of <https://cursors.impossibleos.co/#install> with `time` in front of `sh` on a machine that has no set. For Plasma, `tests/desktops/plasma_mouse.py` has the cases `clock-mouse` and `clock-command`, and `tests/install_linux_all.sh` shows how its container is started.
