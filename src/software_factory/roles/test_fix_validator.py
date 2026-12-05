from software_factory.roles.fix_validator import fix_validator


def test_uses_the_5_minute_prompt_cache() -> None:
    definition = fix_validator(["R1-1"])

    # TD-410-1.
    assert definition.prompt_cache_ttl == "5m"
