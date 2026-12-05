#!/usr/bin/env bash
# Accepts an eval run, which keeps it (TR-39): its summary goes in evals/results/<start time>/
# (TD-44), and its transcripts in
# ${XDG_DATA_HOME:-~/.local/share}/software-factory/eval-transcripts/<start time>/, under the same
# name (TD-483-1).
#
#   bash evals/accept-eval-run.sh evals/scratch/<start time>
#
# The scratch folder's transcripts/ goes to eval-transcripts/, when it has one, and the rest of the
# scratch folder goes to results/.
set -euo pipefail

if (($# != 1)); then
  echo "Give the eval run's folder in scratch/: bash $0 evals/scratch/<start time>" >&2
  exit 2
fi
evals="$(cd "$(dirname "$0")" && pwd)"
if [[ ! -d "$1" ]]; then
  echo "$1 isn't a folder." >&2
  exit 1
fi
folder="$(cd "$1" && pwd)"
name="$(basename "$folder")"
if [[ "$(dirname "$folder")" != "$evals/scratch" ]]; then
  echo "$1 isn't an eval run's folder in $evals/scratch/." >&2
  exit 1
fi
if [[ ! -f "$folder/summary.json" ]]; then
  echo "$1 has no summary.json, so it holds no eval run to keep." >&2
  exit 1
fi

results="$evals/results/$name"
data_home="${XDG_DATA_HOME:-}"
# The XDG Base Directory spec says to ignore a relative XDG_DATA_HOME. Here it would be taken from
# the current folder, which can be inside a checkout.
if [[ "$data_home" != /* ]]; then
  data_home="$HOME/.local/share"
fi
kept_transcripts="$data_home/software-factory/eval-transcripts"
transcripts="$kept_transcripts/$name"
# Never over a kept eval run, since it can be an eval case's baseline.
for kept in "$results" "$transcripts"; do
  if [[ -e "$kept" ]]; then
    echo "$kept already exists, so the eval run wasn't moved." >&2
    exit 1
  fi
done
mkdir -p "$evals/results" "$kept_transcripts"
if [[ -d "$folder/transcripts" ]]; then
  # mv to another filesystem copies, and a copy that fails partway leaves the part it copied. So
  # the transcripts take their kept name only once they're whole, and a partial copy left by an
  # earlier try doesn't block this one.
  partial="$kept_transcripts/.$name.partial"
  rm -rf "$partial"
  mv "$folder/transcripts" "$partial"
  mv "$partial" "$transcripts"
fi
mv "$folder" "$results"
echo "The eval run's summary is in $results, and its transcripts in $transcripts." >&2
