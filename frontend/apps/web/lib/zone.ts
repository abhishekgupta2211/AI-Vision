// Zone geometry for AI detection. A zone is a polygon of 3..32 points; each point is [x, y] as fractions of the coded
// video frame (origin top-left), rounded to 5 decimals, and the polygon covers at least 0.05 % of the frame. The
// backend applies the same rules (api/events.py AiConfigIn); these mirror them so the form can explain a problem
// before saving.

import type { ZonePoint } from "./types";

export const ZONE_MIN_POINTS = 3;
export const ZONE_MAX_POINTS = 32;
export const ZONE_MIN_AREA = 0.0005;

export function clamp01(value: number): number {
  if (!Number.isFinite(value)) return 0;
  return Math.min(1, Math.max(0, value));
}

/** Clamped to 0..1 and rounded to 5 decimals, as the backend stores it. */
export function toCoord(value: number): number {
  return Math.round(clamp01(value) * 100000) / 100000;
}

export function polygonArea(points: readonly ZonePoint[]): number {
  let a = 0;
  for (let i = 0; i < points.length; i++) {
    const [x1, y1] = points[i];
    const [x2, y2] = points[(i + 1) % points.length];
    a += x1 * y2 - x2 * y1;
  }
  return Math.abs(a) / 2;
}

type Grid = readonly [number, number];

function orient(p: Grid, q: Grid, r: Grid): number {
  return Math.sign((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]));
}

function within(p: Grid, q: Grid, r: Grid): boolean {
  return (
    Math.min(p[0], q[0]) <= r[0] &&
    r[0] <= Math.max(p[0], q[0]) &&
    Math.min(p[1], q[1]) <= r[1] &&
    r[1] <= Math.max(p[1], q[1])
  );
}

function segmentsTouch(a: Grid, b: Grid, c: Grid, d: Grid): boolean {
  const d1 = orient(c, d, a);
  const d2 = orient(c, d, b);
  const d3 = orient(a, b, c);
  const d4 = orient(a, b, d);
  if (d1 * d2 < 0 && d3 * d4 < 0) return true;
  return (
    (d1 === 0 && within(c, d, a)) ||
    (d2 === 0 && within(c, d, b)) ||
    (d3 === 0 && within(a, b, c)) ||
    (d4 === 0 && within(a, b, d))
  );
}

/**
 * True when two edges that do not share a corner cross or touch: a bow-tie (corners clicked in "Z" order), a star, or a
 * corner lying on another edge. The AI worker decides "inside" with the even-odd rule, which only matches the drawn
 * area for a polygon whose edges do not cross. Integer arithmetic on the 5-decimal grid, the same test as the backend
 * (api/events.py edges_cross), so both always agree.
 */
export function edgesCross(points: readonly ZonePoint[]): boolean {
  const grid = points.map(([x, y]) => [Math.round(toCoord(x) * 100000), Math.round(toCoord(y) * 100000)] as const);
  const n = grid.length;
  for (let i = 0; i < n; i++) {
    for (let j = i + 2; j < n; j++) {
      if (i === 0 && j === n - 1) continue; // the closing edge shares the first corner
      if (segmentsTouch(grid[i], grid[(i + 1) % n], grid[j], grid[(j + 1) % n])) return true;
    }
  }
  return false;
}

export const ZONE_CROSSING_MESSAGE = "The zone's edges cross. Place the points in order around the area.";

/** Why these points are not a valid zone, or undefined when they are (an empty list is "no zone" and valid here). */
export function zoneProblem(points: readonly ZonePoint[]): string | undefined {
  if (points.length === 0) return undefined;
  if (points.length < ZONE_MIN_POINTS) return `A zone needs at least ${ZONE_MIN_POINTS} points.`;
  if (points.length > ZONE_MAX_POINTS) return `A zone can have at most ${ZONE_MAX_POINTS} points.`;
  const rounded = points.map(([x, y]) => [toCoord(x), toCoord(y)] as ZonePoint);
  if (edgesCross(rounded)) return ZONE_CROSSING_MESSAGE;
  if (polygonArea(rounded) < ZONE_MIN_AREA) return "The zone is too small. Spread the points further apart.";
  return undefined;
}

/** Where "Add point" puts the first three points: a triangle around the middle, already a valid zone. */
const STARTER_TRIANGLE: readonly ZonePoint[] = [
  [0.5, 0.3],
  [0.7, 0.7],
  [0.3, 0.7],
];

/**
 * The point "Add point" adds, and the index it goes in at. The first three points form a triangle around the middle;
 * after that the new point goes halfway along the longest edge, between that edge's corners, so the zone keeps its
 * shape and stays valid however often it is pressed (no crossing, no collinear or stacked points). It is then moved
 * with the arrow keys or the coordinate fields.
 */
export function nextKeyboardPoint(points: readonly ZonePoint[]): { index: number; point: ZonePoint } {
  if (points.length < STARTER_TRIANGLE.length) return { index: points.length, point: STARTER_TRIANGLE[points.length] };
  let best = 0;
  let bestLength = -1;
  for (let i = 0; i < points.length; i++) {
    const [x1, y1] = points[i];
    const [x2, y2] = points[(i + 1) % points.length];
    const length = Math.hypot(x2 - x1, y2 - y1);
    if (length > bestLength) {
      best = i;
      bestLength = length;
    }
  }
  const [x1, y1] = points[best];
  const [x2, y2] = points[(best + 1) % points.length];
  return { index: best + 1, point: [toCoord((x1 + x2) / 2), toCoord((y1 + y2) / 2)] };
}

/**
 * Whether the AI worker applies a zone for this detection module, so the form offers and sends one. Both modules do
 * (ai-engine rules.py EpisodeEngine.qualifying): with a zone only people standing inside it count. Restricted zone
 * intrusion needs one (moduleNeedsZone); person detection without one looks at the whole frame. Change this together
 * with the worker.
 */
export function moduleUsesZone(moduleKey: string): boolean {
  return moduleKey === "restricted_zone_intrusion" || moduleKey === "person_detection";
}

/** Whether the module cannot run without a zone: the API refuses restricted zone intrusion that is on without one. */
export function moduleNeedsZone(moduleKey: string): boolean {
  return moduleKey === "restricted_zone_intrusion";
}

/** A percentage with one decimal, for showing a coordinate. */
export function formatPercent(fraction: number): string {
  return `${(fraction * 100).toFixed(1)}`;
}
