# Install and use the pointers

Choose a set on [the website](https://cursors.impossibleos.co/) and try it before you take it. Every set can be removed again.

| Set | In the name of the download | Scheme in Windows | Theme in Linux |
| --- | --- | --- | --- |
| Windows 11 | `windows-11` | Impossible windows-11 | `Impossible-Windows-11` |
| Mac | `mac` | Impossible mac | `Impossible-Mac` |
| Desktop | `desktop` | Impossible desktop | `Impossible-Desktop` |
| Linux | `linux` | Impossible linux | `Impossible-Linux` |

## How do I install a set in Windows?

1. Download "For Windows" of the set and extract the whole folder.
2. Right-click `install.inf` and choose "Install". Windows 11 shows it under "Show more options".
3. Open "Mouse Properties" (press Start and type `main.cpl`), go to "Pointers" and choose the scheme that the table names for your set.
4. Press "Apply".

To go back, choose "Windows Default" in the same place.

## How do I install a set in Linux?

This installs Desktop. For another set, put its two names from the table in the place of `desktop` and `Impossible-Desktop`.

```
mkdir -p ~/.local/share/icons
tar xzf impossible-cursors-*-desktop-linux.tar.gz -C ~/.local/share/icons
gsettings set org.gnome.desktop.interface cursor-theme Impossible-Desktop
```

The last line is for GNOME. In KDE Plasma open "System Settings", "Cursors" and choose the set. Some programs notice it only after you sign in again.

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

Windows programs load the CUR or ANI file. One of the Windows 11, the Mac or the Desktop set holds 24, 32, 40, 48, 64, 96, 128, 192 and 256 pixels, one of the Linux set 24, 32, 48, 64 and 96. Windows has a drawn size for 100, 125, 150, 200 and 300 percent. When somebody chooses a pointer between two sizes, Windows scales one of them. In the files of these three sets every picture is a PNG, which Windows reads since Vista. The archive "Pictures" holds PNG files and `hotspots.json` with the point that clicks for every size.

Do not work the point out by scaling: it is chosen for each size.
