import { useState } from "react";
import { getRxAccuracy } from "../../api/prescriptions";

const pct = (v) => (v == null ? "–" : `${Math.round(v)}%`);

/**
 * "How accurate is this?" A collapsed box with what the models scored on prescriptions from
 * doctors they never saw. The figures load the first time it is opened.
 */
export default function AccuracyNote({ token }) {
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);

  const onToggle = (e) => {
    if (!e.currentTarget.open || data) return;
    getRxAccuracy(token)
      .then((res) => setData(res.data))
      .catch(() => setFailed(true));
  };

  const ours = data?.readers?.find((r) => r.name.includes("used in MedLock"));
  const p = data?.pipeline;

  return (
    <details onToggle={onToggle} className="card-inset group mt-5 p-4">
      <summary className="focus-ring cursor-pointer select-none text-sm font-bold text-ink">
        How accurate is this?
      </summary>

      {failed && <p className="mt-3 text-sm text-muted">The accuracy figures could not be loaded.</p>}
      {!data && !failed && <p className="mt-3 text-sm text-muted">Loading...</p>}

      {data && (
        <div className="mt-3 space-y-4 text-sm leading-6 text-ink-soft">
          <p>
            MedLock was tested on {data.test_set.pages} handwritten prescriptions from {data.test_set.doctors} doctors
            whose handwriting it never saw while learning. On those pages:
          </p>
          <ul className="grid gap-2 sm:grid-cols-3">
            <Figure value={pct(p.medicines_found)} label="of medicines were found on the page" />
            <Figure value={pct(p.medicine_names_correct)} label="of medicine names came out exactly right" />
            <Figure value={pct(p.correct_when_not_flagged)} label="were right when not marked “Please check”" />
          </ul>
          <p>
            Handwriting is hard. Even the best reader we tested gets{" "}
            <strong className="text-ink">{pct(ours?.medicine_names_correct)}</strong> of names right when it is given
            each name's exact position, compared with {pct(data.readers[0].medicine_names_correct)} for a standard OCR
            engine. Urdu dose instructions are understood well (meaning score{" "}
            {data.pipeline.urdu_meanings_micro_f1.toFixed(2)} out of 1), but English doses are often missed.
          </p>

          <table className="w-full text-left text-sm">
            <caption className="sr-only">Medicine names read correctly by the reader MedLock uses</caption>
            <thead>
              <tr>
                <th scope="col" className="py-1.5 font-semibold text-ink">Reader</th>
                <th scope="col" className="py-1.5 text-right font-semibold text-ink">Names right</th>
              </tr>
            </thead>
            <tbody>
              {(ours ? [ours] : []).map((r) => (
                <tr key={r.name} className="border-t border-line">
                  <td className="py-1.5">{r.name}</td>
                  <td className="py-1.5 text-right font-semibold text-ink">{pct(r.medicine_names_correct)}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <div>
            <p className="font-semibold text-ink">Limits</p>
            <ul className="mt-1 list-disc space-y-1 pl-5">
              {data.limits.map((l) => (
                <li key={l}>{l}</li>
              ))}
            </ul>
          </div>
          <p className="text-xs text-muted">Test data: {data.test_set.dataset}.</p>
        </div>
      )}
    </details>
  );
}

function Figure({ value, label }) {
  return (
    <li className="rounded-control border border-line bg-surface p-3">
      <p className="display text-2xl text-ink">{value}</p>
      <p className="text-xs leading-5 text-muted">{label}</p>
    </li>
  );
}
