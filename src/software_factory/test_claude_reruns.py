import pytest

pytest_plugins = ["pytester"]

NO_STRUCTURED_OUTPUT = (
    "The implementer stopped with an error:"
    " Failed to provide valid structured output after 5 attempts"
)
NO_RESULT = "The test role ended without handing back a result."


def run_test(
    pytester: pytest.Pytester, marker: str, failing_statement: str, fails: int
) -> dict[str, int]:
    """Runs one test, with the project's conftest hook, that runs the line of Python
    `failing_statement` in each of its first `fails` tries, and hands back its
    outcomes."""
    pytester.makeini("[pytest]\nmarkers =\n    claude: calls Claude\n")
    pytester.makeconftest(
        "from software_factory.conftest import pytest_collection_modifyitems\n"
    )
    pytester.makepyfile(
        f"""
        import pytest

        tries = []

        {marker}
        def test_role():
            tries.append(1)
            if len(tries) <= {fails}:
                {failing_statement}
        """
    )
    return pytester.runpytest().parseoutcomes()


@pytest.mark.parametrize("message", [NO_STRUCTURED_OUTPUT, NO_RESULT])
def test_claude_test_with_no_result_passes_on_its_rerun(
    pytester: pytest.Pytester, message: str
) -> None:
    outcomes = run_test(
        pytester, "@pytest.mark.claude", f"raise RuntimeError({message!r})", fails=1
    )

    # Bug: a test marked claude failed when Haiku handed back no valid result, and a
    # second try passed.
    assert outcomes == {"passed": 1, "rerun": 1}


def test_claude_test_with_no_result_gets_only_one_rerun(
    pytester: pytest.Pytester,
) -> None:
    outcomes = run_test(
        pytester, "@pytest.mark.claude", f"raise RuntimeError({NO_RESULT!r})", fails=2
    )

    # Bug: a test marked claude failed when Haiku handed back no valid result, and a
    # second try passed. A test that fails its rerun too gets no third try.
    assert outcomes == {"failed": 1, "rerun": 1}


def test_claude_test_with_a_failed_assert_isnt_rerun(
    pytester: pytest.Pytester,
) -> None:
    outcomes = run_test(pytester, "@pytest.mark.claude", "assert tries == []", fails=1)

    # Bug: a test marked claude failed when Haiku handed back no valid result, and a
    # second try passed. Only that failure gets a rerun.
    assert outcomes == {"failed": 1}


def test_unmarked_test_with_no_result_isnt_rerun(pytester: pytest.Pytester) -> None:
    outcomes = run_test(pytester, "", f"raise RuntimeError({NO_RESULT!r})", fails=1)

    # Bug: a test marked claude failed when Haiku handed back no valid result, and a
    # second try passed. Only a test marked claude gets a rerun.
    assert outcomes == {"failed": 1}
