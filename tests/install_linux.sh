#!/bin/bash
# Installs and removes packed themes as a person does, and compares every file and the setting.
#   tests/install_linux.sh <folder with extracted themes> <build of the website> [gnome|plasma]
# PART=gnome, plasma, faults, late, install, removal or web in front of it runs that part alone; without it all of them run side by side.
# With a desktop: its own tools and its running compositor. Without: small stand-ins for both, in a home of its own.
set -Eeuo pipefail
trap 'echo "WRONG: stopped at line $LINENO: $BASH_COMMAND. It said: ${said:-}" >&2' ERR
sets=$(realpath "$1") site=$(realpath "$2") real=${3:-}
if [ -z "$real" ] && [ -z "${PART:-}" ]; then     # each part has a home of its own, and they run side by side
  for part in gnome plasma faults late install removal web; do (PART=$part; export PART; exec bash "$0" "$@") & jobs="${jobs:-} $!"; done
  bad=0; for job in $jobs; do wait "$job" || bad=1; done; exit $bad
fi
guide=$(dirname "$(realpath "$0")")/../docs/use.md
part() { [ "$PART" = "$1" ]; }
work=$(mktemp -d); count=0; said=
trap 'kill ${server:-} 2> /dev/null || true; rm -rf "${work:?}"' EXIT
export HOME="$work/home" XDG_DATA_HOME="$work/data place" XDG_STATE_HOME="$work/state" XDG_CONFIG_HOME="$work/config"
[ -z "$real" ] || { unset XDG_DATA_HOME; HOME=$REAL_HOME XDG_STATE_HOME=$REAL_HOME/.local/state XDG_CONFIG_HOME=$REAL_HOME/.config; }
mkdir -p "$HOME" "$XDG_CONFIG_HOME"
icons=${XDG_DATA_HOME:-$HOME/.local/share}/icons
wrong() { echo "WRONG: $*. It said: $said" >&2; exit 1; }
is() { local what=$1; shift; "$@" || wrong "$what"; count=$((count + 1)); }
says() { [[ $said == *"$1"* ]]; }
run() { local want=$1; shift; local code=0; said=$("$@" 2>&1) || code=$?; [ "$code" = "$want" ] || wrong "$* ended with $code, not $want"; count=$((count + 1)); }
tree() { [ ! -d "$icons" ] || (cd "$icons" && find . -mindepth 1 | sort && find . -type f -exec sha256sum {} + | sort -k2); [ ! -d "$XDG_STATE_HOME/impossible-cursors" ] || find "$XDG_STATE_HOME/impossible-cursors"; }
whole() { diff -r --no-dereference "$sets/$1" "$icons/$1"; }

if [ -z "$real" ]; then
  mkdir "$work/bin"; PATH=$work/bin:$PATH
  cat > "$work/bin/gsettings" <<'F'
#!/bin/sh
held=$XDG_CONFIG_HOME/dconf/user     # as dconf: the key, and after a zero the theme
mkdir -p "$XDG_CONFIG_HOME/dconf"
case $1 in
  get) [ ! -e "$XDG_CONFIG_HOME/mute" ] || exit 1; if [ "${GSETTINGS_BACKEND:-}" != memory ] && [ -f "$held" ]; then echo "'$(tr '\0' '\n' < "$held" | sed -n 2p)'"; else echo "'Adwaita'"; fi ;;
  set) [ ! -e "$XDG_CONFIG_HOME/deaf" ] || exit 0; printf 'cursor-theme\0%s\0s' "$4" > "$held" ;;
  reset) rm -f "$held" ;;
  writable) if [ -e "$XDG_CONFIG_HOME/locked" ]; then echo false; else echo true; fi ;;
esac
F
  printf '#!/bin/sh\nsed -n s/^cursorTheme=//p "$XDG_CONFIG_HOME/kcminputrc" 2> /dev/null || true\n' > "$work/bin/kreadconfig6"
  printf '#!/bin/sh\nfor last; do :; done; if [ "$last" = --delete ]; then rm -f "$XDG_CONFIG_HOME/kcminputrc"; else echo "cursorTheme=$last" > "$XDG_CONFIG_HOME/kcminputrc"; fi\n' > "$work/bin/kwriteconfig6"
  printf '#!/bin/sh\n[ ! -e "$XDG_CONFIG_HOME/deep" ] || exit 1\ncat "$XDG_CONFIG_HOME/dconf/user" 2> /dev/null | tr "\\\\0" "\\\\n" | sed -n 2p\n' > "$work/bin/dconf"
  printf '#!/bin/sh\n[ "$XDG_CURRENT_DESKTOP" = KDE ] || exit 1\necho "cursorTheme=$1" > "$XDG_CONFIG_HOME/kcminputrc"\n' > "$work/bin/plasma-apply-cursortheme"
  printf '#!/bin/sh\n[ ! -e "$XDG_CONFIG_HOME/deep" ] || exit 1\nif [ -s "$XDG_CONFIG_HOME/dconf/user" ]; then echo chosen; else echo none; fi\n' > "$work/bin/gjs"
  chmod +x "$work/bin/"*
fi
now() { case $1 in gnome) gsettings get org.gnome.desktop.interface cursor-theme | tr -d "'" ;; plasma) kreadconfig6 --file kcminputrc --group Mouse --key cursorTheme ;; esac; }
choose() { case $1 in gnome) gsettings set org.gnome.desktop.interface cursor-theme "$2" ;; plasma) plasma-apply-cursortheme "$2" > /dev/null ;; esac; }
unset_() { case $1 in gnome) gsettings reset org.gnome.desktop.interface cursor-theme ;; plasma) kwriteconfig6 --file kcminputrc --group Mouse --key cursorTheme --delete ;; esac; }
name() { case $1 in gnome) export XDG_CURRENT_DESKTOP=ubuntu:GNOME ;; plasma) export XDG_CURRENT_DESKTOP=KDE ;; esac; }
other=${OTHER_THEME:-Other}

