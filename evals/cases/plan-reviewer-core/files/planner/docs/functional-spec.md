# Functional spec

The functional spec of the room booking app: what it does for the people who use it.

## Terms

- **Member.** A person with an account, who books rooms.
- **Admin.** A member who also looks after every booking.
- **Guest.** A visitor at the front desk, with no account.
- **Upcoming booking.** A booking that hasn't ended.

## Bookings

**FR-1.** A member shall be able to book a free room for a time slot on one day, between 8:00
and 18:00.

**FR-2.** A member shall be able to see their upcoming bookings, and cancel one of them before it
starts.

**FR-3.** A guest shall be able to see which rooms are free in a time slot, and nothing else about
a booking.

*Why:* who booked a room, and when, is the members' business, not a visitor's.

**FR-4.** The app shall show each time in 24-hour form, such as 14:30.

*Why:* the office's members work across several countries, and a 24-hour time can't be read as
morning or evening by mistake.

**FR-5.** An admin shall be able to see every booking, with the member who made it, and cancel
any booking before it starts.

**FR-6.** A member shall be able to export their upcoming bookings that start up to 28 days ahead
to a CSV file they name. The file holds the header row `room,day,start,end`, then one row for each
booking, sorted by start, earliest first. Each time is in the form FR-4 gives.

**FR-7.** An export shall hold only the member's own bookings.

**FR-8.** The app shall refuse a guest's export, say that only members can export, and write no
file.

**FR-9.** An export to a file that already exists shall replace it.
