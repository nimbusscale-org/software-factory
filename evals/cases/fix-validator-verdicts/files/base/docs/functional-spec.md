# Functional spec

What a station's departures board shows, for the riders who read it.

## F-SEC-1. The departures board

**FR-1.** The board shall show the time of the next train to leave the station.

**FR-2.** The board shall show each time as HH:MM, in 24-hour form.

*Why:* the board then matches the station's printed timetable, which riders already read.

**FR-3.** When no train is left today, the board shall show "No more trains today".

**FR-4.** The board shall show the stop before and the stop after the station on the line, and
no stop before the line's first stop or after its last.
