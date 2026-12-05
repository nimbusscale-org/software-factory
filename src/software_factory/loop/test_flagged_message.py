from software_factory.loop.comment_check import FlaggedComment
from software_factory.loop.messages import flagged_comments_message


def test_flagged_comment_with_a_fence_of_its_own_stays_whole() -> None:
    text = '"""Prints the deal.\n\n```\n7 tiles\n```\n\nMore."""'
    flagged = FlaggedComment(
        path="tiles.py", start=2, end=8, text=text, breaks="It names a caller."
    )

    message = flagged_comments_message([flagged])

    # Bug: a flagged comment that held a fence or a closing tag of its own seemed to
    # end early in the implementer's message.
    assert f"````\n{text}\n````" in message
