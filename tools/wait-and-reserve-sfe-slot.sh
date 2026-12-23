#!/usr/bin/env bash
# Waits for a free slot for one issue's run supervisor on this machine, and reserves it
# (FR-630-2).
#
#   bash tools/wait-and-reserve-sfe-slot.sh <owner/name> <issue number>
#   bash tools/wait-and-reserve-sfe-slot.sh --release <owner/name> <issue number>
#
# It counts at once, then once a minute, and exits with 0 once it has written the issue's
# reservation. --release deletes the issue's reservation and no other, and exits with 0, also when
# the issue has none. It exits with 1 when its arguments, the limit or the slot hold time are
# wrong, or Docker can't count the SFEs.
#
# The limit is FACTORY_SFES_AT_ONCE in this script's environment, else 4 (FR-630-1). It only counts
# and waits, and stops no container, since the limit is soft (FR-630-3).
#
# The slot hold time is FACTORY_SLOT_HOLD_MINUTES in this script's environment, in whole minutes,
# else 20. A reservation older than that no longer counts (TR-630-3).
#
# A reservation is a file in the folder named for the runs folder with -sfe-slot-reservations
# after it, next to it. The runs folder is FACTORY_RUNS_FOLDER in the file FACTORY_ENV_FILE names,
# else in the machine's settings file, ${XDG_CONFIG_HOME:-~/.config}/software-factory/.env. When the
# file doesn't set it, it's ${XDG_DATA_HOME:-~/.local/share}/software-factory/runs.
# It reads nothing from src, since it may run on a machine that has only the operations plugin and
# an SFE image built elsewhere.
set -euo pipefail

usage="Give [--release] <owner/name> <issue number>."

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

# Meets FR-689-2.
env_file="${FACTORY_ENV_FILE:-${XDG_CONFIG_HOME:-$HOME/.config}/software-factory/.env}"
# Read, not sourced, so no other line of the file runs or reaches this shell.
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
# A GitHub owner or repo name never holds a +, so no two issues, in any repo, share a name. GitHub
# ignores case in those names, so it's lowercase, and any spelling of the repo finds the one file.
reservation_name="${repo%%/*}+${repo#*/}+$issue"
reservation_name="${reservation_name,,}"
reservation="$reservations/$reservation_name"

# A release ignores the limit and the slot hold time, so one set wrong never keeps a slot held.
if [[ -n "$release" ]]; then
  rm -f "$reservation"
  exit 0
fi

limit="${FACTORY_SFES_AT_ONCE:-4}"
if [[ ! "$limit" =~ ^[0-9]+$ ]] || ((10#$limit < 1)); then
  echo "FACTORY_SFES_AT_ONCE is $limit. Give a whole number of 1 or more." >&2
  exit 1
fi
limit=$((10#$limit))
# The longest a run supervisor has taken to get to its run is under half the default, so the rest
# leaves room for run-sfe.sh to pull the image first.
hold_minutes="${FACTORY_SLOT_HOLD_MINUTES:-20}"
# Meets TR-743-1.
if [[ ! "$hold_minutes" =~ ^0*[1-9][0-9]*$ ]]; then
  echo "FACTORY_SLOT_HOLD_MINUTES is $hold_minutes. Give a whole number of 1 or more." >&2
  exit 1
fi

mkdir -p "$reservations"
# Meets TR-630-2. The lock is held from the count to the write, so two scripts never both see the
# last free slot. It's outside the reservations folder, so it never counts as a reservation. flock
# lets go of it when the script ends, even when it's killed.
exec {lock}>"$reservations.lock"

while :; do
  flock "$lock"
  # Meets TR-630-3.
  find "$reservations" -maxdepth 1 -type f -mmin "+$hold_minutes" -delete
  # Not by a label of the image, such as software-factory.version. Docker gives an image's labels to
  # each of its containers, so that would count the ones that aren't SFEs too (FR-630-2).
  if ! sfes="$(docker ps --quiet --filter label=software-factory.run-folder)"; then
    echo "Docker couldn't count the SFEs running." >&2
    exit 1
  fi
  sfes_running="$(grep -c . <<<"$sfes" || true)"
  # The issue's own reservation, when it has one, is replaced, so it isn't counted.
  reserved="$(find "$reservations" -maxdepth 1 -type f ! -name "$reservation_name" | wc -l)"
  if ((sfes_running + reserved < limit)); then
    touch "$reservation"
    exit 0
  fi
  flock --unlock "$lock"
  sleep 60
done
