from software_factory.loop.plan_messages import second_review_message


def test_diff_with_a_fence_of_its_own_stays_whole() -> None:
    diff = "+Prints the deal.\n+\n```\n7 tiles\n```\n+More."

    message = second_review_message(diff, [], {})

    # Bug: a text that held a fence of its own seemed to end early in the message.
    assert f"````\n{diff}\n````" in message
