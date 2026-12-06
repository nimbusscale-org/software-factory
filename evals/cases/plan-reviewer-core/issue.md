## Why

Members forget the books they borrowed, and the shelf runs short. The volunteer emails each of them
by hand once they notice. A command that emails each member with an overdue loan saves the
volunteer that work, and brings the books back sooner.

## Design

- The volunteer runs the reminder command by hand, like the app's other commands (TD-4).
- A member with several overdue loans gets one email that lists them all.
- A member shouldn't get a reminder the day after a book was due. Give each loan some days of grace
  before it gets a reminder.

## Do

1. Plan the reminders in `docs/blueprints/overdue-reminders.md`.

## The owner's decisions

- **The club's mail account.** "Send the reminders from the club's mail account, over SMTP. I'll
  put its login in environment variables on the laptop."
