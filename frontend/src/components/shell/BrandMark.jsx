import { NavLink } from "react-router-dom";
import { Lock } from "lucide-react";

/** The MedLock logo as a link to a portal's home page. `compact` shows only the lock. */
export default function BrandMark({ to, compact = false, className = "" }) {
  return (
    <NavLink
      to={to}
      aria-label="MedLock home"
      className={`focus-ring flex items-center gap-2 rounded-control ${className}`}
    >
      <span className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-control bg-brand text-brand-on">
        <Lock aria-hidden="true" size={18} strokeWidth={2.4} />
      </span>
      {!compact && (
        <span className="display text-xl leading-none text-ink">
          med<span className="text-brand">lock</span>
        </span>
      )}
    </NavLink>
  );
}
