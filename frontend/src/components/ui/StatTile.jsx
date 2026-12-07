import { Link } from "react-router-dom";
import { Skeleton } from "./Skeleton";

const TONES = {
  brand: "bg-brand-subtle text-brand",
  ok: "bg-ok-subtle text-ok-ink",
  warn: "bg-warn-subtle text-warn-ink",
  bad: "bg-bad-subtle text-bad-ink",
  info: "bg-info-subtle text-info-ink",
  plain: "bg-plain-subtle text-plain-ink",
};

/**
 * One headline number with a label and an icon.
 *
 *   <StatTile icon={FileText} label="Records" value={24} />
 *   <StatTile icon={Clock} tone="warn" label="Awaiting review" value={2} to="/patient/reports" />
 *
 * Pass `loading` while the number is not known yet. Never show a made up
 * number: use `loading` or pass a text value such as "No records yet".
 */
export default function StatTile({ icon: Icon, label, value, hint, tone = "brand", to, loading = false }) {
  const body = (
    <>
      {Icon && (
        <span className={`flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-control ${TONES[tone] ?? TONES.brand}`}>
          <Icon aria-hidden="true" size={20} />
        </span>
      )}
      <span className="min-w-0 flex-1">
        <span className="block text-sm text-muted">{label}</span>
        {loading ? (
          <Skeleton className="mt-1.5 h-7 w-16" />
        ) : (
          <span className="display mt-0.5 block truncate text-2xl leading-8 tabular-nums text-ink">{value}</span>
        )}
        {hint && !loading && <span className="mt-0.5 block text-xs text-muted">{hint}</span>}
      </span>
    </>
  );

  const base = "card flex items-center gap-3.5 p-4";
  if (to) {
    return (
      <Link to={to} className={`${base} focus-ring transition-colors hover:border-line-strong`}>
        {body}
      </Link>
    );
  }
  return <div className={base}>{body}</div>;
}
