/**
 * Card: a soft rounded surface. Give it a `title` (and optionally an
 * `action`) to get a header row with a divider. Use `padded={false}` when the
 * content is a list or table that should reach the edges.
 */
export default function Card({ title, action, headingId, padded = true, className = "", children, ...rest }) {
  return (
    <div className={`card overflow-hidden ${className}`} {...rest}>
      {(title || action) && (
        <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-3.5">
          {title && (
            <h2 id={headingId} className="h3 !text-lg">
              {title}
            </h2>
          )}
          {action}
        </div>
      )}
      <div className={padded ? "p-5" : ""}>{children}</div>
    </div>
  );
}

/**
 * Section: a heading row with an optional action on the right, then the
 * content. It has no box, so cards and lists can sit inside it.
 */
export function Section({ id, title, action, className = "", children }) {
  return (
    <section aria-labelledby={id} className={className}>
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 id={id} className="h3">
          {title}
        </h2>
        {action}
      </div>
      {children}
    </section>
  );
}
