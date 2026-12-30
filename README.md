# Weather-Aware Truck Routing

A React + Django web app that helps a truck driver choose the safest of
three routes based on weather, load weight and travel time.

Enter an origin, destination, departure time and load weight. The app
generates three driving routes, samples the forecast every 10, 25 or 50
miles (depending on trip length) at the time the truck is estimated to
reach each checkpoint, scores every checkpoint with the risk rules below,
and recommends the best route. A weather heatmap covers the trip corridor
with a 0 to 48 hour forecast slider.

Live app: https://spotter-truck-routing.pages.dev

![Desktop view](docs/screenshot-desktop.png)

## Architecture

- `frontend/` React + TypeScript + MapLibre GL. Map, route comparison
  cards, checkpoint popups, heatmap slider. All 49 heatmap hours arrive in
  one response, so the slider updates instantly with no extra requests.
- `backend/` Django + Django REST Framework. Every decision (checkpoint
  sampling, ETA interpolation, risk classification, load rules, ranking)
  lives in the backend in small, tested modules:
  - `planner/risk.py` the exact threshold tables and load rules
  - `planner/checkpoints.py` mile marks, position and ETA interpolation
  - `planner/routing.py` OSRM alternatives plus detour fallback
  - `planner/weather.py` Open-Meteo batched hourly forecast and geocoding
  - `planner/planner.py` orchestration, summaries, ranking, heatmap grid
- The API is stateless, so there is no database to run.

External services, all free and keyless: OSRM routing on OpenStreetMap
data, Open-Meteo weather and geocoding, OpenFreeMap basemap tiles.

## How the logic works

1. **Three routes.** OSRM is asked for alternative routes first. OSRM does
   not guarantee alternatives, so when fewer than three distinct routes
   come back, the backend requests routes through detour waypoints offset
   to either side of the direct line. Detour routes are labelled in the UI.
2. **Checkpoints.** Spacing is 10 miles for trips up to 300 miles, 25
   miles up to 800, then 50 miles. Checkpoint position and ETA offset are
   interpolated from the route cumulative distance and duration, so a slow
   first half of the trip pushes later ETAs back correctly.
3. **Weather at ETA.** One batched Open-Meteo request fetches hourly wind
   (mph), rain (in/hr) and snowfall (in/hr) for every checkpoint and every
   heatmap grid point. Each checkpoint uses the forecast hour containing
   its ETA, not the departure hour.
4. **Risk rules.** Wind: Low under 25 mph, Moderate 25 to 34, High 35 to
   44, Severe 45 to 54, No Travel 55 and over. Rain in/hr: Low under 0.10,
   Moderate 0.10 to 0.25, High 0.25 to 0.50, Severe 0.50 to 1.00, No
   Travel over 1.00. Snow in/hr: Low under 0.5, Moderate 0.5 to 1.0, High
   1.0 to 2.0, Severe 2.0 to 3.0, No Travel over 3.0. Load rules: 55 mph
   or more is No Travel for any load; 45 to 54 mph with a load over
   30,000 lb is No Travel; 35 to 44 mph with a load over 40,000 lb is
   Severe. The checkpoint risk is the worst of wind, rain and snow.
5. **Segment miles.** Each segment between checkpoints takes the risk of
   the checkpoint where the truck enters it. Summaries report No Travel,
   Severe, High, Moderate and Low miles plus a distance weighted average
   risk score (Low 0 to No Travel 4).
6. **Recommendation.** Routes rank by fewest No Travel miles, then fewest
   Severe miles, fewest High miles, lowest average risk, then shortest
   travel time. The brief lists Severe first; No Travel was added ahead of
   it because a route the truck must not drive at all is worse than any
   amount of Severe driving. The winning card explains the deciding factor
   in one sentence.
7. **Heatmap.** Grid points inside a corridor around the three routes get
   a risk score for each hour from departure to departure + 48 h. The
   slider and play button step through the prefetched hours client-side.

## Run locally

Backend (Python 3.12):

```bash
cd backend
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py runserver 127.0.0.1:8765
```

Frontend (Node 20+), in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Vite proxies `/api` to the Django server. Open the printed local URL.

## Tests

```bash
cd backend
.venv/bin/python manage.py test planner
```

12 unit tests cover risk boundary values (25/35/45/55 mph, rain and snow
thresholds), load rules including the exact 30,000 and 40,000 lb edges,
checkpoint spacing and ETA interpolation on a slow-then-fast route,
ranking order, and a full plan run with mocked routing and weather APIs.

## Deployment

- Frontend: Cloudflare Pages (static build plus a small Pages Function
  style worker that proxies `/api` to the Django API, so the public site
  is a single pages.dev address).
- Backend: Django WSGI on Vercel Python functions (free tier).
- No paid services and no API keys anywhere.

## Limitations

- The public OSRM demo server and Open-Meteo free tier have fair use
  limits; a production version would self-host OSRM or use a paid routing
  provider and cache forecasts.
- Departures are limited to the next 3 days so every checkpoint ETA stays
  inside the forecast window.
- The serverless API can cold start, so the first request after idle may
  take a few extra seconds.
- Weather is sampled at checkpoint ETAs and hourly resolution, matching
  the forecast data. It is a planning aid, not a safety guarantee.
