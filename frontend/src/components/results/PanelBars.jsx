import { countResults, countText } from "../../utils/results";
import "../../styles/charts.css";

function Bar({ count }) {
  const ordinary = count.outside - count.critical;
  const parts = [
    { key: "ok", n: count.inRange, cls: "pb-seg-ok" },
    { key: "warn", n: ordinary, cls: "pb-seg-warn" },
    { key: "bad", n: count.critical, cls: "pb-seg-bad" },
    { key: "open", n: count.unchecked, cls: "pb-seg-open" },
  ].filter((p) => p.n > 0);
  return (
    <span className="pb-bar" aria-hidden="true">
      {parts.length ? (
        parts.map((p) => <span key={p.key} className={`pb-seg ${p.cls}`} style={{ flexGrow: p.n }} />)
      ) : (
        <span className="pb-empty" />
      )}
    </span>
  );
}

/**
 * One bar per body system, split into tests in range, outside range, critical and not yet
 * checked. Choosing a row filters the page to that system. The counts are written out
 * beside each bar, so colour is never the only way to read it.
 */
export default function PanelBars({ panels, value, onChange }) {
  const rows = [
    { code: "all", name: "Everything", count: countResults(panels.flatMap((p) => p.tests)) },
    ...panels.map((p) => ({ code: p.code, name: p.name, count: countResults(p.tests) })),
  ];
  return (
    <div className="panel-bars">
      <ul role="group" aria-label="Body system">
        {rows.map((r) => (
          <li key={r.code}>
            <button
              type="button"
              aria-pressed={value === r.code}
              onClick={() => onChange(r.code)}
              className={`w-full rounded-control px-2 py-2 text-left transition-colors hover:bg-inset focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand ${
                value === r.code ? "bg-inset ring-1 ring-line-strong" : ""
              }`}
            >
              <span className="flex items-baseline justify-between gap-3">
                <span className="text-sm font-semibold text-ink">{r.name}</span>
                <span className="text-right text-xs tabular-nums text-muted">{countText(r.count)}</span>
              </span>
              <span className="mt-1.5 block">
                <Bar count={r.count} />
              </span>
            </button>
          </li>
        ))}
      </ul>
      <p className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted" aria-hidden="true">
        <span className="inline-flex items-center gap-1.5"><i className="pb-swatch pb-seg-ok" />In range</span>
        <span className="inline-flex items-center gap-1.5"><i className="pb-swatch pb-seg-warn" />Outside range</span>
        <span className="inline-flex items-center gap-1.5"><i className="pb-swatch pb-seg-bad" />Critical</span>
        <span className="inline-flex items-center gap-1.5"><i className="pb-swatch pb-seg-open" />Not yet checked</span>
      </p>
    </div>
  );
}
