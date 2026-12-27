#!/bin/bash
# Makes three sets as the pages of the website make them, beside the ready ones: one in a ready colour, one in a colour of nobody's list and one that inverts.
#   tests/make_own.sh <build of the website>
set -euo pipefail
cd "$(dirname "$0")/.."; site=$(realpath "$1")
own='"look": {"fill": "#7A2BE2", "edge": "#FFFFFF", "wide": 2}, "names": {"title": "Mac, #7A2BE2 with an extra bold edge in #FFFFFF", "id": "mac-7a2be2-ffffff-2", "theme": "Mac 7A2BE2 FFFFFF 2", "line": ""}'
node tests/make.mjs "$site/parts" mac "$site/download" '[
  {"kind": "windows.zip", "file": "mac-7a2be2-ffffff-2-windows.zip", '"$own"'},
  {"kind": "linux.tar.gz", "file": "mac-7a2be2-ffffff-2-linux.tar.gz", '"$own"'},
  {"kind": "windows.zip", "file": "mac-white-windows.zip", "look": {"fill": "#FFFFFF", "edge": "#000000", "wide": false},
   "names": {"title": "Mac, white with a black edge", "id": "mac-white", "theme": "Mac White", "line": ""}}]'
node tests/make.mjs "$site/parts" desktop "$site/download" '[
  {"kind": "windows.zip", "file": "desktop-inverted-0-windows.zip", "look": {"invert": true, "wide": 0},
   "names": {"title": "Desktop, inverted", "id": "desktop-inverted-0", "theme": "Desktop Inverted 0", "line": ""}}]'
