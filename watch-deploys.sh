#!/bin/bash
# Which commit is live, and when did that change?
#
#   ./watch-deploys.sh          asks /health of the live service every 30 seconds, until Ctrl+C, and
#                               adds one line for each answer to results/deploys/health.txt
#   ./watch-deploys.sh report   writes results/deploys.txt from these lines, and from what GitHub
#                               says about the pushes to main and their CI runs. It needs gh.
set -u
cd "$(dirname "$0")" || exit 2
RAW=results/deploys/health.txt
mkdir -p results/deploys

watch() {
  while true; do
    begin=$(date +%s)
    commit=$(curl --silent --max-time 25 https://seat-rush.onrender.com/health | jq -r '.commit // "unnamed"' 2> /dev/null)
    echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) ${commit:-no-answer}" >> "$RAW"
    rest=$((begin + 30 - $(date +%s)))
    [ "$rest" -gt 0 ] && sleep "$rest"
  done
}

# Each push to main since the first answer: "time commit".
pushes() {
  gh api "repos/{owner}/{repo}/activity?ref=refs/heads/main&time_period=month&per_page=100" \
    -q '.[] | "\(.timestamp) \(.after[:7])"' | sort | awk -v from="$1" '$1 >= from'
}

# The CI run of one commit on main: "time result number".
ci() {
  gh run list --branch main --workflow CI --commit "$(git rev-parse "$1")" --limit 1 \
    --json updatedAt,conclusion,databaseId -q '.[] | "\(.updatedAt) \(.conclusion) \(.databaseId)"'
}

report() {
  first=$(head -1 "$RAW" | cut -d' ' -f1)
  all=$(pushes "$first") || exit 2
  events="" red=""
  while read -r time commit; do
    [ -n "$commit" ] || continue
    events+="$time  push   $commit  $(git log -1 --format=%s "$commit")"$'\n'
    read -r done result run <<< "$(ci "$commit")"
    if [ "$result" = success ]; then
      events+="$done  CI     $commit  green"$'\n'
    elif [ "$result" = failure ]; then
      why=$(gh run view "$run" --log-failed | grep -oE '[0-9]+ failed, [0-9]+ passed|Found [0-9]+ errors?' | tail -1)
      events+="$done  CI     $commit  red: $why"$'\n'
      next=$(awk -v t="$time" '$1 > t {print $1; exit}' <<< "$all")
      red+=$(awk -v c="$commit" -v from="$done" -v to="${next:-9}" '
        function seconds(t,  p) { split(t, p, /[-:TZ]/); return ((p[3] * 24 + p[4]) * 60 + p[5]) * 60 + p[6] }
        $2 == c { named++ }
        $1 >= from && $1 < to { asked++; if (!a) a = $1; z = $1; if ($2 == "no-answer") none++ }
        END {
          printf "%s: from red CI until the next push /health was asked %d times, ", c, asked
          printf "over %.1f minutes.\n", (seconds(z) - seconds(a)) / 60
          printf "         %d of these had no answer. ", none
          printf "In the whole file %d answers name this commit.", named
        }' "$RAW")$'\n'
    fi
  done <<< "$all"
  changes=$(awk '$2 != last && $2 != "no-answer" { print $1 "  live   " $2 "  /health names it" (last ? ", before that " last " (last at " at ")" : "") }
    $2 != "no-answer" { last = $2; at = $1 }' "$RAW")
  {
    echo "Which commit was live, and when. Written by ./watch-deploys.sh report."
    echo "Do not change it by hand."
    echo
    echo "/health was asked every 30 seconds from this laptop. All times are UTC. The times of the"
    echo "pushes and of CI come from GitHub, those of /health from the clock of the laptop."
    echo
    echo "From $first to $(tail -1 "$RAW" | cut -d' ' -f1): $(grep -c . "$RAW") times asked," \
      "$(grep -c no-answer "$RAW") times no answer."
    echo "Every answer is in $RAW."
    echo
    printf '%s%s\n' "$events" "$changes" | sort
    [ -z "$red" ] || printf '\nCommits with red CI\n%s' "$red"
  } > results/deploys.txt.new && mv results/deploys.txt.new results/deploys.txt
}

case "${1:-watch}" in
  watch) watch ;;
  report) report ;;
  *) echo "Only: ./watch-deploys.sh or ./watch-deploys.sh report"; exit 2 ;;
esac
