"""Role users for tests, on a machine with no role users: each runs a command as the
test's own user, through `fake-as-role.sh`, and has the test user's own group."""

import grp
import os
from pathlib import Path

from software_factory.role_users import RoleUser, RoleUsers

FAKE_AS_ROLE = Path(__file__).parent / "fake-as-role.sh"
# A home folder no test uses, for the role users of tests that don't read one.
NO_HOME = Path("/nonexistent")


def fake_role_users(home: Path = NO_HOME) -> RoleUsers:
    """Role users whose home folders are in `home`, each in a folder of its name."""
    group = grp.getgrgid(os.getgid()).gr_name

    def user(name: str) -> RoleUser:
        return RoleUser(name=name, group=group, home=home / name, as_role=FAKE_AS_ROLE)

    return RoleUsers(
        implementer=user("implementer"),
        quality_reviewer=user("quality-reviewer"),
        doc_reviewer=user("doc-reviewer"),
        decision_reviewer=user("decision-reviewer"),
        fact_checker=user("fact-checker"),
        fix_validator=user("fix-validator"),
        planner=user("planner"),
        plan_reviewer=user("plan-reviewer"),
    )


FAKE_ROLE_USERS = fake_role_users()
