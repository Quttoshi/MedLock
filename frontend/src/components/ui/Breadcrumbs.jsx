import { Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";

/**
 * Where the person is, as links back up the tree. The last item is the current
 * page, so it needs no link: <Breadcrumbs items={[{ label: "Records", to: "/patient/reports" }, { label: "Blood test" }]} />
 */
export default function Breadcrumbs({ items, className = "" }) {
  if (!items?.length) return null;
  return (
    <nav aria-label="Breadcrumb" className={className}>
      <ol className="flex flex-wrap items-center gap-1 text-sm text-muted">
        {items.map((crumb, i) => {
          const last = i === items.length - 1;
          return (
            <li key={`${crumb.label}-${i}`} className="flex min-w-0 items-center gap-1">
              {crumb.to && !last ? (
                <Link to={crumb.to} className="focus-ring rounded font-semibold text-ink-soft hover:text-brand hover:underline">
                  {crumb.label}
                </Link>
              ) : (
                <span aria-current={last ? "page" : undefined} className={`truncate ${last ? "font-semibold text-ink" : ""}`}>
                  {crumb.label}
                </span>
              )}
              {!last && <ChevronRight aria-hidden="true" size={14} className="flex-shrink-0" />}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
