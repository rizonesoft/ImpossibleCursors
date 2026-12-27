#!/bin/sh
trap 'echo "This script did not arrive whole. Fetch it again. Nothing was changed." >&2; exit 1' EXIT     # main takes this back
# Installs a set of pointers of Impossible Cursors for you alone, selects it in GNOME or KDE Plasma, and removes it again.
#   sh install.sh               the set in whose folder this script lies
#   sh install.sh desktop       fetches the set: windows-11, mac, desktop or linux
#   sh install.sh --remove      the pointers before it come back; with a name for that set
# Everything stands in functions, so a script that arrived cut in half does nothing and ends with 1.

site=${IMPOSSIBLE_CURSORS_SITE:-https://cursors.impossibleos.co}
config=${XDG_CONFIG_HOME:-${HOME:?}/.config}
icons=${XDG_DATA_HOME:-${HOME:?}/.local/share}/icons
state=${XDG_STATE_HOME:-${HOME:?}/.local/state}/impossible-cursors
list=files.sha256
needed='default pointer help context-menu progress wait cell crosshair text vertical-text alias copy move no-drop not-allowed grab grabbing
  all-scroll col-resize row-resize n-resize e-resize s-resize w-resize ne-resize nw-resize se-resize sw-resize ew-resize ns-resize nesw-resize
  nwse-resize zoom-in zoom-out left_ptr'     # a set without one of these is not whole, whatever its list says
tab=$(printf '\t')
tmp='' held=''

say() { printf '%s\n' "$*"; }
fail() { printf '%s\n' "$*" >&2; exit 1; }
tidy() {
  if [ -n "$tmp" ]; then rm -rf "${tmp:?}"; fi
  if [ -n "$held" ] && [ -n "$(holder)" ]; then rm -f "${state:?}/lock"; fi
  rmdir "$state" 2>/dev/null || true
}

# --- whose file it is ---

# This script gives four files a name: lock, before, files.sha256 and owner. Such a name alone says nothing: whether file $2 is
# ours is asked here, of the whole file and before each write and each removal. A link, a folder, an empty file, one that cannot
# be read and one with a single line of somebody else are not ours.
is_our() {
  [ -f "$2" ] && [ ! -L "$2" ] && [ -s "$2" ] || return 1
  case $1 in
    lock) form='install\.sh 0*[1-9][0-9]*' most=1 ;;
    before) form="(gnome|plasma)$tab.*" most=2 ;;
    list) form='[0-9a-f]{64}  (cursors/)?[A-Za-z0-9_+][A-Za-z0-9._+-]*' most=9999 ;;
    owner) form='Impossible Cursors writes .* by the list [0-9a-f]{64}, and takes it away again' most=1 ;;
  esac
  [ "$(wc -l < "$2")" -le $most ] || return 1
  LC_ALL=C grep -qvxE "$form" "$2" 2> /dev/null; [ $? = 1 ]     # 1: no other line. 2: it cannot be read
}

# --- one at a time ---

# The number of the run that wrote its line into the lock. A file there that is not ours is held as well as any other, and nothing
# is written into it or taken away.
holder() { if is_our lock "$state/lock"; then sed 's/^install\.sh 0*//' "$state/lock"; fi; }
line() { printf 'install.sh %010d\n' $$; }     # always as long, so the next run writes over it and the file is never empty
# Each program that this script starts for a file holds the lock with it. So after a kill the lock is held until the last of them
# has ended its work, and that is waited for. Only a run whose line names a program that is gone is waited for: when it is still
# there, or when no line says who holds the lock, this one ends at once.
lock() {
  if { [ -e "$state/lock" ] || [ -L "$state/lock" ]; } && [ ! -f "$state/lock" ]; then fail "$state/lock is not a file. Move it away and start again. Nothing was changed."; fi
  last=$(($(date +%s) + 5))
  until mkdir -p "$state" && { (set -C; line > "$state/lock") 2> /dev/null || [ -f "$state/lock" ]; } &&
        exec 9>> "$state/lock" && flock -n 9 && [ /proc/self/fd/9 -ef "$state/lock" ]; do
    run=$(holder)
    if [ "$(date +%s)" -gt $last ]; then return 1; fi
    if [ -n "$run" ]; then if [ "$run" != $$ ] && kill -0 "$run" 2> /dev/null; then return 1; fi; elif ! flock -n 9; then return 1; fi
    sleep .1
  done
  held=yes
  if [ -n "$(holder)" ]; then line 1<> "$state/lock"; fi
}

