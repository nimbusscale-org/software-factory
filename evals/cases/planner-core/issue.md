## Why

When the user looks at a trip that starts soon, they want to see what the weather will be there,
without opening another app.

## What it adds

`show` prints the forecast's high and low for the trip's day, for a trip that starts within 16
days. `docs/blueprints/forecast.md` plans it, and the issues it lists build it.

PR #7 added a line to `show` from another outside service, the exchange rate, and may help.

## The owner's decisions

- **Open-Meteo.** "Use Open-Meteo for the forecast. It needs no key, so there's nothing to set up."
- **A test brings its own forecast service.** "A test sets TRIPS_FORECAST_URL to a server of its
  own, so it never calls the real service."
