import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CircleDashed,
  Info,
  Loader2,
  Pencil,
  Pill,
  Plus,
  RotateCw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import StatusPill from "../ui/StatusPill";
import ConfirmDialog from "../ui/ConfirmDialog";
import { useToast } from "../ui/useToast";
import { parseServerDate } from "../../utils/dates";
import PageView, { BoxCrop } from "./PageView";
import MedicineEditor from "./MedicineEditor";
import AccuracyNote from "./AccuracyNote";

const POLL_MS = 5000;

// The pipeline's reasons, in the words a patient would use.
const REASON_TEXT = {
  "unsure this is a medicine": "May not be a medicine",
  "handwriting hard to read": "Handwriting hard to read",
  "not in drug list": "Not in MedLock's medicine list",
  "closest drug-list name is uncertain": "Unsure which medicine this is",
  "no dose found": "No dose found next to it",
  "Urdu dose unclear": "Urdu instruction unclear",
  "dose hard to read": "Dose hard to read",
  "dose meaning not recognised": "Dose not understood",
};

const formatDay = (value) =>
  value
    ? parseServerDate(value).toLocaleDateString("en-PK", { day: "numeric", month: "long", year: "numeric" })
    : "";

const doctorName = (name) => (!name ? "a doctor" : /^dr\.?\s/i.test(name) ? name : `Dr. ${name}`);

// Only the fields people may change go back to the server; it keeps the model's fields by id.
const toPayload = (items) =>
  items.map(({ id, name, strength, schedule, dose_text, note, removed }) => ({
    ...(id ? { id } : {}),
    name: name.trim(),
    strength,
    schedule,
    dose_text,
    note,
    removed: !!removed,
  }));

/**
 * A handwritten prescription read by MedLock: the page with the medicines it found, and the
 * list of medicines. The reading is only a suggestion until a doctor verifies it. Patients and
 * doctors with access (`canEdit`) can correct it; a doctor (`verify` given) can verify it.
 * `load` and `loadPage` must be stable functions (useCallback). Renders nothing for reports
 * that were not read as prescriptions.
 */