# --- the desktops ---

desktop() {
  case ":${XDG_CURRENT_DESKTOP:-}:" in
    *:GNOME:* | *:GNOME-Classic:*) echo gnome ;;
    *:KDE:*) echo plasma ;;
    *) echo other ;;
  esac
}
title() { case $1 in gnome) echo GNOME ;; plasma) echo Plasma ;; esac; }
kde() { for n in 6 5; do if command -v "k$1config$n" > /dev/null; then echo "k$1config$n"; return; fi; done; return 1; }
gnome_key='org.gnome.desktop.interface cursor-theme' gnome_path=/org/gnome/desktop/interface/cursor-theme
gnome_asks='print(new imports.gi.Gio.Settings({schema_id: "org.gnome.desktop.interface"}).get_user_value("cursor-theme") === null ? "none" : "chosen")'

# The theme that was chosen in a desktop, or nothing when none was: then the desktop shows its own. A program that gives no answer
# is a failure of this, never the answer that none was.
# The programs of a desktop do not get the lock (9>&-), because they can leave a service that stays.
chosen() {
  case $1 in
    gnome)
      now=$(gsettings get $gnome_key) && own=$(GSETTINGS_BACKEND=memory gsettings get $gnome_key) || return 1
      # The theme of the desktop itself can be chosen too. dconf tells that from none, or gjs, which GNOME brings. Without both the
      # one that is seen counts as chosen, so it is the one that comes back.
      if [ "$now" = "$own" ]; then
        if command -v dconf > /dev/null; then asked=$(dconf read $gnome_path) || return 1; if [ -z "$asked" ]; then return 0; fi
        elif command -v gjs > /dev/null; then
          case $(gjs -c "$gnome_asks" || echo failed) in none) return 0 ;; chosen) ;; *) return 1 ;; esac
        fi 2> /dev/null
      fi
      now=${now#\'}; say "${now%\'}" ;;
    plasma) "$(kde read)" --file kcminputrc --group Mouse --key cursorTheme ;;
  esac
} 9>&-

# The file in which a desktop keeps its settings, when that names theme $2 or cannot be read. The tools of a desktop that does not
# run can be gone, or they answer with the theme that it would have without this file.
names_it() {
  case $1 in gnome) kept=$config/dconf/user ;; plasma) kept=$config/kcminputrc ;; esac
  if absent "$kept"; then return 1; fi
  if cat "$kept" > "$tmp/kept" && tr '\0' '\n' < "$tmp/kept" > "$tmp/raw"; then grep -aqE "$2(\$|[^A-Za-z0-9-])" "$tmp/raw"; [ $? = 1 ] && return 1; fi 2> /dev/null
  say "$kept"
}
# Whether there is no such file for certain: a folder on the way that lets nobody in hides one.
absent() {
  if [ -e "$1" ] || [ -L "$1" ]; then return 1; fi
  up=$(dirname "$1"); while [ ! -d "$up" ]; do if [ -e "$up" ]; then return 0; fi; up=$(dirname "$up"); done
  [ -x "$up" ]
}

# Selects a theme, or none as before, and reads it back.
choose() {
  case $1 in
    gnome) if [ -n "$2" ]; then gsettings set $gnome_key "$2"; else gsettings reset $gnome_key; fi ;;
    plasma)
      # The tool of Plasma tells the running desktop. Where another one runs, the setting alone is written.
      if [ "$(desktop)" = plasma ]; then plasma-apply-cursortheme "${2:-breeze_cursors}" > /dev/null
      elif [ -n "$2" ]; then "$(kde write)" --file kcminputrc --group Mouse --key cursorTheme "$2"; fi
      if [ -z "$2" ]; then "$(kde write)" --file kcminputrc --group Mouse --key cursorTheme --delete; fi ;;
  esac || return 1
  seen=$(chosen "$1") && [ "$seen" = "$2" ]     # no answer is not the answer that nothing is chosen
} 9>&-

