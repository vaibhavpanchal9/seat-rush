#!/bin/bash
# Run the checking script (app/check.py) once against a database that you name:   ./check-live.sh
#
# It asks for the address and does not show it. It only reads. It ends with 0 if no rule is broken,
# with 1 if one is, and with 2 if the check could not run.
#
# The address goes to the container through a pipe. So it is in no file, in no list of running
# programs, and in nothing that Docker stores. An error never shows it, also not a part of it.
set +x # also if somebody starts this with "bash -x"
set -u
cd "$(dirname "$0")" || exit 2

printf 'Address of the database (you will not see it): '
IFS= read -r -s address
printf '\n'

# SQLAlchemy knows only the longer one of the two beginnings.
case "$address" in
  postgresql://*) ;;
  postgres://*) address="postgresql://${address#postgres://}" ;;
  *)
    echo "This does not begin with postgresql:// or postgres://, so nothing was done."
    exit 2
    ;;
esac

echo "Building the image ..."
if ! docker build --quiet --tag seat-rush . > /dev/null; then
  echo "The image could not be built. Is Docker running?"
  exit 2
fi

# Everything that the container says is kept back, because an error could name the server.
# With the log driver "none" Docker does not write it down either.
output=$(printf '%s\n' "$address" | docker run --rm --interactive --log-driver none seat-rush \
  sh -c 'IFS= read -r DATABASE_URL; export DATABASE_URL; exec python -m app.check' 2>&1)
code=$?
unset address

# Only a complete result is shown. A crash of Python also ends with 1, but without this last line.
case "$code ${output##*$'\n'}" in
  "0 GREEN: "* | "1 RED: "*)
    # Only the lines of the result. A warning could name the server.
    printf '%s\n' "$output" | grep -E '^ *[0-9]+  [a-z]|^GREEN: |^RED: '
    exit "$code"
    ;;
esac

echo "The check could not run. The full error is not shown, because it could hold the address."
case "$output" in
  *"password authentication failed"*) echo "The reason: the name or the password is wrong." ;;
  *"resolve host"* | *"translate host name"*) echo "The reason: there is no such server." ;;
  *"Connection refused"* | *"timeout"* | *"timed out"*) echo "The reason: the server does not answer." ;;
  *"does not exist"*) echo "The reason: the database or its tables are not there." ;;
esac
exit 2
