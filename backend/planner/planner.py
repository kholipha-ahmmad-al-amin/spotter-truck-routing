"""Trip planning orchestration.

Flow: 3 routes from OSRM, checkpoints per route, one batched weather
request for every checkpoint plus the heatmap corridor grid, risk per
checkpoint at its ETA hour, segment miles per risk level, then ranking.

Ranking follows the brief (fewest Severe miles, fewest High miles, lowest
average risk, shortest time) with one addition: No Travel miles rank
first, because a route the truck must not drive at all is worse than any
amount of Severe driving. This is documented in the README.
"""
import math
from datetime import datetime, timezone

from . import routing, weather
from .checkpoints import METERS_PER_MILE, build_checkpoints, choose_spacing_miles
from .risk import Risk, checkpoint_risk

HEATMAP_HOURS = 49  # hour 0 to hour 48 inclusive, for the slider
MAX_HEATMAP_POINTS = 90


def _segment_miles(checkpoints):
    """Miles covered after each checkpoint; the last one covers none."""
    miles = []
    for i, cp in enumerate(checkpoints):
        if i + 1 < len(checkpoints):
            miles.append(checkpoints[i + 1].mile - cp.mile)
        else:
            miles.append(0.0)
    return miles


def summarize_route(route, checkpoints, risks):
    """Risk miles and average risk for one route.

    Each segment takes the risk of the checkpoint where the truck enters
    it, which is the weather the driver is about to drive into.
    """
    segment_miles = _segment_miles(checkpoints)
    miles_by_risk = {risk: 0.0 for risk in Risk}
    weighted = 0.0
    for miles, risk in zip(segment_miles, risks):
        miles_by_risk[risk] += miles
        weighted += miles * int(risk)
    total_miles = route.distance_m / METERS_PER_MILE
    average_risk = weighted / total_miles if total_miles else 0.0
    return {
        "distance_miles": round(total_miles, 1),
        "duration_minutes": round(route.duration_s / 60),
        "no_travel_miles": round(miles_by_risk[Risk.NO_TRAVEL], 1),
        "severe_miles": round(miles_by_risk[Risk.SEVERE], 1),
        "high_miles": round(miles_by_risk[Risk.HIGH], 1),
        "moderate_miles": round(miles_by_risk[Risk.MODERATE], 1),
        "low_miles": round(miles_by_risk[Risk.LOW], 1),
        "average_risk": round(average_risk, 2),
    }


def rank_key(summary):
    return (
        summary["no_travel_miles"],
        summary["severe_miles"],
        summary["high_miles"],
        summary["average_risk"],
        summary["duration_minutes"],
    )


def recommendation_reason(best, others):
    """One plain sentence explaining why the best route won."""
    if not others:
        return "Only route available for this trip."
    runner_up = min(others, key=rank_key)
    if best["no_travel_miles"] < runner_up["no_travel_miles"]:
        return (f"Fewest No Travel miles ({best['no_travel_miles']} mi) "
                f"for this load and departure time.")
    if best["severe_miles"] < runner_up["severe_miles"]:
        return (f"Fewest Severe miles ({best['severe_miles']} mi) "
                f"of the three options.")
    if best["high_miles"] < runner_up["high_miles"]:
        return (f"Same Severe miles, but fewer High risk miles "
                f"({best['high_miles']} mi).")
    if best["average_risk"] < runner_up["average_risk"]:
        return "Lowest average weather risk across the whole trip."
    if best["duration_minutes"] < runner_up["duration_minutes"]:
        return "Equal weather risk, and it is the fastest option."
    return "Best balance of weather risk and travel time."


