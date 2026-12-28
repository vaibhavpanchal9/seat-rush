#!/bin/bash
# The load runs. They only ever reach the service in Docker, by its name in the network of Compose.
#
#   ./load/run.sh all                 all measured runs, by the method in the log
#   ./load/run.sh try SCRIPT VERSION  one run that does not count. Shows its numbers, writes no file
#
# SCRIPT: rush, sale, browse or login. VERSION: A (5 connections kept, 10 extra) or B (15 and 0).
set -euo pipefail
cd "$(dirname "$0")/.."

PAUSE=${PAUSE:-60} # seconds without work before a run. This Mac has no fan
ROUNDS=3
LIMIT=0.5 # a run that counts begins only if the other programs use at most this many processors
compose() { docker compose --progress quiet --profile load --profile race "$@"; }
temporary=$(mktemp -d)
trap 'compose rm --stop --force service k6 > /dev/null 2>&1; rm -rf "$temporary"' EXIT

# Looks at the Mac for 10 seconds, again and again, until the other programs are quiet. The names of
# the busiest ones go to the screen only.
wait_for_a_quiet_mac() {
  local number
  waited=0
  while true; do
    load/mac.sh look > "$temporary/before"
    sleep 10
    load/mac.sh look > "$temporary/after"
    load/mac.sh compare "$temporary/before" "$temporary/after" > "$temporary/others"
    number=$(head -1 "$temporary/others")
    if awk "BEGIN { exit !($number <= $LIMIT) }"; then return; fi
    waited=$((waited + 1))
    echo "$(date '+%H:%M:%S')  waiting: the other programs use $number processors. The busiest:" \
      "$(sed -n 2p "$temporary/others")" >&2
    sleep 20
  done
}

one_run() { # script, round, version, file
  local script=$1 round=$2 version=$3 file=$4 exit_code=0
  case $version in
    A) export DB_CONNECTIONS_KEPT=5 DB_CONNECTIONS_EXTRA=10 ;;
    B) export DB_CONNECTIONS_KEPT=15 DB_CONNECTIONS_EXTRA=0 ;;
    *) echo "There is no version $version." >&2 && exit 1 ;;
  esac

  # The tables set back, a freshly started service, a warm-up that does not count, and a pause.
  compose rm --stop --force service k6 > /dev/null 2>&1
  compose run --rm -T race python -m load.reset
  compose up --detach --no-build --wait service
  LOAD_SCRIPT=warmup compose run --rm -T k6 > "$temporary/warmup" 2>&1
  sleep "$PAUSE"
  waited=0
  if [ "$round" != 0 ]; then wait_for_a_quiet_mac; fi # round 0 is a trial and does not count

  LOW_POWER_MODE=$(low_power_mode)
  export LOW_POWER_MODE
  LOAD_SCRIPT=$script compose create k6
  WATCH="$(compose ps -q service) $(compose ps -q postgres) $(compose ps -aq k6)"
  export WATCH
  : > "$temporary/watch"
  compose run --rm -T watch python -m load.watch > "$temporary/watch" &
  local watcher=$!
  until grep -q ready "$temporary/watch"; do
    kill -0 $watcher || { echo "The watcher did not start." >&2 && exit 1; }
    sleep 0.2
  done
  load/mac.sh look > "$temporary/before"
  docker start --attach "$(compose ps -aq k6)" > "$temporary/k6" 2> "$temporary/k6-errors" ||
    exit_code=$?
  load/mac.sh look > "$temporary/after"
  wait $watcher
  load/mac.sh compare "$temporary/before" "$temporary/after" > "$temporary/others"
  echo "          the busiest other programs: $(sed 1d "$temporary/others" | paste -sd , -)" >&2

  grep -oE 'LOAD-ERROR [a-z]+ [0-9]+ [0-9]+' "$temporary/k6-errors" > "$temporary/errors" || true
  cat "$temporary/k6" "$temporary/watch" "$temporary/errors" |
    compose run --rm -T race python -m load.collect "$script" "$round" "$version" \
      "$DB_CONNECTIONS_KEPT" "$DB_CONNECTIONS_EXTRA" "$exit_code" \
      "$(head -1 "$temporary/others")" "$waited" > "$file"
  if [ "$exit_code" != 0 ]; then
    grep -v LOAD-ERROR "$temporary/k6-errors" | tail -5 >&2 || true
  fi
}

COMMIT=$(git rev-parse --short HEAD)
if [ "$(uname)" = Darwin ]; then
  MACHINE="$(sysctl -n machdep.cpu.brand_string), macOS $(sw_vers -productVersion)"
else
  MACHINE=$(uname -sm)
fi
export COMMIT MACHINE

# In Low Power Mode the Mac is slower on purpose. Some Macs call the setting powermode: 1 is low.
low_power_mode() {
  local value
  value=$(pmset -g 2> /dev/null | awk '$1 == "lowpowermode" || $1 == "powermode" { print $2 }')
  case $value in 0 | 2) echo off ;; 1) echo on ;; *) echo unknown ;; esac
}

case "${1:-}" in
  try)
    compose build service race
    one_run "$2" 0 "$3" "$temporary/run"
    cat "$temporary/run"
    ;;
  all)
    if [ -n "$(git status --porcelain)" ]; then
      echo "There are changes that are not committed. Commit them first." >&2 && exit 1
    fi
    if [ -e results/load ]; then
      echo "results/load is already there. No run is repeated." >&2 && exit 1
    fi
    if [ "$(uname)" = Darwin ]; then
      if ! pmset -g batt | grep -q "AC Power"; then
        echo "The charger is not in." >&2 && exit 1
      fi
      if [ "$(low_power_mode)" != off ]; then
        echo "Low Power Mode must be off. It is: $(low_power_mode)." >&2 && exit 1
      fi
      caffeinate -is -w $$ & # the Mac stays awake until this script ends
    fi
    others=$(docker ps --format '{{.Names}}' | grep -v '^seat-rush-' || true)
    if [ -n "$others" ]; then
      echo "Other containers are running: $others" >&2 && exit 1
    fi
    compose build service race
    mkdir -p results/load
    for script in rush sale browse login; do
      for round in $(seq $ROUNDS); do
        order="A B"
        if [ "$round" = 2 ]; then order="B A"; fi # so B does not always get the warmer Mac
        for version in $order; do
          if [ $script = login ] && [ $version = B ]; then continue; fi # measured only as built
          file=results/load/$script-$round-$version.json
          echo "$(date '+%H:%M:%S')  $script, round $round, version $version"
          one_run $script "$round" $version "$file"
          # A run that is not valid is kept, and everything stops.
          if ! grep -q '"not_valid_because": \[\]' "$file"; then
            echo "This run is not valid:" >&2 && grep -A5 '"not_valid_because"' "$file" >&2
            compose run --rm -T race python -m load.report > results/load_connections.txt || true
            exit 1
          fi
        done
      done
    done
    compose build race # the results are inside this image
    compose run --rm -T race python -m load.report > results/load_connections.txt
    cat results/load_connections.txt
    ;;
  *)
    sed -n '2,8p' "$0" >&2
    exit 1
    ;;
esac