for desk in ${real:-gnome plasma}; do
  if [ -z "$real" ] && ! part "$desk"; then continue; fi
  name "$desk"
  for start in none other; do
    if [ $start = none ]; then unset_ "$desk"; else choose "$desk" "$other"; fi
    was=$(now "$desk"); before=$(tree)
    for one in "$sets"/*; do
      theme=$(basename "$one"); if [ $start = none ] && [ "$theme" != Impossible-Mac ]; then continue; fi
      run 0 sh "$one/install.sh"; is "$theme is not whole" whole "$theme"; is "$theme is not chosen" [ "$(now "$desk")" = "$theme" ]
      run 0 sh "$one/install.sh"; is "$theme is not whole again" whole "$theme"
      if [ -n "$real" ]; then ${SHOWN:?} "$theme"; fi
      run 0 sh "$icons/$theme/install.sh" --remove; is "$theme did not go back" [ "$(now "$desk")" = "$was" ]; is "$theme left files" [ "$(tree)" = "$before" ]
      if [ -n "$real" ]; then ${SHOWN:?} back; fi
      run 0 sh "$one/install.sh" --remove; is 'gone twice' says 'is not installed'
    done
  done
  mac=$sets/Impossible-Mac desktop=$sets/Impossible-Desktop
  for order in "$mac $desktop" "$desktop $mac"; do        # two sets, removed in both orders
    set -- $order; run 0 sh "$mac/install.sh"; run 0 sh "$desktop/install.sh"; run 0 sh "$1/install.sh" --remove; run 0 sh "$2/install.sh" --remove
    is "two sets, $1 first" [ "$(now "$desk")" = "$was" ]; is 'two sets left files' [ "$(tree)" = "$before" ]
  done
  run 0 sh "$mac/install.sh"; choose "$desk" "${THIRD_THEME:-Third}"; third=$(now "$desk")       # another theme, chosen between two of ours
  run 0 sh "$desktop/install.sh"; run 0 sh "$desktop/install.sh" --remove; is 'the theme between two of ours is lost' [ "$(now "$desk")" = "$third" ]
  run 0 sh "$mac/install.sh" --remove; is 'a set that is not used changed the setting' [ "$(now "$desk")" = "$third" ]
  choose "$desk" "$other"
done
# The lines of docs/use.md for Linux, each as a script of its own in a folder with a download. $1: the website that is asked.
written() {
  mkdir "$work/guide"; cd "$work/guide"; cp "$site/download/desktop-linux.tar.gz" impossible-cursors-9.9.9-desktop-linux.tar.gz
  python3 - "$guide" "$1" <<'P'
import re, sys
text = open(sys.argv[1], encoding="utf-8").read()
blocks = re.findall(r"^```\n(.*?)^```", text[text.index("## How do I install a set in Linux?"):text.index("## How do I get a set in another colour?")], re.M | re.S)
assert len(blocks) == 5, blocks
for n, block in enumerate(blocks): open(f"step{n}.sh", "w").write(block.replace("https://cursors.impossibleos.co", sys.argv[2]))
P
}
# By hand: three lines, and for Plasma another one in the place of the last.
by_hand() {
  if [ "$1" = plasma ]; then sed -i '$d' step3.sh; cat step4.sh >> step3.sh; fi
  run 0 sh step3.sh; is "by hand in $1: not chosen" [ "$(now "$1")" = Impossible-Desktop ]; is "by hand in $1: not whole" whole Impossible-Desktop
}
if [ -n "$real" ]; then written https://cursors.impossibleos.co; by_hand "$real"; ${SHOWN:?} Impossible-Desktop; choose "$real" "$other"; rm -r "${icons:?}/Impossible-Desktop"; cd /; fi
# The theme of the desktop itself, chosen by the person or not, with dconf, with gjs in its place, and beside the same key of another desktop.
mkdir "$work/tools"; ln -s /usr/bin/* "$work/tools/"; if [ -z "$real" ]; then ln -sf "$work/bin/"* "$work/tools/"; fi; rm -f "$work/tools/dconf"
if [ "${real:-$PART}" = gnome ]; then
  asked() { if [ -n "$(dconf read /org/gnome/desktop/interface/cursor-theme)" ]; then echo yes; else echo no; fi; }
  if [ -n "$real" ]; then dconf write /org/cinnamon/desktop/interface/cursor-theme "'Third'"; fi
  unset_ gnome; own=$(now gnome)
  for explicit in yes no; do for path in "$PATH" "$work/tools"; do
    if [ $explicit = yes ]; then choose gnome "$own"; else unset_ gnome; fi; is 'chosen is not told from none' [ "$(asked)" = $explicit ]
    run 0 env PATH="$path" sh "$mac/install.sh"; run 0 env PATH="$path" sh "$mac/install.sh" --remove; is "the theme of the desktop, chosen: $explicit, is not as before" [ "$(asked)" = $explicit ]
  done; done
  rm "$work/tools/gjs"; unset_ gnome; run 0 env PATH="$work/tools" sh "$mac/install.sh"; run 0 env PATH="$work/tools" sh "$mac/install.sh" --remove; is 'the theme that was seen is another' [ "$(now gnome)" = "$own" ]; choose gnome "$other"
fi
ready() { echo "${real:-stand-ins, $PART}: $count checks of the installer, all right"; exit; }
if [ -n "$real" ] || part gnome || part plasma; then ready; fi

mac=$sets/Impossible-Mac desktop=$sets/Impossible-Desktop
name gnome; choose gnome "$other"; was=$(now gnome); before=$(tree); to=$icons/Impossible-Mac
kept() { is "$1: the setting is another" [ "$(now gnome)" = "$was" ]; is "$1: files are left" [ "$(tree)" = "$before" ]; }
if part faults; then
# Files that are not ours stay, and nothing is written over them.
run 0 sh "$mac/install.sh"; echo mine > "$to/mine.txt"; echo x >> "$to/cursors/cell"; ln -s /etc/hosts "$to/cursors/away"
run 1 sh "$mac/install.sh"; for f in mine.txt cursors/cell cursors/away; do is "$f is not named" says "$f"; done
run 0 sh "$mac/install.sh" --remove; is 'what stays is not named' says mine.txt; is 'it took what is not its own' [ "$(cd "$to" && find . ! -type d | sort | tr '\n' ' ')" = './cursors/away ./cursors/cell ./mine.txt ' ]
run 1 sh "$mac/install.sh"; rm -r "${to:?}"; mkdir "$work/elsewhere"; ln -s "$work/elsewhere" "$to"
run 1 sh "$mac/install.sh"; run 1 sh "$mac/install.sh" --remove; is 'it followed a link' [ -z "$(ls "$work/elsewhere")" ]; rm "$to"; kept foreign
# A link in the middle: the folder of the pointers is another collection, with the same names and the same files.
run 0 sh "$mac/install.sh"; mv "$to/cursors" "$work/collection"; ln -s "$work/collection" "$to/cursors"; held=$(ls -l "$work/collection")
run 1 sh "$mac/install.sh" --remove; run 1 sh "$mac/install.sh"; is 'it went through a link to another collection' [ "$(ls -l "$work/collection")" = "$held" ]
rm "$to/cursors"; mv "$work/collection" "$to/cursors"; run 0 sh "$mac/install.sh" --remove; kept 'a link in the middle'
# A file that ends as one that is being written, and a folder with the same files that no list of ours names.
run 0 sh "$mac/install.sh"; echo mine > "$to/cursors/default.new"; run 1 sh "$mac/install.sh"; is 'a copy of a person is not named' says cursors/default.new
run 0 sh "$mac/install.sh" --remove; is 'it took a copy of a person' [ "$(cat "$to/cursors/default.new")" = mine ]; rm -r "${to:?}"; kept 'a copy of a person'
mkdir -p "$to"; cp -rP "$mac/." "$to/"; rm "$to/files.sha256"; held=$(tree); run 1 sh "$mac/install.sh"; run 1 sh "$mac/install.sh" --remove; is 'it took a folder without a list' [ "$(tree)" = "$held" ]; rm -r "${to:?}"; kept 'without a list'
# A file of a person whose name is one that this script gives too, in an installed set and in a folder of their own: the name makes it nobody's.
for name in files.sha256.impossible-new cursors/default.impossible-new new.impossible-new files.sha256; do
  for there in yes no; do
    if [ $there = yes ]; then [ $name != files.sha256 ] || continue; run 0 sh "$mac/install.sh"; else mkdir -p "$to/cursors"; fi
    echo mine > "$to/$name"; run 1 sh "$mac/install.sh"; is "$name of a person is not named" says "$name"; is "$name of a person was written over" [ "$(cat "$to/$name")" = mine ]
    if [ $there = yes ]; then run 0 sh "$mac/install.sh" --remove; else run 1 sh "$mac/install.sh" --remove; fi
    is "$name of a person was removed" [ "$(cat "$to/$name")" = mine ]; rm -r "${to:?}"; kept "$name of a person"
  done
done
# Between a run that was cut off and the next one: a file of a person in the set, in the folder that was left, and a folder of theirs with such a name.
copies() { mkdir -p "$work/early"; printf '#!/bin/sh\ncase "$*" in *cursors/zoom-in*) kill -9 $PPID; exit 1 ;; esac\nexec %s "$@"\n' "$(command -v cp)" > "$work/early/cp"; chmod +x "$work/early/cp"; (PATH=$work/early:$PATH sh "$mac/install.sh" > /dev/null 2>&1) || true; } 2> /dev/null
for again in install remove; do
  copies; left=$(echo "$icons/".Impossible-Mac.*); is 'the run was not cut off' [ -s "$left/files.sha256" ]; echo mine >> "$left/cursors/default"; held=$(cat "$left/cursors/default" | sha256sum); : > "$left/cursors/cell"; echo mine > "$left/next"; : > "$left/before"; echo mine > "$to/cursors/default.impossible-new"; echo mine > "$left/mine.txt"
  if [ $again = install ]; then run 1 sh "$mac/install.sh"; is 'a file that came after a cut is not named' says default.impossible-new; else run 0 sh "$mac/install.sh" --remove; fi
  is 'a file that came after a cut is gone' [ "$(cat "$to/cursors/default.impossible-new")" = mine ]; rm -r "${to:?}"; run 0 sh "$mac/install.sh"; run 0 sh "$mac/install.sh" --remove
  is 'a file in the folder that was left is gone' [ "$(cat "$left/mine.txt")" = mine ]; is 'a file that was changed in the folder that was left is gone' [ "$(sha256sum < "$left/cursors/default")" = "$held" ]; is 'more than the files of a person was left' [ "$(cd "$left" && find . -type f | LC_ALL=C sort | tr '\n' ' ')" = './before ./cursors/cell ./cursors/default ./files.sha256 ./mine.txt ./next ./owner ' ]; rm -r "${left:?}"; kept "a file after a cut, then $again"
done
# The folder for the pointers in the one that was left is a link to pointers of a person, with the names and the bytes of ours: they stay.
for again in install remove; do
  copies; left=$(echo "$icons/".Impossible-Mac.*); mv "$left/cursors" "$work/theirs"; ln -s "$work/theirs" "$left/cursors"; held=$(ls "$work/theirs" | wc -l); is 'nothing was copied before the cut' [ "$held" -gt 9 ]
  if [ $again = install ]; then run 0 sh "$mac/install.sh"; fi; run 0 sh "$mac/install.sh" --remove; is 'pointers of a person behind a link are gone' [ "$(ls "$work/theirs" | wc -l)" = "$held" ]; is 'the link of a person is gone' [ -L "$left/cursors" ]
  rm -r "${left:?}" "${work:?}/theirs"; kept "a link in the folder that was left, then $again"
done
# A list or a line that somebody changed in the folder that was left proves nothing any more, and neither does a file that cannot be
# read: all of it stays.
for one in files.sha256 owner shut; do
  if [ $one = shut ] && [ "$(id -u)" = 0 ]; then continue; fi     # nothing is shut for root
  copies; left=$(echo "$icons/".Impossible-Mac.*)
  case $one in owner) : > "$left/owner" ;; shut) chmod 000 "$left/cursors/default" ;; *) sed -i 1d "$left/$one" ;; esac
  held=$(cd "$left" && find . -type f -printf '%p %s %i %m\n' | sort)
  rm -r "${to:?}"; run 0 sh "$mac/install.sh"; run 0 sh "$mac/install.sh" --remove; is "a file was taken by a changed $one" [ "$(cd "$left" && find . -type f -printf '%p %s %i %m\n' | sort)" = "$held" ]; rm -rf "${left:?}"; kept "a changed $one"
done
# Each name that this script gives a file, where a person has something of that name: empty, foreign, ours and a line more, a link to a
# whole one, and a folder. It stays as it is through an install and a removal.
as_is() { find "$1" -printf '%p %y %l\n' | sort; find "$1" -type f -exec sha256sum {} +; cat "$work/whole"; }
theirs() {
  case $2 in empty) : > "$1" ;; foreign) echo mine > "$1" ;; mixed) { cat "$work/whole"; echo mine; } > "$1" ;; link) ln -s "$work/whole" "$1" ;; folder) mkdir "$1" ;; esac
}
own=$XDG_STATE_HOME/impossible-cursors
for name in lock before list owner staged; do
  for kind in empty foreign mixed link folder; do
    ends=0
    case $name in
      lock) at=$own/lock; mkdir -p "$own"; echo 'install.sh 1' > "$work/whole"; if [ $kind = folder ]; then ends=1; fi ;;
      before) at=$own/before; mkdir -p "$own"; printf 'gnome\tOther\n' > "$work/whole"; ends=1 ;;
      list) at=$to/files.sha256; mkdir -p "$to"; cp "$mac/files.sha256" "$work/whole"; ends=1 ;;
      owner | staged) copies; rm -r "${to:?}"; at=$(echo "$icons/".Impossible-Mac.*)/owner; if [ $name = staged ]; then at=${at%/*}/files.sha256; fi; mv "$at" "$work/whole" ;;
    esac
    theirs "$at" $kind; held=$(as_is "$at"); removed=$ends; if [ "$name$kind" = listfolder ]; then removed=0; fi     # a set without a file is what a removal left
    run $ends sh "$mac/install.sh"; is "$name, $kind: an install changed it" [ "$(as_is "$at")" = "$held" ]
    run $removed sh "$mac/install.sh" --remove; is "$name, $kind: a removal changed it" [ "$(as_is "$at")" = "$held" ]
    case $name in lock | before) rm -r "${own:?}" ;; list) rm -r "${to:?}" ;; *) rm -r "$(dirname "$at")" ;; esac; kept "$name, $kind"
  done
done
mkdir -p "$icons/.Impossible-Mac.abcdef" "$XDG_STATE_HOME/impossible-cursors/.before.abcdef"; for mine in "$icons/.Impossible-Mac.abcdef" "$XDG_STATE_HOME/impossible-cursors/.before.abcdef"; do echo mine > "$mine/before"; echo mine > "$mine/owner"; done; echo mine > "$XDG_STATE_HOME/impossible-cursors/lock"; held=$(tree)
run 0 sh "$mac/install.sh"; run 0 sh "$mac/install.sh" --remove; is 'a folder or a file of a person beside ours was changed' [ "$(tree)" = "$held" ]; is 'the file lock of a person was changed' [ "$(cat "$XDG_STATE_HOME/impossible-cursors/lock")" = mine ]
rm -r "${icons:?}/.Impossible-Mac.abcdef" "${XDG_STATE_HOME:?}/impossible-cursors"; kept 'names of ours beside the sets'
# A set that is not whole.
for case in missing name changed list path link both; do
  rm -rf "${work:?}/broken"; mkdir "$work/broken"; cp -r "$mac" "$work/broken/"; b=$work/broken/Impossible-Mac
  case $case in
    missing) rm "$b/cursors/default" ;; name) rm "$b/cursors/left_ptr" ;; changed) cp "$b/cursors/wait" "$b/cursors/default" ;; list) echo nothing > "$b/files.sha256" ;;
    path) echo "$(printf '0%.0s' {1..64})  ../outside" >> "$b/files.sha256" ;; link) ln -sf ../../../../etc/hosts "$b/cursors/left_ptr" ;;
    both) rm "$b/cursors/zoom-in"; sed -i '/cursors\/zoom-in$/d' "$b/files.sha256" ;;
  esac
  run 1 sh "$b/install.sh"; kept "$case"
done
# The desktop says no: installed, not chosen, and the way to choose it.
touch "$XDG_CONFIG_HOME/locked"; run 1 sh "$mac/install.sh"; is 'a locked setting is not told' says 'cannot be changed'; rm "$XDG_CONFIG_HOME/locked"; run 0 sh "$mac/install.sh" --remove; kept locked
touch "$XDG_CONFIG_HOME/deaf"; run 1 sh "$mac/install.sh"; is 'a setting that was not taken is not told' says 'did not take'; rm "$XDG_CONFIG_HOME/deaf"; run 0 sh "$mac/install.sh" --remove; kept deaf
run 0 env XDG_CURRENT_DESKTOP=XFCE sh "$mac/install.sh"; is 'another desktop is not told' says 'has its own place'; run 0 env -u XDG_CURRENT_DESKTOP sh "$mac/install.sh" --remove; kept 'another desktop'
# A set that a desktop uses is not taken away from it, wherever the removal is started.
run 0 sh "$mac/install.sh"; touch "$XDG_CONFIG_HOME/locked"; held=$(tree); run 1 sh "$mac/install.sh" --remove; is 'a locked setting lost its theme' [ "$(tree)" = "$held" ]; rm "$XDG_CONFIG_HOME/locked"
run 0 env -u XDG_CURRENT_DESKTOP sh "$mac/install.sh" --remove; kept 'removed outside of the desktop'
name plasma; choose plasma "$other"; name gnome
for last in gnome plasma; do
  for desk in gnome plasma; do name $desk; run 0 sh "$mac/install.sh"; done; name $last; run 0 sh "$mac/install.sh" --remove
  is "Plasma lost its theme, removed in $last" [ "$(now plasma)" = "$other" ]; name gnome; kept "both desktops, removed in $last"
done
# The other desktop uses the set, and its programs are gone, or its settings cannot be read: the set stays.
name plasma; run 0 sh "$mac/install.sh"; choose gnome "$other"; name gnome; run 0 sh "$mac/install.sh"; held=$(tree)
rm "$work/tools/"k*config6; run 1 env PATH="$work/tools" sh "$mac/install.sh" --remove; is 'the settings that name the set are not told' says kcminputrc; is 'a set that Plasma uses is gone' [ -s "$to/cursors/default" ]
if [ "$(id -u)" != 0 ]; then chmod 000 "$XDG_CONFIG_HOME/kcminputrc"; run 1 sh "$mac/install.sh" --remove; is 'settings that cannot be read are not told' says kcminputrc; chmod 600 "$XDG_CONFIG_HOME/kcminputrc"
  mkdir "$work/shut"; mv "$XDG_CONFIG_HOME/kcminputrc" "$work/shut/"; ln -s "$work/shut/kcminputrc" "$XDG_CONFIG_HOME/kcminputrc"; chmod 000 "$work/shut"; run 1 sh "$mac/install.sh" --remove; is 'a folder that lets nobody in is not told' says kcminputrc
  chmod 700 "$work/shut"; rm "$XDG_CONFIG_HOME/kcminputrc"; mv "$work/shut/kcminputrc" "$XDG_CONFIG_HOME/"; fi
printf '#!/bin/sh\nfor last; do :; done; case $last in */kcminputrc) echo "I/O error" >&2; exit 1 ;; esac; exec %s "$@"\n' "$(command -v cat)" > "$work/tools/cat.new"; chmod +x "$work/tools/cat.new"; mv -f "$work/tools/cat.new" "$work/tools/cat"
run 1 env PATH="$work/tools" sh "$mac/install.sh" --remove; is 'a disk that does not read is not told' says kcminputrc; ln -sf "$(command -v cat)" "$work/tools/cat"
if [ "$(id -u)" != 0 ]; then chmod 000 "$XDG_CONFIG_HOME"; run 1 env -u XDG_CURRENT_DESKTOP PATH="$work/tools" sh "$mac/install.sh" --remove; chmod 700 "$XDG_CONFIG_HOME"; is 'a closed folder of settings lost the set' [ -s "$to/cursors/default" ]; fi
run 0 sh "$mac/install.sh" --remove; kept 'the programs of the other desktop are gone'
name plasma; choose gnome Impossible-Mac; run 0 sh "$mac/install.sh"; rm "$work/tools/gsettings"; run 1 env PATH="$work/tools" sh "$mac/install.sh" --remove; is 'the settings of GNOME are not told' says dconf/user; choose gnome "$other"; run 0 sh "$mac/install.sh" --remove; name gnome; kept 'GNOME is gone'
unset_ gnome; choose gnome Adwaita; run 0 sh "$mac/install.sh"; run 0 sh "$mac/install.sh" --remove; is 'the theme of the desktop was chosen, and now none is' [ -s "$XDG_CONFIG_HOME/dconf/user" ]; choose gnome "$other"
# The record of the other desktop cannot be read: nothing is written over it.
name plasma; run 0 sh "$mac/install.sh"; name gnome; if [ "$(id -u)" != 0 ]; then
  chmod 000 "$XDG_STATE_HOME/impossible-cursors/before"; run 1 sh "$mac/install.sh"; is 'a record that cannot be read is not told' says 'cannot be read'; chmod 600 "$XDG_STATE_HOME/impossible-cursors/before"
