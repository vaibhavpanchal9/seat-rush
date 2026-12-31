#!/bin/bash
# The trial of the rush: the live image with a tenth of a processor, only in Docker.
#
#   ./load/rush_trial.sh              20 rushes, and it writes results/rush_50_outside.txt, with the
#                                     number of buyers in its name. Commit first
#   ROUNDS=2 ./load/rush_trial.sh try only to look. It writes no file
#   HEALTH=inside ...                 with the check that Docker makes inside the container. The three
#                                     old files, like results/rush_50.txt, were made with it
set -Eeuo pipefail
cd "$(dirname "$0")/.."
export HEALTH=${HEALTH:-outside}
files=(--file docker-compose.yml)
if [ "$HEALTH" = outside ]; then files+=(--file load/rush_trial.yml); fi
compose() { docker compose --progress quiet "${files[@]}" --profile race "$@"; }
trap 'compose rm --stop --force service > /dev/null 2>&1' EXIT

if [ "${1:-}" != try ]; then
  if [ "$HEALTH" != outside ]; then echo "Only a try has the check inside." >&2 && exit 1; fi
  if [ -n "$(git status --porcelain app load Dockerfile requirements.txt)" ]; then
    echo "There are changes in the service that are not committed. Commit them first." >&2 && exit 1
  fi
fi
COMMIT=$(git rev-parse --short HEAD)
MACHINE=$(sysctl -n machdep.cpu.brand_string 2> /dev/null || uname -sm)
export COMMIT MACHINE
compose build service race
compose rm --stop --force service > /dev/null 2>&1
compose run --rm -T race python -m load.reset
compose up --detach --no-build --wait service # it starts with the whole processor
compose run --rm -T --no-deps race python - << 'END'
import time, urllib.request
for _ in range(60):  # until the evenings are there and it answers
    try:
        urllib.request.urlopen("http://service:8000/health", timeout=2)
        break
    except OSError:
        time.sleep(0.5)
END
docker update --cpus 0.1 "$(compose ps -q service)" > /dev/null
sleep 5
if [ "${1:-}" = try ]; then
  compose run --rm -T -e ROUNDS -e HEALTH race python -m load.rush_trial
else
  count=$(compose run --rm -T --no-deps race \
    python -c 'from app.seed import *; print(len(RUSH_BUYERS))')
  file=results/rush_${count}_outside.txt
  if [ -e "$file" ]; then echo "$file is already there. No trial is repeated." >&2 && exit 1; fi
  compose run --rm -T -e HEALTH race python -m load.rush_trial > "$file" || true
  cat "$file"
fi
