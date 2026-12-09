#!/usr/bin/env bash
# Waits for a free slot for one issue's run supervisor on this machine, and reserves it
# (FR-630-2).
#
#   bash tools/wait-and-reserve-sfe-slot.sh <owner/name> <issue number>
#   bash tools/wait-and-reserve-sfe-slot.sh --release <owner/name> <issue number>
#
# It counts at once, then once a minute, and exits with 0 once it has written the issue's
# reservation. --release deletes the issue's reservation and no other, and exits with 0, also when
# the issue has none. It exits with 1 when its arguments or the limit are wrong, or Docker can't
# count the SFEs.
#
# The limit is FACTORY_SFES_AT_ONCE in this script's environment, else 4 (FR-630-1). It only counts
# and waits, and stops no container, since the limit is soft (FR-630-3).
#
# A reservation is a file in the folder named for the runs folder with -sfe-slot-reservations
# after it, next to it. The runs folder is FACTORY_RUNS_FOLDER in the file FACTORY_ENV_FILE names,
# else in the .env at the repo's root, else ${XDG_DATA_HOME:-~/.local/share}/software-factory/runs.
# It reads nothing from src, since it may run on a machine that has only the operations plugin and
# an SFE image built elsewhere.
set -euo pipefail

usage="Give [--release] <owner/name> <issue number>."
repo_root="$(cd "$(dirname "$0")/.." && pwd)"

release=""
if [[ "${1:-}" == --release ]]; then
  release=1
  shift
fi
if (($# != 2)) || [[ ! "$1" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ || ! "$2" =~ ^[0-9]+$ ]]; then
  echo "$usage" >&2
  exit 1
fi
repo="$1"
issue="$2"

limit="${FACTORY_SFES_AT_ONCE:-4}"
if [[ ! "$limit" =~ ^[0-9]+$ ]] || ((10#$limit < 1)); then
  echo "FACTORY_SFES_AT_ONCE is $limit. Give a whole number of 1 or more." >&2
  exit 1
fi
limit=$((10#$limit))

# Read, not sourced, so no other line of the file runs or reaches this shell.
env_file="${FACTORY_ENV_FILE:-$repo_root/.env}"
runs_folder=""
if [[ -f "$env_file" ]]; then
  runs_folder="$(sed -n 's/^FACTORY_RUNS_FOLDER=//p' "$env_file" | tail -n 1)"
fi
runs_folder="${runs_folder%\"}"
runs_folder="${runs_folder#\"}"
if [[ "$runs_folder" == "~/"* ]]; then
  runs_folder="$HOME/${runs_folder#"~/"}"
fi
runs_folder="${runs_folder:-${XDG_DATA_HOME:-$HOME/.local/share}/software-factory/runs}"

reservations="$runs_folder-sfe-slot-reservations"
# A GitHub owner or repo name never holds a +, so no two issues, in any repo, share a name.
reservation="$reservations/${repo%%/*}+${repo#*/}+$issue"

if [[ -n "$release" ]]; then
  rm -f "$reservation"
  exit 0
fi

mkdir -p "$reservations"
# Meets TR-630-2. The lock is held from the count to the write, so two scripts never both see the
# last free slot. It's outside the reservations folder, so it never counts as a reservation. flock
# lets go of it when the script ends, even when it's killed.
exec {lock}>"$reservations.lock"

while :; do
  flock "$lock"
  # A reservation older than 20 minutes isn't live. The longest a run supervisor has taken to get
  # to its run is about 9 minutes, and 20 leaves room for run-sfe.sh to rebuild the image first.
  find "$reservations" -maxdepth 1 -type f -mmin +20 -delete
  if ! sfes="$(docker ps --quiet --filter label=software-factory.version)"; then
    echo "Docker couldn't count the SFEs running." >&2
    exit 1
  fi
  sfes_running="$(grep -c . <<<"$sfes" || true)"
  # The issue's own reservation, when it has one, is replaced, so it isn't counted.
  reserved="$(find "$reservations" -maxdepth 1 -type f ! -path "$reservation" | wc -l)"
  if ((sfes_running + reserved < limit)); then
    touch "$reservation"
    exit 0
  fi
  flock --unlock "$lock"
  sleep 60
done
