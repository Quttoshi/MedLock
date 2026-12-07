/**
 * Placeholder shapes shown while data loads. They keep the layout from
 * jumping when the real content arrives. The pulse is skipped for people who
 * ask for less motion.
 */
export function Skeleton({ className = "" }) {
  return <span aria-hidden="true" className={`block rounded-md bg-inset motion-safe:animate-pulse ${className}`} />;
}

/** A few lines of text. The last line is shorter, like a real paragraph. */
export function SkeletonText({ lines = 2, className = "" }) {
  return (
    <span aria-hidden="true" className={`block space-y-2 ${className}`}>
      {Array.from({ length: lines }, (_, i) => (
        <Skeleton key={i} className={`h-3.5 ${i === lines - 1 && lines > 1 ? "w-2/3" : "w-full"}`} />
      ))}
    </span>
  );
}

/** A stack of list rows (icon square plus two lines). Announces "Loading" once. */
export function SkeletonRows({ rows = 3, className = "" }) {
  return (
    <div role="status" aria-live="polite" className={`divide-y divide-line ${className}`}>
      <span className="sr-only">Loading</span>
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} aria-hidden="true" className="flex items-center gap-3 px-4 py-3.5">
          <Skeleton className="h-9 w-9 flex-shrink-0 rounded-control" />
          <div className="min-w-0 flex-1 space-y-2">
            <Skeleton className="h-3.5 w-1/2" />
            <Skeleton className="h-3 w-1/3" />
          </div>
        </div>
      ))}
    </div>
  );
}

export default Skeleton;
