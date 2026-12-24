"""A test of the setting that turns the page check off."""

from software_factory.loop.settings import project_settings


def test_a_project_turns_the_page_check_off() -> None:
    turned_off = project_settings("deployed = true\ncheck_deployed_page = false\n")
    left_on = project_settings("deployed = true\ncheck_deployed_page = true\n")

    # FR-791-2.
    assert turned_off.check_deployed_page is False
    assert left_on.check_deployed_page is True
