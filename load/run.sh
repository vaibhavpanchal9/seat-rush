#!/bin/bash
# The load runs. They only ever reach the service in Docker, by its name in the network of Compose.
#
#   ./load/run.sh all                 all measured runs, by the method in the log
#   ./load/run.sh try SCRIPT VERSION  one run that does not count. Shows its numbers, writes no file
#
# SCRIPT: greedy, rush, sale, browse or login. VERSION:
#   G0, G1, G2  only for greedy: without the greedy client, with it and without limits, with both
#   O, H        without limits, or with limits so high that nobody is refused
#   S, P        only for sale: like H, and in the middle Redis is stopped, or paused so that it hangs
#   old, new    like H, with the service of the end of stage 4, or with the one of version 1.0
#   before, now, order   like H, and only for rush and sale: single holds with the service of version
#               1.0, single holds with the one of version 2.0, and there orders with one seat
set -Eeuo pipefail
# If a command fails, the script ends. This says which one it was.
trap 'echo "run.sh ends: line $LINENO failed: $BASH_COMMAND" >&2' ERR
cd "$(dirname "$0")/.."

PAUSE=${PAUSE:-60} # seconds without work before a run. This Mac has no fan
HALF=1250 # of the 2,500 bookings of the sale
SERIES=one_seat # the series before are in results/load, seat_map, limits and stages
RESULTS=results/$SERIES
OLD=7ac2c8a # the end of stage 4
NEW=c72efca # version 1.0. Version 1.1 has the same app/
ORDERS_TOO=42dc292 # its app/ is the one of version 2.0
LIMIT=0.5 # a run that counts begins only if the other programs use at most this many processors
FILES=(-f docker-compose.yml)
compose() { docker compose "${FILES[@]}" --progress quiet --profile load --profile race "$@"; }

# The images of a commit are built from the files of that commit, and not from this folder: the
# service, and the tools that set its tables back and check them.
build_versions() { # commits
  local commit
  for commit in "$@"; do
    git archive "$commit" | docker build --quiet --target live --tag "seat-rush-of:$commit" - > /dev/null
    git archive "$commit" |
      docker build --quiet --target test --tag "seat-rush-tools-of:$commit" - > /dev/null
  done
}
temporary=$(mktemp -d)
trap 'compose rm --stop --force service k6 > /dev/null 2>&1; redis_is_back; rm -rf "$temporary"' EXIT

# In the drill Redis goes away as soon as half of the bookings are there.
broken=no
count_bookings() {
  docker exec "$(compose ps -q postgres)" psql -U seatrush -d seatrush_test -At \
    -c "SELECT count(*) FROM bookings"
}
break_redis() { # version, redis, half of the bookings
  until [ "$(count_bookings)" -ge "$3" ]; do sleep 0.1; done
  if [ "$1" = S ]; then docker stop --time 1 "$2"; else docker pause "$2"; fi > /dev/null
  local how=stopped
  if [ "$1" = P ]; then how=paused; fi
  echo "{\"redis_broken\": {\"how\": \"$how\", \"after_bookings\": $(count_bookings)}}" \
    > "$temporary/broken"
}
redis_is_back() {
  if [ $broken = no ]; then return; fi
  compose unpause redis > /dev/null 2>&1 || true
  compose up --detach --no-build --wait redis > /dev/null 2>&1 || true
  broken=no
}

