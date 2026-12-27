#!/bin/bash
# Extracts the archives of a build of the website and tests their installer; then sets and installers that are wrong have to fail.
#   tests/install_linux_all.sh <build of the website> <rules|gnome|plasma|mouse>
set -euo pipefail
here=$(dirname "$(realpath "$0")") site=$(realpath "$1") what=$2 work=$(mktemp -d)
trap 'rm -rf "${work:?}"' EXIT
mkdir "$work/sets"; for pack in "$site"/download/*-linux.tar.gz; do tar -xzf "$pack" -C "$work/sets"; done
# The way of docs/use.md that needs no terminal: System Settings of a running Plasma, a mouse, a plain set and one in a colour that the website made.
if [ "$what" = mouse ]; then
  for pack in "$site/download/desktop-linux.tar.gz" "$site/download/mac-7a2be2-ffffff-2-linux.tar.gz"; do [ -f "$pack" ] || { echo "$pack is not there: tests/make_own.sh $1 makes it" >&2; exit 1; }; done
  for desk in plasma plasma-mouse; do docker build --quiet --tag "cursors-$desk" --file "$here/desktops/$desk.Dockerfile" "$here/desktops" || { sleep 30; docker build --quiet --tag "cursors-$desk" --file "$here/desktops/$desk.Dockerfile" "$here/desktops"; }; done
  one() {
    local case=$1; shift; mkdir -m 777 "$work/$case"
    timeout 300 docker run --rm --init "$@" --volume "$here:/tests:ro" --volume "$here/../docs/use.md:/docs/use.md:ro" --volume "$site/download:/sets:ro" --volume "$work/$case:/out" \
      cursors-plasma-mouse bash /tests/desktops/plasma_mouse.sh "$case" /docs/use.md /sets /out > "$work/$case.log" 2>&1 || echo "$case ends with $?" >> "$work/$case.log"
  }
  cases=(plain coloured cancel broken full locked unapplied); bad=0
  for ((i = 0; i < ${#cases[@]}; i += 2)); do      # two sessions at a time
    for case in "${cases[@]:i:2}"; do if [ "$case" = full ]; then one full --tmpfs /home/person/.icons:size=300k,mode=1777 & else one "$case" & fi; done; wait
  done
  for case in "${cases[@]}"; do
    echo "== $case"; grep -E '^(ok|WRONG|all right|theme)' "$work/$case.log" | cut -c1-600 || true
    # PLANTED: without Apply the screen has to keep its pointer, and the test has to say so.
    if [ "$case" = unapplied ]; then grep -q '^WRONG the screen shows the arrow of the set' "$work/$case.log" || { echo 'a set that is not applied was not noticed'; bad=1; }
    elif ! grep -qx 'all right' "$work/$case.log" || grep -q ' ends with ' "$work/$case.log"; then tail -30 "$work/$case.log" | cut -c1-400; bad=1; fi
  done
  exit "$bad"
fi
if [ "$what" = rules ]; then run() { bash "$here/install_linux.sh" "$1" "$site"; }
else
  build() { docker build --quiet --tag "cursors-$what" --file "$here/desktops/$what.Dockerfile" "$here/desktops"; }
  build || { sleep 30; build; }     # a mirror of Fedora that does not answer once is no fault of a set
  run() { timeout 900 docker run --rm --init --volume "$here:/tests:ro" --volume "$here/../docs/use.md:/docs/use.md:ro" --volume "$1:/sets:ro" --volume "$site:/site:ro" "cursors-$what" bash /tests/install_desktop.sh "$what" /sets /site; }
fi
run "$work/sets"
# PLANTED: what is wrong, and what the test has to say about it. The list of sums is made anew, so only the test can find it.
wrong() {
  local case=$1 said=$2 mac=$work/$1/Impossible-Mac; cp -r "$work/sets" "$work/$case"; shift 2; (cd "$mac" && "$@")
  ! diff -r "$work/sets/Impossible-Mac" "$mac" > /dev/null || { echo "$case is not planted"; exit 1; }
  (cd "$mac" && find . ! -type d ! -name files.sha256 | sed 's|^\./||' | LC_ALL=C sort | xargs sha256sum > files.sha256)
  local out; if out=$(PART=${PART:-} run "$work/$case" 2>&1); then echo "$case was not noticed"; exit 1; fi
  [[ $out == *"$said"* ]] || { echo "$case: it said $out"; exit 1; }
  echo "refused: $case"
}
# Each change has to find its line: one that finds none leaves a fault out, and the rest of the case would hide that.
plant() { local one; for one; do cp install.sh ../was; sed -i "$one" install.sh; if cmp -s ../was install.sh; then echo "not planted: $one" >&2; exit 1; fi; rm ../was; done; }
if [ "$what" = rules ]; then export PART=gnome; fi
wrong 'a set that is not selected' 'is not chosen' plant 's/^  if ! choose "\$where" "\$theme"; then/  if false; then/'
wrong 'a record that is not brought back' 'did not go back' plant 's/^    choose "\$desk" "\$old" || fail/    true || fail/'
wrong 'a file that is not copied' 'is not whole' plant 's|^      mv -f "\$made/\$name" "\$to/\$name"|      [ "$name" = cursors/wait ] \|\| mv -f "$made/$name" "$to/$name"|' 's/^  whole "\$to" && /  true || /'
missing() { rm cursors/default cursors/left_ptr; for n in cursors/*; do [ -e "$n" ] || rm "$n"; done; plant 's/^lacks() { for one in .needed; do/lacks() { for one in pointer; do/'; }
if [ "$what" != rules ]; then wrong 'a pointer that is missing' 'does not open the files' missing; fi
