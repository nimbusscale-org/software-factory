"""The workflow the init script adds to a project's repo to delete a closed issue's
branches."""

DELETE_BRANCHES_WORKFLOW_FILE = ".github/workflows/delete-branches.yml"

# Meets FR-430-1 and TD-430-1.
DELETE_BRANCHES_WORKFLOW = """\
# Deletes a closed issue's run branches and its acceptance branch on GitHub. The
# software factory's init script writes this file, and writes it again when it differs.
name: Delete branches

on:
  issues:
    types: [closed]

permissions:
  contents: write

jobs:
  delete-branches:
    runs-on: ubuntu-latest
    steps:
      - env:
          GH_TOKEN: ${{ github.token }}
          REPO: ${{ github.repository }}
          ISSUE: ${{ github.event.issue.number }}
        run: |
          refs_starting_with() {
            gh api --paginate "repos/$REPO/git/matching-refs/heads/$1" --jq '.[].ref'
          }

          # Each list gets its own assignment, since a loop over the call itself would
          # hide a failed call, and the step would pass with nothing deleted.
          run_refs=$(refs_starting_with "factory/issue-$ISSUE-")
          acceptance_refs=$(refs_starting_with "acceptance/issue-$ISSUE")

          # GitHub matches only the start of a name, so issue 12's list also holds issue
          # 123's acceptance branch. Only a whole name that fits is deleted.
          own="^refs/heads/(factory/issue-$ISSUE-[0-9]{8}-[0-9]{6}|acceptance/issue-$ISSUE)$"
          failed=0
          for ref in $run_refs $acceptance_refs; do
            if [[ ! $ref =~ $own ]]; then
              continue
            fi
            branch=${ref#refs/heads/}
            if gh api --method DELETE "repos/$REPO/git/refs/heads/$branch"; then
              echo "Deleted $branch."
              continue
            fi
            # A merge that closes the issue can also have GitHub delete the PR's branch
            # while this runs, so a branch that's gone isn't a failure.
            if ! left=$(refs_starting_with "$branch") ||
              grep -Fxq "$ref" <<< "$left"; then
              echo "::error::Couldn't delete $branch."
              failed=1
            fi
          done
          exit "$failed"
"""