# Says why a desktop cannot be told, or nothing.
hindrance() {
  case $1 in
    gnome)
      command -v gsettings > /dev/null || { say 'the program gsettings is missing'; return; }
      [ "$(gsettings writable $gnome_key 2> /dev/null)" = true ] || say 'the setting for the pointer cannot be changed' ;;
    plasma)
      for n in read write; do kde $n > /dev/null || { say "the program k${n}config6 is missing"; return; }; done
      [ "$(desktop)" != plasma ] || command -v plasma-apply-cursortheme > /dev/null || say 'the program plasma-apply-cursortheme is missing' ;;
  esac
} 9>&-

by_hand() {
  case $1 in
    gnome) say "Choose it yourself: gsettings set $gnome_key $2" ;;
    plasma) say "Choose it yourself in System Settings, Colors & Themes, Cursors: $2" ;;
    *) say "This desktop has its own place for the theme of the pointer. Choose $2 there." ;;
  esac
}

# --- what was there before: a line for each desktop, its name, a tab and the theme ---

remembered() { [ -f "$state/before" ] && grep -q "^$1$tab" "$state/before"; }
before() { sed -n "s/^$1$tab//p" "$state/before"; }
# Whether the record is still as it was when this run began. Another one that came since then is not ours to write over or to delete.
as_it_was() { if [ -s "$tmp/was" ]; then is_our before "$state/before" && cmp -s "$tmp/was" "$state/before"; else [ ! -e "$state/before" ] && [ ! -L "$state/before" ]; fi; }
remember() {
  grep -v "^$1$tab" "$tmp/was" > "$tmp/before"; [ $? -le 1 ] || return 1     # 1: no other line
  { printf '%s\t%s\n' "$1" "$2" >> "$tmp/before" && say "$(sha256sum < "$tmp/before" | cut -c1-64)  before" > "$tmp/one"; } || return 1
  own_folder "$state" before "$tmp/one" && write "$tmp/before" "$made/before" && as_it_was && mv "$made/before" "$state/before" && clear_folders "$state" before
}

# --- files ---

# A theme here is a folder Impossible-Something. A name from outside is never part of a path before this.
is_theme() { case $1 in Impossible-*[!A-Za-z0-9-]* | Impossible-) return 1 ;; Impossible-*) ;; *) return 1 ;; esac; }

# What is being written lies in a folder of its own until it is whole. Its name is a new one each time. A line in it says whose it is
# and has the sum of the list beside it, and the list has the sum of each file: only what this chain proves is ours. No name says
# that, and no file that is empty or written by half. A run that was cut off leaves such a folder, and the next one takes it.
owner() { say "Impossible Cursors writes $2 in $(basename "$1") by the list $3, and takes it away again"; }
write() { cp -P "$1" "$2" || { rm -f "$2"; return 1; }; }     # what was not written whole goes while it is known whose it is
own_folder() {
  sum=$(sha256sum < "$3" | cut -c1-64) && made=$(mktemp -d "$1/.$2.XXXXXX") || return 1
  owner "$made" "$2" "$sum" > "$made/owner" && write "$3" "$made/$list" || { rm -f "$made/owner"; rmdir "$made"; return 1; }
}
# The sum in the line of folder $1 for $2, when it is such a line and nothing else.
said() {
  sum=$(sed -n '1s/^.* by the list \([0-9a-f]\{64\}\), and .*$/\1/p' "$1/owner" 2> /dev/null)
  [ -n "$sum" ] && is_our owner "$1/owner" && owner "$1" "$2" "$sum" | cmp -s - "$1/owner"
}
# Whether the list in folder $1 is the one that its line names, after said.
listed() { is_our list "$1/$list" && [ "$(sha256sum < "$1/$list" | cut -c1-64)" = "$sum" ]; }
# The folders of $2 in $1 that say so, or that are empty.
own_folders() {
  for one in "$1/.$2."??????; do
    if [ -d "$one" ] && [ ! -L "$one" ] && { [ -z "$(ls -A "$one")" ] || said "$one" "$2"; }; then say "$one"; fi
  done
}
# Takes away from them what is there as this script wrote it, found without following a link, and the folder when nothing else is
# in it.
clear_folders() {
  own_folders "$1" "$2" > "$tmp/work" || return 1
  while read -r left; do
    if said "$left" "$2" && listed "$left"; then
      { cp "$left/$list" "$tmp/lists" && foreign "$left" '' > "$tmp/kept" && grep -vxF -f "$tmp/kept" "$tmp/all"; } > "$tmp/proven"; [ $? -le 1 ] || return 1
      (cd "$left" && xargs rm -f) < "$tmp/proven" || return 1
      if [ -z "$(cd "$left" && find . ! -type d ! -path ./owner ! -path "./$list")" ]; then rm -f "${left:?}/$list" || return 1; fi
    fi
    if [ -d "$left/cursors" ] && [ ! -L "$left/cursors" ]; then rmdir "$left/cursors" 2> /dev/null || true; fi
    if [ -n "$(ls -A "$left" | grep -vxF owner)" ]; then say "$left stays, because something in it is not as this script wrote it. Delete it when you do not need it."; continue; fi
    rm -f "${left:?}/owner" && rmdir "$left" || return 1
  done < "$tmp/work"
}
unfinished() { [ -n "$(own_folders "$icons" "$theme")" ]; }
no_link() { for one in "$1" "$1/cursors"; do if [ -L "$one" ]; then fail "$one is a link to another place. Nothing was changed."; fi; done; }

