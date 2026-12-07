import { useRef, useState, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { LogOut } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { initials } from "../../adapters/patientStory";
import { useDismiss } from "./useDismiss";

export default function AvatarMenu({ roleLabel }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const close = useCallback(() => setOpen(false), []);
  useDismiss(ref, open, close);

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="true"
        aria-expanded={open}
        aria-label="Account menu"
        className="focus-ring flex h-11 w-11 items-center justify-center rounded-full bg-brand text-sm font-bold text-brand-on transition-colors hover:bg-brand-strong"
      >
        {initials(user?.name)}
      </button>

      {open && (
        <div className="absolute right-0 top-12 z-50 w-64 overflow-hidden rounded-card border border-line bg-surface shadow-card">
          <div className="border-b border-line px-5 py-4">
            <p className="h3 truncate !text-lg">{user?.name || "Your account"}</p>
            {user?.email && <p className="mt-0.5 truncate text-sm text-muted">{user.email}</p>}
            {roleLabel && <span className="pill pill-brand mt-2">{roleLabel}</span>}
          </div>
          <div className="p-2">
            <button
              type="button"
              onClick={handleLogout}
              className="focus-ring flex w-full items-center gap-3 min-h-[44px] rounded-control px-3 py-2.5 text-left text-sm font-semibold text-bad-ink transition-colors hover:bg-bad-subtle"
            >
              <LogOut aria-hidden="true" size={18} strokeWidth={2} />
              Sign out
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
