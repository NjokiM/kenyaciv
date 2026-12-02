#!/bin/bash
# Capture the two kenyaciv reference screenshots with a throwaway Chrome profile.
set -u
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
OUT_DIR="${1:-/tmp}"
shot() {
  local url="$1" out="$2" prof="$3"
  rm -rf "$prof" "$out"
  "$CHROME" --headless=new --disable-gpu --hide-scrollbars \
    --user-data-dir="$prof" --window-size=1720,1080 --virtual-time-budget=9000 \
    --screenshot="$out" "$url" >"$prof.log" 2>&1 &
  local pid=$!
  for _ in $(seq 1 90); do
    [ -s "$out" ] && break
    sleep 0.3
  done
  sleep 0.5
  kill "$pid" 2>/dev/null
  wait "$pid" 2>/dev/null
  if [ -s "$out" ]; then
    echo "OK   $out $(wc -c <"$out" | tr -d ' ') bytes"
  else
    echo "FAIL $out (see $prof.log)"
  fi
  grep -icE "uncaught|SyntaxError|TypeError" "$prof.log" 2>/dev/null | sed "s/^/     js-errors: /"
}

shot "http://127.0.0.1:8765/?v=4#terrain" "$OUT_DIR/kenyaciv-terrain.png" /tmp/kp-terrain
shot "http://127.0.0.1:8765/?v=4&county=KE-30#population" "$OUT_DIR/kenyaciv-selected.png" /tmp/kp-sel