# The first pointer that a list does not name although each set has it.
lacks() { for one in $needed; do grep -qxE "[0-9a-f]{64}  cursors/$one" "$1" || { say "$one"; return; }; done; }
# Whether a file is the list of one of our sets: its name alone does not say that.
is_list() { is_our list "$1" && [ -z "$(lacks "$1")" ]; }
ours() { is_theme "$1" && is_list "$icons/$1/$list"; }

# Writes into $tmp/lists what is known of folder $1: its own list, and that of a run that was cut off.
lists() {
  : > "$tmp/lists" || return 1
  if is_list "$1/$list" 2> /dev/null; then cat "$1/$list" >> "$tmp/lists" || return 1; fi
  own_folders "$icons" "$theme" > "$tmp/folders" || return 1
  while read -r one; do if said "$one" "$theme" && listed "$one"; then cat "$one/$list" >> "$tmp/lists" || return 1; fi; done < "$tmp/folders"
}

# The files of folder $1 that are not as its own lists say. Without a list that is every file. A name that is a link is ours
# when it leads to the file beside it that has its sum in the list, also when that file is not there yet.
others() {
  lists "$1" || return 1
  known=''; if is_list "$1/$list" 2> /dev/null; then known=$list; fi
  foreign "$1" "$known"
}
# The same by the lists in $tmp/lists, without a word about the file $2.
foreign() {
  (cd "$1" && find . -type f -exec sha256sum {} + > "$tmp/raw" && sed 's|  \./|  |' "$tmp/raw" > "$tmp/sums" &&
   find . -type l -exec sh -c 'for f; do printf "%s\t%s\n" "${f#./}" "$(readlink "$f")"; done' sh {} + > "$tmp/links" &&
   find . ! -path . ! \( -type d -path ./cursors \) > "$tmp/raw" && sed 's|^\./||' "$tmp/raw" > "$tmp/all") || return 1
  awk -v list="$2" '
    FILENAME == ARGV[1] { said[$0]; next }
    FILENAME == ARGV[2] { if ($0 in said) good[substr($0, 67)]; next }
    FILENAME == ARGV[3] {
      split($0, part, "\t"); at = part[1]; sub(/[^\/]*$/, "", at)
      for (line in said) if (substr(line, 67) == part[1] && (substr(line, 1, 66) at part[2]) in said) good[part[1]]
      next
    }
    $0 == list || $0 in good { next }
    { print }' "$tmp/lists" "$tmp/sums" "$tmp/links" "$tmp/all"
}

# What is at $1: the sum of a file, where a link leads, or that there is nothing or something else.
is_at() {
  if [ -L "$1" ]; then say "-> $(readlink "$1")"; elif [ -f "$1" ]; then sum=$(sha256sum < "$1"); say "${sum%% *}"; elif [ -e "$1" ]; then say other; else say nothing; fi
}
# Behind each name that comes in, what others found there. Each write and each removal compares with that just before it.
as_found() {
  awk '
    FILENAME == ARGV[1] { was[substr($0, 67)] = substr($0, 1, 64); next }
    FILENAME == ARGV[2] { split($0, part, "\t"); was[part[1]] = "-> " part[2]; next }
    { print $0, ($0 in was) ? was[$0] : "nothing" }' "$tmp/sums" "$tmp/links" -
}

