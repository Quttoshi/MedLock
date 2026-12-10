import { useState } from "react";
import TrendChart from "./TrendChart";
import ResultStatus, { UncheckedPill } from "./ResultStatus";
import FilterChips from "../ui/FilterChips";
import { formatDay, formatValue, timeDomain } from "../../utils/results";

// Tests that are usually read together.
const PRESETS = [
  { label: "Anaemia", value: "anaemia", tests: ["hemoglobin", "mcv", "ferritin"] },
  { label: "Kidney", value: "kidney", tests: ["creatinine", "egfr", "urea"] },
  { label: "Diabetes", value: "diabetes", tests: ["hba1c", "glucose_fasting", "glucose_random"] },
  { label: "Cholesterol", value: "lipids", tests: ["ldl", "hdl", "triglycerides", "cholesterol_total"] },
  { label: "Liver", value: "liver", tests: ["alt", "ast", "alp"] },
  { label: "Thyroid", value: "thyroid", tests: ["tsh", "ft4", "ft3"] },
];

/**
 * Related tests stacked on one shared time axis, so a change in one can be read against the
 * others on the same dates. Only groups with at least two tests that have results are offered.
 */
export default function CompareTests({ tests }) {
  const [choice, setChoice] = useState(null);
  const byCode = Object.fromEntries(tests.map((t) => [t.code, t]));
  const groups = PRESETS.map((p) => ({ ...p, found: p.tests.map((c) => byCode[c]).filter(Boolean) })).filter(
    (p) => p.found.length >= 2,
  );
  if (!groups.length) return null;

  const group = groups.find((g) => g.value === choice) ?? groups[0];
  const xDomain = timeDomain(group.found.flatMap((t) => t.points));

  return (
    <section aria-labelledby="compare-heading" className="card mt-8 p-5 sm:p-6">
      <h2 id="compare-heading" className="display text-xl text-ink">Compare related tests</h2>
      <p className="mt-1 max-w-2xl text-sm leading-6 text-muted">
        These charts share the same dates, so you can read down the page to see what changed together. Lining tests up
        shows what happened at the same time. It does not show that one caused the other.
      </p>
      <div className="mt-4">
        <FilterChips
          label="Tests to compare"
          value={group.value}
          onChange={setChoice}
          options={groups.map((g) => ({ label: g.label, value: g.value }))}
        />
      </div>

      <div className="mt-5 space-y-5">
        {group.found.map((t, i) => (
          <div key={t.code} role="group" aria-label={t.name}>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
              <h3 className="text-base font-bold text-ink">
                {t.name} <span className="font-normal text-muted">({t.unit})</span>
              </h3>
              <span className="text-sm text-ink">
                Latest <strong>{formatValue(t.latest.value, t.decimals)}</strong>, {formatDay(t.latest.date)}
              </span>
              <ResultStatus label={t.status_label} flag={t.latest.flag} band={t.band} />
              {!t.latest.trusted && <UncheckedPill />}
            </div>
            <div className="mt-2">
              <TrendChart test={t} height={150} xDomain={xDomain} showKey={i === 0} />
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
