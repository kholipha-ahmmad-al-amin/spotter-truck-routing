"""Checkpoint sampling along a route.

A route geometry comes with cumulative distance and duration at every
geometry point (from OSRM annotations). Checkpoints sit at fixed mile
marks; position and ETA offset are linearly interpolated between the two
geometry points that bracket each mark, so the ETA reflects how fast the
truck actually covers that part of the route, not a flat average speed.
"""
from dataclasses import dataclass

METERS_PER_MILE = 1609.344


@dataclass
class Checkpoint:
    mile: float
    lat: float
    lon: float
    eta_offset_seconds: float


def choose_spacing_miles(distance_miles: float) -> float:
    """Adaptive spacing from the brief: 10 / 25 / 50 miles by trip length."""
    if distance_miles <= 300:
        return 10.0
    if distance_miles <= 800:
        return 25.0
    return 50.0


def _interpolate(coords, cum_distance_m, cum_duration_s, target_m):
    """Position and duration offset at target_m meters along the route."""
    if target_m <= 0:
        lon, lat = coords[0]
        return lat, lon, 0.0
    if target_m >= cum_distance_m[-1]:
        lon, lat = coords[-1]
        return lat, lon, cum_duration_s[-1]
    # Binary search for the segment containing target_m.
    lo, hi = 0, len(cum_distance_m) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if cum_distance_m[mid] <= target_m:
            lo = mid
        else:
            hi = mid
    seg_m = cum_distance_m[hi] - cum_distance_m[lo]
    frac = 0.0 if seg_m == 0 else (target_m - cum_distance_m[lo]) / seg_m
    lon = coords[lo][0] + (coords[hi][0] - coords[lo][0]) * frac
    lat = coords[lo][1] + (coords[hi][1] - coords[lo][1]) * frac
    offset = cum_duration_s[lo] + (cum_duration_s[hi] - cum_duration_s[lo]) * frac
    return lat, lon, offset


def build_checkpoints(coords, cum_distance_m, cum_duration_s,
                      spacing_miles: float) -> list[Checkpoint]:
    """Checkpoints at 0, spacing, 2*spacing, ... and the destination."""
    total_miles = cum_distance_m[-1] / METERS_PER_MILE
    marks = []
    mile = 0.0
    while mile < total_miles:
        marks.append(mile)
        mile += spacing_miles
    marks.append(total_miles)

    checkpoints = []
    for mark in marks:
        lat, lon, offset = _interpolate(
            coords, cum_distance_m, cum_duration_s, mark * METERS_PER_MILE)
        checkpoints.append(Checkpoint(
            mile=round(mark, 1), lat=lat, lon=lon, eta_offset_seconds=offset))
    return checkpoints
