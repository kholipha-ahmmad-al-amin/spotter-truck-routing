"""JSON API views. Validation lives here, trip logic in planner.py."""
from datetime import datetime, timedelta, timezone

from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import planner, routing, weather


@api_view(["GET"])
def health(request):
    return Response({"status": "ok", "service": "truck-routing-api"})


@api_view(["GET"])
def geocode(request):
    query = (request.query_params.get("q") or "").strip()
    if len(query) < 2:
        return Response({"places": []})
    try:
        return Response({"places": weather.geocode(query)})
    except weather.WeatherError as exc:
        return Response({"error": str(exc)}, status=502)


def _valid_place(value):
    return (isinstance(value, dict)
            and isinstance(value.get("lat"), (int, float))
            and isinstance(value.get("lon"), (int, float))
            and -90 <= value["lat"] <= 90
            and -180 <= value["lon"] <= 180)


@api_view(["GET", "POST"])
def plan(request):
    # GET is the primary form: planning is a read-only computation, and
    # query parameters keep the request cacheable and simple to share.
    # POST with a JSON body is accepted too.
    if request.method == "GET":
        q = request.query_params
        try:
            data = {
                "origin": {"name": q.get("origin_name", "Origin"),
                           "lat": float(q["origin_lat"]),
                           "lon": float(q["origin_lon"])},
                "destination": {"name": q.get("destination_name", "Destination"),
                                "lat": float(q["destination_lat"]),
                                "lon": float(q["destination_lon"])},
                "departure_time": q.get("departure_time"),
                "load_lb": q.get("load_lb"),
            }
        except (KeyError, TypeError, ValueError):
            return Response(
                {"error": "Missing or invalid trip parameters."}, status=400)
    else:
        data = request.data
    origin, destination = data.get("origin"), data.get("destination")
    if not _valid_place(origin) or not _valid_place(destination):
        return Response(
            {"error": "Pick an origin and a destination from the suggestions."},
            status=400)
    try:
        load_lb = float(data.get("load_lb"))
    except (TypeError, ValueError):
        return Response({"error": "Load weight must be a number."}, status=400)
    if not 0 <= load_lb <= 200_000:
        return Response(
            {"error": "Load weight must be between 0 and 200,000 lb."},
            status=400)
    try:
        departure = datetime.fromisoformat(
            str(data.get("departure_time")).replace("Z", "+00:00"))
    except ValueError:
        return Response({"error": "Departure time is not valid."}, status=400)
    if departure.tzinfo is None:
        departure = departure.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    if departure < now - timedelta(hours=1):
        return Response(
            {"error": "Departure time is in the past. Pick a future time."},
            status=400)
    if departure > now + timedelta(days=3):
        return Response(
            {"error": "Forecasts cover the next 3 days. "
                      "Pick an earlier departure."},
            status=400)

    origin = {"name": str(origin.get("name", "Origin"))[:80],
              "lat": float(origin["lat"]), "lon": float(origin["lon"])}
    destination = {"name": str(destination.get("name", "Destination"))[:80],
                   "lat": float(destination["lat"]),
                   "lon": float(destination["lon"])}
    try:
        result = planner.plan_trip(origin, destination, departure, load_lb)
    except (routing.RoutingError, weather.WeatherError) as exc:
        return Response({"error": str(exc)}, status=502)
    return Response(result)

