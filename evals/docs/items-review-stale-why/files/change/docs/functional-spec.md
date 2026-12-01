# Functional spec

The functional spec: what the app should do, in the user's terms. Requirements are in GEARS, with
`FR` IDs. It never links to other docs. Other docs, prompts and code point to its IDs.

## F-SEC-1. Terms

- **Member.** A person with an account in the app.
- **Admin.** A member who runs the office's rooms.
- **Room.** A meeting room in the office.
- **Time slot.** A half hour that starts on the hour or on the half hour.
- **Booking.** A room held for one member for one time slot.
- **Organizer.** The member a booking is for.

## F-SEC-2. Making a booking

**FR-1.** The app shall make a booking only for a time slot that starts up to 14 days after the
day the member asks for it, not later.

**FR-2.** When a member asks for a booking of a room for a time slot, the app shall make the
booking only if no other booking holds that room for that time slot.

**FR-3.** While a booking hasn't started, the app shall let its organizer cancel it.

**FR-4.** The app shall make a booking only for a time slot that starts at 8 am or later and ends
by 6 pm, not outside those hours.

*Why:* the office turns off its heating and lights at 6 pm.

**FR-5.** The app shall let a member hold at most 3 upcoming bookings, or 10 for an admin, not
more.

*Why:* the office has 4 rooms for 20 members, so with more, a few members could fill the week.
