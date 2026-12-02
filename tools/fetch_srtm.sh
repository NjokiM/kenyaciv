#!/bin/bash
# One-off: download the SRTM skadi tiles covering the Kenya map bbox.
# Resumable (curl -C -), validates gzip + exact 3601x3601 int16 payload.
set -u
cd "$(dirname "$0")/.." || exit 1
DIR=data/raw/srtm_1arcsec
mkdir -p "$DIR"
EXPECT=$((2*3601*3601))

need_tile() {
  local n="$1" f="$DIR/$1.hgt.gz"
  [ -s "$f" ] && [ "$(gzip -dc "$f" 2>/dev/null | wc -c | tr -d ' ')" = "$EXPECT" ] && return 1
  return 0
}

fetch_one() {
  local name="$1"
  local out="$DIR/${name}.hgt.gz" part="$DIR/${name}.hgt.gz.part"
  need_tile "$name" || { echo "ok   $name"; return 0; }
  local pref="${name:0:3}"
  local url="https://s3.amazonaws.com/elevation-tiles-prod/skadi/${pref}/${name}.hgt.gz"
  for attempt in 1 2 3 4 5 6 7 8; do
    curl -sf -C - --max-time 900 --connect-timeout 20 -o "$part" "$url"
    if [ -s "$part" ]; then
      local got
      got=$(gzip -dc "$part" 2>/dev/null | wc -c | tr -d ' ')
      if [ "$got" = "$EXPECT" ]; then mv "$part" "$out"; echo "ok   $name"; return 0; fi
    fi
    sleep 2
  done
  echo "FAIL $name"
  return 1
}
export -f need_tile fetch_one
export DIR EXPECT

TILES=$(python3 - <<'PY'
import json
d = json.load(open("web/data/counties.json"))
tiles = set()
for c in d["counties"]:
    b = c.get("bbox")
    if not b: continue
    x0, y0, x1, y1 = b
    for lat in range(int(y0 // 1), int(y1 // 1) + 1):
        for lon in range(int(x0 // 1), int(x1 // 1) + 1):
            tiles.add((lat, lon))
for lat, lon in sorted(tiles, key=lambda t: (-t[0], t[1])):
    print(("N%02d" % lat if lat >= 0 else "S%02d" % -lat) + ("E%03d" % lon if lon >= 0 else "W%03d" % -lon))
PY
)
echo "tiles to consider: $(echo "$TILES" | wc -l | tr -d ' ')"
echo "$TILES" | xargs -P 24 -n 1 bash -c 'fetch_one "$0"'
echo "COMPLETE: $(ls "$DIR"/*.hgt.gz 2>/dev/null | wc -l | tr -d ' ')/$(echo "$TILES" | wc -l | tr -d ' ')"
echo "SIZE: $(du -sh "$DIR" | cut -f1)"
