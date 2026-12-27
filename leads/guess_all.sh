#!/bin/sh
# Look for unlisted websites in several cantons, one after the other: sh guess_all.sh SH JU ...
# Can be repeated at any time: what was fetched and looked up before is remembered.
cd "$(dirname "$0")" || exit 1
mkdir -p data/log
for c in "$@"; do
  { python3 build.py "$c" refresh && python3 build.py "$c" fetch 3000 && python3 build.py "$c" guess 3000; } > "data/log/guess_$c.log" 2>&1
  echo "$(date -u +%H:%M:%S) $c: $(tail -n 1 "data/log/guess_$c.log")"
done
