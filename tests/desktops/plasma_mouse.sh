#!/bin/bash
# A session of Plasma on a screen of its own, for plasma_mouse.py.
if [ -z "${DBUS_SESSION_BUS_ADDRESS:-}" ]; then exec dbus-run-session bash "$0" "$@"; fi
set -euo pipefail
export XDG_RUNTIME_DIR=/tmp/run DISPLAY=:1 QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 QT_ACCESSIBILITY=1 XDG_CURRENT_DESKTOP=KDE KDE_FULL_SESSION=true KDE_SESSION_VERSION=6 XDG_SESSION_TYPE=wayland
# What Fedora sets before it starts Plasma: with it, somebody who never chose a pointer has the standard one of the distribution.
set +u; . /etc/xdg/plasma-workspace/env/env.sh; set -u
mkdir -m 700 "$XDG_RUNTIME_DIR"; mkdir -p ~/Downloads ~/.config
# Every window fills the screen, so that its places are those of the screen.
printf '[1]\nDescription=all\nmaximizehoriz=true\nmaximizehorizrule=3\nmaximizevert=true\nmaximizevertrule=3\nnoborder=true\nnoborderrule=2\nwmclassmatch=0\n[General]\ncount=1\nrules=1\n' > ~/.config/kwinrulesrc
Xvfb :1 -screen 0 1024x768x24 > /dev/null 2>&1 &
/usr/libexec/at-spi-bus-launcher --launch-immediately --a11y=1 > /dev/null 2>&1 &
for _ in $(seq 50); do [ ! -S /tmp/.X11-unix/X1 ] || break; sleep .1; done
exec python3 "$(dirname "$0")/plasma_mouse.py" "$@"