# Writes the names in the list of folder $1 into $tmp/files, a link after every file it could lead to.
in_order() {
  cut -c67- "$1/$list" | while read -r name; do if [ -L "$1/$name" ]; then say "2 $name"; else say "1 $name"; fi; done | sort | cut -c3- > "$tmp/files"
  [ "$(wc -l < "$tmp/files")" = "$(wc -l < "$1/$list")" ]
}
whole() { (cd "$1" && sha256sum --check --quiet "$list") > /dev/null 2>&1; }

fetch() {
  # Somebody who looks on sees how far it is.
  if command -v curl > /dev/null; then curl -fSL "$(if [ -t 2 ]; then echo --progress-bar; else echo -s; fi)" --retry 2 "$1" -o "$2"
  elif command -v wget > /dev/null; then wget -q "$1" -O "$2"
  else fail 'This needs curl or wget to fetch the set.'; fi
}

# Puts the set $1 of the website into $tmp and says its folder.
download() {
  fetch "$site/download/SHA256SUMS" "$tmp/SHA256SUMS" || fail "The checksums did not come from $site. Nothing was changed."
  want=$(grep -E "^[0-9a-f]{64}  impossible-cursors-[0-9.]+-$1-linux\.tar\.gz\$" "$tmp/SHA256SUMS" | cut -c1-64)
  [ "${#want}" = 64 ] || fail "The checksums of $site do not name $1. Nothing was changed."
  say "Fetching $1 from $site ..."
  fetch "$site/download/$1-linux.tar.gz" "$tmp/set.tar.gz" || fail "The set did not come from $site. Nothing was changed."
  [ "$(sha256sum < "$tmp/set.tar.gz" | cut -c1-64)" = "$want" ] || fail 'The set that came does not fit its checksum. Nothing was changed. Try it again later.'
  tar -tzf "$tmp/set.tar.gz" > "$tmp/names" || fail 'The set that came cannot be opened. Nothing was changed.'
  top=$(sed 's|/.*||' "$tmp/names" | sort -u)
  if ! is_theme "$top" || grep -qE '(^|/)\.\.?(/|$)' "$tmp/names"; then fail 'The set that came has files outside of its folder. Nothing was changed.'; fi
  { mkdir "$tmp/set" && tar -xzf "$tmp/set.tar.gz" -C "$tmp/set" --no-same-owner; } || fail 'The set that came cannot be opened. Nothing was changed.'
  from=$tmp/set/$top
}

# --- the two ways ---