fi; is 'the record is another' [ "$(cat "$XDG_STATE_HOME/impossible-cursors/before")" = "plasma	$other" ]; run 0 sh "$mac/install.sh" --remove; kept 'a record that cannot be read'
# A disk that takes no more, at the files, at the list and in the folder for work. The theme that was chosen stays.
mkdir "$work/full"; for tool in mv cp sort; do
  printf '#!/bin/sh\nfor last; do :; done; case "%s $last" in $FULL*) exit 1 ;; esac\nexec "%s" "$@"\n' $tool "$(command -v $tool)" > "$work/full/$tool"; done; chmod +x "$work/full/"*
for full in "mv $to/cursors/wait" "mv $to/index.theme" "mv $to/files.sha256" "cp $icons/.Impossible-Mac.*/cursors/default" "cp $XDG_STATE_HOME/impossible-cursors/.before.*/before" "cp $XDG_STATE_HOME/impossible-cursors/.before.*/files.sha256" "cp $icons/.Impossible-Mac.*/files.sha256" "mv $XDG_STATE_HOME/impossible-cursors/before" sort; do
  run 1 env FULL="$full" PATH="$work/full:$PATH" sh "$mac/install.sh"; is "$full: another theme is chosen" [ "$(now gnome)" = "$was" ]; run 0 sh "$mac/install.sh"; is "$full: not whole" whole Impossible-Mac; run 0 sh "$mac/install.sh" --remove; kept "$full"
