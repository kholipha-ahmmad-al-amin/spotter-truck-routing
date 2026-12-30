import { useEffect, useRef, useState } from "react";
import { geocode } from "../lib/api";
import type { Place } from "../lib/types";

interface Props {
  label: string;
  value: Place | null;
  onChange: (place: Place | null) => void;
}

/** Place search with debounced suggestions from the backend geocoder. */
export default function PlaceInput({ label, value, onChange }: Props) {
  const [text, setText] = useState(value?.name ?? "");
  const [suggestions, setSuggestions] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => {
    setText(value?.name ?? "");
  }, [value]);

  function handleType(next: string) {
    setText(next);
    onChange(null);
    window.clearTimeout(timer.current);
    if (next.trim().length < 2) {
      setSuggestions([]);
      return;
    }
    timer.current = window.setTimeout(async () => {
      const places = await geocode(next.trim());
      setSuggestions(places);
      setOpen(true);
    }, 300);
  }

  return (
    <label className="field">
      <span>{label}</span>
      <input
        value={text}
        placeholder="Start typing a city"
        onChange={(e) => handleType(e.target.value)}
        onFocus={() => suggestions.length > 0 && setOpen(true)}
        onBlur={() => window.setTimeout(() => setOpen(false), 150)}
        autoComplete="off"
      />
      {open && suggestions.length > 0 && (
        <ul className="suggestions">
          {suggestions.map((place) => (
            <li key={`${place.name}-${place.lat}-${place.lon}`}>
              <button
                type="button"
                onMouseDown={(e) => {
                  e.preventDefault();
                  onChange(place);
                  setText(place.name);
                  setOpen(false);
                }}
              >
                {place.name}
              </button>
            </li>
          ))}
        </ul>
      )}
    </label>
  );
}