install_set() {
  theme=$(basename "$from"); to=$icons/$theme; where=$(desktop); old=
  { is_theme "$theme" && [ -f "$from/index.theme" ]; } || fail 'There is no set beside this script. Name one: windows-11, mac, desktop or linux.'
  is_our list "$from/$list" || fail 'The list of files of this set is damaged. Download it again. Nothing was changed.'
  if [ -n "$(find "$from" -type l -exec readlink {} + | grep /)" ]; then fail 'A name in this set leads out of its folder. Nothing was changed.'; fi
  name=$(lacks "$from/$list"); if [ -n "$name" ]; then fail "This set has no pointer $name. Download it again. Nothing was changed."; fi
  whole "$from" || fail 'A file of this set is missing or is not as it was made. Download it again. Nothing was changed.'
  no_link "$to"
  if [ -e "$to" ]; then
    foreign=$(others "$to") || fail "$to cannot be read. Nothing was changed."
    if [ -n "$foreign" ]; then fail "In $to there is something that this script did not put there: $(say "$foreign" | tr '\n' ' '). Move it away and start again. Nothing was changed."; fi
  fi
  why=$(hindrance "$where")

  # step: the files, first all of them in a folder of their own
  if [ "$(cd "$from" && pwd -P)" != "$(cd "$to" 2> /dev/null && pwd -P)" ]; then
    # Its list comes first, so after a power cut each file is still known, here and there.
    { mkdir -p "$to/cursors" && lists "$to" && own_folder "$icons" "$theme" "$from/$list" && mkdir "$made/cursors"; } || fail "$to cannot be written."
    in_order "$from" || fail 'There is no room for the work of this script. Nothing was changed.'
    while read -r name; do write "$from/$name" "$made/$name" || fail "$name was not written. Is the disk full? The pointers are as they were."; done < "$tmp/files"
    # step: they take their places, when nothing of somebody else came there in the meantime
    foreign=$(others "$to") || fail "$to cannot be read. The pointers are as they were."
    if [ -n "$foreign" ]; then clear_folders "$icons" "$theme"; fail "In $to something changed while the files were written: $(say "$foreign" | tr '\n' ' '). Move it away and start again. The pointers are as they were."; fi
    { cat "$tmp/files" && say "$list"; } | as_found > "$tmp/places"
    cut -c67- "$tmp/lists" | sort -u | grep -vxF -f "$tmp/files" | as_found > "$tmp/gone"
    while read -r name was; do
      if [ "$(is_at "$to/$name")" != "$was" ]; then fail "$to/$name changed while this wrote, so it is left as it is. Move it away and start again. The pointers are as they were."; fi
      if [ "$name" = "$list" ]; then     # it is the last one, after what no set of now has
        while read -r old_name old_was; do if [ "$(is_at "$to/$old_name")" = "$old_was" ]; then rm -f "${to:?}/${old_name:?}"; fi; done < "$tmp/gone"
      fi
      mv -f "$made/$name" "$to/$name" || fail "$name was not written. Start this again."
    done < "$tmp/places"
    { clear_folders "$icons" "$theme"; } || fail "$to cannot be written. Start this again."
  fi
  whole "$to" && cmp -s "$from/$list" "$to/$list" || fail "$to is not as it should be. Is the disk full? Start this again. The pointers are as they were."
  say "$theme is installed in $icons."
  if [ "$where" != other ] && [ -z "$why" ]; then old=$(chosen "$where") || why='the setting for the pointer cannot be read'; fi

  if [ "$where" = other ] || [ -n "$why" ]; then
    if [ -n "$why" ]; then say "It is not selected: $why."; fi
    by_hand "$where" "$theme"
    [ "$where" = other ]; return
  fi
  # step: what was there before, unless that is one of ours already
  if ! ours "$old"; then remember "$where" "$old" || fail "$state cannot be written. The pointers are as they were."; fi
  # step: select it
  seen=$(chosen "$where") || fail "$(title "$where") does not say any more which pointers it uses, so they are left as they are. Start this again."
  if [ "$seen" != "$old" ]; then fail "Other pointers than ${old:-its own} were chosen in $(title "$where") just now, so they are left as they are. Start this again."; fi
  if ! choose "$where" "$theme"; then
    # Back, also when it gives no answer: then ours is what was written last. Anything else that is there now is not from here.
    if ! seen=$(chosen "$where") || [ "$seen" = "$theme" ]; then choose "$where" "$old" || true; fi
    say 'It is not selected: the desktop did not take the setting.'; by_hand "$where" "$theme"; return 1
  fi
  say "Your desktop uses it now, in place of ${old:-its own pointers}. Some programs notice it after you sign in again."
  say "To go back: sh $to/install.sh --remove"
}

