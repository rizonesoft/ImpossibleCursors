"""Does in a running Plasma what docs/use.md tells a person to do with the mouse, and looks at the pointer that the screen shows.

    plasma_mouse.py <case> <docs/use.md> <folder with the archives> <folder for pictures>

Each click is one of a mouse, on the word that the guide names and where the screen has it. Nothing is asked of Plasma by another way.
"""
import ctypes
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import pyatspi

CASE, GUIDE, SETS, OUT = sys.argv[1], *map(Path, sys.argv[2:])
HOME = Path.home()
ICONS, LOADS = HOME / '.icons', HOME / 'Downloads'
WIDE, HIGH = 1024, 768
PLAIN, COLOURED = ('desktop-linux.tar.gz', 'Impossible-Desktop', 'Impossible Desktop'), ('mac-7a2be2-ffffff-2-linux.tar.gz', 'Impossible-Mac-7A2BE2-FFFFFF-2', 'Impossible Mac 7A2BE2 FFFFFF 2')


def run(*words):
    return subprocess.run(words, capture_output=True, text=True, timeout=30).stdout.strip()


def guide():
    """The words in bold of the guide: those of the way there, and those of the way back."""
    text = GUIDE.read_text().split('## How do I install a set in Plasma with the mouse?\n')[1].split('\n## ')[0]
    steps, back = text.split('\nTo go back, ')
    return re.findall(r'\*\*(.+?)\*\*', steps), re.findall(r'\*\*(.+?)\*\*', back.split('\n')[0])


# What is on the screen, as a screen reader hears it.

def every(node=None, depth=0):
    if node is None:
        desktop = pyatspi.Registry.getDesktop(0)
        for i in range(desktop.childCount):
            if (app := desktop.getChildAtIndex(i)) is not None:
                yield from every(app)
        return
    yield node
    try:
        children = [node.getChildAtIndex(i) for i in range(node.childCount)] if depth < 40 else []
    except Exception:       # a window that closes meanwhile
        return
    for child in children:
        if child is not None:
            yield from every(child, depth + 1)


def place(node):
    """(left, top, width, height) on the screen. Places count from the corner of a window, and a small one stands in the middle."""
    def box(one):
        e = one.queryComponent().getExtents(pyatspi.WINDOW_COORDS)
        return e.x, e.y, e.width, e.height
    top = node
    while top.parent is not None and top.getRoleName() not in ('dialog', 'frame'):
        top = top.parent
    x, y, width, height = box(node)
    if top.getRoleName() == 'dialog':
        _, _, wide, high = box(top)
        x, y = x + (WIDE - wide) // 2, y + (HIGH - high) // 2
    return x, y, width, height


def seen(name=None, role=None):
    for node in every():
        try:
            if (name is None or (node.name or '').strip() == name) and (role is None or node.getRoleName() == role) and node.getState().contains(pyatspi.STATE_SHOWING) and place(node)[2] > 0:
                yield node
        except Exception:
            continue


def find(name, role=None, wait=20):
    until = time.monotonic() + wait
    while time.monotonic() < until:
        if (node := next(seen(name, role), None)) is not None:
            return node
        time.sleep(.1)
    raise AssertionError(f'{name!r} is not on the screen')


