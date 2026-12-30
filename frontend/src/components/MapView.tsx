import { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { RISK_COLORS, ROUTE_COLORS, type PlanResult } from "../lib/types";

interface Props {
  plan: PlanResult | null;
  selected: number;
  heatmapHour: number;
  showHeatmap: boolean;
}

const EMPTY: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };

function heatmapData(plan: PlanResult, hour: number): GeoJSON.FeatureCollection {
  return {
    type: "FeatureCollection",
    features: plan.heatmap.points.map((p) => ({
      type: "Feature" as const,
      geometry: { type: "Point" as const, coordinates: [p.lon, p.lat] },
      // Small floor weight so calm corridors still tint faintly green.
      properties: { weight: 0.12 + (p.scores[hour] ?? 0) / 4 },
    })),
  };
}

export default function MapView({ plan, selected, heatmapHour, showHeatmap }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const readyRef = useRef(false);
  const planRef = useRef<PlanResult | null>(null);
  planRef.current = plan;

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: "https://tiles.openfreemap.org/styles/liberty",
      center: [-96.1, 31.3],
      zoom: 6,
    });
    map.addControl(new maplibregl.NavigationControl(), "top-right");
    mapRef.current = map;

    map.on("load", () => {
      map.addSource("heatmap", { type: "geojson", data: EMPTY });
      map.addLayer({
        id: "heatmap-layer",
        type: "heatmap",
        source: "heatmap",
        paint: {
          "heatmap-weight": ["get", "weight"],
          "heatmap-intensity": 1.1,
          "heatmap-radius": 55,
          "heatmap-opacity": 0.55,
          "heatmap-color": [
            "interpolate", ["linear"], ["heatmap-density"],
            0, "rgba(46,158,91,0)",
            0.25, "rgba(46,158,91,0.45)",
            0.45, "rgba(227,181,5,0.55)",
            0.65, "rgba(224,123,36,0.65)",
            0.85, "rgba(214,58,47,0.75)",
            1, "rgba(122,16,32,0.85)",
          ],
        },
      });
      map.addSource("routes", { type: "geojson", data: EMPTY });
      map.addLayer({
        id: "routes-casing",
        type: "line",
        source: "routes",
        paint: { "line-color": "#ffffff", "line-width": 7, "line-opacity": 0.8 },
        layout: { "line-cap": "round", "line-join": "round" },
      });
      map.addLayer({
        id: "routes-line",
        type: "line",
        source: "routes",
        paint: {
          "line-color": ["get", "color"],
          "line-width": ["case", ["get", "selected"], 5.5, 3.5],
          "line-opacity": ["case", ["get", "selected"], 1, 0.75],
        },
        layout: { "line-cap": "round", "line-join": "round" },
      });
      map.addSource("checkpoints", { type: "geojson", data: EMPTY });
      map.addLayer({
        id: "checkpoints-layer",
        type: "circle",
        source: "checkpoints",
        paint: {
          "circle-radius": ["case", ["get", "selected"], 6, 4],
          "circle-color": ["get", "color"],
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 1.6,
        },
      });
      map.addSource("endpoints", { type: "geojson", data: EMPTY });
      map.addLayer({
        id: "endpoints-layer",
        type: "circle",
        source: "endpoints",
        paint: {
          "circle-radius": 8,
          "circle-color": "#12314e",
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 2.5,
        },
      });

      map.on("click", "checkpoints-layer", (event) => {
        const feature = event.features?.[0];
        if (!feature) return;
        const p = feature.properties as Record<string, string>;
        const eta = new Date(p.eta).toLocaleString([], {
          weekday: "short", hour: "numeric", minute: "2-digit",
          month: "short", day: "numeric",
        });
        new maplibregl.Popup({ offset: 10 })
          .setLngLat((feature.geometry as GeoJSON.Point).coordinates as [number, number])
          .setHTML(
            `<strong>Mile ${p.mile} | ${p.risk}</strong><br/>` +
            `ETA ${eta}<br/>Wind ${p.wind} mph<br/>` +
            `Rain ${p.rain} in/hr<br/>Snow ${p.snow} in/hr`,
          )
          .addTo(map);
      });
      map.on("mouseenter", "checkpoints-layer", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "checkpoints-layer", () => {
        map.getCanvas().style.cursor = "";
      });
      readyRef.current = true;
      if (planRef.current) drawPlan(map, planRef.current, 0);
    });

    return () => {
      map.remove();
      mapRef.current = null;
      readyRef.current = false;
    };
  }, []);

  function drawPlan(map: maplibregl.Map, current: PlanResult, sel: number) {
    const routesSource = map.getSource("routes") as maplibregl.GeoJSONSource;
    routesSource.setData({
      type: "FeatureCollection",
      features: current.routes.map((route, i) => ({
        type: "Feature" as const,
        geometry: { type: "LineString" as const, coordinates: route.geometry },
        properties: { color: ROUTE_COLORS[i], selected: i === sel },
      })),
    });
    const cpSource = map.getSource("checkpoints") as maplibregl.GeoJSONSource;
    cpSource.setData({
      type: "FeatureCollection",
      features: current.routes.flatMap((route, i) =>
        route.checkpoints.map((cp) => ({
          type: "Feature" as const,
          geometry: { type: "Point" as const, coordinates: [cp.lon, cp.lat] },
          properties: {
            color: RISK_COLORS[cp.risk_score],
            selected: i === sel,
            mile: cp.mile,
            risk: cp.risk,
            eta: cp.eta,
            wind: cp.wind_mph,
            rain: cp.rain_in_per_hr,
            snow: cp.snow_in_per_hr,
          },
        })),
      ),
    });
    const epSource = map.getSource("endpoints") as maplibregl.GeoJSONSource;
    epSource.setData({
      type: "FeatureCollection",
      features: [current.origin, current.destination].map((place) => ({
        type: "Feature" as const,
        geometry: { type: "Point" as const, coordinates: [place.lon, place.lat] },
        properties: {},
      })),
    });
    const bounds = new maplibregl.LngLatBounds();
    current.routes.forEach((route) =>
      route.geometry.forEach((coord) => bounds.extend(coord as [number, number])),
    );
    map.fitBounds(bounds, {
      padding: { top: 48, bottom: 150, left: 48, right: 48 },
      duration: 700,
    });
  }

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !readyRef.current || !plan) return;
    drawPlan(map, plan, selected);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [plan]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !readyRef.current || !plan) return;
    // Selection change only restyles lines, no camera move.
    const routesSource = map.getSource("routes") as maplibregl.GeoJSONSource;
    routesSource.setData({
      type: "FeatureCollection",
      features: plan.routes.map((route, i) => ({
        type: "Feature" as const,
        geometry: { type: "LineString" as const, coordinates: route.geometry },
        properties: { color: ROUTE_COLORS[i], selected: i === selected },
      })),
    });
  }, [selected, plan]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !readyRef.current || !plan) return;
    const source = map.getSource("heatmap") as maplibregl.GeoJSONSource;
    source.setData(showHeatmap ? heatmapData(plan, heatmapHour) : EMPTY);
  }, [plan, heatmapHour, showHeatmap]);

  return <div ref={containerRef} className="map" aria-label="Route map" />;
}
