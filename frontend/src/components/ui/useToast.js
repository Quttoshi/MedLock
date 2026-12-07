import { useContext } from "react";
import { ToastContext } from "./toastContext";

/**
 * const { toast } = useToast();
 * toast("Access revoked");                      // green, disappears after 5 seconds
 * toast("Could not save", { tone: "bad" });     // red, read out straight away
 */
export function useToast() {
  return useContext(ToastContext);
}
