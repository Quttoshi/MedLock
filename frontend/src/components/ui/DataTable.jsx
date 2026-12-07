import { SkeletonRows } from "./Skeleton";

// Columns hidden in the wide table below a breakpoint. The phone layout always
// shows every column.
const HIDE_BELOW = {
  md: "hidden md:table-cell",
  lg: "hidden lg:table-cell",
  xl: "hidden xl:table-cell",
};

/**
 * Table that turns into a list of cards on phones, so nothing scrolls sideways.
 *
 *   <DataTable
 *     caption="Latest reports uploaded by your center"
 *     columns={[
 *       { key: "file", header: "File", primary: true, render: (r) => r.original_filename },
 *       { key: "patient", header: "Patient", hideBelow: "md", render: (r) => r.patient_name },
 *       { key: "status", header: "Status", render: (r) => <StatusPill ...>... </StatusPill> },
 *     ]}
 *     rows={reports}
 *     loading={reports === null}
 *     empty={<EmptyState title="No reports yet" />}
 *   />
 *
 * `primary` marks the column used as the card title on phones. `render`
 * defaults to row[key]. `rowKey` defaults to row.id.
 */
export default function DataTable({ caption, columns, rows, rowKey = (row) => row.id, loading = false, empty = null, skeletonRows = 4 }) {
  if (loading) {
    return (
      <div className="card overflow-hidden">
        <SkeletonRows rows={skeletonRows} />
      </div>
    );
  }
  if (!rows || rows.length === 0) return empty;

  const cell = (column, row) => (column.render ? column.render(row) : row[column.key]);
  const primary = columns.find((c) => c.primary) ?? columns[0];
  const rest = columns.filter((c) => c !== primary);

  return (
    <>
      {/* Wide screens: a real table. */}
      <div className="card hidden overflow-x-auto sm:block">
        <table className="w-full text-sm">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr>
              {columns.map((c) => (
                <th
                  key={c.key}
                  scope="col"
                  className={`sticky top-0 whitespace-nowrap bg-inset px-4 py-2.5 text-left text-xs font-bold uppercase tracking-wider text-muted ${HIDE_BELOW[c.hideBelow] ?? ""}`}
                >
                  {c.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {rows.map((row) => (
              <tr key={rowKey(row)}>
                {columns.map((c) => (
                  <td key={c.key} className={`px-4 py-3 align-middle text-ink-soft ${c.className ?? ""} ${HIDE_BELOW[c.hideBelow] ?? ""}`}>
                    {cell(c, row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Phones: one card per row. */}
      <ul className="card divide-y divide-line overflow-hidden sm:hidden" aria-label={caption}>
        {rows.map((row) => (
          <li key={rowKey(row)} className="px-4 py-3.5">
            <div className="break-words text-base font-semibold text-ink">{cell(primary, row)}</div>
            <dl className="mt-2 grid gap-1.5 text-sm">
              {rest.map((c) => (
                <div key={c.key} className="flex items-baseline justify-between gap-4">
                  <dt className="flex-shrink-0 text-muted">{c.header}</dt>
                  <dd className="min-w-0 text-right text-ink-soft">{cell(c, row)}</dd>
                </div>
              ))}
            </dl>
          </li>
        ))}
      </ul>
    </>
  );
}
