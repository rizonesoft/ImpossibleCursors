#!/bin/sh
# Installs a set of pointers of Impossible Cursors for you alone, selects it in GNOME or KDE Plasma, and removes it again.
#   sh install.sh               the set in whose folder this script lies
#   sh install.sh desktop       fetches the set: windows-11, mac, desktop or linux
#   sh install.sh --remove      the pointers before it come back; with a name for that set
# Everything stands in functions, so a script that arrived cut in half does nothing.

site=${IMPOSSIBLE_CURSORS_SITE:-https://cursors.impossibleos.co}
icons=${XDG_DATA_HOME:-${HOME:?}/.local/share}/icons
state=${XDG_STATE_HOME:-${HOME:?}/.local/state}/impossible-cursors
list=files.sha256
tab=$(printf '\t')
tmp='' held=''

say() { printf '%s\n' "$*"; }
fail() { printf '%s\n' "$*" >&2; exit 1; }
tidy() {
  if [ -n "$tmp" ]; then rm -rf "${tmp:?}"; fi
  if [ -n "$held" ] && [ ! -f "$state/before" ]; then rm -f "${state:?}/lock"; fi
  rmdir "$state" 2>/dev/null || true
}

# --- the desktops ---

desktop() {
  case ":${XDG_CURRENT_DESKTOP:-}:" in
    *:GNOME:* | *:GNOME-Classic:*) echo gnome ;;
    *:KDE:*) echo plasma ;;
    *) echo other ;;
  esac
}
kde() { for n in 6 5; do if command -v "k$1config$n" > /dev/null; then echo "k$1config$n"; return; fi; done; return 1; }
gnome_key='org.gnome.desktop.interface cursor-theme'

# The theme that was chosen in a desktop, or nothing when none was: then the desktop shows its own.
chosen() {
  case $1 in
    gnome)
      now=$(gsettings get $gnome_key) && own=$(GSETTINGS_BACKEND=memory gsettings get $gnome_key) || return 1
      if [ "$now" != "$own" ]; then now=${now#\'}; say "${now%\'}"; fi ;;
    plasma) "$(kde read)" --file kcminputrc --group Mouse --key cursorTheme ;;
  esac
}

# Selects a theme, or none as before, and reads it back.
choose() {
  case $1 in
    gnome) if [ -n "$2" ]; then gsettings set $gnome_key "$2"; else gsettings reset $gnome_key; fi ;;
    plasma)
      plasma-apply-cursortheme "${2:-breeze_cursors}" > /dev/null
      if [ -z "$2" ]; then "$(kde write)" --file kcminputrc --group Mouse --key cursorTheme --delete; fi ;;
  esac || return 1
  [ "$(chosen "$1")" = "$2" ]
}

# Says why a desktop cannot be told, or nothing.
hindrance() {
  case $1 in
    gnome)
      command -v gsettings > /dev/null || { say 'the program gsettings is missing'; return; }
      [ "$(gsettings writable $gnome_key 2> /dev/null)" = true ] || say 'the setting for the pointer cannot be changed' ;;
    plasma)
      for n in read write; do kde $n > /dev/null || { say "the program k${n}config6 is missing"; return; }; done
      command -v plasma-apply-cursortheme > /dev/null || say 'the program plasma-apply-cursortheme is missing' ;;
  esac
}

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
remember() {
  { if [ -f "$state/before" ]; then grep -v "^$1$tab" "$state/before" || true; fi; printf '%s\t%s\n' "$1" "$2"; } > "$state/before.new" && mv "$state/before.new" "$state/before"
}

# --- files ---

# A theme here is a folder Impossible-Something. A name from outside is never part of a path before this.
is_theme() { case $1 in Impossible-*[!A-Za-z0-9-]* | Impossible-) return 1 ;; Impossible-*) ;; *) return 1 ;; esac; }
ours() { is_theme "$1" && [ -f "$icons/$1/$list" ]; }

# Whether each line of a list is a sum and a plain name in the theme or in its cursors/.
sound() { [ -s "$1" ] && ! grep -qvE '^[0-9a-f]{64}  (cursors/)?[A-Za-z0-9_+][A-Za-z0-9._+-]*$' "$1"; }

