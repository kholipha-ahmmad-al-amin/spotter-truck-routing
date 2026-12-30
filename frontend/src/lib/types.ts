export interface Place {
  name: string;
  lat: number;
  lon: number;
}

export interface Checkpoint {
  mile: number;
  lat: number;
  lon: number;
  eta: string;
  wind_mph: number;
  rain_in_per_hr: number;
  snow_in_per_hr: number;
  risk: string;
  risk_score: number;
  note: string | null;
}

export interface RouteSummary {
  distance_miles: number;
  duration_minutes: number;
  no_travel_miles: number;
  severe_miles: number;
  high_miles: number;
  moderate_miles: number;
  low_miles: number;
  average_risk: number;
}

export interface RouteOption {
  via: string;
  geometry: [number, number][];
  checkpoints: Checkpoint[];
  summary: RouteSummary;
  recommended: boolean;
  rank: number;
  reason?: string;
}

export interface HeatmapPoint {
  lat: number;
  lon: number;
  scores: number[];
  wind_mph: number[];
}

export interface PlanResult {
  origin: Place;
  destination: Place;
  departure_time: string;
  load_lb: number;
  spacing_miles: number;
  routes: RouteOption[];
  heatmap: { base_time: string; hours: number; points: HeatmapPoint[] };
}

export const RISK_COLORS = ["#2e9e5b", "#e3b505", "#e07b24", "#d63a2f", "#7a1020"];
export const ROUTE_COLORS = ["#1668c4", "#8b46c7", "#0e9594"];
