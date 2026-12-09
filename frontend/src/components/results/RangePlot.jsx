import { useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, ChevronUp } from "lucide-react";
import {
  distanceText, flagTone, formatValue, plotOrder, plotPercent, rangeFraction,
} from "../../utils/results";
import "../../styles/charts.css";

const DOT = { ok: "rp-dot-series", warn: "rp-dot-warn", bad: "rp-dot-bad" };
const SHOWN = 8;

/**
 * Every test on one scale. Each row is a test: the shaded middle is its own normal range,
 * and the dot is the latest result. Results outside the range come first, furthest out on
 * top, so the eye goes to what matters. The words beside each dot say the same thing, so
 * the plot never relies on colour or position alone.
 */
export default function RangePlot({ tests }) {
  const [all, setAll] = useState(false);
  const rows = plotOrder(tests);
  if (!rows.length) return null;
  const shown = all ? rows : rows.slice(0, SHOWN);

  return (
    <div className="range-plot">
      <div className="rp-row px-2 pb-1 text-[11px] text-muted" aria-hidden="true">
        <span />
        <span className="grid grid-cols-3 text-center">
          <span>Below</span>
          <span>Normal range</span>
          <span>Above</span>
        </span>
      </div>
      <ul>
        {shown.map((t) => {
          const l = t.latest;
          const fraction = rangeFraction(l.value, l.ref_low, l.ref_high);
          const distance = distanceText(l);
          return (
            <li key={t.code}>
              <Link
                to={`/patient/health/${t.code}`}
                className="rp-row rounded-control px-2 py-2 transition-colors hover:bg-inset focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand"
              >
                <span className="min-w-0">
                  <span className="block truncate text-sm font-semibold text-ink">{t.name}</span>
                  <span className="block text-xs tabular-nums text-muted">
                    {formatValue(l.value, t.decimals)} {t.unit}
                    {" \u00b7 "}
                    {l.trusted ? t.status_label : "not yet checked"}
                    {distance && l.trusted ? ` \u00b7 ${distance}` : ""}
                  </span>
                </span>
                <span className="rp-track" aria-hidden="true">
                  <span className="rp-rail" />
                  {fraction != null && <span className="rp-band" />}
                  {fraction != null && (
                    <span
                      className={`rp-dot ${DOT[flagTone(l.flag)]} ${l.trusted ? "" : "rp-dot-open"}`}
                      style={{ left: `${plotPercent(fraction)}%` }}
                    />
                  )}
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
      {rows.length > SHOWN && (
        <button type="button" onClick={() => setAll((v) => !v)} className="btn btn-ghost btn-sm mt-2" aria-expanded={all}>
          {all ? <ChevronUp aria-hidden="true" size={16} /> : <ChevronDown aria-hidden="true" size={16} />}
          {all ? "Show fewer" : `Show all ${rows.length} tests`}
        </button>
      )}
      <p className="mt-3 text-xs leading-5 text-muted">
        Each test is drawn against its own normal range, so tests with different units can share one scale. Hollow dots
        are results not yet checked.
      </p>
    </div>
  );
}
