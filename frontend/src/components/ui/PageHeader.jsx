import Breadcrumbs from "./Breadcrumbs";

/**
 * Title block at the top of a page.
 *
 *   <PageHeader
 *     title="Your patients"
 *     subtitle="Patients who approved your access"
 *     breadcrumbs={[{ label: "Patients", to: "/doctor/patients" }, { label: "Ali Khan" }]}
 *     actions={<Link className="btn btn-primary">Request access</Link>}
 *   />
 *
 * The last breadcrumb is the current page, so it needs no link.
 */
export default function PageHeader({ title, subtitle, breadcrumbs, actions, id = "page-title" }) {
  return (
    <header className="mb-6">
      <Breadcrumbs items={breadcrumbs} className="mb-2" />
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <h1 id={id} className="h1 break-words">
            {title}
          </h1>
          {subtitle && <p className="mt-1 max-w-2xl text-base text-muted">{subtitle}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
    </header>
  );
}