export default function PrescriptionReading({ token, load, loadPage, save, retry, verify, canEdit = false, role = "patient" }) {
  const { toast } = useToast();
  const [reading, setReading] = useState(null);
  const [missing, setMissing] = useState(false);
  const [loadFailed, setLoadFailed] = useState(false);
  const [tick, setTick] = useState(0);
  const [pageSrc, setPageSrc] = useState(null);
  const [pageFailed, setPageFailed] = useState(false);
  const [draft, setDraft] = useState(null); // the items being corrected; null when not correcting
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);
  const [confirmVerify, setConfirmVerify] = useState(false);
  const [activeId, setActiveId] = useState(null);

  useEffect(() => {
    let alive = true;
    load()
      .then((res) => {
        if (!alive) return;
        setReading(res.data);
        setLoadFailed(false);
      })
      .catch((err) => {
        if (!alive) return;
        if (err.response?.status === 404) setMissing(true);
        else setLoadFailed(true);
      });
    return () => {
      alive = false;
    };
  }, [load, tick]);

  // While the models are reading the page, look again every few seconds.
  const waiting = reading?.status === "pending" || reading?.status === "processing";
  useEffect(() => {
    if (!waiting) return undefined;
    const timer = setTimeout(() => setTick((n) => n + 1), POLL_MS);
    return () => clearTimeout(timer);
  }, [waiting, tick]);

  const haveReading = !!reading;
  useEffect(() => {
    if (!haveReading) return undefined;
    let alive = true;
    let url = null;
    loadPage()
      .then((res) => {
        if (!alive) return;
        url = URL.createObjectURL(res.data);
        setPageSrc(url);
      })
      .catch(() => alive && setPageFailed(true));
    return () => {
      alive = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [haveReading, loadPage]);

  // Kept medicines are numbered 1, 2, 3... in the list and on the page alike.
  let n = 0;
  const numbered = (draft ?? reading?.items ?? []).map((item) => ({ item, number: item.removed ? null : ++n }));
  const kept = numbered.filter((m) => !m.item.removed);

  if (missing) return null;
  if (!reading) {
    return loadFailed ? (
      <section className="card card-pad">
        <p className="text-sm text-muted">The medicines read from this prescription could not be loaded.</p>
      </section>
    ) : null;
  }

  const read = reading.status === "unverified" || reading.status === "verified";
  const labels = reading.schedule_labels || {};
  const editing = draft !== null;

  const select = (id) => {
    setActiveId(id);
    document.getElementById(`rx-item-${id}`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  };

  const startEditing = () => {
    setDraft(reading.items.map((it) => ({ ...it, schedule: [...(it.schedule || [])] })));
    setErrors({});
  };

  const addMedicine = () =>
    setDraft((d) => [
      ...d,
      { _key: `new-${Date.now()}`, source: "added", name: "", strength: "", schedule: [], dose_text: "", note: "", removed: false, box: null },
    ]);

  const updateAt = (index, next) => setDraft((d) => d.map((it, i) => (i === index ? next : it)));

  // A medicine the models read is marked removed; one added by hand is simply dropped.
  const removeAt = (index) =>
    setDraft((d) => (d[index].id ? d.map((it, i) => (i === index ? { ...it, removed: true } : it)) : d.filter((_, i) => i !== index)));

  const submit = async () => {
    const found = {};
    draft.forEach((it) => {
      if (!it.removed && !it.name.trim()) found[it.id || it._key] = "Enter the medicine's name, or remove it.";
    });
    setErrors(found);
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      const res = await save(toPayload(draft));
      setReading(res.data);
      setDraft(null);
      toast(
        role === "doctor"
          ? "Corrections saved. Verify the prescription when it is right."
          : "Corrections saved. A doctor you share it with can now verify it."
      );
    } catch (err) {
      toast(err.response?.data?.detail || "Could not save. Please try again.", { tone: "bad" });
    } finally {
      setBusy(false);
    }
  };

  const doVerify = async () => {
    setBusy(true);
    try {
      const res = await verify();
      setReading(res.data);
      toast("Prescription verified.");
    } catch (err) {
      toast(err.response?.data?.detail || "Could not verify. Please try again.", { tone: "bad" });
    } finally {
      setBusy(false);
      setConfirmVerify(false);
    }
  };

  const doRetry = async () => {
    setBusy(true);
    try {
      const res = await retry();
      setReading(res.data);
    } catch (err) {
      toast(err.response?.data?.detail || "Could not start reading again.", { tone: "bad" });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card card-pad" aria-labelledby="rx-heading">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="rx-heading" className="display flex items-center gap-2.5 text-xl text-ink">
            <Pill aria-hidden="true" size={22} className="text-brand" />
            Medicines
          </h2>
          <p className="mt-1 text-sm text-muted">
            Read from the handwriting by MedLock
            {read ? ` · ${kept.length} ${kept.length === 1 ? "medicine" : "medicines"}` : ""}
          </p>
        </div>
        <StatusBadge status={reading.status} />
      </div>

      {waiting && (
        <div role="status" className="card-inset mt-5 flex items-center gap-3 p-4 text-sm text-ink-soft">
          <Loader2 aria-hidden="true" size={20} className="animate-spin text-brand" />
          MedLock is reading the handwriting. This usually takes under a minute, and this page updates by itself.
        </div>
      )}

      {reading.status === "failed" && (
        <FailedNotice reading={reading} canRetry={!!retry} busy={busy} onRetry={doRetry} />
      )}

      {read && (
        <>
          <StatusBanner reading={reading} role={role} />

          {reading.warnings?.length > 0 && (
            <ul className="mt-3 space-y-2">
              {reading.warnings.map((w) => (
                <li key={w.code} className="flex gap-2.5 rounded-xl bg-info-subtle p-3.5 text-sm leading-6 text-info-ink">
                  <Info aria-hidden="true" size={18} className="mt-0.5 flex-shrink-0" />
                  {w.message}
                </li>
              ))}
            </ul>
          )}

          <div className="mt-5 grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
            <div className="lg:sticky lg:top-4 lg:self-start">
              {pageFailed ? (
                <div className="card-inset p-4 text-sm text-muted">The page image could not be shown.</div>
              ) : (
                <PageView
                  src={pageSrc}
                  pageSize={reading.page_size}
                  medicines={kept}
                  activeId={activeId}
                  onSelect={select}
                />
              )}
            </div>

            <div className="min-w-0">
              {editing && reading.status === "verified" && (
                <p className="mb-2 rounded-xl bg-warn-subtle p-3.5 text-sm leading-6 text-warn-ink">
                  Saving changes removes the doctor's verification until a doctor checks it again.
                </p>
              )}

              {editing ? (
                <ul className="divide-y divide-line">
                  {numbered.map(({ item, number }, index) => (
                    <MedicineEditor
                      key={item.id || item._key}
                      item={item}
                      number={number}
                      labels={labels}
                      pageSrc={pageSrc}
                      pageSize={reading.page_size}
                      error={errors[item.id || item._key]}
                      onChange={(next) => updateAt(index, next)}
                      onRemove={() => removeAt(index)}
                    />
                  ))}
                </ul>
              ) : kept.length ? (
                <ul className="divide-y divide-line">
                  {kept.map(({ item, number }) => (
                    <MedicineRow
                      key={item.id}
                      item={item}
                      number={number}
                      labels={labels}
                      pageSrc={pageSrc}
                      pageSize={reading.page_size}
                      showReview={reading.status === "unverified"}
                      active={item.id === activeId}
                      onActivate={() => setActiveId(item.id)}
                    />
                  ))}
                </ul>
              ) : (
                <p className="card-inset p-4 text-sm text-muted">
                  No medicines are listed.{canEdit ? " Use “Correct medicines” to add them." : ""}
                </p>
              )}

              {!editing && reading.unlinked_doses?.length > 0 && (
                <p className="mt-3 text-xs text-muted">
                  {reading.unlinked_doses.length} dose{" "}
                  {reading.unlinked_doses.length === 1 ? "instruction" : "instructions"} on the page could not be matched
                  to a medicine.
                </p>
              )}

              {canEdit && (
                <div className="mt-5 flex flex-wrap items-center gap-2">
                  {editing ? (
                    <>
                      <button type="button" className="btn btn-ghost btn-sm" onClick={addMedicine} disabled={busy}>
                        <Plus aria-hidden="true" size={16} />
                        Add medicine
                      </button>
                      <span className="flex-1" />
                      <button type="button" className="btn btn-ghost" onClick={() => setDraft(null)} disabled={busy}>
                        Cancel
                      </button>
                      <button type="button" className="btn btn-primary" onClick={submit} disabled={busy}>
                        {busy ? "Saving..." : "Save corrections"}
                      </button>
                    </>
                  ) : (
                    <>
                      <button type="button" className="btn btn-secondary" onClick={startEditing}>
                        <Pencil aria-hidden="true" size={16} />
                        Correct medicines
                      </button>
                      {verify && reading.status === "unverified" && (
                        <button
                          type="button"
                          className="btn btn-primary"
                          onClick={() => setConfirmVerify(true)}
                          disabled={!kept.length}
                        >
                          <ShieldCheck aria-hidden="true" size={16} />
                          Verify prescription
                        </button>
                      )}
                    </>
                  )}
                </div>
              )}
            </div>
          </div>
        </>
      )}

      <AccuracyNote token={token} />

      {verify && (
        <ConfirmDialog
          open={confirmVerify}
          title="Verify this prescription?"
          confirmLabel="Verify"
          busy={busy}
          onConfirm={doVerify}
          onCancel={() => setConfirmVerify(false)}
        >
          You confirm that the {kept.length} {kept.length === 1 ? "medicine" : "medicines"} listed, with their strengths
          and doses, match what the prescribing doctor wrote. Your name is shown with it, and the patient sees it as
          verified.
        </ConfirmDialog>
      )}
    </section>
  );
}

function StatusBadge({ status }) {
  if (status === "verified") return <StatusPill tone="ok" icon={ShieldCheck}>Verified by a doctor</StatusPill>;
  if (status === "unverified") return <StatusPill tone="warn" icon={CircleDashed}>Not verified</StatusPill>;
  if (status === "failed") return <StatusPill tone="bad" icon={ShieldAlert}>Not read</StatusPill>;
  return <StatusPill tone="info" icon={Loader2}>Reading</StatusPill>;
}

function StatusBanner({ reading, role }) {
  if (reading.status === "verified") {
    return (
      <p className="mt-5 flex gap-2.5 rounded-xl bg-ok-subtle p-3.5 text-sm leading-6 text-ok-ink">
        <ShieldCheck aria-hidden="true" size={18} className="mt-0.5 flex-shrink-0" />
        <span>
          Verified by <strong>{doctorName(reading.verified_by)}</strong>
          {reading.verified_at ? ` on ${formatDay(reading.verified_at)}` : ""}. The medicines below were checked
          against the handwritten prescription.
        </span>
      </p>
    );
  }
  return (
    <p className="mt-5 flex gap-2.5 rounded-xl bg-warn-subtle p-3.5 text-sm leading-6 text-warn-ink">
      <AlertTriangle aria-hidden="true" size={18} className="mt-0.5 flex-shrink-0" />
      <span>
        <strong>Not verified yet.</strong>{" "}
        {role === "doctor"
          ? "MedLock read this handwriting automatically and it can be wrong. Compare each medicine with the page, correct anything that is wrong, then verify it."
          : "MedLock read this handwriting automatically and it can be wrong. Check each medicine against the page and correct anything that is wrong. A doctor you share it with can then verify it. Do not rely on it until then."}
        {reading.edited_at ? ` Last corrected ${formatDay(reading.edited_at)}.` : ""}
      </span>
    </p>
  );
}

function FailedNotice({ reading, canRetry, busy, onRetry }) {
  const unavailable = /not installed|turned off|needs torch|could not be loaded/i.test(reading.error_message || "");
  return (
    <div role="alert" className="mt-5 rounded-xl bg-bad-subtle p-4 text-sm leading-6 text-bad-ink">
      <p className="font-semibold">
        {unavailable
          ? "Prescription reading is not available on this server right now."
          : "MedLock could not read this prescription."}
      </p>
      <p className="mt-1">
        The file is stored safely and can still be downloaded.{" "}
        {canRetry ? "You can ask MedLock to try again." : "The patient can ask MedLock to try again."}
      </p>
      {canRetry && (
        <button type="button" className="btn btn-secondary btn-sm mt-3" onClick={onRetry} disabled={busy}>
          <RotateCw aria-hidden="true" size={16} />
          {busy ? "Starting..." : "Try again"}
        </button>
      )}
      {reading.error_message && (
        <details className="mt-3">
          <summary className="cursor-pointer text-xs font-semibold">Technical details</summary>
          <p className="hash mt-1 !text-bad-ink">{reading.error_message}</p>
        </details>
      )}
    </div>
  );
}

function MedicineRow({ item, number, labels, pageSrc, pageSize, showReview, active, onActivate }) {
  const readDiffers = item.read_text && item.read_text.toLowerCase() !== item.name.toLowerCase();
  const reasons = showReview && item.needs_review ? item.reasons || [] : [];
  return (
    <li
      id={`rx-item-${item.id}`}
      onMouseEnter={onActivate}
      onFocus={onActivate}
      className={`-mx-3 flex gap-3 rounded-xl px-3 py-4 transition-colors ${active ? "bg-brand-subtle/60" : ""}`}
    >
      <span
        aria-hidden="true"
        className="mt-0.5 flex h-6 min-w-6 flex-shrink-0 items-center justify-center rounded-full bg-brand px-1.5 text-xs font-bold text-brand-on"
      >
        {number}
      </span>
      <div className="min-w-0 flex-1 space-y-2">
        <p className="font-bold text-ink">
          <span className="sr-only">Medicine {number}: </span>
          {item.name}
          {item.strength && <span className="ml-2 text-sm font-normal text-muted">{item.strength}</span>}
          {item.source === "added" && <span className="ml-2 text-xs font-normal text-muted">(added by hand)</span>}
        </p>

        {item.box && (
          <p className="flex flex-wrap items-center gap-2 text-xs text-muted">
            <BoxCrop src={pageSrc} box={item.box} pageSize={pageSize} />
            {readDiffers && <span>read as “{item.read_text}”</span>}
          </p>
        )}

        {item.schedule?.length ? (
          <ul className="flex flex-wrap gap-1.5" aria-label="When to take it">
            {item.schedule.map((code) => (
              <li key={code} className="pill pill-plain">
                {labels[code] || code}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-muted">When to take it was not found.</p>
        )}

        {(item.dose_text || item.urdu_dose) && (
          <p className="text-sm text-ink-soft">
            {item.dose_text && <>Dose as written: <span className="font-semibold text-ink">{item.dose_text}</span></>}
            {item.dose_text && item.urdu_dose && " · "}
            {item.urdu_dose && "Urdu instruction read"}
          </p>
        )}
        {item.note && <p className="text-sm text-ink-soft">Note: {item.note}</p>}

        {reasons.length > 0 && (
          <p className="flex flex-wrap items-center gap-2 text-xs text-warn-ink">
            <StatusPill tone="warn" icon={AlertTriangle}>Please check</StatusPill>
            {reasons.map((r) => REASON_TEXT[r] || r).join(" · ")}
          </p>
        )}
      </div>
    </li>
  );
}
