#!/usr/bin/env bash
# Accepts an eval run, which keeps it (TR-39): its summary goes in evals/results/<start time>/, and
# its transcripts in evals/transcripts/<start time>/, under the same name (TD-48).
#
#   bash evals/accept-eval-run.sh evals/scratch/<start time>
#
# The scratch folder's transcripts/ goes to transcripts/, when it has one, and the rest of the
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
transcripts="$evals/transcripts/$name"
# Never over a kept eval run, since it can be an eval case's baseline.
for kept in "$results" "$transcripts"; do
  if [[ -e "$kept" ]]; then
    echo "$kept already exists, so the eval run wasn't moved." >&2
    exit 1
  fi
done
mkdir -p "$evals/results" "$evals/transcripts"
if [[ -d "$folder/transcripts" ]]; then
  mv "$folder/transcripts" "$transcripts"
fi
mv "$folder" "$results"
echo "The eval run's summary is in $results, and its transcripts in $transcripts." >&2
