/**
 * Shown when a list has nothing in it yet. Say what will appear here and, when
 * there is a next step, offer it as a button.
 *
 *   <EmptyState icon={FileText} title="No records yet" action={<Link ...>Upload a record</Link>}>
 *     Reports you upload will appear here.
 *   </EmptyState>
 */
export default function EmptyState({ icon: Icon, title, children, action, className = "" }) {
  return (
    <div className={`rounded-card border border-dashed border-line-strong px-6 py-8 text-center ${className}`}>
      {Icon && (
        <span className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-inset text-muted">
          <Icon aria-hidden="true" size={22} />
        </span>
      )}
      {title && <p className="text-base font-semibold text-ink">{title}</p>}
      {children && <p className="mx-auto mt-1 max-w-md text-sm text-muted">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
