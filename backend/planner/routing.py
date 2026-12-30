"""Routing via the public OSRM demo server (OpenStreetMap data).

OSRM can return alternative routes, but it does not guarantee any. When
fewer than three distinct routes come back, we ask OSRM for routes through
detour waypoints offset to either side of the direct line. Those are real
road routes, just biased through a different corridor, which is exactly
what a driver comparing options wants to see.
"""
import math
from dataclasses import dataclass

import requests

OSRM_BASE = "https://router.project-osrm.org/route/v1/driving"
USER_AGENT = "spotter-truck-routing-assessment/1.0"


class RoutingError(Exception):
    pass


@dataclass
class Route:
    coords: list          # [[lon, lat], ...] full geometry
    cum_distance_m: list  # cumulative meters at each geometry point
    cum_duration_s: list  # cumulative seconds at each geometry point
    distance_m: float
    duration_s: float
    via: str              # "alternative" or "detour", shown in the UI


def _parse_route(raw: dict, via: str) -> Route:
    coords = raw["geometry"]["coordinates"]
    # Annotations give per-segment distance/duration between geometry
    # points. Cumulative sums let us interpolate any mile mark later.
    cum_distance = [0.0]
    cum_duration = [0.0]
    for leg in raw["legs"]:
        ann = leg["annotation"]
        for d, t in zip(ann["distance"], ann["duration"]):
            cum_distance.append(cum_distance[-1] + d)
            cum_duration.append(cum_duration[-1] + t)
    # Annotation arrays can be one short of the geometry on some routes;
    # pad with the route totals so indexes always line up.
    while len(cum_distance) < len(coords):
        cum_distance.append(raw["distance"])
        cum_duration.append(raw["duration"])
    return Route(coords=coords, cum_distance_m=cum_distance,
                 cum_duration_s=cum_duration, distance_m=raw["distance"],
                 duration_s=raw["duration"], via=via)


def _osrm(points, alternatives: int) -> list[dict]:
    path = ";".join(f"{lon},{lat}" for lat, lon in points)
    resp = requests.get(
        f"{OSRM_BASE}/{path}",
        params={
            "alternatives": alternatives,
            "overview": "full",
            "geometries": "geojson",
            "annotations": "true",
        },
        headers={"User-Agent": USER_AGENT},
        timeout=20,
    )
    if resp.status_code != 200:
        raise RoutingError(f"Routing service returned {resp.status_code}")
    data = resp.json()
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RoutingError("No driving route found between those places")
    return data["routes"]


def _is_distinct(route: Route, existing: list[Route]) -> bool:
    """Two routes count as the same when distance and midpoint match."""
    mid = route.coords[len(route.coords) // 2]
    for other in existing:
        other_mid = other.coords[len(other.coords) // 2]
        same_distance = abs(route.distance_m - other.distance_m) < 1000
        same_mid = (abs(mid[0] - other_mid[0]) < 0.05
                    and abs(mid[1] - other_mid[1]) < 0.05)
        if same_distance and same_mid:
            return False
    return True


def _detour_waypoints(origin, destination):
    """Points offset perpendicular to the direct line, both sides."""
    (lat1, lon1), (lat2, lon2) = origin, destination
    dlat, dlon = lat2 - lat1, lon2 - lon1
    length = math.hypot(dlat, dlon)
    if length == 0:
        return []
    # Perpendicular unit vector in lat/lon space. Rough at high latitudes,
    # but this only biases the corridor, OSRM snaps to real roads.
    plat, plon = -dlon / length, dlat / length
    waypoints = []
    for frac in (0.5, 0.35, 0.65):
        for scale in (0.18, -0.18, 0.32, -0.32):
            offset = length * scale
            waypoints.append((
                lat1 + dlat * frac + plat * offset,
                lon1 + dlon * frac + plon * offset,
            ))
    return waypoints


def get_three_routes(origin, destination) -> list[Route]:
    """origin/destination are (lat, lon). Returns up to 3 distinct routes."""
    routes: list[Route] = []
    for raw in _osrm([origin, destination], alternatives=3):
        route = _parse_route(raw, via="alternative")
        if _is_distinct(route, routes):
            routes.append(route)
        if len(routes) == 3:
            return routes

    for waypoint in _detour_waypoints(origin, destination):
        if len(routes) == 3:
            break
        try:
            raw = _osrm([origin, waypoint, destination], alternatives=0)[0]
        except RoutingError:
            continue
        route = _parse_route(raw, via="detour")
        # Skip detours that are absurdly longer than the direct route.
        if routes and route.distance_m > routes[0].distance_m * 1.6:
            continue
        if _is_distinct(route, routes):
            routes.append(route)
    return routes
