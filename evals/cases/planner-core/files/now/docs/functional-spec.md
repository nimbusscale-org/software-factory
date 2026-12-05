# Functional spec

What trips does, for the person who uses it. trips is a command-line tool that plans trips.

## Terms

- **Trip.** A journey the user plans, with a name, the city it goes to, and the day it starts.

## F-SEC-1. Trips

**FR-1.** When the user runs `python3 trips.py add <name> <city> <day>`, the tool shall add the
trip, with its day written as YYYY-MM-DD, unless the city isn't Lisbon, Oslo or Kyoto, the day is
written in another form, or another trip has the name.

**FR-2.** When the user runs `python3 trips.py list`, the tool shall print one line for each trip,
the soonest first, with its name, its city and its day.

**FR-3.** When the user runs `python3 trips.py show <name>`, the tool shall print three lines: the
trip's name, its city and its day.

**FR-7.** When a line `show` prints comes from an outside service, and the service can't be
reached, doesn't answer within 10 seconds or answers with an error, `show` shall print that line as
its label followed by `: unavailable`, and still print each of the trip's other lines.

## F-SEC-2. Packing

**FR-4.** When the user runs `python3 trips.py pack <name>`, the tool shall print a packing list for
the trip, which a model writes from the lines `show` prints for it.

**FR-5.** When the model can't be reached, `pack` shall say so, and exit with status 1.
