# Install and use the pointers

Choose a set on [the website](https://cursors.impossibleos.co/) and try it before you take it. Every set can be removed again.

| Set | In the name of the download | Scheme in Windows | Theme in Linux |
| --- | --- | --- | --- |
| Windows 11 | `windows-11` | Impossible windows-11 | `Impossible-Windows-11` |
| Mac | `mac` | Impossible mac | `Impossible-Mac` |
| Desktop | `desktop` | Impossible desktop | `Impossible-Desktop` |
| Linux | `linux` | Impossible linux | `Impossible-Linux` |

## How do I install a set in Windows?

1. Download "For Windows" of the set, right-click the file and choose "Extract All".
2. Open the folder and double-click `Install`. Windows may say that it does not know the publisher: choose "More info" and "Run anyway", or "Run".
3. It names the pointers you have now and the ones that come. Press Enter.

Windows uses the set at once. You need no administrator, and nobody else on the computer gets other pointers.

To go back, open "Settings", "Apps", "Installed apps" and remove the set there, or double-click `Remove` in the folder. You get the pointers that you had before. If you changed a single pointer since then, that one stays as you chose it.

For a larger pointer open "Settings", "Accessibility", "Mouse pointer and touch" and move the slider for the size. Each step from 32 to 256 pixels is drawn, except the largest ones of the pointers that move: the page of a pointer names those.

## How do I install a set in Linux?

In GNOME or KDE Plasma, paste this into a terminal. For Plasma there is also [a way with the mouse alone](#how-do-i-install-a-set-in-plasma-with-the-mouse).

```
sh -c 's=$(curl -fL https://cursors.impossibleos.co/install.sh) && sh -c "$s$(printf "\nexit 1")" - $0 || exit 1' desktop
```

It fetches Desktop, compares it with its checksum, puts it into `~/.local/share/icons` and selects it. For another set write `windows-11`, `mac` or `linux` in the place of the last word. It needs no `sudo`. Some programs notice the new pointers only after you sign in again.

To go back to the theme that you had before:

```
sh ~/.local/share/icons/Impossible-Desktop/install.sh --remove
```

This needs no network, because each set has the script inside. The table below has the name of the folder of each set.

Did you download "For Linux" yourself? Extract it and start the script inside:

```
tar xzf impossible-cursors-*-desktop-linux.tar.gz && sh Impossible-Desktop/install.sh
```

## How do I install a set in Plasma with the mouse?

1. Download "For Linux" and leave the file as it is: Plasma extracts it.
2. Open System Settings and go to **Colors & Themes**, then **Pointers**. Older versions call this page "Cursors".
3. Press **Install from File…**, choose the file and press **Open**.
4. Remember which set you have now: you need its name to go back. Then choose the new set and press **Apply**.

To go back, choose the set that you had before, **Breeze Dark** if you never changed it, and press **Apply**. Then move over our set, press the bin **Remove pointer theme** and press **Apply** again. Your other sets stay as they are.

What if something goes wrong?

- "The file is not a valid icon theme archive": the download was cut off. Fetch it again.
- Plasma asks whether to overwrite a theme: you have this set already. "Cancel" leaves it as it is, and "Overwrite" puts the new version in its place.
- The new set has no pictures, although Plasma says "Theme installed successfully": the disk was full. Make room, remove the set with the bin and install it again.
- The pointer does not change after **Apply**: Plasma could not write its settings, and it does not say so. The pointer that you had stays. Look at who owns the file `~/.config/kcminputrc`.

## What does the installer change?

It copies the set into a folder of its own and selects it. Before that it writes down what you had, and that comes back when you remove the set. It never replaces or deletes a file that it did not put there: it names the file and stops. If the power fails in the middle, start the same command again.

| What | Windows | Linux |
| --- | --- | --- |
| The set | `%LOCALAPPDATA%\Impossible Cursors` | `~/.local/share/icons` |
| What you had before | `before.json` in the same folder | `~/.local/state/impossible-cursors/before` |
| What it sets | your pointers and a scheme, for you alone | the theme of the pointer of your desktop |

## How do I install a set for everybody on a Windows computer?

An administrator can copy a set into the folder of Windows: right-click `install.inf` and choose "Install". Windows 11 shows it under "Show more options". Then each person opens "Mouse Properties" (press Start and type `main.cpl`), goes to "Pointers", chooses the scheme that the table names and presses "Apply". To go back, choose "Windows Default (system scheme)" in the same place and press "Apply".

## How do I do it by hand in Linux?

On another desktop than GNOME and Plasma, or without the script, put the theme into its place and choose it:

```
mkdir -p ~/.local/share/icons
tar xzf impossible-cursors-*-desktop-linux.tar.gz -C ~/.local/share/icons
gsettings set org.gnome.desktop.interface cursor-theme Impossible-Desktop
```

The last line is for GNOME. In KDE Plasma write this in its place:

```
plasma-apply-cursortheme Impossible-Desktop
```

Other desktops have their own place for the theme of the pointer. For another set put its two names from the table in the place of `desktop` and `Impossible-Desktop`.

## How do I get a set in another colour?

Choose a colour on [the website](https://cursors.impossibleos.co/?colour=yellow), and a bold edge if you want one. The buttons under "Take a set" then make the set in that colour, in your browser. Nothing is sent anywhere. It takes some seconds.

Windows 11, Mac and Desktop have colours, and the Linux set has none. Install a coloured set like any other. It stands beside the original and can be removed without it, because its names have the colour in them:

| What you took | Scheme in Windows | Theme in Linux |
| --- | --- | --- |
| Mac in yellow | Impossible mac yellow | `Impossible-Mac-Yellow` |
| Mac in yellow, bold | Impossible mac yellow bold | `Impossible-Mac-Yellow-Bold` |

The bold edge begins at 48 pixels. Below that the pointer has no room for it and stays as it is. The page shows the SHA-256 of what it made. It is not in `SHA256SUMS`, because every browser packs a file a little differently.

## How do I get a pointer in my own colour?

Open [the maker](https://cursors.impossibleos.co/make/). Choose the fill, the edge and one of three widths, or type the six digits of a colour. Your own pointer becomes it at once, and the page tells you when a choice is hard to see on some grounds and offers the nearest one that is not. Then take the set for Windows, for Linux or as pictures. The address of the page keeps your choice, so you can send it to somebody.

Such a set has its colours and its width in its names, so two of them can stand beside each other:

| What you took | Scheme in Windows | Theme in Linux |
| --- | --- | --- |
| Mac, fill #7A2BE2, extra bold edge #FFFFFF | Impossible mac 7a2be2 ffffff 2 | `Impossible-Mac-7A2BE2-FFFFFF-2` |
| Mac, inverted | Impossible mac inverted 0 | none |

"Invert what is behind it" is for Windows. The pointer has no colour of its own: it is dark on light and light on dark. Its edges are hard, because Windows draws it with one bit for each pixel, and on a middle grey it nearly disappears. Linux has no such pointer.

## How do I check a download?

`SHA256SUMS`, beside the downloads and in every release, holds the checksum of each archive. Put it into the folder of your download. On Linux:

```
sha256sum --check --ignore-missing SHA256SUMS
```

On a Mac:

```
shasum -a 256 --check --ignore-missing SHA256SUMS
```

In Windows, PowerShell writes the name of each download and True when it is the right one:

```
Get-ChildItem impossible-cursors-* -File | ForEach-Object {
  "$($_.Name) $((Get-Content SHA256SUMS) -contains "$((Get-FileHash $_).Hash.ToLower())  $($_.Name)")"
}
```

If one does not fit, download it again.

## Can I install them on a Mac?

No. macOS shows its own pointers everywhere and lets you change only their size and colours. The pointers of a program or a website are their own choice, so there you can use them.

## How do I use one on a website?

Every pointer has a page with the line to copy. The two numbers are the point that clicks in the picture of 32 pixels; every other size has its own, and the page shows it beside the size:

```css
.map { cursor: url(crosshair-32.png) 16 16, crosshair; }
```

This is the crosshair of the Windows 11, the Mac and the Desktop set. The word at the end is what the browser shows when it cannot load the picture. Browsers refuse a picture larger than 128 pixels, and some show one larger than 32 only inside the page.

For a sharp pointer on every screen give two pictures. The browser counts the point in pixels of the page, so it is half of the one of the 64:

```css
.map { cursor: image-set(url(crosshair-32.png) 1x, url(crosshair-64.png) 2x) 16 16, crosshair; }
```

## How do I use one in a program?

Windows programs load the CUR or ANI file. One of the Windows 11, the Mac or the Desktop set holds 24, 32, 40, 48, 64, 96, 128, 192 and 256 pixels, one of the Linux set 24, 32, 48, 64 and 96. Windows has a drawn size for 100, 125, 150, 200 and 300 percent. The three sets also hold the steps between, 80, 112, 144, 160, 176, 208, 224 and 240, for everybody who moves the size slider. In busy and working some of the largest are left out, because Windows loads no more in one file, and there it scales the nearest one. In the files of these three sets every picture is a PNG, which Windows reads since Vista. The archive "Pictures" holds PNG files and `hotspots.json` with the point that clicks for every size.

Do not work the point out by scaling: it is chosen for each size.

## What about the pointers for drawing?

The Windows 11, the Mac and the Desktop set have seven for programs that draw: `pencil`, `brush`, `eraser`, `fill`, `color-picker`, `rotate` and `dot`. No system knows these names, and the Linux set does not have them. So always name the crosshair as the second choice.

On a website it is the word at the end:

```css
.paper { cursor: url(pencil-32.png) 2 22, crosshair; }
```

In a Linux program ask the theme for one name and then for the other:

```c
XcursorImages *images = XcursorLibraryLoadImages("pencil", theme, size);
if (!images) images = XcursorLibraryLoadImages("crosshair", theme, size);
```

In Windows the files lie beside the others, for example `pencil.cur`, and the program loads its file itself. When it cannot, it takes `LoadCursor(NULL, IDC_CROSS)`. Windows shows the pencil of these sets for handwriting.
