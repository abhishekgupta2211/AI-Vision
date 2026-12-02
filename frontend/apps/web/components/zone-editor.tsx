"use client";

import {
  type KeyboardEvent as ReactKeyboardEvent,
  type ReactNode,
  type PointerEvent as ReactPointerEvent,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import type { ZonePoint } from "@/lib/types";
import { formatPercent, nextKeyboardPoint, toCoord, ZONE_MAX_POINTS } from "@/lib/zone";
import { Button, cx } from "./ui";

/** viewBox width; the height follows the frame's aspect ratio, so one unit is the same size on both axes. */
const VIEW_W = 1000;
/** Arrow keys move a point by 1 % of the frame, with Shift by 5 %. */
const STEP = 0.01;
const BIG_STEP = 0.05;
/** A press on the picture that moves further than this (CSS pixels) before it is released does not add a point. */
const TAP_SLOP_PX = 6;
/** On-screen sizes in CSS pixels, converted to viewBox units from the rendered width. */
const POINT_PX = 7;
const HIT_PX = 16;
const LABEL_PX = 12;
const FOCUS_RING_PX = 12;

function frameSize(width?: number | null, height?: number | null): { w: number; h: number } {
  return width && height && width > 0 && height > 0 ? { w: width, h: height } : { w: 16, h: 9 };
}

function position([x, y]: ZonePoint): string {
  return `x ${formatPercent(x)} %, y ${formatPercent(y)} %`;
}

/**
 * Polygon editor for a detection zone over the camera picture. Coordinates are fractions (0..1) of the coded frame,
 * origin top-left, computed from the drawing's bounding box, clamped and rounded to 5 decimals.
 *
 * With `onChange`: a click (or tap) on the picture adds a point, points can be dragged (mouse, pen or touch), a focused
 * point moves with the arrow keys (Delete removes it, Enter announces where it is), "Add point" adds one without a
 * pointer, and the coordinate fields set exact values. Keyboard changes are announced to screen readers. Without
 * `onChange` it is a read-only view with no editing handlers.
 */
export function ZoneEditor({
  points,
  onChange,
  frameWidth,
  frameHeight,
  background,
  emptyText,
  error,
}: {
  points: readonly ZonePoint[];
  onChange?: (points: ZonePoint[]) => void;
  frameWidth?: number | null;
  frameHeight?: number | null;
  /** Shown behind the zone and stretched to the frame (the live video). */
  background?: ReactNode;
  /** Shown under the drawing when there are no points. */
  emptyText?: ReactNode;
  error?: string;
}) {
  const { w, h } = frameSize(frameWidth, frameHeight);
  const viewH = (VIEW_W * h) / w;
  const editable = onChange !== undefined;
  const svgRef = useRef<SVGSVGElement>(null);
  const drag = useRef<{ index: number; pointerId: number } | null>(null);
  const press = useRef<{ pointerId: number; x: number; y: number } | null>(null);
  const focusNext = useRef<number | null>(null);
  const [focused, setFocused] = useState<number | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const [renderedWidth, setRenderedWidth] = useState(700);
  const baseId = useId();
  const helpId = `${baseId}-help`;
  const errorId = `${baseId}-error`;
  const positionId = (i: number) => `${baseId}-pos-${i}`;

  // viewBox units per CSS pixel, so points and labels keep a usable size on a phone and on a wide screen
  useEffect(() => {
    const svg = svgRef.current;
    if (!svg || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width ?? 0;
      if (width > 0) setRenderedWidth(width);
    });
    observer.observe(svg);
    return () => observer.disconnect();
  }, []);
  const unit = VIEW_W / renderedWidth;

  // a point added with "Add point" takes the focus, so the arrow keys move it straight away
  useEffect(() => {
    const index = focusNext.current;
    if (index === null || index >= points.length) return;
    focusNext.current = null;
    svgRef.current?.querySelector<SVGGElement>(`[data-zone-point="${index}"]`)?.focus();
  });

  const toFraction = (clientX: number, clientY: number): ZonePoint | null => {
    const svg = svgRef.current;
    if (!svg) return null;
    const r = svg.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) return null;
    return [toCoord((clientX - r.left) / r.width), toCoord((clientY - r.top) / r.height)];
  };

  const replace = (index: number, point: ZonePoint) => {
    onChange?.(points.map((p, i) => (i === index ? point : p)));
  };

  const remove = (index: number) => {
    onChange?.(points.filter((_, i) => i !== index));
    const left = points.length - 1;
    setAnnouncement(`Point ${index + 1} removed. ${left} ${left === 1 ? "point" : "points"} left.`);
  };

  const addPoint = () => {
    if (!onChange || points.length >= ZONE_MAX_POINTS) return;
    const { index, point } = nextKeyboardPoint(points);
    onChange([...points.slice(0, index), point, ...points.slice(index)]);
    focusNext.current = index;
    setAnnouncement(`Point ${index + 1} added at ${position(point)}. Use the arrow keys to move it.`);
  };

  // A press and release on the picture (not on a point, without moving) adds a point. Pointer events rather than
  // click: a press on a point starts a drag and never reaches here, so the end of a drag cannot add a point.
  const onCanvasDown = (e: ReactPointerEvent<SVGSVGElement>) => {
    if (e.button !== 0) return;
    if (e.target instanceof Element && e.target.closest("[data-zone-point]")) return;
    press.current = { pointerId: e.pointerId, x: e.clientX, y: e.clientY };
  };

  const onCanvasUp = (e: ReactPointerEvent<SVGSVGElement>) => {
    const start = press.current;
    press.current = null;
    if (!onChange || !start || start.pointerId !== e.pointerId) return;
    if (Math.hypot(e.clientX - start.x, e.clientY - start.y) > TAP_SLOP_PX) return;
    if (points.length >= ZONE_MAX_POINTS) return;
    const p = toFraction(e.clientX, e.clientY);
    if (p) onChange([...points, p]);
  };

  const onPointDown = (index: number) => (e: ReactPointerEvent<SVGGElement>) => {
    if (e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    e.currentTarget.focus();
    try {
      e.currentTarget.setPointerCapture(e.pointerId);
    } catch {
      // the pointer is already gone; the drag simply ends
    }
    drag.current = { index, pointerId: e.pointerId };
  };

  const onPointMove = (e: ReactPointerEvent<SVGGElement>) => {
    const d = drag.current;
    if (!d || d.pointerId !== e.pointerId) return;
    const p = toFraction(e.clientX, e.clientY);
    if (p) replace(d.index, p);
  };

  const onPointUp = (e: ReactPointerEvent<SVGGElement>) => {
    if (drag.current?.pointerId === e.pointerId) drag.current = null;
  };

  const onPointKey = (index: number) => (e: ReactKeyboardEvent<SVGGElement>) => {
    const step = e.shiftKey ? BIG_STEP : STEP;
    const [x, y] = points[index];
    let next: ZonePoint;
    switch (e.key) {
      case "ArrowLeft":
        next = [toCoord(x - step), y];
        break;
      case "ArrowRight":
        next = [toCoord(x + step), y];
        break;
      case "ArrowUp":
        next = [x, toCoord(y - step)];
        break;
      case "ArrowDown":
        next = [x, toCoord(y + step)];
        break;
      case "Enter":
      case " ":
        e.preventDefault();
        setAnnouncement(`Point ${index + 1} at ${position(points[index])}.`);
        return;
      case "Delete":
      case "Backspace":
        e.preventDefault();
        remove(index);
        return;
      default:
        return;
    }
    e.preventDefault();
    replace(index, next);
    setAnnouncement(`Point ${index + 1} at ${position(next)}.`);
  };

  const scaled = points.map(([x, y]) => [x * VIEW_W, y * viewH] as const);
  const polygon = scaled.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const gridLines = Array.from({ length: 9 }, (_, k) => k + 1);
  const describedBy = [editable ? helpId : "", error ? errorId : ""].filter(Boolean).join(" ") || undefined;

  return (
    <div className="flex flex-col gap-3">
      <div
        className="relative mx-auto w-full overflow-hidden rounded-md border border-line bg-neutral-100"
        style={{ aspectRatio: `${w} / ${h}`, maxWidth: `min(100%, calc(70vh * ${(w / h).toFixed(4)}))` }}
      >
        {background ? <div className="absolute inset-0">{background}</div> : null}
        {/* biome-ignore lint/a11y/useSemanticElements: <fieldset> cannot be used inside SVG; the group holds the point buttons. Clicking the picture is a pointer shortcut: "Add point", the arrow keys and the coordinate fields do the same without one. */}
        <svg
          ref={svgRef}
          data-testid="zone-canvas"
          role="group"
          aria-label="Zone editor"
          aria-describedby={describedBy}
          viewBox={`0 0 ${VIEW_W} ${viewH.toFixed(3)}`}
          preserveAspectRatio="none"
          className={cx("absolute inset-0 h-full w-full select-none", editable ? "cursor-crosshair" : "")}
          // a finger on the drawing places and drags points instead of scrolling the page (Chromium ignores
          // touch-action on SVG children, so it is set here as well as on the points); pinch zoom stays available
          style={editable ? { touchAction: "pinch-zoom" } : undefined}
          onPointerDown={editable ? onCanvasDown : undefined}
          onPointerUp={editable ? onCanvasUp : undefined}
          onPointerCancel={
            editable
              ? () => {
                  press.current = null;
                }
              : undefined
          }
        >
          {background ? null : <rect x="0" y="0" width={VIEW_W} height={viewH} fill="#f5f5f4" />}
          <g>
            {gridLines.map((k) => (
              <line
                key={`v${k}`}
                x1={(k * VIEW_W) / 10}
                x2={(k * VIEW_W) / 10}
                y1={0}
                y2={viewH}
                stroke={background ? "rgb(255 255 255 / 0.25)" : "#d6d3d1"}
                strokeWidth={1}
                vectorEffect="non-scaling-stroke"
              />
            ))}
            {gridLines.map((k) => (
              <line
                key={`h${k}`}
                x1={0}
                x2={VIEW_W}
                y1={(k * viewH) / 10}
                y2={(k * viewH) / 10}
                stroke={background ? "rgb(255 255 255 / 0.25)" : "#d6d3d1"}
                strokeWidth={1}
                vectorEffect="non-scaling-stroke"
              />
            ))}
            {points.length >= 3 ? (
              // even-odd, as the AI worker decides "inside": a zone whose edges cross shows the area really watched
              <polygon
                points={polygon}
                fill="rgb(174 49 53 / 0.25)"
                fillRule="evenodd"
                stroke="#ae3135"
                strokeWidth={2}
                strokeLinejoin="round"
                vectorEffect="non-scaling-stroke"
              />
            ) : points.length === 2 ? (
              <polyline
                points={polygon}
                fill="none"
                stroke="#ae3135"
                strokeWidth={2}
                vectorEffect="non-scaling-stroke"
              />
            ) : null}
          </g>
          {scaled.map(([x, y], i) => {
            const label = `Point ${i + 1}`;
            const marker = (
              <>
                <circle cx={x} cy={y} r={HIT_PX * unit} fill="transparent" />
                {focused === i ? (
                  // two tones, so the focus shows on the light grid and on dark video alike
                  <g data-testid="zone-point-focus">
                    <circle
                      cx={x}
                      cy={y}
                      r={FOCUS_RING_PX * unit}
                      fill="none"
                      stroke="#ffffff"
                      strokeWidth={6}
                      vectorEffect="non-scaling-stroke"
                    />
                    <circle
                      cx={x}
                      cy={y}
                      r={FOCUS_RING_PX * unit}
                      fill="none"
                      stroke="#1c1917"
                      strokeWidth={2.5}
                      vectorEffect="non-scaling-stroke"
                    />
                  </g>
                ) : null}
                <circle
                  cx={x}
                  cy={y}
                  r={POINT_PX * unit}
                  fill="#ffffff"
                  stroke="#ae3135"
                  strokeWidth={2.5}
                  vectorEffect="non-scaling-stroke"
                />
                <text
                  x={x + (POINT_PX + 4) * unit}
                  y={y - (POINT_PX + 2) * unit}
                  fontSize={LABEL_PX * unit}
                  fontWeight={600}
                  fill="#ffffff"
                  stroke="#1c1917"
                  strokeWidth={3}
                  paintOrder="stroke"
                  vectorEffect="non-scaling-stroke"
                >
                  {i + 1}
                </text>
              </>
            );
            return editable ? (
              // biome-ignore lint/a11y/useSemanticElements: <button> cannot be used inside SVG
              <g
                // biome-ignore lint/suspicious/noArrayIndexKey: points are positional (point N is the Nth corner of the polygon)
                key={i}
                data-zone-point={i}
                role="button"
                aria-roledescription="zone point"
                tabIndex={0}
                aria-label={label}
                aria-describedby={positionId(i)}
                className="cursor-grab touch-none outline-none active:cursor-grabbing"
                onPointerDown={onPointDown(i)}
                onPointerMove={onPointMove}
                onPointerUp={onPointUp}
                onPointerCancel={onPointUp}
                onKeyDown={onPointKey(i)}
                onFocus={() => setFocused(i)}
                onBlur={() => setFocused((f) => (f === i ? null : f))}
              >
                {marker}
              </g>
            ) : (
              // biome-ignore lint/suspicious/noArrayIndexKey: points are positional (point N is the Nth corner of the polygon)
              <g key={i} data-zone-point={i}>
                {marker}
              </g>
            );
          })}
        </svg>
      </div>

      {editable ? (
        <>
          {/* the position of each point, read as the description of its handle */}
          <div hidden>
            {points.map((p, i) => (
              // biome-ignore lint/suspicious/noArrayIndexKey: points are positional
              <span key={i} id={positionId(i)}>
                {position(p)}
              </span>
            ))}
          </div>
          <p className="sr-only" aria-live="polite" data-testid="zone-announcement">
            {announcement}
          </p>
          <p id={helpId} className="text-xs text-ink/60">
            Click on the picture to add a point (up to {ZONE_MAX_POINTS}), or use Add point. Drag a point to move it,
            select it and use the arrow keys (Shift for bigger steps), or type exact values in the table. Delete removes
            a selected point.
          </p>
        </>
      ) : null}
      {error ? (
        <p id={errorId} className="text-xs font-medium text-red-700" data-testid="zone-error">
          {error}
        </p>
      ) : null}

      {editable ? (
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="secondary" size="sm" onClick={addPoint} disabled={points.length >= ZONE_MAX_POINTS}>
            Add point
          </Button>
          <Button variant="secondary" size="sm" onClick={() => remove(points.length - 1)} disabled={!points.length}>
            Undo last point
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              onChange?.([]);
              setAnnouncement("Zone cleared.");
            }}
            disabled={!points.length}
          >
            Clear zone
          </Button>
          <span className="text-xs text-ink/60" aria-live="polite">
            {points.length} of {ZONE_MAX_POINTS} points
          </span>
        </div>
      ) : null}

      {points.length === 0 ? (
        emptyText ? (
          <p className="text-sm text-ink/70">{emptyText}</p>
        ) : null
      ) : (
        <div className="overflow-x-auto rounded-md border border-line">
          <table className="w-full text-left text-sm" data-testid="zone-points">
            <caption className="sr-only">Zone coordinates in percent of the frame</caption>
            <thead className="bg-neutral-50 text-xs text-ink/60">
              <tr>
                <th scope="col" className="px-3 py-2 font-medium">
                  #
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  x %
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  y %
                </th>
                {editable ? (
                  <th scope="col" className="px-3 py-2 text-right font-medium">
                    <span className="sr-only">Actions</span>
                  </th>
                ) : null}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {points.map(([x, y], i) => (
                // biome-ignore lint/suspicious/noArrayIndexKey: points are positional (point N is the Nth corner of the polygon)
                <tr key={i} data-testid="zone-point-row">
                  <td className="px-3 py-1.5 text-ink/70 tabular-nums">{i + 1}</td>
                  {editable ? (
                    <>
                      <td className="px-3 py-1">
                        <CoordInput
                          label={`x % of point ${i + 1}`}
                          value={x}
                          onCommit={(value) => replace(i, [value, points[i][1]])}
                        />
                      </td>
                      <td className="px-3 py-1">
                        <CoordInput
                          label={`y % of point ${i + 1}`}
                          value={y}
                          onCommit={(value) => replace(i, [points[i][0], value])}
                        />
                      </td>
                      <td className="px-3 py-1 text-right">
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={`Remove point ${i + 1}`}
                          onClick={() => remove(i)}
                        >
                          Remove
                        </Button>
                      </td>
                    </>
                  ) : (
                    <>
                      <td className="px-3 py-1.5 tabular-nums">{formatPercent(x)}</td>
                      <td className="px-3 py-1.5 tabular-nums">{formatPercent(y)}</td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

/**
 * A coordinate in percent (0..100, one decimal shown) that can be typed or stepped with the field's arrows: the
 * pointer-free and drag-free way to place a point exactly. A valid value applies at once; leaving the field shows the
 * stored value again.
 */
function CoordInput({
  label,
  value,
  onCommit,
}: {
  label: string;
  value: number;
  onCommit: (fraction: number) => void;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  return (
    <input
      type="number"
      inputMode="decimal"
      min={0}
      max={100}
      step={0.1}
      aria-label={label}
      value={draft ?? formatPercent(value)}
      onFocus={() => setDraft(formatPercent(value))}
      onChange={(e) => {
        const text = e.target.value;
        setDraft(text);
        const n = Number(text);
        if (text.trim() !== "" && Number.isFinite(n) && n >= 0 && n <= 100) onCommit(toCoord(n / 100));
      }}
      onBlur={() => setDraft(null)}
      className="h-8 w-20 rounded-md border border-line bg-white px-2 text-sm text-ink tabular-nums focus:border-brand-600 focus:ring-2 focus:ring-brand-600/25 focus:outline-none"
    />
  );
}
