import { useCallback, useEffect, useRef, useState } from "react";
import MapView from "./components/MapView";
import PlaceInput from "./components/PlaceInput";
import RouteCards from "./components/RouteCards";
import { planTrip } from "./lib/api";
import type { Place, PlanResult } from "./lib/types";

const PRESETS: { label: string; origin: Place; destination: Place }[] = [
  {
    label: "Dallas to Houston",
    origin: { name: "Dallas, Texas", lat: 32.7767, lon: -96.797 },
    destination: { name: "Houston, Texas", lat: 29.7604, lon: -95.3698 },
  },
  {
    label: "Chicago to Denver",
    origin: { name: "Chicago, Illinois", lat: 41.8781, lon: -87.6298 },
    destination: { name: "Denver, Colorado", lat: 39.7392, lon: -104.9903 },
  },
  {
    label: "Seattle to Portland",
    origin: { name: "Seattle, Washington", lat: 47.6062, lon: -122.3321 },
    destination: { name: "Portland, Oregon", lat: 45.5152, lon: -122.6784 },
  },
];

function defaultDeparture(): string {
  const d = new Date(Date.now() + 2 * 3600 * 1000);
  d.setMinutes(0, 0, 0);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:00`;
}

export default function App() {
  const [origin, setOrigin] = useState<Place | null>(PRESETS[0].origin);
  const [destination, setDestination] = useState<Place | null>(PRESETS[0].destination);
  const [departure, setDeparture] = useState(defaultDeparture);
  const [loadLb, setLoadLb] = useState(35000);
  const [plan, setPlan] = useState<PlanResult | null>(null);
  const [selected, setSelected] = useState(0);
  const [heatmapHour, setHeatmapHour] = useState(0);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [playing, setPlaying] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const requestId = useRef(0);

  const run = useCallback(
    async (o: Place | null, d: Place | null, dep: string, load: number) => {
      if (!o || !d) {
        setError("Pick an origin and a destination from the suggestions.");
        return;
      }
      const id = ++requestId.current;
      setLoading(true);
      setError(null);
      try {
        const result = await planTrip(o, d, new Date(dep).toISOString(), load);
        if (id !== requestId.current) return;
        setPlan(result);
        setSelected(Math.max(0, result.routes.findIndex((r) => r.recommended)));
        setHeatmapHour(0);
      } catch (err) {
        if (id !== requestId.current) return;
        setError(err instanceof Error ? err.message : "Something went wrong.");
      } finally {
        if (id === requestId.current) setLoading(false);
      }
    },
    [],
  );

  // Load the Dallas to Houston example immediately so the first screen
  // already shows routes, checkpoints and the heatmap.
  useEffect(() => {
    void run(PRESETS[0].origin, PRESETS[0].destination, defaultDeparture(), 35000);
  }, [run]);

  useEffect(() => {
    if (!playing) return;
    const timer = window.setInterval(
      () => setHeatmapHour((h) => (h + 1) % 49),
      450,
    );
    return () => window.clearInterval(timer);
  }, [playing]);

  const heatmapTime = plan
    ? new Date(new Date(plan.heatmap.base_time).getTime() + heatmapHour * 3600 * 1000)
    : null;

  return (
    <div className="layout">
      <aside className="panel">
        <header>
          <h1>Weather-Aware Truck Routing</h1>
          <p>
            Three route options scored by the weather your truck will
            actually meet, checkpoint by checkpoint.
          </p>
        </header>

        <div className="presets">
          {PRESETS.map((preset) => (
            <button
              key={preset.label}
              type="button"
              onClick={() => {
                setOrigin(preset.origin);
                setDestination(preset.destination);
                void run(preset.origin, preset.destination, departure, loadLb);
              }}
            >
              {preset.label}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void run(origin, destination, departure, loadLb);
          }}
        >
          <PlaceInput label="Origin" value={origin} onChange={setOrigin} />
          <PlaceInput label="Destination" value={destination} onChange={setDestination} />
          <label className="field">
            <span>Departure date and time</span>
            <input
              type="datetime-local"
              value={departure}
              onChange={(e) => setDeparture(e.target.value)}
              required
            />
          </label>
          <label className="field">
            <span>Load weight (lb)</span>
            <input
              type="number"
              min={0}
              max={200000}
              step={500}
              value={loadLb}
              onChange={(e) => setLoadLb(Number(e.target.value))}
              required
            />
            <small>Over 30,000 lb and 40,000 lb the wind rules get stricter.</small>
          </label>
          <button className="primary" type="submit" disabled={loading}>
            {loading ? "Checking routes and weather..." : "Compare routes"}
          </button>
        </form>

        {error && <div className="error" role="alert">{error}</div>}

        {plan && (
          <>
            <p className="meta">
              Weather sampled every {plan.spacing_miles} miles at each
              checkpoint ETA. Click a checkpoint on the map for details.
            </p>
            <RouteCards routes={plan.routes} selected={selected} onSelect={setSelected} />
          </>
        )}

        <footer>
          Routing by OSRM and OpenStreetMap. Weather by Open-Meteo.
          Risk rules follow the assessment brief exactly.
        </footer>
      </aside>

      <main className="map-wrap">
        <MapView
          plan={plan}
          selected={selected}
          heatmapHour={heatmapHour}
          showHeatmap={showHeatmap}
        />
        {loading && <div className="map-loading">Loading routes and forecast...</div>}
        <div className="legend">
          <strong>Checkpoint risk</strong>
          <span><i style={{ background: "#2e9e5b" }} />Low</span>
          <span><i style={{ background: "#e3b505" }} />Moderate</span>
          <span><i style={{ background: "#e07b24" }} />High</span>
          <span><i style={{ background: "#d63a2f" }} />Severe</span>
          <span><i style={{ background: "#7a1020" }} />No Travel</span>
        </div>
        {plan && (
          <div className="slider-box">
            <div className="slider-head">
              <strong>Corridor weather heatmap</strong>
              <label className="toggle">
                <input
                  type="checkbox"
                  checked={showHeatmap}
                  onChange={(e) => setShowHeatmap(e.target.checked)}
                />
                Show
              </label>
              <button type="button" onClick={() => setPlaying((p) => !p)}>
                {playing ? "Pause" : "Play"}
              </button>
            </div>
            <input
              type="range"
              min={0}
              max={48}
              step={1}
              value={heatmapHour}
              onChange={(e) => setHeatmapHour(Number(e.target.value))}
              aria-label="Forecast hour offset"
            />
            <div className="slider-labels">
              <span>Departure</span>
              <span>
                +{heatmapHour} h
                {heatmapTime
                  ? ` | ${heatmapTime.toLocaleString([], {
                      weekday: "short", hour: "numeric", minute: "2-digit",
                    })}`
                  : ""}
              </span>
              <span>+48 h</span>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
