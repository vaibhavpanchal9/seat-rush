#!/bin/bash
# How busy the other programs of the Mac are, without Docker. load/run.sh uses it.
#
#   load/mac.sh look                  writes down how much processor time each program has used so far
#   load/mac.sh compare BEFORE AFTER  from two looks: how many processors the others used in between
#
# The first line of "compare" is the number. After it come the names of the three busiest programs.
# The names are only for the screen and never for a file: this repository is public.
set -euo pipefail

case "${1:-}" in
  look)
    perl -MTime::HiRes=time -e 'printf "%.2f\n", time'
    ps -Axo pid=,time=,comm=
    ;;
  compare)
    awk '
      # "1:02.50" is 62.5 seconds, "1:00:00" is an hour.
      function seconds(text,   parts, count, i, sum) {
        count = split(text, parts, ":")
        for (i = 1; i <= count; i++) sum = sum * 60 + parts[i]
        return sum
      }
      FNR == 1 { file++; moment[file] = $1; next }
      {
        name = $0
        sub(/^ *[0-9]+ +[0-9:.]+ +/, "", name)
        # Docker itself: its programs, the command "docker", and the Linux machine that it runs in.
        if (name ~ /Docker\.app|com\.docker\.|Virtualization\.VirtualMachine|(^|\/)docker(-compose)?$/) next
        used = seconds($2)
        id = $1 " " name
        if (file == 1) { before[id] = used; next }
        used -= before[id]  # a program that began in between was at 0
        sub(/.*\//, "", name)
        if (used > 0) { by_name[name] += used; all += used }
      }
      END {
        time = moment[2] - moment[1]
        printf "%.2f\n", all / time
        for (n = 1; n <= 3; n++) {
          best = ""
          for (name in by_name) if (best == "" || by_name[name] > by_name[best]) best = name
          if (best == "") break
          printf "%.2f %s\n", by_name[best] / time, best
          delete by_name[best]
        }
      }
    ' "$2" "$3"
    ;;
  *)
    sed -n '2,8p' "$0" >&2
    exit 1
    ;;
esac
