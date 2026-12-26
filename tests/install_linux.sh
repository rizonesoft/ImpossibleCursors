#!/bin/bash
# Installs and removes packed themes as a person does, and compares every file and the setting.
#   tests/install_linux.sh <folder with extracted themes> <build of the website> [gnome|plasma]
# With a desktop: its own tools and its running compositor. Without: small stand-ins for both, in a home of its own.
set -Eeuo pipefail
trap 'echo "WRONG: stopped at line $LINENO: $BASH_COMMAND. It said: ${said:-}" >&2' ERR
sets=$(realpath "$1") site=$(realpath "$2") real=${3:-}
if [ -z "$real" ] && [ -z "${PART:-}" ]; then     # each part has a home of its own, and they run side by side
  for part in gnome plasma faults install removal web; do (PART=$part; export PART; exec bash "$0" "$@") & jobs="${jobs:-} $!"; done
  bad=0; for job in $jobs; do wait "$job" || bad=1; done; exit $bad
fi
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
held=$XDG_CONFIG_HOME/gnome
case $1 in
  get) if [ "${GSETTINGS_BACKEND:-}" != memory ] && [ -f "$held" ]; then echo "'$(cat "$held")'"; else echo "'Adwaita'"; fi ;;
  set) [ ! -e "$XDG_CONFIG_HOME/deaf" ] || exit 0; printf %s "$4" > "$held" ;;
  reset) rm -f "$held" ;;
  writable) if [ -e "$XDG_CONFIG_HOME/locked" ]; then echo false; else echo true; fi ;;
esac
F
  printf '#!/bin/sh\ncat "$XDG_CONFIG_HOME/plasma" 2> /dev/null || true\n' > "$work/bin/kreadconfig6"
  printf '#!/bin/sh\nrm -f "$XDG_CONFIG_HOME/plasma"\n' > "$work/bin/kwriteconfig6"
  printf '#!/bin/sh\necho "$1" > "$XDG_CONFIG_HOME/plasma"\n' > "$work/bin/plasma-apply-cursortheme"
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
# A set that is not whole.
for case in missing name changed list path link; do
  rm -rf "${work:?}/broken"; mkdir "$work/broken"; cp -r "$mac" "$work/broken/"; b=$work/broken/Impossible-Mac
  case $case in
    missing) rm "$b/cursors/default" ;; name) rm "$b/cursors/left_ptr" ;; changed) cp "$b/cursors/wait" "$b/cursors/default" ;; list) echo nothing > "$b/files.sha256" ;;
    path) echo "$(printf '0%.0s' {1..64})  ../outside" >> "$b/files.sha256" ;; link) ln -sf ../../../../etc/hosts "$b/cursors/left_ptr" ;;
  esac
  run 1 sh "$b/install.sh"; kept "$case"
done
# The desktop says no: installed, not chosen, and the way to choose it.
touch "$XDG_CONFIG_HOME/locked"; run 1 sh "$mac/install.sh"; is 'a locked setting is not told' says 'cannot be changed'; rm "$XDG_CONFIG_HOME/locked"; run 0 sh "$mac/install.sh" --remove; kept locked
touch "$XDG_CONFIG_HOME/deaf"; run 1 sh "$mac/install.sh"; is 'a setting that was not taken is not told' says 'did not take'; rm "$XDG_CONFIG_HOME/deaf"; run 0 sh "$mac/install.sh" --remove; kept deaf
run 0 env XDG_CURRENT_DESKTOP=XFCE sh "$mac/install.sh"; is 'another desktop is not told' says 'has its own place'; run 0 env -u XDG_CURRENT_DESKTOP sh "$mac/install.sh" --remove; kept 'another desktop'
# A second run beside the first.
mkdir -p "$XDG_STATE_HOME/impossible-cursors"; (flock 9; sleep 3) 9> "$XDG_STATE_HOME/impossible-cursors/lock" & sleep .5; run 1 sh "$mac/install.sh"; is 'two at once' says 'another window'; wait $!; rm -r "${XDG_STATE_HOME:?}/impossible-cursors"; kept 'two at once'
ready; fi
# A power cut after each command that changes something: the theme that is chosen is there, and the same command goes on.
mkdir "$work/cut"
for tool in cp mv rm rmdir mkdir gsettings; do printf '#!/bin/sh\nn=$(($(cat "$CUT" 2> /dev/null || echo 0) + 1)); echo $n > "$CUT"\nif [ $n -gt "$AT" ]; then kill -9 $(cat "$CUT.pid"); exit 1; fi\nexec "%s" "$@"\n' "$(command -v $tool)" > "$work/cut/$tool"; done; chmod +x "$work/cut/"*
cut_at() { { AT=$1; shift; rm -f "$work/n"; CUT=$work/n AT=$AT PATH=$work/cut:$PATH sh -c 'echo $$ > "$CUT.pid"; exec sh "$@"' sh "$@" 9>&- || true; [ "$(cat "$work/n" 2> /dev/null || echo 0)" -gt "$AT" ]; } > /dev/null 2>&1; }
steady() { local t; t=$(now gnome); case $t in Impossible-*) is "$1: the chosen theme has no files" [ -s "$icons/$t/cursors/default" ] ;; esac; }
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
get() { sh -c "curl -fsSL $IMPOSSIBLE_CURSORS_SITE/install.sh -o install-cursors.sh && sh install-cursors.sh $1"; }
for one in windows-11:Windows-11 mac:Mac desktop:Desktop linux:Linux; do
  run 0 get "${one%:*}"; is "$one is not chosen" [ "$(now gnome)" = "Impossible-${one#*:}" ]; is "$one is not whole" whole "Impossible-${one#*:}"
  run 0 env IMPOSSIBLE_CURSORS_SITE=http://127.0.0.1:1 sh install-cursors.sh --remove "${one%:*}"; kept "$one"
done
run 1 get yellow; is 'an unknown name is not told' says "no set 'yellow'"; run 1 env IMPOSSIBLE_CURSORS_SITE=http://127.0.0.1:1 sh install-cursors.sh mac; kept 'no website'
run 1 sh install-cursors.sh; is 'a script without a set does not say so' says 'Name one'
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
lines=$(wc -l < "$site/install.sh"); for ((n = 1; n < lines; n += 7)); do head -n $n "$site/install.sh" > half.sh; sh half.sh mac > /dev/null 2>&1 || true; done; kept 'half a script'
size=$(wc -c < "$site/install.sh"); for ((n = 10; n < size - 12; n += 611)); do head -c $n "$site/install.sh" > half.sh; sh half.sh mac > /dev/null 2>&1 || true; done; kept 'a script cut anywhere'
ready
