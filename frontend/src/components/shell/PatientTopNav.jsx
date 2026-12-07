import { NavLink } from "react-router-dom";
import BrandMark from "./BrandMark";
import HeaderTools from "./HeaderTools";
import { PATIENT_LINKS } from "./patientLinks";

// Top bar for the patient screens: logo, the main areas as pills from `md` up
// (phones use the bottom tab bar instead), then the header tools.
export default function PatientTopNav() {
  return (
    <header className="dash-top sticky top-0 z-20 border-b border-line bg-surface/90 backdrop-blur">
      <div className="mx-auto flex h-16 w-full max-w-[1280px] items-center gap-4 px-4 md:px-8">
        <BrandMark to="/patient/dashboard" />
        <nav aria-label="Main" className="ml-4 hidden items-center gap-1 md:flex">
          {PATIENT_LINKS.map((link) => {
            const NavIcon = link.Icon;
            const { to, end, label } = link;
            return (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `focus-ring flex min-h-[40px] items-center gap-2 whitespace-nowrap rounded-full px-4 text-sm font-semibold transition-colors ${
                  isActive ? "bg-brand-subtle text-brand-strong" : "text-ink-soft hover:bg-inset hover:text-ink"
                }`
              }
            >
              <NavIcon aria-hidden="true" size={17} strokeWidth={2} />
              {label}
            </NavLink>
            );
          })}
        </nav>
        <div className="ml-auto">
          <HeaderTools notificationsPath="/patient/notifications" roleLabel="Patient" />
        </div>
      </div>
    </header>
  );
}
