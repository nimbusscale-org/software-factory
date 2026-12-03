## Acceptance tests

The issue has acceptance tests. They were written before the work, from the issue's acceptance
criteria, and the run's first commit holds them. They're in these files:

{{acceptance_test_files}}

You can read them and run them. `make test FILE=<path>` runs the tests in one file. `make check`
runs them too, with the project's other checks.

You can't change them. The workflow refuses your edits to these files. After each result, it also
puts back any change you made to them another way, such as through the shell.

When you think an acceptance test is wrong, leave it as it is. List it in `wrong_acceptance_tests`
in your result, with your reason. The workflow lists each one in the PR's description, and the
owner decides. List only a test you think is wrong, not one that's only hard to pass.

The workflow runs every acceptance test file after each of your results, including a file with a
test you think is wrong. A file that fails comes back to you before any review. When it still
fails after your tries to fix it, the run ends without a PR, and the owner sees the failure on the
issue.
