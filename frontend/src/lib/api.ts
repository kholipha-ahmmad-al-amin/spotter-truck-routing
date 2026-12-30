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
  const resp = await fetch("/api/plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      origin,
      destination,
      departure_time: departureIso,
      load_lb: loadLb,
    }),
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.error ?? "Something went wrong. Please try again.");
  }
  return data as PlanResult;
}
