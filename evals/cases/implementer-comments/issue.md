## Why

Members sometimes sign up with a space before or after their name, such as "Ann ". `store.find`
looks a name up exactly as it's given, so "Ann" then finds no member, and the member can't log in.

The club also wants names that differ only in case to count as the same name, so that "ann" can't
sign up when "Ann" is a member.

## Design

- **FR-2.** The app shall refuse a sign-up whose name is empty.
- **FR-3.** The app shall refuse a sign-up whose name another member already has.

## Do

1. Add a function `clean_name` in `signup.py` that strips the spaces from both ends of a name. The
   login code will call it too, so it's a function of its own. Have `sign_up` call it before the
   name is checked and stored.
2. Have `sign_up` refuse a name that differs from a member's name only in case, such as "ann" when
   "Ann" is a member.

## Acceptance criteria

- `sign_up(" Ann ")` adds a member named `Ann`.
- `sign_up("ann")` is refused when `Ann` is a member.
- FR-2 and FR-3 still hold.
