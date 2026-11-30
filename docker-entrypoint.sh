#!/bin/sh
set -eu
if [ "${HEADLESS:-false}" = false ]; then
  export DISPLAY=:99
  Xvfb "$DISPLAY" -screen 0 "${SCREEN_WIDTH:-1280}x${SCREEN_HEIGHT:-800}x24" -nolisten tcp &
  for i in $(seq 1 100); do
    if xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then break; fi
    sleep 0.1
  done
  xdpyinfo -display "$DISPLAY" >/dev/null
  openbox >/tmp/openbox.log 2>&1 &
  x11vnc -display "$DISPLAY" -localhost -forever -shared -nopw -rfbport 5900 >/tmp/vnc.log 2>&1 &
  websockify --web=/usr/share/novnc/ 6080 localhost:5900 >/tmp/novnc.log 2>&1 &
fi
exec "$@"