remove_set() {
  to=$icons/$theme
  no_link "$to"
  if [ ! -d "$to" ]; then clear_folders "$icons" "$theme"; say "$theme is not installed. Nothing was changed."; forget; return; fi
  # Without a list and without a file it is what an installation or a removal left that was cut off.
  is_list "$to/$list" 2> /dev/null || unfinished || [ -z "$(find "$to" ! -type d)" ] || fail "$to was not put there by this script. Nothing was changed."

  # step: the pointers before it, in each desktop that uses this set, also in one that does not run now
  for desk in gnome plasma; do
    if ! now=$(chosen "$desk" 2> /dev/null); then
      if [ "$desk" = "$(desktop)" ]; then fail "Your desktop does not say which pointers it uses: $(hindrance "$desk"). Nothing was removed."; fi
      now=     # it is not installed, or only its settings are left
    fi
    if [ "$now" != "$theme" ]; then
      if at=$(names_it "$desk" "$theme"); then fail "$at cannot be read or still names $theme. Choose other pointers in $(title "$desk") first and start this again. Nothing was removed."; fi
      continue
    fi
    why=$(hindrance "$desk"); if [ -n "$why" ]; then fail "$(title "$desk") uses $theme, and it cannot be told otherwise: $why. Nothing was removed."; fi
    old=; if remembered "$desk"; then old=$(before "$desk"); fi
    seen=$(chosen "$desk") || fail "$(title "$desk") does not say any more which pointers it uses. Start this again. Nothing was removed."
    if [ "$seen" != "$theme" ]; then fail "Other pointers were chosen in $(title "$desk") just now, so they are left as they are. Start this again. Nothing was removed."; fi
    choose "$desk" "$old" || fail "$(title "$desk") did not take back ${old:-its own pointers}. Choose others in its settings and start this again. Nothing was removed."
    say "$(title "$desk") uses ${old:-its own pointers} again."
  done

  # step: its files, the list of them last
  { others "$to" > "$tmp/foreign" && cut -c67- "$tmp/lists" > "$tmp/raw" && sort -u "$tmp/raw" > "$tmp/files"; } || fail "$to cannot be read. No file was removed."
  if is_list "$to/$list" 2> /dev/null; then say "$list" >> "$tmp/files"; fi
  { grep -vxF -f "$tmp/foreign" "$tmp/files" > "$tmp/mine"; [ $? -le 1 ]; } && as_found < "$tmp/mine" > "$tmp/places" || fail "$to cannot be read. No file was removed."
  while read -r name was; do
    if [ "$was" = nothing ]; then continue; fi
    if [ "$(is_at "$to/$name")" != "$was" ]; then say "$name" >> "$tmp/foreign"; continue; fi
    rm -f "${to:?}/${name:?}" || fail "$to/$name cannot be removed. Start this again."
  done < "$tmp/places"
  clear_folders "$icons" "$theme"; rmdir "$to/cursors" "$to" 2> /dev/null || true
  say "$theme is removed."
  if [ -s "$tmp/foreign" ]; then say "In $to these files stay, because this script did not put them there or they were changed: $(tr '\n' ' ' < "$tmp/foreign")"; fi
  # step: the record, after the last set
  forget
}

# What was there before is needed as long as one of ours is installed.
forget() {
  for folder in "$icons"/Impossible-*; do if [ -f "$folder/$list" ]; then return; fi; done
  if ! as_it_was; then say "$state/before stays, because it is not as it was when this began."; elif [ -s "$tmp/was" ]; then rm -f "${state:?}/before"; fi
}

main() {
  trap - EXIT
  set -u
  remove='' name=''
  for word in "$@"; do
    case $word in
      --remove) remove=yes ;;
      windows-11) name=$word theme=Impossible-Windows-11 ;;
      mac) name=$word theme=Impossible-Mac ;;
      desktop) name=$word theme=Impossible-Desktop ;;
      linux) name=$word theme=Impossible-Linux ;;
      *) fail "There is no set '$word'. Name one: windows-11, mac, desktop or linux. A set in another colour comes from $site, with this script inside." ;;
    esac
  done
  for tool in sha256sum flock awk; do command -v $tool > /dev/null || fail "This needs the program $tool. Nothing was changed."; done
  trap tidy EXIT; trap 'exit 1' HUP INT TERM
  { tmp=$(mktemp -d) && mkdir -p "$state"; } || fail "$state cannot be written. Nothing was changed."
  lock || fail 'This script is still at work in another window. Nothing was changed.'
  if [ -e "$state/before" ] || [ -L "$state/before" ]; then
    if [ -e "$state/before" ] && [ ! -r "$state/before" ]; then fail "$state/before cannot be read, and it says which pointers you had. Nothing was changed."; fi
    if ! is_our before "$state/before"; then fail "$state/before is not a file of this script. Move it away and start again. Nothing was changed."; fi
  fi
  { : > "$tmp/was" && if [ -e "$state/before" ]; then cp "$state/before" "$tmp/was"; fi; } || fail "$tmp cannot be written. Nothing was changed."
  clear_folders "$state" before || fail "$state cannot be written. Nothing was changed."
  from=$(cd "$(dirname "$0")" && pwd -P)
  if [ -n "$remove" ]; then
    if [ -z "$name" ]; then theme=$(basename "$from"); is_theme "$theme" || fail 'Name the set to remove: windows-11, mac, desktop or linux.'; fi
    remove_set
  else
    if [ -n "$name" ]; then download "$name"; fi
    install_set
  fi
}

# The last sign of the script closes this: without it nothing here runs.
{ main "$@"; exit; }
