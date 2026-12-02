#!/usr/bin/env bash
# Runs the eval's tests in evals/test_evals.py in an SFE, with this checkout mounted at /factory,
# 8 at once, then copies the eval run's summary and transcripts into evals/scratch/<start time>/.
#
#   bash evals/run-evals.sh core|extended|full [pytest arguments]
#
# The first argument picks which eval cases run, each by its default kind of run. A core run runs
# the core eval cases. An extended run runs the extended ones too, leaving out the eval cases
# tagged regression. A full run runs every eval case. "Tiers" in evals/README.md says when to use
# each. The pytest arguments go on to pytest after the run's -m, such as -m write,
# -k skips-last-item or --ablation. pytest takes the last -m it's given, so a -m among them
# replaces it. The SFE's image needs the factory's Python packages as this checkout locks them, so
# build it with tools/build-sfe.sh when they differ. tools/run-sfe.sh says where the tokens come
# from. FACTORY_TEST_MODEL isn't passed on, since each role runs on its own model (TR-38), and each
# eval case's skill runs on the model its case.yaml gives.
set -euo pipefail

case "${1:-}" in
  core) markers="default and core" ;;
  extended) markers="default and not regression" ;;
  full) markers="default" ;;
  *)
    echo "Usage: bash evals/run-evals.sh core|extended|full [pytest arguments]" >&2
    exit 2
    ;;
esac
shift

evals="$(cd "$(dirname "$0")" && pwd)"
repo_root="$(cd "$evals/.." && pwd)"

# Worked out here, since /factory is read-only in the SFE (TD-45). Changes not committed include
# files git doesn't track and doesn't ignore, since the eval run runs them too.
FACTORY_EVAL_COMMIT="$(git -C "$repo_root" rev-parse HEAD)"
export FACTORY_EVAL_COMMIT
export FACTORY_EVAL_CHANGES_NOT_COMMITTED=0
if [[ -n "$(git -C "$repo_root" status --porcelain)" ]]; then
  FACTORY_EVAL_CHANGES_NOT_COMMITTED=1
fi

stderr_log="$(mktemp)"
scratch=""
# Leaves no empty scratch folder when the eval run writes no summary, or when the owner stops it,
# since a scratch folder is taken for an eval run's summary and transcripts. rmdir removes only an
# empty folder. The INT and TERM traps make a stop by Ctrl-C or SIGTERM exit through the EXIT trap.
remove_temporary() {
  rm -f "$stderr_log"
  if [[ -n "$scratch" ]]; then
    rmdir "$scratch" 2>/dev/null || true
  fi
}
trap remove_temporary EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# The scratch folder is made before the eval run starts, and named by its start time. mkdir without
# -p fails when another eval run started in the same second, so this one then takes the next
# second, and the two never share a folder.
mkdir -p "$evals/scratch"
while true; do
  read -r started_at run_name < <(date -u '+%Y-%m-%dT%H:%M:%SZ %Y%m%dT%H%M%SZ')
  if mkdir "$evals/scratch/$run_name" 2>/dev/null; then
    scratch="$evals/scratch/$run_name"
    break
  fi
  if [[ ! -d "$evals/scratch/$run_name" ]]; then
    echo "Couldn't make the folder $evals/scratch/$run_name." >&2
    exit 1
  fi
  sleep 1
done
export FACTORY_EVAL_STARTED_AT="$started_at"

# run-sfe.sh prints on stderr the path of the folder it mounts in the SFE, where the eval run
# writes its summary and transcripts.
status=0
bash "$repo_root/tools/run-sfe.sh" --factory "$repo_root" \
  --env FACTORY_EVAL_STARTED_AT \
  --env FACTORY_EVAL_COMMIT \
  --env FACTORY_EVAL_CHANGES_NOT_COMMITTED \
  --entrypoint /opt/sfe/venv/bin/pytest \
  -p no:cacheprovider --rootdir /factory -n 8 -m "$markers" \
  /factory/evals/test_evals.py \
  "$@" 2> >(tee "$stderr_log" >&2) || status=$?
# Waits for tee to write the last of stderr to the log.
wait $!

mounted="$(sed -n 's/^The run folder is //p' "$stderr_log" | tail -n 1)"
if [[ -z "$mounted" || ! -f "$mounted/summary.json" ]]; then
  echo "The eval run wrote no summary, so nothing was copied into evals/scratch/." >&2
  exit $((status == 0 ? 1 : status))
fi
cp "$mounted/summary.json" "$scratch/"
cp -R "$mounted/transcripts" "$scratch/transcripts"
echo "The eval run's summary and transcripts are in $scratch" >&2
exit "$status"
