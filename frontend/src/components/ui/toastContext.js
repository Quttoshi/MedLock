import { createContext } from "react";

// Does nothing when no provider is mounted, so a component can call toast()
// without crashing in a test or the component gallery.
export const NOOP_TOAST = { toast: () => 0, dismiss: () => {} };

export const ToastContext = createContext(NOOP_TOAST);
