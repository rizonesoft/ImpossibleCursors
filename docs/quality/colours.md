# Colours and the bold edge

Windows 11, Mac and Desktop in yellow, black, white, green, pink and orange, each plain and with the bold edge. A coloured set is put together by `site/make.js` from the parts that `tools/colours.py` makes, so what was looked at here are the drawings rendered in each colour, and `tests/test_colours.py` holds every coloured file to them within 2 of 255 steps.

## What was looked at

On 2026-12-26: all 25 pointers of each set in each colour at 32 px (plain, as the bold edge begins at 48) and at 96 px, plain and bold, on white, black, mid grey (#808080) and a busy wallpaper of coloured shapes and lines. Desktop in white in its nine sizes from 24 to 256 px, with the arrow plain and bold, the open hand and the bold ring.

![Six pointers of each set at 96 px on a busy wallpaper, each colour plain and bold](colours-wallpaper.png)

From left to right Windows 11, Mac and Desktop; from top to bottom yellow, black, white, green, pink and orange, each plain and then bold.

| Part | Verdict | What was seen |
| --- | --- | --- |
| Arrow on the wallpaper | Pass | Its outline can be followed all round in every colour, plain and bold. |
| Hands of Mac | Pass | White with a black edge in the original, against black arrows. In a colour they are filled like the arrow. |
| Red, green and blue badges | Pass | They keep their colours, because these are signs. The bold edge goes around them. |
| Ring of Windows 11 | Pass | It stays blue: it is a sign of its own, and it is seen on all four grounds. |
| Wheel of Mac | Pass | It keeps its six colours. Its thin ring takes the colour of the edge. |
| Ring of Desktop | Pass | It is filled like the arrow, and the arc that turns has the colour of the edge. |
| Sign "not allowed" of Windows 11 | Pass | Red as before. Its border takes the colour of the edge, black for five of the six. |
| Question mark, bold | Pass | Its open end grew too late in the first try, was seen by the test and is drawn all round now. |
| Black on black, white on white | Pass | The edge alone is seen there, and the shape can still be read. |

## What is measured

- The fill and the edge of a colour have at least 3 to 1 beside each other, and on every grey from black to white one of the two has 3 to 1 with it. `python3 tools/check.py` refuses a colour without that.
- In the finished pictures of every pointer, colour and size on white, black and mid grey, a line of pixels as long as half the picture has 3 to 1 with its ground. At 24 px it is 2 to 1, and so it is for the wheel of Mac at 32: a line there is thinner than a pixel and mixes with what is behind it.
- The bold edge is one of 32 units wider from 48 px on, nothing is cut off, and the point that clicks stays on the tip.
