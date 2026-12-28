#!/usr/bin/env bash
# The check in all three browsers on a computer that lacks the libraries of WebKit: all.sh build/site [--every]
# It runs in the container that Playwright publishes for this version, as you, in this folder and without a network. It takes
# one core, because others work on the same computer: CPUS=4 all.sh build/site gives it four.
set -eu
cd "$(dirname "$0")/../../.."
version=$(node -p "require('./tools/common/browser/package.json').dependencies['playwright-core']")
in=(docker run --rm --init --ipc=host --network none --cpus "${CPUS:-1}" --user "$(id -u):$(id -g)" --env HOME=/tmp --env ENGINES --env TRACES --env CHECK_LIMIT --volume "$PWD:$PWD" --workdir "$PWD" "mcr.microsoft.com/playwright:v$version-noble")
if [ "${1:-}" = --test ]; then ENGINES=chromium,firefox,webkit exec "${in[@]}" node --test tools/common/browser/check.test.mjs; fi
exec "${in[@]}" node tools/common/browser/check.mjs "$@" --all
