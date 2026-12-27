# How a pointer is drawn

[The working file](cursors.md) holds the commands, the exact limits and the release rules. This page says what they are for.

## What is the grid?

A pointer of our own is drawn on 32 by 32 as an SVG file and rendered at 24, 32, 40, 48, 64, 96, 128, 192 and 256 pixels. [`catalogue.json`](../catalogue.json) names the sizes of each set. A pointer that moves has 24 drawings of 30 milliseconds.

## What is the point that clicks?

One pixel of a pointer is where the click goes: the tip of the arrow, the end of the finger, the middle of the cross. It is written down in the drawing's grid and worked out for each size. A test reads it back from every file. One pixel beside it is a fault, because people feel it.

## What does a test measure?

- **It can be seen.** Every picture is looked at on white, black, light grey and dark grey, at every size.
- **It is the same everywhere.** The Windows, Linux and PNG files are read back and compared pixel by pixel.
- **It stands still.** While a pointer moves, the point that clicks does not.
- **The dot leaves its neighbours free.** Its middle is one pixel of the 32 that a drawing is wide. A picture of 64 px is for a screen at 200 percent, where a pixel of a program is two wide, and so is the middle. Nothing lies over what is beside it. Who sets a larger pointer on a screen at 100 percent gets a larger middle too, so that it can be seen.
- **It has all its names.** Programs ask for a pointer under 59 names, and each leads to one of the 25 drawings. Nine more names lead to the seven pointers for drawing.
- **It installs.** GitHub installs and removes each set on clean machines with Windows, GNOME and Plasma and checks every file and setting.

## Which pointers do drawing programs need?

The Windows 11, the Mac and the Desktop set have seven: a pencil, a brush, an eraser, a bucket, a colour picker, a rotating arrow and a dot. The list says who needs which, so that no pointer is drawn without a use. Impossible OS answered on 26 December 2026. The other three programs are not built yet, so their lines are read from their plans on the same day, and nobody there has confirmed them.

| Program | Where it is from | What it needs |
| --- | --- | --- |
| Impossible OS | Its own answer | Pen, eraser, colour picker, a rotating arrow and a precise dot. No bucket and no hand with a note. |
| Paint | Its plan, tools and selection | Pencil, brush, eraser, bucket for the fill, colour picker, a rotating arrow, and the crosshair that is here already |
| Icon Editor | Its plan, canvas and hot spot | Pencil, bucket for the fill and a precise dot for the point that clicks |
| Imprint | Its plan | Nothing of its own: it writes images to devices and draws nothing |

## How do I propose a change?

[Open an issue](https://github.com/rizonesoft/ImpossibleCursors/issues) with the name of the pointer, the set, the size and a picture of the fault. The Linux set is the GNOME Project's: a wish for another shape there belongs to them.
