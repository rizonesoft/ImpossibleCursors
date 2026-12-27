#!/usr/bin/env bash
# Runs a command in the distribution whose librsvg drew the pointers, as tests.yml and release.yml do: the website renders
# the parts of the colours, and another version of librsvg would give other bytes. Only the installation is done by root: the
# command runs as the owner of this folder, because nothing is closed to root and a test of a closed folder would mean nothing.
#   .github/drawn.sh python3 tools/website.py --out build/site
set -euo pipefail
image=ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd
docker run --rm --volume "$PWD:/work" --workdir /work --env OWNER="$(id -u):$(id -g)" --env DEBIAN_FRONTEND=noninteractive "$image" bash -euo pipefail -c '
  apt-get update -q > /dev/null
  apt-get install -qy --no-install-recommends ca-certificates git librsvg2-bin libxcursor1 nodejs python3 python3-pip > /dev/null
  git config --system --add safe.directory /work
  python3 -m pip install --break-system-packages --quiet -r requirements.txt
  mkdir -m 777 /home/drawn
  HOME=/home/drawn exec setpriv --reuid "${OWNER%:*}" --regid "${OWNER#*:}" --clear-groups "$@"' drawn "$@"