# The files of folder $1 that are not as one of the lists $2 and $3 says. A name that is a link is ours when it leads to
# the file beside it that has its sum in the list, also when that file is not there yet.
others() {
  (cd "$1" && find . -type f -exec sha256sum {} + | sed 's|  \./|  |' > "$tmp/sums"
   find . -type l -exec sh -c 'for f; do printf "%s\t%s\n" "${f#./}" "$(readlink "$f")"; done' sh {} + > "$tmp/links"
   find . ! -type d | sed 's|^\./||' > "$tmp/all")
  cat "$2" "$3" 2> /dev/null > "$tmp/lists" || true
  awk -v list="$list" '
    FILENAME == ARGV[1] { said[$0]; name[substr($0, 67)]; next }
    FILENAME == ARGV[2] { if ($0 in said) good[substr($0, 67)]; next }
    FILENAME == ARGV[3] {
      split($0, part, "\t"); at = part[1]; sub(/[^\/]*$/, "", at)
      for (line in said) if (substr(line, 67) == part[1] && (substr(line, 1, 66) at part[2]) in said) good[part[1]]
      next
    }
    { plain = $0; sub(/\.new$/, "", plain) }
    $0 == list || $0 == list ".new" || $0 in good || (plain != $0 && plain in name) { next }
    { print }' "$tmp/lists" "$tmp/sums" "$tmp/links" "$tmp/all"
}

# The names in the list $2 of folder $1, a link after every file it could lead to.
in_order() { cut -c67- "$2" | while read -r name; do if [ -L "$1/$name" ]; then say "2 $name"; else say "1 $name"; fi; done | sort | cut -c3-; }

fetch() {
  if command -v curl > /dev/null; then curl -fsSL --retry 2 "$1" -o "$2"
  elif command -v wget > /dev/null; then wget -q "$1" -O "$2"
  else fail 'This needs curl or wget to fetch the set.'; fi
}

# Puts the set $1 of the website into $tmp and says its folder.
download() {
  fetch "$site/download/SHA256SUMS" "$tmp/SHA256SUMS" || fail "The checksums did not come from $site. Nothing was changed."
  want=$(grep -E "^[0-9a-f]{64}  impossible-cursors-[0-9.]+-$1-linux\.tar\.gz\$" "$tmp/SHA256SUMS" | cut -c1-64)
  [ "${#want}" = 64 ] || fail "The checksums of $site do not name $1. Nothing was changed."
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
  sound "$from/$list" || fail 'The list of files of this set is damaged. Download it again. Nothing was changed.'
  if [ -n "$(find "$from" -type l -exec readlink {} + | grep /)" ]; then fail 'A name in this set leads out of its folder. Nothing was changed.'; fi
  (cd "$from" && sha256sum --check --quiet "$list") > /dev/null 2>&1 || fail 'A file of this set is missing or is not as it was made. Download it again. Nothing was changed.'
  if [ -L "$to" ]; then fail "$to is a link to another place. Nothing was changed."; fi
  if [ -e "$to" ]; then
    foreign=$(others "$to" "$from/$list" "$to/$list")
    if [ -n "$foreign" ]; then fail "In $to there is something that this script did not put there: $(say "$foreign" | tr '\n' ' '). Move it away and start again. Nothing was changed."; fi
  fi
  why=$(hindrance "$where")
  if [ "$where" != other ] && [ -z "$why" ]; then old=$(chosen "$where") || why='the setting for the pointer cannot be read'; fi

  # step: the files, first all of them beside the old ones
  if [ "$(cd "$from" && pwd -P)" != "$(cd "$to" 2> /dev/null && pwd -P)" ]; then
    { mkdir -p "$to/cursors" && cp "$from/$list" "$to/$list.new"; } || fail "$to cannot be written."
    in_order "$from" "$from/$list" > "$tmp/files"
    while read -r name; do cp -P "$from/$name" "$to/$name.new" || fail "$name was not written. Is the disk full? The pointers are as they were."; done < "$tmp/files"
    # step: they take their places
    : > "$tmp/gone"
    if [ -f "$to/$list" ] && sound "$to/$list"; then cut -c67- "$to/$list" | grep -vxF -f "$tmp/files" > "$tmp/gone" || true; fi
    while read -r name; do mv -f "$to/$name.new" "$to/$name" || fail "$name was not written. Start this again."; done < "$tmp/files"
    while read -r name; do rm -f "${to:?}/${name:?}"; done < "$tmp/gone"
    mv -f "$to/$list.new" "$to/$list"
  fi
  say "$theme is installed in $icons."

  if [ "$where" = other ] || [ -n "$why" ]; then
    if [ -n "$why" ]; then say "It is not selected: $why."; fi
    by_hand "$where" "$theme"
    [ "$where" = other ]; return
  fi
  # step: what was there before, unless that is one of ours already
  if ! ours "$old"; then remember "$where" "$old" || fail "$state cannot be written. The pointers are as they were."; fi
  # step: select it
  if ! choose "$where" "$theme"; then
    choose "$where" "$old" || true
    say 'It is not selected: the desktop did not take the setting.'; by_hand "$where" "$theme"; return 1
  fi
  say "Your desktop uses it now, in place of ${old:-its own pointers}. Some programs notice it after you sign in again."
  say "To go back: sh $to/install.sh --remove"
}

