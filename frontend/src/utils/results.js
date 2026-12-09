// Helpers for showing lab results: numbers, dates, tones and plain words.
// The API sends values in each test's own unit with `decimals` for display.

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// Collection dates are date-only ("2026-03-12"). Parse the parts so no timezone can
// move them to the day before.
export function parseDay(value) {
  if (!value) return null;
  const [y, m, d] = String(value).slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function dayTime(value) {
  return parseDay(value)?.getTime() ?? null;
}

export function formatDay(value) {
  const d = parseDay(value);
  return d ? `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}` : "";
}

export function formatMonth(value) {
  const d = typeof value === "number" ? new Date(value) : parseDay(value);
  return d ? `${MONTHS[d.getMonth()]} ${String(d.getFullYear()).slice(2)}` : "";
}

export function formatValue(value, decimals = 1) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "";
  return Number(value).toLocaleString("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

// "12.0 – 15.5", "below 100", "above 40"
export function formatRange(low, high, decimals = 1) {
  if (low != null && high != null) return `${formatValue(low, decimals)} – ${formatValue(high, decimals)}`;
  if (high != null) return `below ${formatValue(high, decimals)}`;
  if (low != null) return `above ${formatValue(low, decimals)}`;
  return "";
}

// ok / warn / bad, used for pills, range bars and chart points.
export function flagTone(flag) {
  if (!flag || flag === "normal") return "ok";
  if (flag.startsWith("critical")) return "bad";
  return "warn";
}

// A test with guideline bands (HbA1c, eGFR, LDL...) uses the band's tone.
export function resultTone(flag, band) {
  if (flag?.startsWith("critical")) return "bad";
  if (band?.tone) return band.tone;
  return flagTone(flag);
}

export function flagWord(flag) {
  return {
    normal: "in range",
    low: "below range",
    high: "above range",
    critical_low: "very low",
    critical_high: "very high",
  }[flag] ?? "";
}

// "Down 0.6 since 6 Jun 2026"
export function changeText(change, decimals = 1) {
  if (!change) return "";
  if (change.direction === "same") return `No change since ${formatDay(change.from_date)}`;
  const word = change.direction === "up" ? "Up" : "Down";
  return `${word} ${formatValue(Math.abs(change.amount), decimals)} since ${formatDay(change.from_date)}`;
}

export const CONFIDENCE_NOTE =
  "Read automatically from the report and not yet checked. Compare it with the report and confirm or correct it.";

export const DISCLAIMER =
  "These are your lab values with the ranges labs use. They are not a diagnosis. Talk to your doctor about what they mean for you.";

// Scale that fits the value, the range, any bands and action lines, with some room
// either side. One-sided ranges (LDL below 100, HDL above 40) start at zero.
export function scaleFor({ values = [], low, high, bands = [], action = {} }) {
  const nums = [...values, low, high, action.low, action.high, ...bands.flatMap((b) => [b.low, b.high])]
    .filter((n) => n !== null && n !== undefined && Number.isFinite(Number(n)))
    .map(Number);
  if (!nums.length) return { min: 0, max: 1 };
  let min = Math.min(...nums);
  let max = Math.max(...nums);
  if (min === max) {
    min = min * 0.8;
    max = max * 1.2 || 1;
  }
  const pad = (max - min) * 0.2;
  // "Below 100" ranges are shown from zero so the whole good area is visible.
  min = low == null && high != null ? 0 : Math.max(0, min - pad);
  return { min, max: max + pad };
}

const DAY = 24 * 60 * 60 * 1000;

// The time axis for a chart, or shared by several stacked charts (pass all their points).
export function timeDomain(points) {
  const times = points.map((p) => dayTime(p.date)).filter((t) => t != null);
  if (!times.length) return [0, 1];
  const min = Math.min(...times);
  const max = Math.max(...times);
  const pad = Math.max((max - min) * 0.04, 20 * DAY);
  return [min - pad, max + pad];
}

// The guideline band a value falls in (bands include their lower bound).
export function bandFor(bands, value) {
  return (bands ?? []).find((b) => (b.low == null || value >= b.low) && (b.high == null || value < b.high)) ?? null;
}

// ── Honest summaries, ranges and history ─────────────────────────────────────────

// Lines are drawn through results taken up to this far apart. Past it, the line breaks:
// joining two results more than about a year apart would suggest a trend nobody measured.
const GAP_DAYS = 400;

/**
 * Several results on the same day become one point (the last one is drawn); `same_day`
 * keeps all of them so the tooltip can list each.
 */
export function mergeSameDay(points = []) {
  const merged = [];
  for (const p of points) {
    const prev = merged[merged.length - 1];
    if (prev && dayTime(prev.date) === dayTime(p.date)) {
      merged[merged.length - 1] = { ...p, same_day: [...prev.same_day, p] };
    } else {
      merged.push({ ...p, same_day: [p] });
    }
  }
  return merged;
}

/** Add an empty point in the middle of every long gap, so the line has a break there. */
export function breakGaps(points) {
  const out = [];
  points.forEach((p, i) => {
    const prev = points[i - 1];
    if (prev && p.t - prev.t > GAP_DAYS * DAY) out.push({ t: (prev.t + p.t) / 2, value: null, gap: true });
    out.push(p);
  });
  return out;
}

/**
 * The normal range as a step: each result is judged against the range printed on its own
 * report, so the shading changes where the range changed. Runs from halfway to the
 * neighbouring results; equal neighbours join up.
 */
export function rangeSteps(points, domain) {
  const [start, end] = domain;
  const steps = [];
  points.forEach((p, i) => {
    if (p.ref_low == null && p.ref_high == null) return;
    const from = i === 0 ? start : (points[i - 1].t + p.t) / 2;
    const to = i === points.length - 1 ? end : (p.t + points[i + 1].t) / 2;
    const last = steps[steps.length - 1];
    if (last && last.low === p.ref_low && last.high === p.ref_high && last.to === from) {
      last.to = to;
    } else {
      steps.push({ from, to, low: p.ref_low, high: p.ref_high });
    }
  });
  return steps;
}

/**
 * How many tests are in range, outside it, or not yet checked. A value read from a photo
 * that nobody has checked is not counted as in or out of range: it may be misread.
 */
export function countResults(tests = []) {
  const count = { inRange: 0, outside: 0, critical: 0, unchecked: 0, total: 0 };
  for (const t of tests) {
    const latest = t.latest;
    if (!latest) continue;
    count.total += 1;
    if (!latest.trusted) count.unchecked += 1;
    else if (latest.flag === "normal") count.inRange += 1;
    else {
      count.outside += 1;
      if (latest.flag?.startsWith("critical")) count.critical += 1;
    }
  }
  return count;
}

// "3 in range, 1 outside range, 2 not yet checked"
export function countText(count) {
  return [
    count.inRange ? `${count.inRange} in range` : "",
    count.outside ? `${count.outside} outside range` : "",
    count.unchecked ? `${count.unchecked} not yet checked` : "",
  ].filter(Boolean).join(", ");
}

// Where a result's range came from: the lab's own printed range, or MedLock's standard one.
export function rangeSourceText(source) {
  if (source === "lab") return "range printed on the report";
  if (source === "standard") return "standard adult range";
  return "";
}

// How a result got into MedLock, in words.
export function provenanceText(p) {
  if (p.derived_from) return `Calculated from ${p.derived_from}`;
  if (p.status === "confirmed") return "Checked against the report";
  if (p.status === "corrected") return "Corrected after checking the report";
  if (p.trusted) return "Read exactly from the report's text";
  return "Read from a photo or scan, not yet checked";
}

// "Slightly high" is MedLock's own wording, so it is explained wherever it appears.
export function statusExplanation(label) {
  const match = /^Slightly (high|low)$/.exec(label ?? "");
  if (!match) return "";
  const limit = match[1] === "high" ? "upper" : "lower";
  return `"${label}" is MedLock's own wording for a value within 10% of the ${limit} limit of its range. It is not a medical category.`;
}

// Time windows for the detail chart. `months` of null means everything.
export const CHART_WINDOWS = [
  { label: "6M", value: "6", months: 6 },
  { label: "1Y", value: "12", months: 12 },
  { label: "2Y", value: "24", months: 24 },
  { label: "All", value: "all", months: null },
];

// The last `months` months up to today (plus a few days of room on the right), as [start, end] timestamps.
export function windowDomain(months, now = new Date()) {
  const start = new Date(now.getFullYear(), now.getMonth() - months, now.getDate()).getTime();
  return [start, now.getTime() + 10 * DAY];
}

// The most recent collection date among the tests' latest results.
export function latestDate(tests = []) {
  const dates = tests.map((t) => t.latest?.date).filter(Boolean).sort();
  return dates[dates.length - 1] ?? null;
}

// ── Overview charts ──────────────────────────────────────────────────────────────

// The dot plot shows each result against its own range: 0 is the lower limit, 1 the upper
// limit, so tests with different units and ranges can share one scale.
export const PLOT_MIN = -1;
export const PLOT_MAX = 2;

/**
 * Where a value sits relative to its range: 0 at the lower limit, 1 at the upper limit.
 * A range with only an upper limit starts at zero; one with only a lower limit ends at twice it.
 * Returns null when there is no range to compare with.
 */
export function rangeFraction(value, low, high) {
  if (value == null || (low == null && high == null)) return null;
  const lo = low ?? 0;
  const hi = high ?? (lo * 2 || 1);
  if (hi <= lo) return null;
  return (value - lo) / (hi - lo);
}

// Position on the plot as a percentage, kept just inside the edges.
export function plotPercent(fraction) {
  const clamped = Math.min(PLOT_MAX, Math.max(PLOT_MIN, fraction));
  return 2 + ((clamped - PLOT_MIN) / (PLOT_MAX - PLOT_MIN)) * 96;
}

// How far outside the range, in words: "1.4x the upper limit", "60% of the lower limit".
export function distanceText(latest) {
  if (!latest || latest.flag === "normal") return "";
  const { value, ref_low: low, ref_high: high } = latest;
  if (high != null && high > 0 && value > high && value / high >= 1.1) return `${(value / high).toFixed(1)}x the upper limit`;
  if (low != null && low > 0 && value < low && value / low <= 0.9) return `${Math.round((value / low) * 100)}% of the lower limit`;
  return "";
}

/**
 * Tests ordered for the dot plot: results outside the range first (furthest out on top),
 * then unchecked ones, then those in range.
 */
export function plotOrder(tests = []) {
  const away = (t) => {
    const n = rangeFraction(t.latest.value, t.latest.ref_low, t.latest.ref_high);
    if (n == null) return 0;
    return n < 0 ? -n : n > 1 ? n - 1 : 0;
  };
  const group = (t) => (!t.latest.trusted ? 1 : t.latest.flag === "normal" ? 2 : 0);
  return tests
    .filter((t) => t.latest)
    .map((t, i) => ({ t, i, g: group(t), d: away(t) }))
    .sort((a, b) => a.g - b.g || (a.g === 2 ? a.i - b.i : b.d - a.d))
    .map((x) => x.t);
}