def click(name, role=None):
    node = find(name, role)
    if not node.getState().contains(pyatspi.STATE_ENABLED):
        time.sleep(.5)
    x, y, width, height = place(find(name, role))
    run('xdotool', 'mousemove', str(x + width // 2), str(y + height // 2), 'sleep', '0.15', 'click', '1')
    time.sleep(.3)


def says(text, wait=10):
    until = time.monotonic() + wait
    while time.monotonic() < until:
        if any(text in (n.name or '') for n in seen()):
            return True
        time.sleep(.1)
    return False


# The pointer that the screen shows, and the files of a set.

class Shown(ctypes.Structure):
    _fields_ = [('x', ctypes.c_short), ('y', ctypes.c_short), ('width', ctypes.c_ushort), ('height', ctypes.c_ushort), ('left', ctypes.c_ushort), ('top', ctypes.c_ushort),
                ('serial', ctypes.c_ulong), ('pixels', ctypes.POINTER(ctypes.c_ulong)), ('atom', ctypes.c_ulong), ('name', ctypes.c_char_p)]


X11, FIXES = ctypes.CDLL('libX11.so.6'), ctypes.CDLL('libXfixes.so.3')
X11.XOpenDisplay.restype, FIXES.XFixesGetCursorImage.restype = ctypes.c_void_p, ctypes.POINTER(Shown)
SCREEN = ctypes.c_void_p(X11.XOpenDisplay(b':1'))
FIXES.XFixesQueryExtension(SCREEN, ctypes.byref(ctypes.c_int()), ctypes.byref(ctypes.c_int()))


def around(width, left, top, pixels):
    """The pixels that are not clear, each by how far it is from the point that clicks."""
    return sorted((i % width - left, i // width - top, p & 0xffffffff) for i, p in enumerate(pixels) if p >> 24 & 255)


def pictures(file):
    data = file.read_bytes()
    for n in range(struct.unpack_from('<I', data, 12)[0]):
        kind, _, at = struct.unpack_from('<3I', data, 16 + 12 * n)
        if kind == 0xfffd0002:
            width, height, left, top = struct.unpack_from('<4I', data, at + 16)
            yield around(width, left, top, struct.unpack_from(f'<{width * height}I', data, at + 36))


def shown():
    image = FIXES.XFixesGetCursorImage(SCREEN).contents
    return around(image.width, image.left, image.top, image.pixels[:image.width * image.height])


def wears(folder, wait=5):
    """Over an empty place of the page the screen shows the arrow of the set in FOLDER, pixel by pixel."""
    run('xdotool', 'mousemove', '640', '600')
    until, arrow = time.monotonic() + wait, folder / 'cursors/default'
    wanted = list(pictures(arrow)) if arrow.exists() else []
    while time.monotonic() < until:
        if shown() in wanted:
            return True
        time.sleep(.05)
    return False


def look():
    """What the screen shows over the same empty place, once it stands still."""
    run('xdotool', 'mousemove', '640', '600')
    time.sleep(.6)
    return shown()


def theme():
    return run('kreadconfig6', '--file', 'kcminputrc', '--group', 'Mouse', '--key', 'cursorTheme')


def files(folder):
    return {str(p.relative_to(folder)): str(p.readlink()) if p.is_symlink() else p.read_bytes() for p in sorted(folder.rglob('*')) if p.is_symlink() or p.is_file()}


def packed(file):
    with tarfile.open(file) as pack:
        return {m.name.partition('/')[2]: m.linkname if m.issym() else pack.extractfile(m).read() for m in pack if not m.isdir()}


# The session and the way of the guide.

session = []


def start():
    log = Path('/tmp/session.log').open('a')
    session.append(subprocess.Popen(['kwin_wayland', '--x11-display', ':1', '--width', str(WIDE), '--height', str(HIGH), '--socket', 'wayland-9'], stdout=log, stderr=log))
    until = time.monotonic() + 30
    while not Path('/tmp/run/wayland-9').exists():
        assert time.monotonic() < until, 'KWin does not start'
        time.sleep(.1)
    time.sleep(1)
    screen = {k: v for k, v in os.environ.items() if k != 'DISPLAY'} | {'WAYLAND_DISPLAY': 'wayland-9', 'QT_QPA_PLATFORM': 'wayland'}
    session.append(subprocess.Popen(['systemsettings'], env=screen, stdout=log, stderr=log))
    find('Colors & Themes')


def stop():
    for one in reversed(session):
        one.terminate()
        one.wait(20)
    session.clear()


def check(what, right):
    print('ok   ' if right else 'WRONG', what, flush=True)
    if not right:
        print(f'theme {theme()!r}, sets {sorted(p.name for p in ICONS.glob("*"))}, on the screen {[n.name for n in seen() if n.name]}')
        raise SystemExit(1)


THERE, BACK = guide()
PAGE, OPEN, APPLY = THERE[:2], THERE[2:4], THERE[4]
STANDARD, _, BIN, _ = BACK


def page():
    for word in PAGE:
        click(word)
    find(OPEN[0])


def choose(file, end=OPEN[1]):
    click(OPEN[0])
    click('Downloads', 'list item')
    click(file)
    click(end, 'button')


def fetched(kind):
    """The archive as the website gives it, in the folder for downloads."""
    file, = SETS.glob(kind[0])
    shutil.copy(file, LOADS)
    return file.name, ICONS / kind[1], kind[2]


def way(kind, before, apply=True):
    """There and back: BEFORE is the title and the name of the theme that the person had chosen, or None."""
    file, folder, title = fetched(kind)
    start(); page()
    old = before or (STANDARD, 'breeze_cursors')
    click(old[0], 'list item'); click(APPLY); time.sleep(1)
    check(f'{old[0]} is chosen first', theme() == old[1])
    first = look()
    if not before:       # whoever never chose one has no setting, and a container without the settings of a distribution then shows another arrow
        stop(); (HOME / '.config/kcminputrc').unlink(); start(); page()
    others = files(ICONS)
    choose(file)
    check('Plasma says that it is installed', says('Theme installed successfully.'))
    check('the files are those of the archive', files(folder) == packed(LOADS / file))
    click(title, 'list item')
    check('without Apply nothing changes', theme() == (before[1] if before else '') and not wears(folder, 1))
    if apply:
        click(APPLY)
    check('the screen shows the arrow of the set', wears(folder))
    check('the setting has the set', theme() == folder.name)
    run('import', '-window', 'root', str(OUT / f'{CASE}.png'))
    stop(); start()
    check('a new session shows it too', wears(folder) and theme() == folder.name)
    page()
    with (folder / 'index.theme').open('a') as own:       # what lies there is not what comes, so the two answers can be told apart
        own.write('# changed by hand\n')
    changed = files(folder)
    choose(file); click('Cancel', 'button')
    check('a second time and Cancel leaves it as it is', files(folder) == changed and wears(folder))
    choose(file); click('Overwrite', 'button'); time.sleep(2)
    check('a second time and Overwrite puts the files of the archive there', files(folder) == packed(LOADS / file))
    click(old[0], 'list item'); click(APPLY); time.sleep(1)
    check(f'{old[0]} is chosen again, and the screen shows what it showed before', theme() == old[1] and look() == first)
    x, y, width, height = place(find(title, 'list item'))
    run('xdotool', 'mousemove', str(x + width // 2), str(y + height // 2)); time.sleep(.5)
    bins = [n for n in seen(BIN, 'button') if x <= place(n)[0] < x + width and y <= place(n)[1] < y + height]
    check('our set has the bin', len(bins) == 1)
    x, y, width, height = place(bins[0])
    run('xdotool', 'mousemove', str(x + width // 2), str(y + height // 2), 'sleep', '0.15', 'click', '1'); time.sleep(.3)
    click(APPLY); time.sleep(2)
    check('the set is gone and the others are as before', not folder.exists() and files(ICONS) == others)
    stop(); start()
    check(f'a new session has {old[0]}, on the screen too', theme() == old[1] and look() == first)


def failure(kind):
    """What goes wrong leaves the pointer that was there, and says what the guide tells."""
    file, folder, title = fetched(kind)
    if CASE == 'broken':
        data = (LOADS / file).read_bytes()
        (LOADS / file).write_bytes(data[:len(data) // 2])
    start(); page()
    old = look()
    if CASE == 'cancel':
        choose(file, 'Cancel')
        check('nothing is installed', not folder.exists())
    elif CASE == 'broken':
        choose(file)
        check('Plasma names the broken download', says('The file is not a valid icon theme archive.') and not folder.exists())
    elif CASE == 'full':
        choose(file)
        check('Plasma says that it is installed, although the disk was full', says('Theme installed successfully.') and files(folder) != packed(LOADS / file))
        x, y, width, height = place(find(folder.name, 'list item'))
        run('xdotool', 'mousemove', str(x + width // 2), str(y + height // 2)); time.sleep(.5)
        click(BIN, 'button'); click(APPLY); time.sleep(2)
        check('the bin takes away what was installed in part', not folder.exists())
    elif CASE == 'locked':
        choose(file); find(title, 'list item')
        config = HOME / '.config'
        (config / 'kcminputrc').touch(); (config / 'kcminputrc').chmod(0o400); config.chmod(0o500)
        click(title, 'list item'); click(APPLY); time.sleep(2)
        check('Apply could not write, and the setting is as before', theme() == '' and not wears(folder, 1))
        config.chmod(0o700); (config / 'kcminputrc').chmod(0o600)
    check('the pointer is the one from before', theme() == '')
    check('and the screen shows it', look() == old)


def clock():
    """For docs/quality/install.md, and in no test: how long from the first click until the screen shows the pointer, for a hand that never waits.
    Both ways begin with System Settings open and nothing fetched, and end with the same look at the screen."""
    _, name, title = PLAIN
    folder = (ICONS if CASE == 'clock-mouse' else HOME / '.local/share/icons') / name
    start()
    begun = time.monotonic()
    if CASE == 'clock-mouse':
        subprocess.run(['curl', '-fsSLo', LOADS / PLAIN[0], f'https://cursors.impossibleos.co/download/{PLAIN[0]}'], check=True)
        page(); choose(PLAIN[0]); click(title, 'list item'); click(APPLY)
    else:
        line = re.search(r"^sh -c '.*' desktop$", GUIDE.read_text(), re.M)[0]
        subprocess.run(['sh', '-c', line], check=True, env=os.environ | {'WAYLAND_DISPLAY': 'wayland-9'}, stdin=subprocess.DEVNULL)
    check('the screen shows the arrow of the set', wears(folder, 20))
    print(f'{CASE}: {round((time.monotonic() - begun) * 1000)} milliseconds')


try:
    if CASE == 'plain':
        way(PLAIN, None)
    elif CASE == 'coloured':
        # Another colour of the same set and something of the person's own lie there already.
        for name in ('Impossible-Mac', 'mine'):
            (ICONS / name).mkdir(parents=True)
            (ICONS / name / 'index.theme').write_text('[Icon Theme]\nName=Mine\n')
        way(COLOURED, ('Breeze Light', 'Breeze_Light'))
    elif CASE == 'unapplied':
        way(PLAIN, None, apply=False)
    elif CASE.startswith('clock-'):
        clock()
    else:
        failure(PLAIN)
    print('all right')
except AssertionError as error:
    print('WRONG', error, [n.name for n in seen() if n.name])
    raise SystemExit(1) from None
finally:
    run('import', '-window', 'root', str(OUT / f'{CASE}-end.png'))
    stop()
