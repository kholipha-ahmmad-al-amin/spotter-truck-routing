import type { Place, PlanResult } from "./types";

export async function geocode(query: string): Promise<Place[]> {
  const resp = await fetch(`/api/geocode?q=${encodeURIComponent(query)}`);
  if (!resp.ok) return [];
  const data = await resp.json();
  return data.places ?? [];
}

export async function planTrip(
  origin: Place,
  destination: Place,
  departureIso: string,
  loadLb: number,
): Promise<PlanResult> {
  const params = new URLSearchParams({
    origin_name: origin.name,
    origin_lat: String(origin.lat),
    origin_lon: String(origin.lon),
    destination_name: destination.name,
    destination_lat: String(destination.lat),
    destination_lon: String(destination.lon),
    departure_time: departureIso,
    load_lb: String(loadLb),
  });
  const resp = await fetch(`/api/plan?${params.toString()}`);
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.error ?? "Something went wrong. Please try again.");
  }
  return data as PlanResult;
}
