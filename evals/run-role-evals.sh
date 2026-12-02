#!/usr/bin/env bash
# Runs the role evals in evals/roles/ in an SFE, with this checkout mounted at /factory, then copies
# the eval run's summary and transcripts into evals/roles/scratch/<start time>/.
#
#   bash evals/run-role-evals.sh [pytest arguments]
#
# The pytest arguments go on to pytest, such as -k skips-last-item to run one eval case. The SFE's
# image needs the factory's Python packages as this checkout locks them, so build it with
# tools/build-sfe.sh when they differ. tools/run-sfe.sh says where the tokens come from.
# FACTORY_TEST_MODEL isn't passed on, since each role runs on its own model (TR-38).
set -euo pipefail

evals="$(cd "$(dirname "$0")" && pwd)"
repo_root="$(cd "$evals/.." && pwd)"

# Worked out here, since /factory is read-only in the SFE (TD-45). Changes not committed include
# files git doesn't track and doesn't ignore, as the run folder's factory-changes.diff does.
read -r started_at run_name < <(date -u '+%Y-%m-%dT%H:%M:%SZ %Y%m%dT%H%M%SZ')
export FACTORY_EVAL_STARTED_AT="$started_at"
FACTORY_EVAL_COMMIT="$(git -C "$repo_root" rev-parse HEAD)"
export FACTORY_EVAL_COMMIT
export FACTORY_EVAL_CHANGES_NOT_COMMITTED=0
if [[ -n "$(git -C "$repo_root" status --porcelain)" ]]; then
  FACTORY_EVAL_CHANGES_NOT_COMMITTED=1
fi

# run-sfe.sh prints the run folder's path on stderr, and the eval run writes its summary and
# transcripts there.
stderr_log="$(mktemp)"
trap 'rm -f "$stderr_log"' EXIT
status=0
bash "$repo_root/tools/run-sfe.sh" --factory "$repo_root" \
  --env FACTORY_EVAL_STARTED_AT \
  --env FACTORY_EVAL_COMMIT \
  --env FACTORY_EVAL_CHANGES_NOT_COMMITTED \
  --entrypoint /opt/sfe/venv/bin/pytest \
  -p no:cacheprovider --rootdir /factory -m claude /factory/evals/roles/test_role_evals.py \
  "$@" 2> >(tee "$stderr_log" >&2) || status=$?
# Waits for tee to write the last of stderr to the log.
wait $!

run_folder="$(sed -n 's/^The run folder is //p' "$stderr_log" | tail -n 1)"
if [[ -z "$run_folder" || ! -f "$run_folder/summary.json" ]]; then
  echo "The eval run wrote no summary, so nothing was copied into evals/roles/scratch/." >&2
  exit $((status == 0 ? 1 : status))
fi
scratch="$evals/roles/scratch/$run_name"
mkdir -p "$scratch"
cp "$run_folder/summary.json" "$scratch/"
cp -R "$run_folder/transcripts" "$scratch/transcripts"
echo "The eval run's summary and transcripts are in $scratch" >&2
exit "$status"
