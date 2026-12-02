#!/usr/bin/env bash
# Accepts an eval run, which keeps it (TR-39): its summary goes in
# evals/<kind>/results/<start time>/, and its transcripts in evals/<kind>/transcripts/<start time>/,
# under the same name (TD-48).
#
#   bash evals/accept-eval-run.sh evals/<kind>/scratch/<start time>
#
# <kind> is the eval's folder, such as roles or docs. The scratch folder's transcripts/ goes to
# transcripts/, when it has one, and the rest of the scratch folder goes to results/.
set -euo pipefail

if (($# != 1)); then
  echo "Give the eval run's folder in scratch/: bash $0 evals/<kind>/scratch/<start time>" >&2
  exit 2
fi
evals="$(cd "$(dirname "$0")" && pwd)"
if [[ ! -d "$1" ]]; then
  echo "$1 isn't a folder." >&2
  exit 1
fi
folder="$(cd "$1" && pwd)"
name="$(basename "$folder")"
scratch="$(dirname "$folder")"
kind_folder="$(dirname "$scratch")"
if [[ "$(basename "$scratch")" != scratch || "$(dirname "$kind_folder")" != "$evals" ]]; then
  echo "$1 isn't an eval run's folder in $evals/<kind>/scratch/." >&2
  exit 1
fi
# Not a check for summary.json, since another kind's eval run, such as a docs eval run, names its
# files differently.
if [[ -z "$(ls -A "$folder")" ]]; then
  echo "$1 is empty, so it holds no eval run to keep." >&2
  exit 1
fi

results="$kind_folder/results/$name"
transcripts="$kind_folder/transcripts/$name"
# Never over a kept eval run, since it can be a case's baseline.
for kept in "$results" "$transcripts"; do
  if [[ -e "$kept" ]]; then
    echo "$kept already exists, so the eval run wasn't moved." >&2
    exit 1
  fi
done
mkdir -p "$kind_folder/results" "$kind_folder/transcripts"
if [[ -d "$folder/transcripts" ]]; then
  mv "$folder/transcripts" "$transcripts"
fi
mv "$folder" "$results"
echo "The eval run's summary is in $results, and its transcripts in $transcripts." >&2