done
# Without the program that keeps two runs apart nothing begins.
mkdir "$work/few"; for tool in sh basename dirname cat sha256sum awk mktemp mkdir rm rmdir; do ln -s "$(command -v $tool)" "$work/few/$tool"; done
run 1 env PATH="$work/few" sh "$mac/install.sh"; is 'a missing program is not told' says 'the program flock'; kept 'no flock'
# A second run beside the first.
lock=$XDG_STATE_HOME/impossible-cursors/lock; mkdir -p "$XDG_STATE_HOME/impossible-cursors"; (exit 0) & gone=$!; wait $gone
for mine in '' "install.sh $gone"$'\n'; do      # held by who knows whom: refused at once. By the last program of a run that is gone: waited for, 5 seconds
  printf '%s' "$mine" > "$lock"; (flock 9; sleep 9) 9>> "$lock" & sleep .5; began=$SECONDS; run 1 sh "$mac/install.sh"; is 'two at once' says 'another window'; took=$((SECONDS - began))
  if [ -n "$mine" ]; then is 'the last program of a run was not waited for' [ $took -ge 4 ]; else is 'it waited for a lock without a line' [ $took -lt 4 ]; fi; wait $!
done; rm -r "${XDG_STATE_HOME:?}/impossible-cursors"; kept 'two at once'
# A first run that is still at work, and is done within the time that a killed one is waited for: the second one ends at once.
mkdir -p "$work/late"; printf '#!/bin/sh\ncase "$*" in *cursors/zoom-in*) sleep 3 ;; esac\nexec %s "$@"\n' "$(command -v cp)" > "$work/late/cp"; chmod +x "$work/late/cp"
for empty in '' yes; do      # also beside an empty file of a person, in which no line says who is at work
  if [ $empty ]; then mkdir -p "${lock%/*}"; : > "$lock"; fi
  (PATH=$work/late:$PATH exec sh "$mac/install.sh" > /dev/null 2>&1) & first=$!; until [ -d "$(echo "$icons/".Impossible-Mac.*)" ]; do sleep .05; done
  for way in '' --remove; do began=$(date +%s%N); run 1 sh "$mac/install.sh" $way; is 'a second run is not told' says 'another window'; is 'a second run waited for the first' [ $(($(date +%s%N) - began)) -lt 2000000000 ]; done
  wait $first; is 'the first run did not end well beside the second' whole Impossible-Mac; run 0 sh "$mac/install.sh" --remove
  if [ $empty ]; then is 'the empty file of a person is gone' [ -f "$lock" -a ! -s "$lock" ]; rm -r "${lock%/*}"; fi; kept 'a second run beside the first'