remove_set() {
  to=$icons/$theme; where=$(desktop)
  if [ -L "$to" ]; then fail "$to is a link to another place. Nothing was changed."; fi
  if [ ! -d "$to" ]; then say "$theme is not installed. Nothing was changed."; forget; return; fi
  # Without a list and without a file it is what an installation or a removal left that was cut off.
  [ -f "$to/$list" ] || [ -f "$to/$list.new" ] || [ -z "$(find "$to" ! -type d)" ] || fail "$to was not put there by this script. Nothing was changed."

  # step: the pointers before it
  if [ "$where" != other ] && [ -z "$(hindrance "$where")" ] && [ "$(chosen "$where")" = "$theme" ]; then
    old=; if remembered "$where"; then old=$(before "$where"); fi
    choose "$where" "$old" || fail "The desktop did not take back ${old:-its own pointers}. Choose others in its settings and start this again."
    say "Your desktop uses ${old:-its own pointers} again."
  fi

  # step: its files, the list of them last
  others "$to" "$to/$list" "$to/$list.new" > "$tmp/foreign"
  for one in "$to/$list" "$to/$list.new"; do if sound "$one"; then cut -c67- "$one"; fi; done 2> /dev/null | sort -u > "$tmp/files"
  grep -vxF -f "$tmp/foreign" "$tmp/files" > "$tmp/mine" || true
  while read -r name; do rm -f "${to:?}/${name:?}.new" "${to:?}/${name:?}" || fail "$to/$name cannot be removed. Start this again."; done < "$tmp/mine"
  while read -r name; do rm -f "${to:?}/${name:?}.new"; done < "$tmp/files"
  rm -f "${to:?}/$list.new" "${to:?}/$list"; rmdir "$to/cursors" "$to" 2> /dev/null || true
  say "$theme is removed."
  if [ -s "$tmp/foreign" ]; then say "In $to these files stay, because this script did not put them there or they were changed: $(tr '\n' ' ' < "$tmp/foreign")"; fi
  # step: the record, after the last set
  forget
}

# What was there before is needed as long as one of ours is installed.
forget() {
  for folder in "$icons"/Impossible-*; do if ours "$(basename "$folder")"; then return; fi; done
  rm -f "${state:?}/before" "${state:?}/before.new"
}

main() {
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
  command -v sha256sum > /dev/null || fail 'This needs the program sha256sum.'
  trap tidy EXIT; trap 'exit 1' HUP INT TERM
  { tmp=$(mktemp -d) && mkdir -p "$state"; } || fail "$state cannot be written. Nothing was changed."
  if command -v flock > /dev/null; then exec 9> "$state/lock"; flock -n 9 || fail 'This script is still at work in another window. Nothing was changed.'; held=yes; fi
  from=$(cd "$(dirname "$0")" && pwd -P)
  if [ -n "$remove" ]; then
    if [ -z "$name" ]; then theme=$(basename "$from"); is_theme "$theme" || fail 'Name the set to remove: windows-11, mac, desktop or linux.'; fi
    remove_set
  else
    if [ -n "$name" ]; then download "$name"; fi
    install_set
  fi
}

main "$@"
