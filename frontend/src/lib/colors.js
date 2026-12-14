// Categorical slots in fixed, validated order (see README: palette checked
// with a CVD validator). Colour follows the entity, never its rank, so a
// filtered-out settlement never repaints the others.
export const SERIES = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)"];

export function colorFor(key, allKeys) {
  const i = allKeys.indexOf(key);
  return SERIES[i >= 0 ? i % SERIES.length : 0];
}

// Sequential single-hue ramp (blue 100 -> 700) for the heatmap.
const LIGHT = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"];
const DARK = ["#16324f", "#173f6b", "#1b4f8a", "#1b64be", "#2b7ad8", "#519ced", "#9dc8f7"];

export function rampColor(t, dark) {
  const ramp = dark ? DARK : LIGHT;
  const x = Math.max(0, Math.min(1, t)) * (ramp.length - 1);
  return ramp[Math.round(x)];
}

export const rampStops = (dark) => (dark ? DARK : LIGHT);
