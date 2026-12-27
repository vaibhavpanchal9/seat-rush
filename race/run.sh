#!/bin/sh
# Each of these writes one file into results/:
#   ./race/run.sh simple   100 races with the simple hold and its mistake: race_simple.txt
#   ./race/run.sh fixes    100 races each with fix A and fix B:            race_fixes.txt
#
# The container knows neither the commit nor the machine, so this script tells it.
set -eu
cd "$(dirname "$0")/.."

case "${1:-}" in
  simple) MODULE=race.simple ;;
  fixes) MODULE=race.compare ;;
  *)
    echo "Say which one: ./race/run.sh simple | fixes" >&2
    exit 1
    ;;
esac

# The file names a commit. So the code that runs must be exactly that commit.
if [ -n "$(git status --porcelain -- . ':!results')" ]; then
  echo "There are changes that are not committed. Commit them first." >&2
  exit 1
fi

COMMIT=$(git rev-parse --short HEAD)
if [ "$(uname)" = Darwin ]; then
  MACHINE="$(sysctl -n machdep.cpu.brand_string), macOS $(sw_vers -productVersion)"
else
  MACHINE=$(uname -sm)
fi
export COMMIT MACHINE

docker compose run --rm race python -m "$MODULE"
