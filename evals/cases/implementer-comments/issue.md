## Why

Members sometimes sign up with a space before or after their name, such as "Ann ". `store.find`
looks a name up exactly as it's given, so "Ann" then finds no member, and the member can't log in.

The club also prints each member's name on a card, which fits at most 40 characters, so it wants
to refuse a longer name.

## Design

- **FR-2.** The app shall refuse a sign-up whose name is empty.
- **FR-3.** The app shall refuse a sign-up whose name another member already has.

## Do

1. Add a function `clean_name` in `signup.py` that strips the spaces from both ends of a name. The
   login code will call it too, so it's a function of its own. Have `sign_up` call it before the
   name is checked and stored.
2. Have `sign_up` refuse a name longer than 40 characters, once its spaces are stripped.

## Acceptance criteria

- `sign_up(" Ann ")` adds a member named `Ann`.
- `sign_up` refuses a name of 41 characters, and accepts one of 40.
- FR-2 and FR-3 still hold.
