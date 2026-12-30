"""Hourly weather from Open-Meteo (free, no API key).

One batched request covers every checkpoint and heatmap point: Open-Meteo
accepts comma separated latitude/longitude lists and returns one forecast
object per location. Units are requested in mph and inches so values feed
the risk thresholds directly with no conversion mistakes.
"""
import requests

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
USER_AGENT = "spotter-truck-routing-assessment/1.0"


class WeatherError(Exception):
    pass


def fetch_hourly(points, forecast_days: int = 4):
    """points: [(lat, lon), ...]. Returns a list, one dict per point:

    {"times": [unix, ...], "wind_mph": [...], "rain_in": [...],
     "snow_in": [...]}
    """
    if not points:
        return []
    resp = requests.get(
        FORECAST_URL,
        params={
            "latitude": ",".join(f"{lat:.4f}" for lat, _ in points),
            "longitude": ",".join(f"{lon:.4f}" for _, lon in points),
            "hourly": "wind_speed_10m,rain,snowfall",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "UTC",
            "timeformat": "unixtime",
            "forecast_days": forecast_days,
        },
        headers={"User-Agent": USER_AGENT},
        timeout=20,
    )
    if resp.status_code != 200:
        raise WeatherError(f"Weather service returned {resp.status_code}")
    data = resp.json()
    if isinstance(data, dict):  # single location comes back unwrapped
        data = [data]
    result = []
    for entry in data:
        hourly = entry["hourly"]
        result.append({
            "times": hourly["time"],
            "wind_mph": hourly["wind_speed_10m"],
            "rain_in": hourly["rain"],
            "snow_in": hourly["snowfall"],
        })
    return result


def weather_at(forecast: dict, unix_time: float):
    """Weather for the forecast hour containing unix_time.

    Returns (wind_mph, rain_in, snow_in), or None when the time falls
    outside the forecast window.
    """
    times = forecast["times"]
    if not times or unix_time < times[0] or unix_time >= times[-1] + 3600:
        return None
    index = int((unix_time - times[0]) // 3600)
    index = min(index, len(times) - 1)

    def value(key):
        v = forecast[key][index]
        return 0.0 if v is None else float(v)

    return value("wind_mph"), value("rain_in"), value("snow_in")


def geocode(query: str, count: int = 6):
    resp = requests.get(
        GEOCODE_URL,
        params={"name": query, "count": count, "language": "en",
                "format": "json"},
        headers={"User-Agent": USER_AGENT},
        timeout=15,
    )
    if resp.status_code != 200:
        raise WeatherError(f"Geocoding service returned {resp.status_code}")
    places = []
    for item in resp.json().get("results", []):
        label = item["name"]
        region = item.get("admin1") or item.get("country")
        if region and region != item["name"]:
            label = f"{item['name']}, {region}"
        if item.get("country_code") == "US" and item.get("admin1"):
            label = f"{item['name']}, {item['admin1']}"
        places.append({"name": label, "lat": item["latitude"],
                       "lon": item["longitude"]})
    return places
