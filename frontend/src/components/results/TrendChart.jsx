import {
  CartesianGrid, Line, LineChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import {
  breakGaps, dayTime, flagTone, flagWord, formatDay, formatMonth, formatRange, formatValue, mergeSameDay,
  provenanceText, rangeSourceText, rangeSteps, scaleFor, timeDomain,
} from "../../utils/results";
import "../../styles/charts.css";

// The shaded band behind the line. A wash, so the line stays the loudest thing.
const BAND = { ok: "viz-band-ok", warn: "viz-band-warn", bad: "viz-band-bad" };
// In range points take the line colour; only values outside the range take a
// status colour, so two greens never sit next to each other.
const POINT = { ok: "viz-pt-series", warn: "viz-pt-warn", bad: "viz-pt-bad" };

function PointTooltip({ active, payload, unit, decimals }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  if (p.gap) return null;
  // Results from the same day share a point; each one is listed.
  const list = p.same_day?.length > 1 ? p.same_day : [p];
  return (
    <div className="card card-lift max-w-[260px] px-3 py-2 text-xs">
      <p className="font-semibold text-muted">{formatDay(p.date)}</p>
      {list.map((r) => {
        const range = formatRange(r.ref_low, r.ref_high, decimals);
        return (
          <div key={r.id} className="mt-1.5">
            <p className="font-bold text-ink">
              {formatValue(r.value, decimals)} {unit} <span className="font-normal text-muted">{flagWord(r.flag)}</span>
            </p>
            {r.lab_name && <p className="text-muted">{r.lab_name}</p>}
            {range && (
              <p className="text-muted">
                Range {range} ({rangeSourceText(r.ref_source) || "range"})
              </p>
            )}
            <p className={r.trusted ? "text-muted" : "font-semibold text-warn-ink"}>{provenanceText(r)}</p>
          </div>
        );
      })}
    </div>
  );
}

/**
 * A test's history: the normal range (or guideline bands) washed in behind the
 * line, points coloured only when they fall outside the range, and hollow
 * points for values nobody has checked yet. The last point is drawn larger so
 * the eye lands on the current value.
 * `compact` draws a small sparkline without axes for cards.
 */
export default function TrendChart({ test, points, height = 240, compact = false, xDomain, showKey = true }) {
  const std = test.standard_range;
  // Same-day results share one point. A result with no range of its own gets the standard one.
  const real = mergeSameDay(points ?? test.points ?? []).map((p) => {
    const bare = p.ref_low == null && p.ref_high == null;
    return {
      ...p,
      t: dayTime(p.date),
      ref_low: bare ? std?.low ?? null : p.ref_low,
      ref_high: bare ? std?.high ?? null : p.ref_high,
    };
  });
  if (!real.length) return null;
  const domain = xDomain ?? timeDomain(real);
  const data = breakGaps(real);
  const latest = real[real.length - 1];
  const low = latest.ref_low;
  const high = latest.ref_high;
  const bands = test.bands ?? [];
  // Each result is shaded against the range of its own report, so the band steps where the range changed.
  const steps = bands.length ? [] : rangeSteps(real, domain);
  const { min, max } = scaleFor({
    values: [...real.map((p) => p.value), ...steps.flatMap((s) => [s.low, s.high])],
    low, high, bands, action: test.action,
  });
  const decimals = test.decimals ?? 1;
  const hasRange = steps.length > 0 || bands.length > 0;
  const anyUnchecked = real.some((p) => !p.trusted);
  const hasGap = data.some((p) => p.gap);

  // With no range to show, shade nothing. Falling back to the whole plot would
  // paint every value as "in range", which is worse than no shading at all.
  const areas = bands.length
    ? bands.map((b) => ({ y1: Math.max(min, b.low ?? min), y2: Math.min(max, b.high ?? max), tone: b.tone }))
    : steps.map((s) => ({ x1: s.from, x2: s.to, y1: s.low ?? min, y2: s.high ?? max, tone: "ok" }));

  const renderDot = ({ cx, cy, payload, index }) => {
    if (cx == null || cy == null || payload.gap) return null;
    const last = index === data.length - 1;
    // The current value is the one the reader is looking for, so it is bigger.
    const r = compact ? (last ? 4 : 3) : last ? 5.5 : 4;
    return (
      <circle
        key={index}
        cx={cx}
        cy={cy}
        r={r}
        className={`viz-pt ${POINT[flagTone(payload.flag)]} ${payload.trusted ? "" : "viz-pt-open"}`}
      />
    );
  };

  const description = `${test.name} over time: ${real
    .map((p) => `${formatValue(p.value, decimals)} on ${formatDay(p.date)}`)
    .join(", ")}`;

  return (
    <div className="trend-chart">
      <div role="img" aria-label={description} className="w-full" style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={compact ? { top: 6, right: 6, bottom: 6, left: 6 } : { top: 10, right: 16, bottom: 4, left: 0 }}>
            {!compact && <CartesianGrid vertical={false} strokeDasharray="" className="viz-grid" />}
            {areas
              .filter((a) => a.y2 > a.y1)
              .map((a, i) => (
                <ReferenceArea
                  key={i}
                  x1={a.x1}
                  x2={a.x2}
                  y1={a.y1}
                  y2={a.y2}
                  ifOverflow="hidden"
                  shape={(p) => <rect x={p.x} y={p.y} width={p.width} height={p.height} className={BAND[a.tone] ?? BAND.ok} />}
                />
              ))}
            <XAxis
              dataKey="t"
              type="number"
              scale="time"
              domain={domain}
              tickFormatter={formatMonth}
              hide={compact}
              tickLine={false}
              minTickGap={24}
              className="viz-axis"
            />
            <YAxis
              domain={[min, max]}
              tickFormatter={(v) => formatValue(v, decimals)}
              hide={compact}
              width={48}
              tickLine={false}
              axisLine={false}
              allowDataOverflow
              className="viz-axis"
            />
            {!compact && (
              <Tooltip
                content={<PointTooltip unit={test.unit} decimals={decimals} />}
                cursor={{ className: "viz-cursor" }}
              />
            )}
            <Line
              type="linear"
              dataKey="value"
              dot={renderDot}
              activeDot={false}
              isAnimationActive={false}
              className="viz-line"
            />
          </LineChart>
        </ResponsiveContainer>
      </div>

      {/* The shaded band means nothing on its own, so it is spelled out. */}
      {!compact && showKey && (
        <p className="viz-key mt-1.5">
          <span>
            <i className="viz-key-dot" aria-hidden="true" />
            Result
          </span>
          {hasRange && (
            <span>
              <i className="viz-key-band" aria-hidden="true" />
              {bands.length ? "Guideline bands" : steps.length > 1 ? "Normal range (from each report)" : "Normal range"}
            </span>
          )}
          {hasGap && <span>Line breaks where results are over a year apart</span>}
          {anyUnchecked && (
            <span>
              <i className="viz-key-open" aria-hidden="true" />
              Not yet checked
            </span>
          )}
        </p>
      )}
    </div>
  );
}
