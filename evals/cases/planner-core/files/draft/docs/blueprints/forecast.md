---
status: active
retired:
issues: []
---

# The forecast in show

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans the weather forecast that `show` prints for a trip that starts soon, which issue #12 asks
for.

## What the user sees

After the trip's day, `show` prints a line with the forecast for the trip's city on the trip's day:
its high and low, rounded to whole degrees, such as `Forecast: high 21°C, low 12°C`. For a trip
that starts more than 16 days ahead, the line is `Forecast: not available yet`, and `show` doesn't
ask the forecast service, since it forecasts only 16 days ahead. For a trip whose day has passed,
`show` prints no forecast line.

## The forecast service

Open-Meteo's forecast API, as the owner decided in issue #12. `show` sends a GET of
`<base>/v1/forecast` with `latitude`, `longitude`, `daily=temperature_2m_max,temperature_2m_min`,
and `start_date` and `end_date` both set to the trip's day. The answer holds the day's high in
`daily.temperature_2m_max[0]` and its low in `daily.temperature_2m_min[0]`, in °C.

`<base>` is the URL in the environment variable `TRIPS_FORECAST_URL`, or
`https://api.open-meteo.com` when it isn't set, so a test can bring a forecast service of its own.

The cities' latitudes and longitudes: Lisbon 38.72, -9.14. Oslo 59.91, 10.75. Kyoto 35.01, 135.77.

## Open points

- What `show` prints when the forecast service can't be reached, doesn't answer in time, or
  answers with an error.
- Whether `show` keeps the forecast service's answers between runs, so it asks the service less
  often and still has a forecast offline, as PR #7 did for the exchange rate.
- Where the cities' latitudes and longitudes are kept.
- Which spec items the build adds or changes.

## The build

One issue builds the forecast's line in `show`, with its tests.
