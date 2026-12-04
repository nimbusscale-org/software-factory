"""What each role may do (TD-1)."""

PERMISSIONS = {
    "guest": {"view_free"},
    "member": {"view_free", "view_own", "book", "cancel_own"},
    "admin": {"view_free", "view_own", "view_all", "book", "cancel_own", "cancel_any"},
}


def allowed(role: str, action: str) -> bool:
    return action in PERMISSIONS.get(role, set())
