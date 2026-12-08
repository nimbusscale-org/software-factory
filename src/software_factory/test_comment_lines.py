import pytest

from software_factory.comment_lines import changes_only_comment_lines
from software_factory.loop.acceptance_changes import both_versions

TS = """\
const a = `x ${"`"} y
// in a template
${b} z`;
/* a block
// in a block
*/
const c = d.match(/"'`/) ? e / f : g;
// a comment
"""


@pytest.mark.parametrize(
    ("path", "before", "after", "stands"),
    [
        pytest.param(
            "a.ts",
            TS,
            TS.replace("// a comment", "// another comment"),
            True,
            id="ts-after-template-block-and-regex",
        ),
        pytest.param(
            "a.ts",
            TS,
            TS.replace("// in a template", "// in it"),
            False,
            id="ts-template-with-interpolation",
        ),
        pytest.param(
            "a.ts",
            TS,
            TS.replace("// in a block", "// in it"),
            False,
            id="ts-block-comment",
        ),
        pytest.param(
            "a.tsx",
            "const a = (\n  <p>\n    // shown\n  </p>\n);\n",
            "const a = (\n  <p>\n    // shown too\n  </p>\n);\n",
            False,
            id="tsx-jsx-text",
        ),
        pytest.param(
            "a.ts",
            "// one\rexpect(a).toBe(1);\n",
            "// one\rexpect(a).toBe(2);\n",
            False,
            id="lone-carriage-return",
        ),
        pytest.param(
            "a.go",
            "// +build linux\n",
            "//+build ignore\n",
            False,
            id="go-plus-build-without-a-space",
        ),
        pytest.param(
            "a.ts",
            "//@ts-ignore\n",
            "// @ts-ignore it\n",
            False,
            id="ts-at-directive-without-a-space",
        ),
        pytest.param(
            "a.py",
            "x = 1\r\n# one\r\n",
            "x = 1\r\n# two\r\n",
            True,
            id="python-crlf",
        ),
    ],
)
def test_change_stands_only_when_it_changes_comment_lines(
    path: str, before: str, after: str, *, stands: bool
) -> None:
    # FR-597-1: a change stands only when each line it changes is one the factory can
    # tell is a comment line.
    assert changes_only_comment_lines(path, before, after) is stands


def test_both_versions_keep_a_missing_newline_at_the_end() -> None:
    patch = (
        "diff --git a/t.py b/t.py\n--- a/t.py\n+++ b/t.py\n@@ -1,2 +1,2 @@\n"
        " # one\n-x = 1\n\\ No newline at end of file\n+x = 1"
    )

    # FR-597-1: a change to whether a line of code ends with a newline changes it.
    assert both_versions(patch) == ("# one\nx = 1", "# one\nx = 1\n")
    assert not changes_only_comment_lines("t.py", "# one\nx = 1", "# one\nx = 1\n")
