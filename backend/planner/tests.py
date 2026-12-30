"""Unit tests for the risk engine, checkpoints and ranking.

External APIs are mocked: these tests pin down the brief's rules, they do
not test OSRM or Open-Meteo.
"""
from datetime import datetime, timezone
from unittest.mock import patch

from django.test import SimpleTestCase

from . import planner
from .checkpoints import build_checkpoints, choose_spacing_miles
from .risk import Risk, checkpoint_risk, classify_rain, classify_snow, classify_wind
from .routing import Route


class WindBandTests(SimpleTestCase):
    def test_boundaries(self):
        cases = [
            (0, Risk.LOW), (24.9, Risk.LOW),
            (25, Risk.MODERATE), (34.9, Risk.MODERATE),
            (35, Risk.HIGH), (44.9, Risk.HIGH),
            (45, Risk.SEVERE), (54.9, Risk.SEVERE),
            (55, Risk.NO_TRAVEL), (80, Risk.NO_TRAVEL),
        ]
        for wind, expected in cases:
            with self.subTest(wind=wind):
                self.assertEqual(classify_wind(wind), expected)


class RainSnowBandTests(SimpleTestCase):
    def test_rain_boundaries(self):
        cases = [
            (0.0, Risk.LOW), (0.09, Risk.LOW),
            (0.10, Risk.MODERATE), (0.25, Risk.MODERATE),
            (0.26, Risk.HIGH), (0.50, Risk.HIGH),
            (0.51, Risk.SEVERE), (1.00, Risk.SEVERE),
            (1.01, Risk.NO_TRAVEL),
        ]
        for rain, expected in cases:
            with self.subTest(rain=rain):
                self.assertEqual(classify_rain(rain), expected)

    def test_snow_boundaries(self):
        cases = [
            (0.0, Risk.LOW), (0.49, Risk.LOW),
            (0.5, Risk.MODERATE), (1.0, Risk.MODERATE),
            (1.1, Risk.HIGH), (2.0, Risk.HIGH),
            (2.1, Risk.SEVERE), (3.0, Risk.SEVERE),
            (3.1, Risk.NO_TRAVEL),
        ]
        for snow, expected in cases:
            with self.subTest(snow=snow):
                self.assertEqual(classify_snow(snow), expected)


class LoadRuleTests(SimpleTestCase):
    def test_55_mph_no_travel_any_load(self):
        self.assertEqual(checkpoint_risk(55, 0, 0, 0), Risk.NO_TRAVEL)
        self.assertEqual(checkpoint_risk(60, 0, 0, 45_000), Risk.NO_TRAVEL)

    def test_45_to_54_heavy_load_no_travel(self):
        self.assertEqual(checkpoint_risk(45, 0, 0, 30_001), Risk.NO_TRAVEL)
        self.assertEqual(checkpoint_risk(54, 0, 0, 40_000), Risk.NO_TRAVEL)
        # Exactly 30,000 lb is not over the limit, stays Severe.
        self.assertEqual(checkpoint_risk(50, 0, 0, 30_000), Risk.SEVERE)

    def test_35_to_44_very_heavy_load_severe(self):
        self.assertEqual(checkpoint_risk(35, 0, 0, 40_001), Risk.SEVERE)
        self.assertEqual(checkpoint_risk(44, 0, 0, 45_000), Risk.SEVERE)
        self.assertEqual(checkpoint_risk(40, 0, 0, 40_000), Risk.HIGH)

    def test_worst_condition_wins(self):
        self.assertEqual(checkpoint_risk(10, 0.6, 0, 0), Risk.SEVERE)
        self.assertEqual(checkpoint_risk(10, 0, 3.5, 0), Risk.NO_TRAVEL)
        self.assertEqual(checkpoint_risk(30, 0.2, 0.7, 0), Risk.MODERATE)


