#!/bin/sh
set -eu
Xvfb :99 -screen 0 1280x800x24 -nolisten tcp &
sleep 1
google-chrome-stable --no-sandbox --disable-breakpad --disable-dev-shm-usage \
  --user-data-dir=/profile \
  --remote-debugging-address=127.0.0.1 --remote-debugging-port=19229 \
  --no-first-run --no-default-browser-check about:blank &
exec python3 /control.py daemon
