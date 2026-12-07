import { NavLink } from "react-router-dom";
import { PATIENT_LINKS } from "./patientLinks";

// Bottom tab bar for patients on phones. Hidden from `md` up, where the top bar has the links.
export default function MobileTabBar() {
  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-surface pb-[env(safe-area-inset-bottom)] md:hidden"
    >
      <ul className="mx-auto flex max-w-xl items-stretch justify-around">
        {PATIENT_LINKS.map((link) => {
          const TabIcon = link.Icon;
          const { to, end, label } = link;
          return (
          <li key={to} className="flex-1">
            <NavLink
              to={to}
              end={end}
              className={({ isActive }) =>
                `focus-ring flex min-h-[56px] flex-col items-center justify-center gap-0.5 px-1 text-xs font-semibold transition-colors ${
                  isActive ? "text-brand-strong" : "text-muted hover:text-ink"
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <span
                    className={`flex h-7 w-12 items-center justify-center rounded-full transition-colors ${
                      isActive ? "bg-brand-subtle" : ""
                    }`}
                  >
                    <TabIcon aria-hidden="true" size={20} strokeWidth={2} />
                  </span>
                  {label}
                </>
              )}
            </NavLink>
          </li>
          );
        })}
      </ul>
    </nav>
  );
}
