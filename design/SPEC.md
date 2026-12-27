# What the page and the pointers have to be

## The page

| Part | What it does |
| --- | --- |
| Family header | The name, the links of this website, light and dark, the same on all family websites |
| Choice | Four sets and the sizes that a set has, up to 128, the most that a browser shows. A size that the next set has not becomes the nearest one. The visitor's own pointer becomes the chosen one at once, on the whole page |
| Colour | Original, and six colours for the three sets that are drawn here, yellow named as the easiest to see. The bold edge is a choice beside them and begins at 48 pixels. One press on Original leads back. The page says in words what is worn now, that the Linux set has no colours, and when a colour did not arrive, with a button to try again |
| A colour of one's own | `/make/`, reached by "Your own colour" beside the ready ones, which goes along with the set and the size. A card with a start from Original or a ready colour, fill and edge as a colour field and as six digits, three widths of the edge, "Invert what is behind it" and Undo. The line below says whether the look is easy to see on every ground, and when it is not, a button wears the nearest one that is. The whole page wears the look, as on the start page. The three sets that are drawn here are offered, one card takes the chosen one, and one sentence says that the Linux set keeps its look. Inverted, the page keeps the pointer that a browser can draw, the desktop and the tiles show the inverted one, and only the button for Windows is on |
| Desktop | A letter to drag, two folders and a bin that refuses, a window that moves and resizes, words, a table and fields: each of the 25 pointers that every set has gets a reason to appear |
| The word below | Names the pointer that shows now and says what it means |
| Sheet | White paper in light and dark, seven tools with their pointers, five inks and the one that was picked, Undo, Redo and Start again, which Undo takes back; on an empty sheet it forgets the steps too. A letter takes each tool while the sheet has the focus, and stands on it; held while the tool works, it only lends it. A thin ring shows how wide the brush and the eraser are, white inside and dark outside, so it shows on every colour. Mouse, pen, finger and keyboard draw, and a finger has the tip above it, with a strip below the sheet to start in for the lowest lines. What is drawn stays on the page. The Linux set draws with its crosshair, and one sentence at the sheet says why. The frame and the ring of the focus lie outside of the paper, so every pixel of it can be seen |
| All pointers | In seven groups, at the chosen size, on four grounds; the busy ones move. The group for drawing is there for the three sets that have it |
| Take a set | Windows, Linux and pictures for each set, each with its licence. In a colour the buttons make the archive in the browser: they say so, take no second press, and a new choice drops what was asked for. What was made is shown with its name, its size and its SHA-256. The Linux set stays as it is and says so |
| The way to install | Below the sets, for Windows and for Linux side by side: two steps or one command, and the way back. The command names the set that is worn, has a button to copy it that says so, and stands there without scripts too. In a colour it says that such a set is downloaded and has the script inside |
| Page of a pointer | The original look, and it says so. All four sets on light and dark, and for a pointer that draws the three that have it, with one sentence that leads from Linux to the crosshair. The pixels with the point that clicks, 192 and 256 at their real size behind one press each and named as pictures, because no browser takes a pointer that large, all files (a moving one moves, its drawings come together) with the point of each size, the line of code for the 32, the licence, every name, and the names for which Adwaita has a picture of its own |
| Family footer | Every other website of the family |

| Set | Where it comes from | Licence |
| --- | --- | --- |
| Windows 11, Mac, Desktop | Drawn here | MIT |
| Linux | Adwaita of the GNOME Project, taken as it is | CC BY-SA 3.0 or LGPL 3.0 |

- The address keeps the choice: `/?set=mac&size=48&on=dark&colour=yellow&edge=bold`, to the page of a pointer and back. A colour that is not in the list is the original. `/make/?set=mac&fill=7a2be2&rim=ffffff&width=2` and `look=invert` do the same there, and what is not six digits, 0 to 2 or a word of the page counts as not said.
- On a touch screen the pointer is drawn ahead of the finger, so that people see what it does. Its point counts, not the finger, and with the finger it goes.
- On a screen with two pixels to one, the picture of twice the size is used, as the system does it, in the page too, with the point that clicks of that picture.
- Widths: 390 and 1280 pixels are drawn on purpose; everything between flows. Light and dark both. Who asks for less movement sees the busy pointers stand still.
- With the keyboard the letter, the title of the window, its links and its buttons take the focus (the text and the lines of the table do nothing, so they do not), the word below names the pointer, and a screen reader hears what a key or a click did.
- Without scripts all pointers, their pages and downloads are there, in the original look.
- Colours and type come from the site kit in `tools/common/site/`, which is a copy of the one in Impossible Icons.

## The pointers

[How a pointer is drawn](../docs/drawing.md) says what they have to pass, and [the working file](../docs/cursors.md) holds the limits. A pointer is ready when it says what it means at 24 pixels, on every ground, and its point that clicks is where the eye expects it.
