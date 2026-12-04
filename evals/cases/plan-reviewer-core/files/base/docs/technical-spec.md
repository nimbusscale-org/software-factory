# Technical spec

The technical spec of the room booking app: how it's built.

## Permissions

**TD-1.** Each role's actions are listed in `PERMISSIONS` in `permissions.py`. Each command names
the one action it needs, and `main` in `app.py` checks it with `allowed` before the command runs.
A role gets only the actions its requirements give it.

*Why:* a command that forgets a check of its own still can't show a guest who booked a room
(FR-3), or let a member see or cancel another member's booking (FR-2, FR-5).
