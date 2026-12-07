import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, AlertCircle, Info, X } from "lucide-react";
import { ToastContext } from "./toastContext";

const TONES = {
  ok: { Icon: CheckCircle2, className: "text-ok" },
  bad: { Icon: AlertCircle, className: "text-bad" },
  info: { Icon: Info, className: "text-info" },
};

const MAX_VISIBLE = 3;

/**
 * Small messages that confirm an action ("Access revoked") without taking over
 * the screen. Mount <ToastProvider> once near the top of the app, then call
 * useToast().toast("...") from any component.
 */
export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const nextId = useRef(0);
  const timers = useRef(new Map());

  const dismiss = useCallback((id) => {
    clearTimeout(timers.current.get(id));
    timers.current.delete(id);
    setItems((all) => all.filter((t) => t.id !== id));
  }, []);

  const toast = useCallback(
    (message, { tone = "ok", duration = 5000 } = {}) => {
      const id = ++nextId.current;
      setItems((all) => [...all.slice(-(MAX_VISIBLE - 1)), { id, message, tone }]);
      if (duration > 0) timers.current.set(id, setTimeout(() => dismiss(id), duration));
      return id;
    },
    [dismiss]
  );

  useEffect(() => {
    const pending = timers.current;
    return () => pending.forEach((timer) => clearTimeout(timer));
  }, []);

  const value = useMemo(() => ({ toast, dismiss }), [toast, dismiss]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      {/* Sits above the phone tab bar, bottom right on larger screens. */}
      <div
        aria-live="polite"
        className="pointer-events-none fixed inset-x-0 bottom-20 z-[60] flex flex-col items-center gap-2 px-4 md:bottom-6 md:items-end md:px-6"
      >
        {items.map((t) => {
          const { Icon, className } = TONES[t.tone] ?? TONES.ok;
          return (
            <div
              key={t.id}
              role={t.tone === "bad" ? "alert" : undefined}
              className="card pointer-events-auto flex w-full max-w-sm items-start gap-3 px-4 py-3"
            >
              <Icon aria-hidden="true" size={20} className={`mt-0.5 flex-shrink-0 ${className}`} />
              <p className="min-w-0 flex-1 text-sm font-semibold text-ink">{t.message}</p>
              <button
                type="button"
                onClick={() => dismiss(t.id)}
                aria-label="Dismiss message"
                className="focus-ring -m-1 flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-control text-muted hover:bg-inset hover:text-ink"
              >
                <X aria-hidden="true" size={16} />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}
