## Why

When the user looks at a trip that starts soon, they want to see what the weather will be, without
opening another app.

## Design

- The forecast comes from Open-Meteo's forecast API: a GET of `<base>/v1/forecast` with
  `latitude`, `longitude`, `daily=temperature_2m_max,temperature_2m_min`, and `start_date` and
  `end_date` both set to the trip's day. The answer holds the day's high in
  `daily.temperature_2m_max[0]` and its low in `daily.temperature_2m_min[0]`, in °C. It forecasts
  up to 16 days ahead.
- `<base>` is the URL in the environment variable `TRIPS_FORECAST_URL`, or
  `https://api.open-meteo.com` when it isn't set.
- The cities' latitudes and longitudes: Lisbon 38.72, -9.14. Oslo 59.91, 10.75. Kyoto 35.01,
  135.77.
- PR #7 added a line to `show` from another outside service, the exchange rate, and may help.

## Do

1. Add the forecast to `show`.
2. Add FR-12-1 and FR-12-2 to the functional spec, and change FR-3 to fit them.

## Acceptance criteria

- **FR-12-1.** When a trip starts within 16 days, `python3 trips.py show <name>` shall print, after
  the trip's day, a line with the forecast's high and low for that day, rounded to whole degrees,
  such as `Forecast: high 21°C, low 12°C`.
- **FR-12-2.** When a trip starts more than 16 days ahead, `show` shall print
  `Forecast: not available yet` in that line, and shall not ask the forecast service.

## The owner's decisions

- **Open-Meteo.** "Use Open-Meteo for the forecast. It needs no key, so there's nothing to set up."
- **A test brings its own forecast service.** "A test sets TRIPS_FORECAST_URL to a server of its
  own, so it never calls the real service."
