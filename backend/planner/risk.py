"""Weather risk classification.

Implements the exact thresholds from the assessment brief. Each condition
(wind, rain, snow) is classified on its own, load rules can raise the wind
classification, and the checkpoint risk is the worst of the three.
"""
from enum import IntEnum


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return {
            Risk.LOW: "Low",
            Risk.MODERATE: "Moderate",
            Risk.HIGH: "High",
            Risk.SEVERE: "Severe",
            Risk.NO_TRAVEL: "No Travel",
        }[self]


def classify_wind(wind_mph: float) -> Risk:
    if wind_mph < 25:
        return Risk.LOW
    if wind_mph < 35:
        return Risk.MODERATE
    if wind_mph < 45:
        return Risk.HIGH
    if wind_mph < 55:
        return Risk.SEVERE
    return Risk.NO_TRAVEL


def classify_rain(rain_in_per_hr: float) -> Risk:
    if rain_in_per_hr < 0.10:
        return Risk.LOW
    if rain_in_per_hr <= 0.25:
        return Risk.MODERATE
    if rain_in_per_hr <= 0.50:
        return Risk.HIGH
    if rain_in_per_hr <= 1.00:
        return Risk.SEVERE
    return Risk.NO_TRAVEL


def classify_snow(snow_in_per_hr: float) -> Risk:
    if snow_in_per_hr < 0.5:
        return Risk.LOW
    if snow_in_per_hr <= 1.0:
        return Risk.MODERATE
    if snow_in_per_hr <= 2.0:
        return Risk.HIGH
    if snow_in_per_hr <= 3.0:
        return Risk.SEVERE
    return Risk.NO_TRAVEL


def apply_load_rules(wind_mph: float, load_lb: float, wind_risk: Risk) -> Risk:
    """Load rules from the brief, applied on top of the wind band.

    - 55 mph or more is No Travel for any load (already in the wind band).
    - 45 to 54 mph with a load over 30,000 lb is No Travel.
    - 35 to 44 mph with a load over 40,000 lb is Severe.
    """
    if wind_mph >= 55:
        return Risk.NO_TRAVEL
    if 45 <= wind_mph < 55 and load_lb > 30_000:
        return Risk.NO_TRAVEL
    if 35 <= wind_mph < 45 and load_lb > 40_000:
        return max(wind_risk, Risk.SEVERE)
    return wind_risk


def checkpoint_risk(wind_mph: float, rain_in_per_hr: float,
                    snow_in_per_hr: float, load_lb: float) -> Risk:
    wind = apply_load_rules(wind_mph, load_lb, classify_wind(wind_mph))
    return max(wind, classify_rain(rain_in_per_hr), classify_snow(snow_in_per_hr))
