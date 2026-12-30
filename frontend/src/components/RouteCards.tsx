import { RISK_COLORS, ROUTE_COLORS, type RouteOption } from "../lib/types";

interface Props {
  routes: RouteOption[];
  selected: number;
  onSelect: (index: number) => void;
}

function formatDuration(minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return h > 0 ? `${h} h ${m} min` : `${m} min`;
}

function riskBar(route: RouteOption) {
  const s = route.summary;
  const parts = [
    { miles: s.low_miles, color: RISK_COLORS[0], label: "Low" },
    { miles: s.moderate_miles, color: RISK_COLORS[1], label: "Moderate" },
    { miles: s.high_miles, color: RISK_COLORS[2], label: "High" },
    { miles: s.severe_miles, color: RISK_COLORS[3], label: "Severe" },
    { miles: s.no_travel_miles, color: RISK_COLORS[4], label: "No Travel" },
  ].filter((p) => p.miles > 0);
  return (
    <div className="risk-bar" title={parts.map((p) => `${p.label}: ${p.miles} mi`).join(", ")}>
      {parts.map((p) => (
        <span
          key={p.label}
          style={{ width: `${(p.miles / s.distance_miles) * 100}%`, background: p.color }}
        />
      ))}
    </div>
  );
}

export default function RouteCards({ routes, selected, onSelect }: Props) {
  const ordered = routes
    .map((route, index) => ({ route, index }))
    .sort((a, b) => a.route.rank - b.route.rank);
  return (
    <div className="route-cards">
      {ordered.map(({ route, index }) => {
        const s = route.summary;
        return (
          <button
            key={index}
            type="button"
            className={`route-card${index === selected ? " selected" : ""}`}
            onClick={() => onSelect(index)}
          >
            <div className="route-card-head">
              <span className="route-dot" style={{ background: ROUTE_COLORS[index] }} />
              <strong>Route {route.rank}</strong>
              {route.recommended && <span className="badge">Recommended</span>}
              <span className="route-via">{route.via === "detour" ? "detour corridor" : "main corridor"}</span>
            </div>
            {route.recommended && route.reason && (
              <p className="route-reason">{route.reason}</p>
            )}
            <div className="route-stats">
              <span>{s.distance_miles} mi</span>
              <span>{formatDuration(s.duration_minutes)}</span>
              <span>avg risk {s.average_risk.toFixed(2)}</span>
            </div>
            {riskBar(route)}
            <div className="route-risk-miles">
              <span>No Travel {s.no_travel_miles} mi</span>
              <span>Severe {s.severe_miles} mi</span>
              <span>High {s.high_miles} mi</span>
            </div>
          </button>
        );
      })}
    </div>
  );
}