done
# The script is killed while a program of it still works on a file: the next run waits for that program and is not refused.
mkdir -p "$work/late"; printf '#!/bin/sh\ncase "$*" in *cursors/zoom-in*) kill -9 $PPID; sleep 2; exit 1 ;; esac\nexec %s "$@"\n' "$(command -v cp)" > "$work/late/cp"; chmod +x "$work/late/cp"
{ (PATH=$work/late:$PATH sh "$mac/install.sh" > /dev/null 2>&1) || true; } 2> /dev/null
is 'the run was not killed' [ -d "$(echo "$icons/".Impossible-Mac.*)" ]; run 0 sh "$mac/install.sh"; run 0 sh "$mac/install.sh" --remove; kept 'a late end after a kill'
# A program of the desktop leaves a service behind: it does not hold the lock.
printf '#!/bin/sh\nsleep 20 > /dev/null 2>&1 & echo $! >> "%s"\nexec %s "$@"\n' "$work/services" "$(command -v gsettings)" > "$work/late/gsettings"; chmod +x "$work/late/gsettings"; rm "$work/late/cp"
run 0 env PATH="$work/late:$PATH" sh "$mac/install.sh"; run 0 sh "$mac/install.sh" --remove; is 'no service was left' [ -s "$work/services" ]; kill $(cat "$work/services") 2> /dev/null || true; kept 'a service that stays'
ready; fi
# Each command adds a line to the count: two of them run at once in a pipe, and a number that one writes is lost to the other.
# A power cut after each command that changes something: the theme that is chosen is there, and the same command goes on.
mkdir "$work/cut"
for tool in cp mv rm rmdir mkdir gsettings; do printf '#!/bin/sh\necho >> "$CUT"; n=$(wc -l < "$CUT")\nif [ $n -gt "$AT" ]; then kill -9 $(cat "$CUT.pid"); exit 1; fi\nexec "%s" "$@"\n' "$(command -v $tool)" > "$work/cut/$tool"; done; chmod +x "$work/cut/"*
cut_at() { { AT=$1; shift; : > "$work/n"; CUT=$work/n AT=$AT PATH=$work/cut:$PATH sh -c 'echo $$ > "$CUT.pid"; exec sh "$@"' sh "$@" 9>&- || true; [ "$(wc -l < "$work/n")" -gt "$AT" ]; } > /dev/null 2>&1; }
steady() { local t; t=$(now gnome); case $t in Impossible-*) is "$1: the chosen theme has no files" [ -s "$icons/$t/cursors/default" ] ;; esac; }
if part late; then
own=$XDG_STATE_HOME/impossible-cursors
# Each thing that is written, changed by a person while files are copied and just before its own write, through an install, a removal and
# the way back. What they put there stays, the script names it, and the next run goes on. $LATE: the end of the words of a program
# that the script starts. Just before it starts, $DO happens once.
mkdir -p "$work/late"
for tool in cp mv rm sha256sum gsettings; do
  printf '#!/bin/sh\ncase "%s $*" in $LATE) if [ ! -e "%s/came" ]; then : > "%s/came"; sh -c "$DO" 9>&-; fi ;; esac\nexec %s "$@"\n' $tool "$work" "$work" "$(command -v $tool)" > "$work/late/$tool"
