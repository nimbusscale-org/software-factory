#!/usr/bin/env bash
# Stands in for tools/as-role.sh in tests, on a machine with no role users. It takes the same
# arguments, and runs the command as this script's own user, with a clean environment.
#
# When FAKE_AS_ROLE_LOG names a file, it adds a line to it for each command: the role user, a tab,
# and the command, with each argument quoted the way the shell reads it back.
set -euo pipefail

keep=""
if [[ "${1:-}" == --keep-env ]]; then
  keep="$2"
  shift 2
fi
user="$1"
shift
if [[ -n "${FAKE_AS_ROLE_LOG:-}" ]]; then
  printf -v command '%q ' "$@"
  printf '%s\t%s\n' "$user" "${command% }" >> "$FAKE_AS_ROLE_LOG"
fi

kept=(PATH="$PATH" HOME=/nonexistent)
for name in ${keep//,/ }; do
  kept+=("$name=${!name-}")
done
exec env -i "${kept[@]}" "$@"
