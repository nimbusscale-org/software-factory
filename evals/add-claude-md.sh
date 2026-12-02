# Source it in an eval case's place-files.sh, in the repo the script builds, before its first
# commit. It adds the test project's CLAUDE.md, which says to load the doc standards from the
# factory plugin.
cp "$(dirname "${BASH_SOURCE[0]}")/project-claude.md" CLAUDE.md