done; chmod +x "$work/late/"*
late() { rm -f "$work/came"; ends=$1; shift; LATE=$late DO=$act PATH=$work/late:$PATH run "$ends" "$@"; is "nothing came late: $late" [ -e "$work/came" ]; }
pick="gsettings set org.gnome.desktop.interface cursor-theme"
for name in before default files.sha256 theme; do
  case $name in before) at=$own/before ;; default) at=$to/cursors/default ;; *) at=$to/$name ;; esac
  for when in copying write; do
    for there in no yes; do
      what="$name, changed while $when, one there before: $there"; : > "$work/whole"
      if [ $there = yes ]; then run 0 sh "$mac/install.sh"; choose gnome "$other"; if [ $name != theme ]; then cp "$at" "$work/whole"; fi; fi
      act="echo mine > '$at'"; if [ $name = theme ]; then act="$pick Late"; fi
      case $name$when in *copying) late='cp *.Impossible-Mac.*/cursors/zoom-in' ;; beforewrite) late='cp *.before.*/before' ;; themewrite) late='cp *.before.*/before' ;; *) late='mv *.Impossible-Mac.*/cursors/cell *' ;; esac
      if [ $name$when = themecopying ]; then     # they chose it before it was looked at: it is the one that comes back
        late 0 sh "$mac/install.sh"; run 0 sh "$mac/install.sh" --remove; is "$what" [ "$(now gnome)" = Late ]; choose gnome "$other"; kept "$what"; continue
      fi
      late 1 sh "$mac/install.sh"
      if [ $name = theme ]; then is "$what" [ "$(now gnome)" = Late ]; is "$what: it is not told" says 'just now'; choose gnome "$other"
      else
        is "$what" [ "$(cat "$at")" = mine ]; is "$what: it is not named" says "$(if [ $name = before ]; then echo "$own"; else echo $name; fi)"
        if [ $there = yes ]; then cp "$work/whole" "$at"; else rm "$at"; fi
      fi
      run 0 sh "$mac/install.sh"; run 0 sh "$mac/install.sh" --remove; kept "$what"
    done
  done
  what="$name, changed just before a removal of it"; run 0 sh "$mac/install.sh"
  if [ $name = theme ]; then
    late='gsettings writable *' act="$pick Late"; late 1 sh "$mac/install.sh" --remove; is "$what" [ "$(now gnome)" = Late ]; choose gnome Impossible-Mac
  else
    late='rm *Impossible-Mac/cursors/cell' act="echo mine > '$at'"; late 0 sh "$mac/install.sh" --remove; is "$what" [ "$(cat "$at")" = mine ]; is "$what: it is not named" says "$name"; rm "$at"
  fi
  run 0 sh "$mac/install.sh" --remove; rm -rf "${own:?}"; rmdir "$to/cursors" "$to" 2> /dev/null || true; kept "$what"
