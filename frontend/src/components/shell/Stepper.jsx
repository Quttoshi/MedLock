import { Check } from "lucide-react";

/**
 * Progress through a short form. `steps` is a list of labels, `current` the
 * zero based index of the open step. Done steps show a check, so the state is
 * never colour only.
 */
export default function Stepper({ steps, current }) {
  return (
    <ol className="mt-6 flex items-center gap-2" aria-label="Progress">
      {steps.map((label, i) => {
        const done = i < current;
        const active = i === current;
        return (
          <li key={label} className="flex min-w-0 flex-1 items-center gap-2" aria-current={active ? "step" : undefined}>
            <span
              className={`flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full text-sm font-bold ${
                done
                  ? "bg-brand text-brand-on"
                  : active
                    ? "border-2 border-brand bg-brand-subtle text-brand-strong"
                    : "border border-line-strong text-muted"
              }`}
            >
              {done ? <Check aria-hidden="true" size={16} strokeWidth={3} /> : i + 1}
            </span>
            <span className={`truncate text-sm font-semibold ${active ? "text-ink" : "text-muted"}`}>
              {label}
              <span className="sr-only">{done ? " (done)" : active ? " (current step)" : ""}</span>
            </span>
            {i < steps.length - 1 && <span aria-hidden="true" className="h-px min-w-3 flex-1 bg-line-strong" />}
          </li>
        );
      })}
    </ol>
  );
}
