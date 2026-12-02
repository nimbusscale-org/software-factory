# Sourced by each case's place-files.sh, in the repo it builds, before its first commit. Adds the
# test project's CLAUDE.md, which says to load the doc standards from the factory plugin.
cp "$(dirname "${BASH_SOURCE[0]}")/project-claude.md" CLAUDE.md