redis_commands() {
  docker exec "$(compose ps -q redis)" redis-cli info stats | tr -d '\r' |
    awk -F: '$1 == "total_commands_processed" { print $2 }'
}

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
  local breaker="" redis commands built=no
  export LIMITS=high GREEDY=yes ORDERS=no SERVICE_COMMIT=$COMMIT
  FILES=(-f docker-compose.yml)
  case $script-$version in
    greedy-G0) LIMITS="" GREEDY=no ;;
    greedy-G1) LIMITS=off ;;
    greedy-G2) LIMITS="" ;;
    rush-O | sale-O | browse-O | login-O) LIMITS=off ;;
    rush-old | sale-old | browse-old) built=yes SERVICE_COMMIT=$OLD ;;
    rush-new | sale-new | browse-new | rush-before | sale-before) built=yes SERVICE_COMMIT=$NEW ;;
    rush-now | sale-now) built=yes SERVICE_COMMIT=$ORDERS_TOO ;;
    rush-order | sale-order) built=yes SERVICE_COMMIT=$ORDERS_TOO ORDERS=yes ;;
    rush-H | sale-H | browse-H | login-H | sale-S | sale-P) ;;
    *) echo "There is no version $version of $script." >&2 && exit 1 ;;
  esac

  # The tables set back, a freshly started service, a warm-up that does not count, and a pause.
  compose rm --stop --force service k6 > /dev/null 2>&1
  if [ $built = yes ]; then
    export SERVICE_IMAGE=seat-rush-of:$SERVICE_COMMIT RACE_IMAGE=seat-rush-tools-of:$SERVICE_COMMIT
    FILES+=(-f load/stages.yml)
    # An older service does not start with newer tables. So each run makes the tables of its version.
    docker exec "$(compose ps -q postgres)" psql --quiet -U seatrush -d seatrush_test \
      -c "SET client_min_messages = error" -c "DROP SCHEMA public CASCADE" -c "CREATE SCHEMA public"
  fi
  compose run --rm -T race python -m load.reset
  compose up --detach --no-build --wait redis
  redis=$(compose ps -q redis)
  docker exec "$redis" redis-cli -n 1 flushdb > /dev/null # the counters of the last run
  compose up --detach --no-build --wait service
  LOAD_SCRIPT=warmup compose run --rm -T k6 > "$temporary/warmup" 2>&1 ||
    { echo "The warm-up failed:" >&2 && tail -5 "$temporary/warmup" >&2 && exit 1; }
  sleep "$PAUSE"
  waited=0
  if [ "$round" != 0 ]; then wait_for_a_quiet_mac; fi # round 0 is a trial and does not count

  LOW_POWER_MODE=$(low_power_mode)
  export LOW_POWER_MODE
  LOAD_SCRIPT=$script compose create k6
  WATCH="$(compose ps -q service) $(compose ps -q postgres) $(compose ps -q redis)"
  WATCH="$WATCH $(compose ps -aq k6)"
  export WATCH
  : > "$temporary/watch"
  compose run --rm -T watch python -m load.watch > "$temporary/watch" &
  local watcher=$!
  until grep -q ready "$temporary/watch"; do
    kill -0 $watcher || { echo "The watcher did not start." >&2 && exit 1; }
    sleep 0.2
  done
  load/mac.sh look > "$temporary/before"
  : > "$temporary/broken"
  commands=$(redis_commands)
  if [ "$version" = S ] || [ "$version" = P ]; then
    broken=yes
    break_redis "$version" "$redis" "$HALF" &
    breaker=$!
  fi
  docker start --attach "$(compose ps -aq k6)" > "$temporary/k6" 2> "$temporary/k6-errors" ||
    exit_code=$?
  load/mac.sh look > "$temporary/after"
  wait $watcher
  load/mac.sh compare "$temporary/before" "$temporary/after" > "$temporary/others"
  echo "          the busiest other programs: $(sed 1d "$temporary/others" | paste -sd , -)" >&2

  grep -oE 'LOAD-ERROR [a-z]+ [0-9]+ [0-9]+' "$temporary/k6-errors" > "$temporary/errors" || true
  if [ -n "$breaker" ]; then
    kill $breaker 2> /dev/null || true # if it is still waiting, the run was over too early
    wait $breaker 2> /dev/null || true
    redis_is_back
  else
    echo "{\"redis_commands\": $(($(redis_commands) - commands))}" > "$temporary/broken"
  fi
  local pauses
  compose logs --no-log-prefix service > "$temporary/log" 2>&1
  pauses=$(grep -c "Nobody asks it" "$temporary/log" || true)
  grep -E "Redis failed|No good address|ERROR|Traceback|[A-Za-z]Error" "$temporary/log" |
    sed 's/^/SERVICE-LOG /' > "$temporary/warnings" || true
  cat "$temporary/k6" "$temporary/watch" "$temporary/errors" "$temporary/broken" \
    "$temporary/warnings" |
    compose run --rm -T --env SERVICE_COMMIT race python -m load.collect "$script" "$round" "$version" \
      "$exit_code" "$(head -1 "$temporary/others")" "$waited" "$pauses" > "$file"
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
    build_versions $OLD $NEW $ORDERS_TOO
    one_run "$2" 0 "$3" "$temporary/run"
    cat "$temporary/run"
    ;;
  all)
    if [ -n "$(git status --porcelain)" ]; then
      echo "There are changes that are not committed. Commit them first." >&2 && exit 1
    fi
    if [ -e $RESULTS ]; then
      echo "$RESULTS is already there. No run is repeated." >&2 && exit 1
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
    compose build race
    build_versions $NEW $ORDERS_TOO
    mkdir -p $RESULTS
    # In turns, and every version goes first once.
    turns="1-before 1-now 1-order 2-now 2-order 2-before 3-order 3-before 3-now"
    for run in $(printf 'rush-%s ' $turns) $(printf 'sale-%s ' $turns); do
      IFS=- read -r script round version <<< "$run"
      file=$RESULTS/$run.json
      echo "$(date '+%H:%M:%S')  $script, round $round, version $version"
      one_run "$script" "$round" "$version" "$file"
      # A run that is not valid is kept, and everything stops.
      if ! grep -q '"not_valid_because": \[\]' "$file"; then
        echo "This run is not valid:" >&2 && grep -A5 '"not_valid_because"' "$file" >&2
        FILES=(-f docker-compose.yml)
        compose build race
        compose run --rm -T race python -m load.report $SERIES > $RESULTS.txt || true
        exit 1
      fi
    done
    FILES=(-f docker-compose.yml)
    compose build race # the results are inside this image
    compose run --rm -T race python -m load.report $SERIES > $RESULTS.txt
    cat $RESULTS.txt
    ;;
  *)
    sed -n '2,11p' "$0" >&2
    exit 1
    ;;
esac