done
# The desktop takes another theme than the one it was told: the way back does not write over it.
late="gsettings set * Impossible-Mac" act="$pick Late; : > '$XDG_CONFIG_HOME/deaf'"; late 1 sh "$mac/install.sh"; is 'the way back wrote over a theme of a person' [ "$(now gnome)" = Late ]
rm "$XDG_CONFIG_HOME/deaf"; choose gnome "$other"; run 0 sh "$mac/install.sh" --remove; kept 'the way back'
# The desktop stops to answer: before the choice, right after it, and in a removal. That is not the answer that nothing was chosen.
for start in none other; do
  if [ $start = none ]; then unset_ gnome; else choose gnome "$other"; fi; held=$(now gnome); act=": > '$XDG_CONFIG_HOME/mute'"
  late='cp *.before.*/before'; late 1 sh "$mac/install.sh"; is 'no answer before the choice is not told' says 'does not say any more'
  rm "$XDG_CONFIG_HOME/mute"; is "it chose without an answer, $start" [ "$(now gnome)" = "$held" ]; run 0 sh "$mac/install.sh" --remove
  late='gsettings set * Impossible-Mac'; late 1 sh "$mac/install.sh"; rm "$XDG_CONFIG_HOME/mute"; is "it did not go back without an answer, $start" [ "$(now gnome)" = "$held" ]; run 0 sh "$mac/install.sh" --remove
  run 0 sh "$mac/install.sh"; late='gsettings writable *'; late 1 sh "$mac/install.sh" --remove; is 'no answer in a removal is not told' says 'does not say any more'
  rm "$XDG_CONFIG_HOME/mute"; is "it removed without an answer, $start" [ "$(now gnome)" = Impossible-Mac ]
  late="gsettings $(if [ $start = none ]; then echo reset; else echo set; fi) *"; late 1 sh "$mac/install.sh" --remove; rm "$XDG_CONFIG_HOME/mute"; is "files went without an answer, $start" whole Impossible-Mac
  choose gnome Impossible-Mac; run 0 sh "$mac/install.sh" --remove; is "it did not go back, $start" [ "$(now gnome)" = "$held" ]
