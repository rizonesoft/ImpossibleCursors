#!/bin/bash
# Extracts the archives of a build of the website and tests their installer; then sets and installers that are wrong have to fail.
#   tests/install_linux_all.sh <build of the website> <rules|gnome|plasma>
set -euo pipefail
here=$(dirname "$(realpath "$0")") site=$(realpath "$1") what=$2 work=$(mktemp -d)
trap 'rm -rf "${work:?}"' EXIT
mkdir "$work/sets"; for pack in "$site"/download/*-linux.tar.gz; do tar -xzf "$pack" -C "$work/sets"; done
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
