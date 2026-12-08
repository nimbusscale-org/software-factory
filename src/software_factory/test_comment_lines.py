import pytest

from software_factory.comment_lines import only_comment_lines_differ

TS_WITH_STRINGS = """\
const quote = /["`]/;
const text = `tiles ${ {count: 1}.count }
// in a template literal
`;
// FR-3.
const half = total / 2 / 1;
"""

PYTHON_WITH_FIELD = '''\
text = f"""{
# in a replacement field
1}"""
# FR-3.
'''


@pytest.mark.parametrize(
    ("file", "before", "old", "new"),
    [
        pytest.param(
            "a.ts", TS_WITH_STRINGS, "// FR-3.", "// FR-26.", id="ts-after-regex"
        ),
        pytest.param(
            "a.py", PYTHON_WITH_FIELD, "# FR-3.", "# FR-26.", id="py-after-fstring"
        ),
        pytest.param(
            "a.go",
            "package a\r\n\r\n// FR-3.\r\nvar r = '`'\r\n",
            "// FR-3.",
            "// FR-26.",
            id="go-crlf-after-rune",
        ),
    ],
)
def test_comment_line_after_strings_is_a_comment_line(
    file: str, before: str, old: str, new: str
) -> None:
    # FR-597-1: a string, a regular expression or a rune before the comment line
    # doesn't hide it.
    assert only_comment_lines_differ(file, before, before.replace(old, new))


@pytest.mark.parametrize(
    ("file", "before", "old", "new"),
    [
        pytest.param(
            "a.ts",
            TS_WITH_STRINGS,
            "// in a template",
            "// in the template",
            id="ts-template-after-regex",
        ),
        pytest.param(
            "a.py",
            PYTHON_WITH_FIELD,
            "# in a replacement",
            "# in the replacement",
            id="py-fstring-field",
        ),
        pytest.param(
            "a.ts",
            "const a = {}\n/x/.test('`')\n// FR-3.\n",
            "// FR-3.",
            "// FR-26.",
            id="ts-slash-after-brace",
        ),
        pytest.param(
            "a.ts",
            "const a = 'tiles\\\n// FR-3.\n';\n",
            "// FR-3.",
            "// FR-26.",
            id="ts-string-over-two-lines",
        ),
        pytest.param(
            "a.test.tsx",
            "const a = (\n  <p>\n    // Tiles.\n  </p>\n);\n// FR-3.\n",
            "// FR-3.",
            "// FR-26.",
            id="tsx-after-jsx",
        ),
        pytest.param(
            "a.test.tsx",
            "const a = <>\n  // Tiles.\n</>;\n",
            "// Tiles.",
            "// Tile.",
            id="tsx-jsx-text",
        ),
    ],
)
def test_line_the_check_cant_place_outside_a_string_isnt_a_comment_line(
    file: str, before: str, old: str, new: str
) -> None:
    # FR-597-1: the factory puts the file back when it can't tell the line is a
    # comment line.
    assert not only_comment_lines_differ(file, before, before.replace(old, new))


@pytest.mark.parametrize(
    ("file", "before", "after"),
    [
        pytest.param(
            "a_test.go",
            "// Tiles.\npackage a\n",
            "//+build ignore\n// Tiles.\npackage a\n",
            id="go-build-without-a-space",
        ),
        pytest.param(
            "a_test.go",
            "// Tiles.\npackage a\n",
            "//line tiles.go:1\n// Tiles.\npackage a\n",
            id="go-line-directive",
        ),
        pytest.param(
            "a.test.ts",
            "// Tiles.\nconst a = 1;\n",
            "//@ts-nocheck\n// Tiles.\nconst a = 1;\n",
            id="ts-pragma-without-a-space",
        ),
        pytest.param(
            "a.py",
            "# Tiles.\nx = 'é'\n",
            "# -*- coding: latin-1 -*-\n# Tiles.\nx = 'é'\n",
            id="py-encoding-declaration",
        ),
        pytest.param(
            "a.py",
            "# Tiles.\nx = 1\n",
            "#!/usr/bin/env python2\n# Tiles.\nx = 1\n",
            id="py-shebang",
        ),
    ],
)
def test_line_that_changes_how_the_file_is_built_or_run_isnt_a_comment_line(
    file: str, before: str, after: str
) -> None:
    # FR-597-1: such a line isn't a comment line, though it starts with a comment
    # marker.
    assert not only_comment_lines_differ(file, before, after)
