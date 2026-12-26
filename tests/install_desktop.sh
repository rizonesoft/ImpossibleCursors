#!/bin/bash
# In a container of tests/desktops/: a running desktop opens the files of a set after its installation, and those of the theme before after its removal.
#   tests/install_desktop.sh <gnome|plasma> <folder with extracted themes> <build of the website>
set -euo pipefail
here=$(dirname "$(realpath "$0")"); desk=$1
if [ -z "${DBUS_SESSION_BUS_ADDRESS:-}" ]; then exec dbus-run-session bash "$0" "$@" 2> /dev/null; fi
export HOME=/root REAL_HOME=/root XDG_RUNTIME_DIR=/tmp/run THIRD_THEME=Third; mkdir -p -m 700 /tmp/run
# A theme of the desktop's own that is chosen before, and the one that it has when nothing was chosen.
case $desk in gnome) export OTHER_THEME=Adwaita OWN=Adwaita ;; plasma) export OTHER_THEME=Breeze_Light OWN=breeze_cursors ;; esac
mkdir -p ~/.local/share/icons; cp -r /usr/share/icons/$OTHER_THEME ~/.local/share/icons/Third
if [ "$desk" = gnome ]; then
  mkdir -p /run/dbus; dbus-daemon --system --fork; python3 -m dbusmock --system --template logind > /dev/null & sleep 1
fi
# What the desktop opened of a theme since the last look. GNOME reads a theme when it starts without a screen, as after signing in.
start() {
  : > /tmp/opened
  case $desk in
    gnome) strace -f -qq -e trace=openat -e signal=none -o /tmp/opened gnome-shell --headless --virtual-monitor 1024x768 --wayland --no-x11 > /dev/null 2>&1 & ;;
    plasma) strace -f -qq -e trace=openat -e signal=none -o /tmp/opened kwin_wayland --virtual --width 1024 --height 768 --socket wayland-9 > /dev/null 2>&1 & ;;
  esac
}
shown() {
  local want=$1 i
  if [ "$1" = back ]; then
    want=$OTHER_THEME
    if [ "$desk" = plasma ] && [ -z "$(kreadconfig6 --file kcminputrc --group Mouse --key cursorTheme)" ]; then want=$OWN; fi
  fi
  if [ "$desk" = gnome ]; then pkill -x gnome-shell || true; while pgrep -x gnome-shell > /dev/null; do sleep .2; done; start; fi
  for ((i = 0; i < 150; i++)); do
    if grep -aE "/$want/cursors(_scalable)?/" /tmp/opened | grep -qavF ' = -1 '; then : > /tmp/opened; return; fi
    sleep .2
  done
  echo "WRONG: the desktop does not open the files of $want" >&2; tail -3 /tmp/opened >&2; return 1
}
export -f shown start; export desk SHOWN=shown
if [ "$desk" = plasma ]; then export WAYLAND_DISPLAY=wayland-9; start; for i in $(seq 150); do [ ! -S /tmp/run/wayland-9 ] || break; sleep .2; done; sleep 1; fi
bash "$here/install_linux.sh" "$2" "$3" "$desk" > /tmp/result 2>&1 || { grep . /tmp/result | tail -8; exit 1; }
tail -1 /tmp/result
