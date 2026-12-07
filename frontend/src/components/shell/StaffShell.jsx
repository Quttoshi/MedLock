import { useCallback, useEffect, useRef, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { Menu, PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import BrandMark from "./BrandMark";
import HeaderTools from "./HeaderTools";
import SkipLink from "./SkipLink";

const STORAGE_KEY = "medlock.sidebar.collapsed";

function readCollapsed() {
  try {
    return localStorage.getItem(STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

function SideLink({ link, collapsed, onNavigate }) {
  const NavIcon = link.Icon;
  return (
    <NavLink
      to={link.to}
      end={link.end}
      onClick={onNavigate}
      title={collapsed ? link.label : undefined}
      className={({ isActive }) =>
        `focus-ring flex min-h-[44px] items-center gap-3 rounded-control px-3 text-sm font-semibold transition-colors ${
          collapsed ? "justify-center" : ""
        } ${isActive ? "bg-brand-subtle text-brand-strong" : "text-ink-soft hover:bg-inset hover:text-ink"}`
      }
    >
      <NavIcon aria-hidden="true" size={20} strokeWidth={2} className="flex-shrink-0" />
      <span className={collapsed ? "sr-only" : ""}>{link.label}</span>
    </NavLink>
  );
}

function NavGroups({ groups, collapsed, onNavigate }) {
  return (
    <nav aria-label="Main" className="flex-1 overflow-y-auto px-3 py-2">
      {groups.map((group, i) => (
        <div key={group.label ?? i} className={i > 0 ? "mt-5" : ""}>
          {group.label &&
            (collapsed ? (
              i > 0 && <hr className="mb-3 border-line" />
            ) : (
              <p className="eyebrow mb-1.5 px-3">{group.label}</p>
            ))}
          <ul className="space-y-1">
            {group.links.map((link) => (
              <li key={link.to}>
                <SideLink link={link} collapsed={collapsed} onNavigate={onNavigate} />
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );
}

/**
 * Shell for the doctor, medical center and admin portals: a left sidebar
 * (collapsible on large screens, a drawer on small ones), a top bar with the
 * header tools, then the page.
 *
 * Pass `links` for one list, or `groups` ([{ label, links }]) for sections.
 */
export default function StaffShell({
  links = [],
  groups,
  homePath,
  notificationsPath,
  portalLabel,
  roleLabel,
  children,
}) {
  const sections = groups ?? [{ links }];
  const hasNav = sections.some((g) => g.links.length > 0);
  const location = useLocation();

  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [drawer, setDrawer] = useState({ open: false, path: location.pathname });
  // The drawer closes when the route changes, without an effect.
  const drawerOpen = drawer.open && drawer.path === location.pathname;
  const drawerRef = useRef(null);
  const menuBtnRef = useRef(null);

  const toggleCollapsed = () => {
    setCollapsed((v) => {
      const next = !v;
      try {
        localStorage.setItem(STORAGE_KEY, next ? "1" : "0");
      } catch {
        /* storage blocked: the choice just is not remembered */
      }
      return next;
    });
  };

  const closeDrawer = useCallback(() => {
    setDrawer((d) => ({ ...d, open: false }));
    menuBtnRef.current?.focus();
  }, []);

  // Drawer: Esc closes, Tab stays inside, focus moves in on open.
  useEffect(() => {
    if (!drawerOpen) return undefined;
    const root = drawerRef.current;
    const focusables = () =>
      root ? [...root.querySelectorAll("a[href], button:not([disabled])")] : [];
    focusables()[0]?.focus();
    const onKey = (e) => {
      if (e.key === "Escape") {
        closeDrawer();
        return;
      }
      if (e.key !== "Tab") return;
      const items = focusables();
      if (items.length === 0) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [drawerOpen, closeDrawer]);

  return (
    <div className="dash min-h-screen bg-canvas font-sans text-ink">
      <SkipLink />

      {/* Sidebar, large screens */}
      {hasNav && (
        <aside
          className={`fixed inset-y-0 left-0 z-30 hidden flex-col border-r border-line bg-surface lg:flex ${
            collapsed ? "w-[4.5rem]" : "w-64"
          }`}
        >
          <div className={`flex h-16 items-center border-b border-line ${collapsed ? "justify-center" : "px-5"}`}>
            <BrandMark to={homePath} compact={collapsed} />
          </div>
          {!collapsed && portalLabel && <p className="px-5 pb-1 pt-4 text-sm font-semibold text-muted">{portalLabel}</p>}
          <NavGroups groups={sections} collapsed={collapsed} />
          <div className="border-t border-line p-3">
            <button
              type="button"
              onClick={toggleCollapsed}
              aria-pressed={collapsed}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              className={`focus-ring flex min-h-[44px] w-full items-center gap-3 rounded-control px-3 text-sm font-semibold text-muted transition-colors hover:bg-inset hover:text-ink ${
                collapsed ? "justify-center" : ""
              }`}
            >
              {collapsed ? (
                <PanelLeftOpen aria-hidden="true" size={20} />
              ) : (
                <>
                  <PanelLeftClose aria-hidden="true" size={20} />
                  Collapse
                </>
              )}
            </button>
          </div>
        </aside>
      )}

      {/* Drawer, small screens */}
      {hasNav && drawerOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-deep/50" aria-hidden="true" onClick={closeDrawer} />
          <aside
            ref={drawerRef}
            role="dialog"
            aria-modal="true"
            aria-label="Navigation"
            className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col bg-surface shadow-card"
          >
            <div className="flex h-16 items-center justify-between border-b border-line px-5">
              <BrandMark to={homePath} />
              <button
                type="button"
                onClick={closeDrawer}
                aria-label="Close menu"
                className="focus-ring flex h-10 w-10 items-center justify-center rounded-control text-ink hover:bg-inset"
              >
                <X aria-hidden="true" size={20} />
              </button>
            </div>
            {portalLabel && <p className="px-5 pb-1 pt-4 text-sm font-semibold text-muted">{portalLabel}</p>}
            <NavGroups groups={sections} collapsed={false} onNavigate={closeDrawer} />
          </aside>
        </div>
      )}

      <div className={hasNav ? (collapsed ? "lg:pl-[4.5rem]" : "lg:pl-64") : ""}>
        <header className="dash-top sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-line bg-surface/90 px-4 backdrop-blur md:px-8">
          {hasNav ? (
            <button
              ref={menuBtnRef}
              type="button"
              onClick={() => setDrawer({ open: true, path: location.pathname })}
              aria-label="Open menu"
              aria-haspopup="dialog"
              className="focus-ring flex h-10 w-10 items-center justify-center rounded-control text-ink hover:bg-inset lg:hidden"
            >
              <Menu aria-hidden="true" size={22} />
            </button>
          ) : (
            <BrandMark to={homePath} />
          )}
          {hasNav && <BrandMark to={homePath} compact className="lg:hidden" />}
          {portalLabel && <p className="hidden text-sm font-semibold text-muted sm:block lg:hidden">{portalLabel}</p>}
          <div className="ml-auto">
            <HeaderTools notificationsPath={notificationsPath} roleLabel={roleLabel ?? portalLabel} />
          </div>
        </header>
        <main id="main" className="app-main mx-auto w-full max-w-[1280px]">
          {children}
        </main>
      </div>
    </div>
  );
}
