import { useState } from "react";
import { Info } from "lucide-react";
import type { Finding } from "../api/client";
import { open, verified } from "./records";

const shortDate = (d: Date) => d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
function series(items: Finding[], days: number) {
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  start.setDate(start.getDate() - days + 1);
  const values = Array.from({ length: days }, (_, i) => {
    const date = new Date(start);
    date.setDate(date.getDate() + i);
    return { date, exposure: 0, fixes: 0 };
  });
  const byDay = new Map(values.map((v) => [v.date.toDateString(), v]));
  for (const item of items) {
    const day = byDay.get(new Date(item.created_at).toDateString());
    if (!day) continue;
    if (open(item)) day.exposure++;
    if (verified(item)) day.fixes++;
  }
  return values;
}
export function FrequencyChart({ items }: { items: Finding[] | null }) {
  const [days, setDays] = useState(30);
  const [hover, setHover] = useState<number | null>(null);
  const points = series(items ?? [], days);
  const peak = Math.max(...points.map((p) => Math.max(p.exposure, p.fixes)));
  const max = Math.max(1, Math.ceil(peak / 4)) * 4;
  const x = (i: number) => (i / (days - 1)) * 600,
    y = (n: number) => 200 - (n / max) * 200;
  // Horizontal tangents keep the smoothed line between adjacent measured values.
  function path(key: "exposure" | "fixes") {
    return points
      .map((v, i) => {
        const mid = (x(i) + x(i - 1)) / 2;
        return i === 0
          ? `M0,${y(v[key])}`
          : `C${mid},${y(points[i - 1][key])} ${mid},${y(v[key])} ${x(i)},${y(v[key])}`;
      })
      .join(" ");
  }
  const active = hover === null ? null : points[hover];
  const ticks = new Set(Array.from({ length: 7 }, (_, n) => Math.round((n * (days - 1)) / 6)));
  return (
    <section className="card-soft frequency">
      <div className="panel-header">
        <h2>Finding Frequency</h2>
        <div className="segments">
          {[7, 30, 90].map((n) => (
            <button
              key={n}
              aria-pressed={days === n}
              onClick={() => {
                setDays(n);
                setHover(null);
              }}
            >
              {n}d
            </button>
          ))}
        </div>
      </div>
      <div className="legend">
        <span>Open Exposure</span>
        <span>Verified Fixes</span>
        <span className="info-tip" tabIndex={0} aria-label="Current finding status grouped by discovery date">
          <Info size={14} />
          <small>Current status by discovery date</small>
        </span>
      </div>
      <div className="chart-frame">
        <div
          className="plot"
          role="slider"
          aria-label="Daily findings by discovery date"
          aria-valuemin={1}
          aria-valuemax={days}
          aria-valuenow={(hover ?? days - 1) + 1}
          aria-valuetext={
            active
              ? `${shortDate(active.date)}, ${active.exposure} open, ${active.fixes} verified`
              : undefined
          }
          tabIndex={items ? 0 : -1}
          onFocus={() => setHover(days - 1)}
          onBlur={() => setHover(null)}
          onKeyDown={(e) => {
            if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
              e.preventDefault();
              setHover(
                Math.min(days - 1, Math.max(0, (hover ?? days - 1) + (e.key === "ArrowLeft" ? -1 : 1))),
              );
            }
          }}
          onPointerMove={(e) => {
            const box = e.currentTarget.getBoundingClientRect();
            setHover(
              Math.min(days - 1, Math.max(0, Math.round(((e.clientX - box.left) / box.width) * (days - 1)))),
            );
          }}
          onPointerLeave={() => setHover(null)}
        >
          {[0, 1, 2, 3, 4].map((n) => (
            <div key={n} className="gridline" style={{ bottom: n * 25 + "%" }}>
              <small>{(max * n) / 4}</small>
            </div>
          ))}
          {items && (
            <svg viewBox="0 0 600 200" preserveAspectRatio="none" aria-hidden="true">
              {(["exposure", "fixes"] as const).map((key, i) => (
                <g key={key} color={i ? "var(--blue)" : "var(--flare)"}>
                  <defs>
                    <linearGradient id={key} x2="0%" y2="100%">
                      <stop stopColor="currentColor" stopOpacity=".35" />
                      <stop offset="1" stopColor="currentColor" stopOpacity=".015" />
                    </linearGradient>
                  </defs>
                  <path d={path(key) + " L600,200 H0Z"} fill={`url(#${key})`} />
                  <path
                    d={path(key)}
                    stroke="currentColor"
                    fill="none"
                    vectorEffect="non-scaling-stroke"
                    strokeWidth="2.6"
                  />
                </g>
              ))}
            </svg>
          )}
          {points.map(
            (p, i) =>
              ticks.has(i) && (
                <small className="tick" key={i} style={{ left: x(i) / 6 + "%" }}>
                  {shortDate(p.date)}
                </small>
              ),
          )}
          {(!items || !peak) && (
            <span className="no-activity">
              {items ? "No activity in this range" : "Waiting for finding data"}
            </span>
          )}
          {active && items && (
            <div className="crosshair" style={{ left: x(hover!) / 6 + "%" }}>
              <i style={{ top: y(active.exposure) / 2 + "%" }} />
              <i style={{ top: y(active.fixes) / 2 + "%" }} />
              <div className={hover! > days / 2 ? "chart-tip flip" : "chart-tip"}>
                <strong>{shortDate(active.date)}</strong>
                <span>
                  Open <b>{active.exposure}</b>
                </span>
                <span>
                  Verified <b>{active.fixes}</b>
                </span>
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
