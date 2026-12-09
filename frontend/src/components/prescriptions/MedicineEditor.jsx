import { Trash2, Undo2 } from "lucide-react";
import { BoxCrop } from "./PageView";

/**
 * One medicine while correcting: name, strength, when to take it, the dose as written and a
 * note. Model-read medicines are removed by marking them (so the reading keeps its history);
 * medicines added by hand are simply dropped.
 */
export default function MedicineEditor({ item, number, labels, pageSrc, pageSize, error, onChange, onRemove }) {
  const id = item.id || item._key;
  const set = (key) => (e) => onChange({ ...item, [key]: e.target.value });
  const toggle = (code) =>
    onChange({
      ...item,
      schedule: item.schedule.includes(code) ? item.schedule.filter((s) => s !== code) : [...item.schedule, code],
    });

  if (item.removed) {
    return (
      <li className="flex flex-wrap items-center justify-between gap-3 py-3">
        <p className="text-sm text-muted">
          <span className="line-through">{item.name || item.read_text}</span> will be removed.
        </p>
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => onChange({ ...item, removed: false })}>
          <Undo2 aria-hidden="true" size={16} />
          Keep it
        </button>
      </li>
    );
  }

  return (
    <li className="py-4">
      <fieldset className="grid gap-3">
        <legend className="mb-2 flex w-full flex-wrap items-center gap-2 text-sm font-bold text-ink">
          <span className="flex h-6 min-w-6 items-center justify-center rounded-full bg-brand px-1.5 text-xs text-brand-on">
            {number}
          </span>
          {item.source === "added" ? "Added by hand" : "Medicine"}
          {item.box && (
            <span className="ml-1 inline-flex items-center gap-2 font-normal text-muted">
              read from <BoxCrop src={pageSrc} box={item.box} pageSize={pageSize} height={32} />
            </span>
          )}
        </legend>

        <div className="grid gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <div>
            <label htmlFor={`rx-name-${id}`} className="field-label">Medicine name</label>
            <input
              id={`rx-name-${id}`}
              className="field"
              value={item.name}
              maxLength={120}
              onChange={set("name")}
              aria-invalid={error ? "true" : undefined}
              aria-describedby={error ? `rx-name-err-${id}` : undefined}
            />
            {error && <p id={`rx-name-err-${id}`} className="field-error">{error}</p>}
          </div>
          <div>
            <label htmlFor={`rx-strength-${id}`} className="field-label">Strength</label>
            <input
              id={`rx-strength-${id}`}
              className="field"
              placeholder="e.g. 500mg"
              value={item.strength}
              maxLength={60}
              onChange={set("strength")}
            />
          </div>
        </div>

        <div role="group" aria-labelledby={`rx-when-${id}`}>
          <p id={`rx-when-${id}`} className="field-label">When to take it</p>
          <div className="flex flex-wrap gap-2">
            {Object.entries(labels).map(([code, label]) => {
              const on = item.schedule.includes(code);
              return (
                <button
                  key={code}
                  type="button"
                  aria-pressed={on}
                  onClick={() => toggle(code)}
                  className={`focus-ring rounded-full border px-3 py-1.5 text-sm font-semibold transition-colors ${
                    on
                      ? "border-brand bg-brand-subtle text-brand"
                      : "border-line bg-surface text-ink-soft hover:border-line-strong hover:text-ink"
                  }`}
                >
                  {label}
                </button>
              );
            })}
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor={`rx-dose-${id}`} className="field-label">Dose as written</label>
            <input
              id={`rx-dose-${id}`}
              className="field"
              placeholder="e.g. 1+0+1 for 5 days"
              value={item.dose_text}
              maxLength={200}
              onChange={set("dose_text")}
            />
          </div>
          <div>
            <label htmlFor={`rx-note-${id}`} className="field-label">Note</label>
            <input
              id={`rx-note-${id}`}
              className="field"
              placeholder="e.g. with food"
              value={item.note}
              maxLength={300}
              onChange={set("note")}
            />
          </div>
        </div>

        <div>
          <button type="button" className="btn btn-ghost btn-sm text-bad-ink" onClick={onRemove}>
            <Trash2 aria-hidden="true" size={16} />
            Remove this medicine
          </button>
        </div>
      </fieldset>
    </li>
  );
}