def _corridor_grid(routes):
    """Grid points near the routes, for the weather heatmap.

    Samples each route every few miles, then keeps bounding box grid
    points that fall within a corridor width of some sample. The width
    scales with trip length so long trips stay under the point cap.
    """
    samples = []
    for route in routes:
        step = max(1, len(route.coords) // 120)
        samples.extend(route.coords[::step])
    lons = [c[0] for c in samples]
    lats = [c[1] for c in samples]
    span = max(max(lons) - min(lons), max(lats) - min(lats), 0.2)
    corridor = span * 0.10
    grid_step = span / 20

    points = []
    lat = min(lats) - corridor
    while lat <= max(lats) + corridor:
        lon = min(lons) - corridor
        while lon <= max(lons) + corridor:
            near = any(abs(lon - s[0]) <= corridor
                       and abs(lat - s[1]) <= corridor
                       and math.hypot(lon - s[0], lat - s[1]) <= corridor
                       for s in samples)
            if near:
                points.append((round(lat, 4), round(lon, 4)))
            lon += grid_step
        lat += grid_step
    if len(points) > MAX_HEATMAP_POINTS:
        stride = math.ceil(len(points) / MAX_HEATMAP_POINTS)
        points = points[::stride]
    return points


def plan_trip(origin, destination, departure: datetime, load_lb: float):
    routes = routing.get_three_routes(
        (origin["lat"], origin["lon"]), (destination["lat"], destination["lon"]))
    if not routes:
        raise routing.RoutingError("No driving route found between those places")

    spacing = choose_spacing_miles(routes[0].distance_m / METERS_PER_MILE)
    route_checkpoints = [
        build_checkpoints(r.coords, r.cum_distance_m, r.cum_duration_s, spacing)
        for r in routes
    ]
    grid_points = _corridor_grid(routes)

    # One weather request for checkpoints and heatmap points together.
    checkpoint_points = [(cp.lat, cp.lon)
                         for cps in route_checkpoints for cp in cps]
    # Only ask for as many forecast days as the trip plus heatmap needs.
    # Open-Meteo weights each location, so a smaller request also keeps
    # us well inside the free tier rate limit.
    hours_needed = (departure.timestamp() + HEATMAP_HOURS * 3600
                    - datetime.now(timezone.utc).timestamp()) / 3600
    forecast_days = max(3, min(7, int(hours_needed // 24) + 2))
    forecasts = weather.fetch_hourly(
        checkpoint_points + grid_points, forecast_days=forecast_days)
    checkpoint_forecasts = forecasts[:len(checkpoint_points)]
    grid_forecasts = forecasts[len(checkpoint_points):]

    departure_unix = departure.timestamp()
    route_payloads = []
    cursor = 0
    for route, checkpoints in zip(routes, route_checkpoints):
        cp_payloads = []
        risks = []
        for cp in checkpoints:
            forecast = checkpoint_forecasts[cursor]
            cursor += 1
            eta_unix = departure_unix + cp.eta_offset_seconds
            conditions = weather.weather_at(forecast, eta_unix)
            if conditions is None:
                wind = rain = snow = 0.0
                risk = Risk.LOW
                note = "Outside forecast window"
            else:
                wind, rain, snow = conditions
                risk = checkpoint_risk(wind, rain, snow, load_lb)
                note = None
            risks.append(risk)
            cp_payloads.append({
                "mile": cp.mile,
                "lat": round(cp.lat, 5),
                "lon": round(cp.lon, 5),
                "eta": datetime.fromtimestamp(
                    eta_unix, tz=timezone.utc).isoformat(),
                "wind_mph": round(wind, 1),
                "rain_in_per_hr": round(rain, 3),
                "snow_in_per_hr": round(snow, 3),
                "risk": risk.label,
                "risk_score": int(risk),
                "note": note,
            })
        summary = summarize_route(route, checkpoints, risks)
        route_payloads.append({
            "via": route.via,
            "geometry": [[round(lon, 5), round(lat, 5)]
                         for lon, lat in route.coords],
            "checkpoints": cp_payloads,
            "summary": summary,
            "_rank": rank_key(summary),
        })

    order = sorted(range(len(route_payloads)),
                   key=lambda i: route_payloads[i]["_rank"])
    best_index = order[0]
    for i, payload in enumerate(route_payloads):
        payload["recommended"] = i == best_index
        payload["rank"] = order.index(i) + 1
        del payload["_rank"]
    route_payloads[best_index]["reason"] = recommendation_reason(
        route_payloads[best_index]["summary"],
        [p["summary"] for i, p in enumerate(route_payloads) if i != best_index])

    # Heatmap: risk score per grid point for departure hour + 0..48.
    # Prefetching all 49 hours here makes the slider instant client-side.
    base_unix = departure_unix - (departure_unix % 3600)
    heatmap_points = []
    for (lat, lon), forecast in zip(grid_points, grid_forecasts):
        scores = []
        winds = []
        for hour in range(HEATMAP_HOURS):
            conditions = weather.weather_at(forecast, base_unix + hour * 3600)
            if conditions is None:
                scores.append(0)
                winds.append(0.0)
            else:
                wind, rain, snow = conditions
                scores.append(int(checkpoint_risk(wind, rain, snow, load_lb)))
                winds.append(round(wind, 1))
        heatmap_points.append({"lat": lat, "lon": lon,
                               "scores": scores, "wind_mph": winds})

    return {
        "origin": origin,
        "destination": destination,
        "departure_time": departure.astimezone(timezone.utc).isoformat(),
        "load_lb": load_lb,
        "spacing_miles": spacing,
        "routes": route_payloads,
        "heatmap": {
            "base_time": datetime.fromtimestamp(
                base_unix, tz=timezone.utc).isoformat(),
            "hours": HEATMAP_HOURS,
            "points": heatmap_points,
        },
    }
