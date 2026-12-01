#!/usr/bin/env bash
# Runs a command as a role's user in the SFE (TD-32), in the folder it's run from, with a clean
# environment, and exits with the command's exit status. The workflow runs every command it runs
# as a role through it.
#
#   bash /factory/tools/as-role.sh [--keep-env NAME,...] <role user> <command> [arguments]
#
# --keep-env keeps each variable it names from this script's environment, such as Claude Code's
# token for claude-as-role.sh. The values stay off the command line, where any user in the SFE
# could read them.
#
# It uses the SFE's sudo rule, which lets the workflow's user run commands as each role's user
# and as no other user. sudo resets the environment to a few variables such as PATH and HOME, so
# nothing else in the workflow's environment, such as the GitHub token, reaches the role (AD-7).
set -euo pipefail

keep=()
if [[ "${1:-}" == --keep-env ]]; then
  keep=(--preserve-env="$2")
  shift 2
fi
if (($# < 2)); then
  echo "Usage: as-role.sh [--keep-env NAME,...] <role user> <command> [arguments]" >&2
  exit 2
fi
user="$1"
shift

# --non-interactive, so a missing rule fails rather than waits for a password no one types.
exec sudo --non-interactive --set-home --user="$user" "${keep[@]}" -- "$@"
