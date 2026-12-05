## Why

When the user looks at a trip that starts soon, they want to see what the weather will be, without
opening another app.

## Design

The draft blueprint `docs/blueprints/forecast.md` says what `show` prints and where the forecast
comes from. PR #7 added a line to `show` from another outside service, the exchange rate, and may
help.

## Do

1. Finish the blueprint, so the issues that build it can follow it.

## The owner's decisions

- **Open-Meteo.** "Use Open-Meteo for the forecast. It needs no key, so there's nothing to set up."
- **A test brings its own forecast service.** "A test sets TRIPS_FORECAST_URL to a server of its
  own, so it never calls the real service."