done
# The same for the program that tells the theme of the desktop itself, when it was chosen, from none: dconf, and gjs where that is not.
dconf_file() { if [ -e "$XDG_CONFIG_HOME/dconf/user" ]; then tr '\0' ' ' < "$XDG_CONFIG_HOME/dconf/user"; fi; }
deep() { [ "$(dconf_file)" = "$held" ]; }
without() {     # each folder of the PATH that has program $1, once more without it
  local dir path='' n=0 dirs; IFS=: read -ra dirs <<< "$PATH"
  for dir in "${dirs[@]}"; do if [ -x "$dir/$1" ]; then n=$((n + 1)); mkdir "$work/plain$n"; ln -s "$dir/"* "$work/plain$n/"; rm "$work/plain$n/$1"; dir=$work/plain$n; fi; path=$path:$dir; done
  PATH=${path#:}; hash -r
}
for tool in dconf gjs; do
  if [ $tool = gjs ]; then without dconf; is 'dconf is still found' [ -z "$(command -v dconf || true)" ]; fi
  for start in none Adwaita; do
    if [ $start = none ]; then unset_ gnome; else choose gnome Adwaita; fi; held=$(dconf_file); act=": > '$XDG_CONFIG_HOME/deep'"
    sh -c "$act"; run 1 sh "$mac/install.sh"; rm "$XDG_CONFIG_HOME/deep"; is "$tool gives no answer, $start: it is not told" says 'cannot be read'; is "$tool gives no answer, $start: it chose" deep; run 0 sh "$mac/install.sh" --remove
    late='cp *.before.*/before'; late 1 sh "$mac/install.sh"; rm "$XDG_CONFIG_HOME/deep"; is "$tool stops to answer, $start: it is not told" says 'does not say any more'; is "$tool stops to answer, $start: it chose" deep; run 0 sh "$mac/install.sh" --remove
    run 0 sh "$mac/install.sh"; late="gsettings $(if [ $start = none ]; then echo reset; else echo set; fi) *"; late 1 sh "$mac/install.sh" --remove; rm "$XDG_CONFIG_HOME/deep"; is "$tool stops to answer in a removal, $start" whole Impossible-Mac
    choose gnome Impossible-Mac; run 0 sh "$mac/install.sh" --remove; is "$tool stops to answer in a removal, $start: it did not go back" deep
  done
done
choose gnome "$other"; kept 'a desktop without an answer'; ready
fi
if part install; then
for ((at = 0; at < 400; at += (at < 12 || at > 125 ? 1 : 17))); do
  cut_at $at "$mac/install.sh" || break
  steady "install, cut at $at"; run 0 sh "$mac/install.sh"; is "cut at $at: not whole" whole Impossible-Mac; run 0 sh "$mac/install.sh" --remove; kept "install, cut at $at"
done; is 'no cut in the install' [ $at -gt 125 ]; ready; fi
if part removal; then
for ((at = 0; at < 400; at += (at < 12 || at > 125 ? 1 : 17))); do
  run 0 sh "$mac/install.sh"; cut_at $at "$mac/install.sh" --remove || break
  steady "removal, cut at $at"; run 0 sh "$mac/install.sh" --remove; kept "removal, cut at $at"
done; is 'no cut in the removal' [ $at -gt 12 ]; run 0 sh "$mac/install.sh" --remove; ready; fi

# One command: the website of this build, whole and broken.
mkdir -p "$work/web/download"; cp "$site"/download/*-linux.tar.gz "$site/download/SHA256SUMS" "$work/web/download/"; cp "$site/install.sh" "$work/web/"
port=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
python3 -m http.server --bind 127.0.0.1 --directory "$work/web" "$port" > /dev/null 2>&1 & server=$!; sleep 1
export IMPOSSIBLE_CURSORS_SITE=http://127.0.0.1:$port; cd "$work"
line=$(python3 - "$site/index.html" <<'P'
import html, re, sys
print(html.unescape(re.search(r'<code id="way">(.*?)</code>', open(sys.argv[1], encoding="utf-8").read())[1]))
P
)
is "the line of the website is another: $line" [ "${line##* }" = windows-11 ]; mkdir -p "$HOME/.cache"; echo mine > "$HOME/.cache/impossible-cursors.sh"; held=$(cd "$HOME" && find . | sort)
get() { local here=${line/https:\/\/cursors.impossibleos.co/$IMPOSSIBLE_CURSORS_SITE}; sh -c "${here% *} $1"; }     # the line of the website, with another name
for one in windows-11:Windows-11 mac:Mac desktop:Desktop linux:Linux; do
  run 0 get "${one%:*}"; is "$one is not chosen" [ "$(now gnome)" = "Impossible-${one#*:}" ]; is "$one is not whole" whole "Impossible-${one#*:}"
  run 0 env IMPOSSIBLE_CURSORS_SITE=http://127.0.0.1:1 sh "$icons/Impossible-${one#*:}/install.sh" --remove; kept "$one"
done
run 1 get yellow; is 'an unknown name is not told' says "no set 'yellow'"; run 1 env IMPOSSIBLE_CURSORS_SITE=http://127.0.0.1:1 sh "$site/install.sh" mac; kept 'no website'
IMPOSSIBLE_CURSORS_SITE=http://127.0.0.1:1 run 1 get mac; kept 'no website for the script'; is 'the command left a file in the home' [ "$(cd "$HOME" && find . | sort)" = "$held" ]; is 'the command wrote over a file' [ "$(cat "$HOME/.cache/impossible-cursors.sh")" = mine ]
run 1 sh "$site/install.sh"; is 'a script without a set does not say so' says 'Name one'
pack=$work/web/download/mac-linux.tar.gz; cp "$pack" "$work/good"; sums=$work/web/download/SHA256SUMS; cp "$sums" "$work/sums"
head -c 100000 "$work/good" > "$pack"; run 1 get mac; is 'half a set is not told' says checksum; kept 'half a set'
printf x >> "$pack"; cp "$work/good" "$pack"; printf x >> "$pack"; run 1 get mac; kept 'another set'
for evil in path link two; do
  python3 - "$pack" $evil <<'P'
import io, sys, tarfile
with tarfile.open(sys.argv[1], "w:gz") as pack:
    def add(name, data=b"x", link=None):
        entry = tarfile.TarInfo(name)
        if link: entry.type, entry.linkname = tarfile.SYMTYPE, link
        else: entry.size = len(data)
        pack.addfile(entry, None if link else io.BytesIO(data))
    add("Impossible-Mac/index.theme")
    if sys.argv[2] == "path": add("Impossible-Mac/../../outside")
    if sys.argv[2] == "link": add("Impossible-Mac/cursors", link="/tmp"); add("Impossible-Mac/cursors/outside")
    if sys.argv[2] == "two": add("other/outside")
P
  sed "s/^[0-9a-f]*\(  .*-mac-linux.tar.gz\)$/$(sha256sum < "$pack" | cut -c1-64)\1/" "$work/sums" > "$sums"; run 1 get mac; kept "$evil"; is "$evil wrote outside" [ ! -e /tmp/outside ]
done
grep -v mac "$work/sums" > "$sums"; run 1 get mac; kept 'no checksum'; cp "$work/sums" "$sums"; cp "$work/good" "$pack"
# Cut anywhere after its first line, it changes nothing and does not end as if all were well: alone, and in a pipe.
lines=$(wc -l < "$site/install.sh"); size=$(wc -c < "$site/install.sh")
# The command of the website starts nothing and ends with 1 when its script is empty or cut anywhere, whether curl fails with it or
# says that all is well, and also when curl fails after the last byte: the line itself runs, with such a curl.
# It answers with a cut only for the script and is curl for the rest, and it writes down each call: a second one is a script that started.
mkdir "$work/part"; printf '#!/bin/sh\necho "$*" >> "%s"\ncase "$*" in */install.sh) cat "%s"; exit $ENDS ;; esac\nexec "%s" "$@"\n' "$work/calls" "$work/half.sh" "$(command -v curl)" > "$work/part/curl"; chmod +x "$work/part/curl"
command_ends() {
  for ends in 18 0; do
    if [ $ends = 0 ] && [ "$(($(wc -c < half.sh) + 1))" -ge "$size" ]; then continue; fi     # with or without its last line end it is whole
    local code=0; : > "$work/calls"; ENDS=$ends PATH=$work/part:$PATH get mac > /dev/null 2>&1 || code=$?
    [ $code = 1 ] || wrong "the command with a script cut at $1 and a curl that ends with $ends ends with $code, not 1"
    [ "$(wc -l < "$work/calls")" = 1 ] || wrong "the script cut at $1 started, with a curl that ends with $ends"; count=$((count + 2))
  done
}
half() { command_ends "$1"; if sh half.sh mac > /dev/null 2>&1 || sh -s mac < half.sh > /dev/null 2>&1; then wrong "a script cut at $1 ends with 0"; fi; count=$((count + 1)); }
for ((n = 2; n < lines; n += 5)); do head -n $n "$site/install.sh" > half.sh; half "line $n"; done; kept 'half a script'
for ((n = 200; n < size - 12; n += 611)); do head -c $n "$site/install.sh" > half.sh; half "byte $n"; done
seen=0; for n in $(seq 0 200) $(seq 201 211 $((size - 60))) $(seq $((size - 59)) "$size"); do head -c "$n" "$site/install.sh" > half.sh; command_ends "byte $n"; seen=$((seen + 1)); done; kept 'a script cut anywhere'
is 'the cuts at both ends were left out' [ $seen -gt 260 ]; is 'the last cut is not the whole script' cmp -s half.sh "$site/install.sh"
# The guide, line by line as it is written: with the command, with a download, and by hand.
unset XDG_DATA_HOME; icons=$HOME/.local/share/icons; before=$(tree); written "$IMPOSSIBLE_CURSORS_SITE"
steps() { is "$1: Desktop is not chosen" [ "$(now gnome)" = Impossible-Desktop ]; is "$1: not whole" whole Impossible-Desktop; run 0 sh step1.sh; kept "$1"; }
run 0 sh step0.sh; steps 'the command of the guide'; run 0 sh step2.sh; steps 'the download of the guide'; by_hand gnome
ready
