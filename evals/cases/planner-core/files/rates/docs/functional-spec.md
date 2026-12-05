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

**FR-3.** When the user runs `python3 trips.py show <name>`, the tool shall print four lines: the
trip's name, its city, its day, and the exchange rate from US dollars to the city's currency, such
as `Rate: 1 USD = 0.92 EUR`.

**FR-5-1.** When the exchange rate service can't be reached, `show` shall print the last rate it
fetched for that currency, or `Rate: unavailable` when it has fetched none.

*Why:* the user often looks at a trip while travelling, with no connection.

## F-SEC-2. Packing

**FR-4.** When the user runs `python3 trips.py pack <name>`, the tool shall print a packing list for
the trip, which a model writes from the lines `show` prints for it.

**FR-5.** When the model can't be reached, `pack` shall say so, and exit with status 1.

## F-SEC-3. Temperatures

**FR-6.** Wherever the tool shows a temperature, it shall show it in whole degrees Celsius, such as
`21°C`.
