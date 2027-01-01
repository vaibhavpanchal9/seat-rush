#!/bin/bash
# The walk on this Mac. The page and the service must run: docker compose up
#
#   ./walk/run.sh                                         the walk
#   ./walk/run.sh look                                    only the rules for the look, measured
#   ./walk/run.sh bar                                     only the bar of a small screen, every state
#   ./walk/run.sh live COMMIT > results/rush_live.txt     three rushes on the live service. Only
#                                                         when Vaibhav says so
#   ./walk/run.sh picture > docs/rush.png                one rush there, for the README. The same
#   ./walk/run.sh seats > docs/seats.png                 three held seats there. The same
# npm and the script run in Docker, only Chrome runs here: without a window, with an empty profile.
set -Eeuo pipefail
cd "$(dirname "$0")"
PORT=${PORT:-9335} # another one for each, if several run at the same time
script=walk.mjs
if [ "${1:-}" = live ]; then script=live.mjs; fi
if [ "${1:-}" = picture ]; then script=picture.mjs; fi
if [ "${1:-}" = seats ]; then script=seats.mjs; fi
if [ "${1:-}" = look ]; then script=look.mjs; fi
if [ "${1:-}" = bar ]; then script=bar.mjs; fi
profile=$(mktemp -d)
# If Chrome has ended by itself, a red run says nothing about the page. So this is said.
chrome_is_there() {
  kill -0 $chrome 2> /dev/null || { echo "Chrome itself has ended:" && tail -5 "$profile/said"; } >&2
}
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new \
  --remote-debugging-port=$PORT --user-data-dir="$profile" --no-first-run --disable-sync \
  --disable-background-networking about:blank > "$profile/said" 2>&1 &
chrome=$!
trap 'chrome_is_there; kill $chrome 2> /dev/null || true; wait $chrome 2> /dev/null || true; rm -rf "$profile"' EXIT
until curl --silent --fail "http://127.0.0.1:$PORT/json/version" > /dev/null; do sleep 0.2; done
# Chrome answers only to a number and not to a name, so the script asks for the number first.
docker run --rm --volume "$PWD:/from:ro" --workdir /walk node:26.15.1-trixie-slim sh -c "
  cp /from/package.json /from/package-lock.json /from/.npmrc /from/*.mjs . && npm ci --silent &&
  host=\$(getent ahostsv4 host.docker.internal | awk 'NR == 1 { print \$1 }') &&
  CHROME_AT=http://\$host:$PORT node $script ${2:-}"