class CheckpointTests(SimpleTestCase):
    def test_spacing_choice(self):
        self.assertEqual(choose_spacing_miles(120), 10)
        self.assertEqual(choose_spacing_miles(300), 10)
        self.assertEqual(choose_spacing_miles(301), 25)
        self.assertEqual(choose_spacing_miles(800), 25)
        self.assertEqual(choose_spacing_miles(801), 50)

    def test_marks_and_eta_interpolation(self):
        # Straight 100 mile route, first half slow (2h), second half fast
        # (1h). The 50 mile checkpoint must sit at the 2h mark, proving
        # ETA follows route speed, not a flat average.
        mile_m = 1609.344
        coords = [[0.0, 0.0], [1.0, 0.0], [2.0, 0.0]]
        cum_distance = [0.0, 50 * mile_m, 100 * mile_m]
        cum_duration = [0.0, 7200.0, 10800.0]
        cps = build_checkpoints(coords, cum_distance, cum_duration, 25)
        self.assertEqual([cp.mile for cp in cps],
                         [0.0, 25.0, 50.0, 75.0, 100.0])
        self.assertAlmostEqual(cps[2].eta_offset_seconds, 7200.0)
        self.assertAlmostEqual(cps[1].eta_offset_seconds, 3600.0)
        self.assertAlmostEqual(cps[3].eta_offset_seconds, 9000.0)
        self.assertAlmostEqual(cps[2].lon, 1.0)


def _summary(no_travel=0, severe=0, high=0, avg=0.5, minutes=300):
    return {"no_travel_miles": no_travel, "severe_miles": severe,
            "high_miles": high, "average_risk": avg,
            "duration_minutes": minutes}


class RankingTests(SimpleTestCase):
    def test_no_travel_ranks_first(self):
        safe_slow = _summary(severe=50, minutes=600)
        no_travel_fast = _summary(no_travel=10, minutes=200)
        self.assertLess(planner.rank_key(safe_slow),
                        planner.rank_key(no_travel_fast))

    def test_brief_order(self):
        # Severe, then High, then average risk, then time.
        a = _summary(severe=10, high=90, avg=2.0, minutes=900)
        b = _summary(severe=20, high=0, avg=0.1, minutes=100)
        self.assertLess(planner.rank_key(a), planner.rank_key(b))
        c = _summary(severe=10, high=10, avg=2.0, minutes=900)
        self.assertLess(planner.rank_key(c), planner.rank_key(a))
        d = _summary(severe=10, high=10, avg=1.0, minutes=900)
        self.assertLess(planner.rank_key(d), planner.rank_key(c))
        e = _summary(severe=10, high=10, avg=1.0, minutes=100)
        self.assertLess(planner.rank_key(e), planner.rank_key(d))


class PlanTripMockedTests(SimpleTestCase):
    def test_plan_with_mocked_apis(self):
        mile_m = 1609.344
        coords = [[-96.8, 32.78], [-96.0, 32.0], [-95.37, 29.76]]
        route = Route(coords=coords,
                      cum_distance_m=[0.0, 100 * mile_m, 240 * mile_m],
                      cum_duration_s=[0.0, 5400.0, 12600.0],
                      distance_m=240 * mile_m, duration_s=12600.0,
                      via="alternative")
        departure = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
        start = int(departure.timestamp()) - 3600
        fake_forecast = {
            "times": [start + h * 3600 for h in range(96)],
            "wind_mph": [50.0] * 96,   # Severe wind, No Travel over 30k lb
            "rain_in": [0.0] * 96,
            "snow_in": [0.0] * 96,
        }
        with patch.object(planner.routing, "get_three_routes",
                          return_value=[route]), \
             patch.object(planner.weather, "fetch_hourly",
                          side_effect=lambda points, forecast_days=4: [fake_forecast] * len(points)):
            result = planner.plan_trip(
                {"name": "Dallas", "lat": 32.78, "lon": -96.8},
                {"name": "Houston", "lat": 29.76, "lon": -95.37},
                departure, load_lb=35_000)
        self.assertEqual(result["spacing_miles"], 10)
        only = result["routes"][0]
        self.assertTrue(only["recommended"])
        self.assertEqual(only["checkpoints"][0]["risk"], "No Travel")
        self.assertGreater(only["summary"]["no_travel_miles"], 200)
        self.assertEqual(result["heatmap"]["hours"], 49)
        self.assertTrue(result["heatmap"]["points"])
        self.assertEqual(len(result["heatmap"]["points"][0]["scores"]), 49)
