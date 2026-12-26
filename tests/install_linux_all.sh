#!/bin/bash
# Extracts the archives of a build of the website and tests their installer; then sets and installers that are wrong have to fail.
#   tests/install_linux_all.sh <build of the website> <rules|gnome|plasma>
set -euo pipefail
here=$(dirname "$(realpath "$0")") site=$(realpath "$1") what=$2 work=$(mktemp -d)
trap 'rm -rf "${work:?}"' EXIT
mkdir "$work/sets"; for pack in "$site"/download/*-linux.tar.gz; do tar -xzf "$pack" -C "$work/sets"; done
if [ "$what" = rules ]; then run() { bash "$here/install_linux.sh" "$1" "$site"; }
else
  docker build --quiet --tag "cursors-$what" --file "$here/desktops/$what.Dockerfile" "$here/desktops"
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
if [ "$what" = rules ]; then export PART=gnome; fi
wrong 'a set that is not selected' 'is not chosen' sed -i 's/^  if ! choose "\$where" "\$theme"; then/  if false; then/' install.sh
wrong 'a record that is not brought back' 'did not go back' sed -i 's/^    choose "\$desk" "\$old" || fail/    true || fail/' install.sh
wrong 'a file that is not copied' 'is not whole' sed -i -e 's|^    while read -r name; do mv -f "\$made/\$name" "\$to/\$name"|    while read -r name; do [ "$name" = cursors/wait ] \|\| mv -f "$made/$name" "$to/$name"|' -e 's/^  whole "\$to" && /  true || /' install.sh
if [ "$what" != rules ]; then wrong 'a pointer that is missing' 'does not open the files' sh -c 'rm cursors/default cursors/left_ptr; for n in cursors/*; do [ -e "$n" ] || rm "$n"; done; sed -i "s/^lacks() { for one in .needed; do/lacks() { for one in pointer; do/" install.sh'; fi
