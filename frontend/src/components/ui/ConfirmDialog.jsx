import { useEffect, useId, useRef } from "react";

/**
 * Confirmation for actions that are hard to undo. Say what will happen in
 * plain words ("Dr. Sara will lose access straight away"), not just "Are you
 * sure?". It uses the native <dialog>, so focus stays inside while it is open,
 * Esc closes it, and focus returns to the button that opened it.
 *
 *   <ConfirmDialog
 *     open={target !== null}
 *     title="Revoke Dr. Sara's access?"
 *     confirmLabel="Revoke access"
 *     tone="danger"
 *     onConfirm={revoke}
 *     onCancel={() => setTarget(null)}
 *   >
 *     Dr. Sara will lose access to your records straight away.
 *   </ConfirmDialog>
 *
 * Cancel comes first in the tab order, so a quick Enter never confirms by accident.
 */
export default function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  tone = "brand",
  busy = false,
  onConfirm,
  onCancel,
}) {
  const ref = useRef(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  const cancel = () => {
    if (!busy) onCancel?.();
  };

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(event) => {
        // Esc. The parent decides whether to close by changing `open`.
        event.preventDefault();
        cancel();
      }}
      onClick={(event) => {
        // A click on the dimmed area outside the box.
        if (event.target === ref.current) cancel();
      }}
      className="m-auto w-[calc(100%-2rem)] max-w-md rounded-card border border-line bg-surface p-0 text-ink shadow-card backdrop:bg-black/50"
    >
      <div className="p-6">
        <h2 id={titleId} className="h3">
          {title}
        </h2>
        {children && <div className="mt-2 text-base text-ink-soft">{children}</div>}
        <div className="mt-6 flex flex-wrap justify-end gap-3">
          <button type="button" onClick={cancel} disabled={busy} className="btn btn-secondary">
            {cancelLabel}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={busy}
            className={`btn ${tone === "danger" ? "btn-danger" : "btn-primary"}`}
          >
            {busy ? "Please wait..." : confirmLabel}
          </button>
        </div>
      </div>
    </dialog>
  );
}
