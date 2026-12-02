# Source it in an eval case's place-files.sh, in the repo the script builds, before its first
# commit, with the script's arguments: source "$here/../../add-claude-md.sh" "$@". It adds the test
# project's CLAUDE.md, except when the first argument is --ablation, which an ablation run's
# script gets (TD-57).
if [[ "${1:-}" != --ablation ]]; then
  cp "$(dirname "${BASH_SOURCE[0]}")/project-claude.md" CLAUDE.md
fi
