<!-- Restates FR-597-1 and FR-598-1 for the implementer, which can't read the factory's specs. -->

## Acceptance tests

The issue has acceptance tests. They were written before the work, from the issue's acceptance
criteria, on a branch of their own, and the workflow took them into your copy. They're in these
files:

{{acceptance_test_files}}

You can read them and run them. `make test FILE=<path>` runs the tests in one file. `make check`
runs them too, with the project's other checks, except the end-to-end tests, which use the project's
app in a real browser. Only `make test FILE=<path>` runs those, so run each such file on its own.

You may fix a comment line in them, such as a test's rule comment that names the wrong spec item,
and change nothing else in them. A comment line here is a line that holds a comment and nothing
else, in a language the workflow reads: in a `.py` file, a line that starts with `#` after any
spaces, and in a `.ts`, `.tsx` or `.go` file, one that starts with `//`. These aren't comment
lines: a line inside a string or a `/* */` comment, each line of a `.tsx` file that holds JSX or of
a file in any other language, a comment at the end of a line of code, a docstring, and a line that
changes how the file is built or run, such as a Python shebang, `/// <reference>`, `// @ts-ignore`,
or a Go line whose `//` has no space after it, such as `//go:build`. The workflow refuses each
other edit to these files. After each result, it also compares each file with the version it last
took in, from the branch the tests were written on, or from a commit someone else put on the PR's
branch. When you changed anything in a file other than its comment lines, such as through the shell,
or when it can't tell that a line you changed is a comment line, it puts back that version of the
whole file, and your comment fixes in it are lost too.

A finding about a comment line in an acceptance test is a finding like any other, so you fix it or
decline it.

When you think an acceptance test is wrong, leave its code as it is. List it in
`wrong_acceptance_tests` in your result, with your reason. The workflow lists each one in the PR's
description, and the owner decides. List only a test you think is wrong, not one that's only hard
to pass.

The workflow runs every acceptance test file after each of your results, including a file with a
test you think is wrong. A file that fails comes back to you before any review. When it still
fails after your tries to fix it, the run ends without a PR, and the owner sees the failure on the
issue.
