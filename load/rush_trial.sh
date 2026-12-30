#!/bin/bash
# The trial of the rush: the live image with a tenth of a processor, only in Docker.
#
#   ./load/rush_trial.sh              20 rushes, and it writes results/rush_30.txt, with the number
#                                     of buyers in its name. Commit first
#   ROUNDS=2 ./load/rush_trial.sh try only to look. It writes no file
set -Eeuo pipefail
cd "$(dirname "$0")/.."
compose() { docker compose --progress quiet --profile race "$@"; }
trap 'compose rm --stop --force service > /dev/null 2>&1' EXIT

if [ "${1:-}" != try ] && [ -n "$(git status --porcelain app load Dockerfile requirements.txt)" ]; then
  echo "There are changes in the service that are not committed. Commit them first." >&2 && exit 1
fi
COMMIT=$(git rev-parse --short HEAD)
MACHINE=$(sysctl -n machdep.cpu.brand_string 2> /dev/null || uname -sm)
export COMMIT MACHINE
compose build service race
compose rm --stop --force service > /dev/null 2>&1
compose run --rm -T race python -m load.reset
compose up --detach --no-build --wait service # it starts with the whole processor
docker update --cpus 0.1 "$(compose ps -q service)" > /dev/null
sleep 5
if [ "${1:-}" = try ]; then
  compose run --rm -T -e ROUNDS race python -m load.rush_trial
else
  count=$(compose run --rm -T --no-deps race python -c 'from app.seed import *; print(len(RUSH_BUYERS))')
  file=results/rush_$count.txt
  if [ -e "$file" ]; then echo "$file is already there. No trial is repeated." >&2 && exit 1; fi
  compose run --rm -T race python -m load.rush_trial > "$file" || true
  cat "$file"
fi
