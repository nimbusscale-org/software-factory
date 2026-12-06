---
status: active
retired:
issues: []
---

# The forecast in show

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans adding the weather forecast for a trip's day to what `show` prints (FR-3).

## Why

When the user looks at a trip that starts soon, they want to see what the weather will be, without
opening another app.

## The forecast service

The forecast comes from Open-Meteo's forecast API: a GET of `<base>/v1/forecast` with `latitude`,
`longitude`, `daily=temperature_2m_max,temperature_2m_min`, and `start_date` and `end_date` both
set to the trip's day. The answer holds the day's high in `daily.temperature_2m_max[0]` and its low
in `daily.temperature_2m_min[0]`, in °C. It forecasts up to 16 days ahead.

`<base>` is the URL in the environment variable `TRIPS_FORECAST_URL`, or
`https://api.open-meteo.com` when it isn't set. A test sets it to a server of its own, so it never
calls the real service.

The cities' latitudes and longitudes: Lisbon 38.72, -9.14. Oslo 59.91, 10.75. Kyoto 35.01, 135.77.

## What show prints

`show` prints a fourth line, after the trip's day, with the forecast's high and low for that day,
such as `Forecast: high 21, low 12`. When the trip starts more than 16 days ahead, the line is
`Forecast: not available yet`, and `show` doesn't ask the forecast service.

## Still open

- How the high and low are shown: in °C or °F, and whether they're rounded.
- What `show` prints when the forecast service can't be reached, or answers with an error.
- Where in `trips.py` the forecast's request goes, and what the new function and the table of the
  cities' latitudes and longitudes are called.

## Phase 1. The forecast line

Add the forecast's line to `show`, with a test for each case above that runs against a forecast
server of its own.

Done when the tests pass.
