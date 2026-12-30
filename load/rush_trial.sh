#!/bin/bash
# The trial of the rush: the live image with a tenth of a processor, only in Docker.
#
#   ./load/rush_trial.sh              20 rushes, and it writes results/rush.txt. Commit first
#   ROUNDS=2 ./load/rush_trial.sh try only to look. It writes no file
set -Eeuo pipefail
cd "$(dirname "$0")/.."
compose() { docker compose --progress quiet --profile race "$@"; }
trap 'compose rm --stop --force service > /dev/null 2>&1' EXIT

if [ "${1:-}" != try ] && [ -n "$(git status --porcelain)" ]; then
  echo "There are changes that are not committed. Commit them first." >&2 && exit 1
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
  compose run --rm -T race python -m load.rush_trial > results/rush.txt || true
  cat results/rush.txt
fi
