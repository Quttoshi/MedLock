import { useState } from "react";
import { Link } from "react-router-dom";
import { Sun, Moon, Search, Upload, ArrowRight, Lock, ShieldCheck, FileText, Clock, Users, Activity } from "lucide-react";
import StatusPill from "../components/ui/StatusPill";
import FilterChips from "../components/ui/FilterChips";
import PageHeader from "../components/ui/PageHeader";
import StatTile from "../components/ui/StatTile";
import AttentionCard from "../components/ui/AttentionCard";
import EmptyState from "../components/ui/EmptyState";
import Card, { Section as CardSection } from "../components/ui/Card";
import Avatar from "../components/ui/Avatar";
import DataTable from "../components/ui/DataTable";
import { Skeleton, SkeletonText, SkeletonRows } from "../components/ui/Skeleton";
import ConfirmDialog from "../components/ui/ConfirmDialog";
import { useToast } from "../components/ui/useToast";

/*
 * Dev only page at /dev/components. It exists so the design pieces can be
 * checked in one place, in light and dark, before any real page uses them.
 * It is not part of a production build. All data below is sample data.
 */

const SURFACE_SWATCHES = [
  ["canvas", "bg-canvas"],
  ["surface", "bg-surface"],
  ["inset", "bg-inset"],
];
const TEXT_SWATCHES = [
  ["ink", "bg-ink"],
  ["ink-soft", "bg-ink-soft"],
  ["muted", "bg-muted"],
];
const LINE_SWATCHES = [
  ["line", "bg-line"],
  ["line-strong", "bg-line-strong"],
];
const BRAND_SWATCHES = [
  ["brand", "bg-brand"],
  ["brand-strong", "bg-brand-strong"],
  ["brand-subtle", "bg-brand-subtle"],
  ["brand-on", "bg-brand-on"],
];
const STATUS_SWATCHES = [
  ["ok", "bg-ok"],
  ["ok-subtle", "bg-ok-subtle"],
  ["ok-ink", "bg-ok-ink"],
  ["warn", "bg-warn"],
  ["warn-subtle", "bg-warn-subtle"],
  ["warn-ink", "bg-warn-ink"],
  ["bad", "bg-bad"],
  ["bad-subtle", "bg-bad-subtle"],
  ["bad-ink", "bg-bad-ink"],
  ["info", "bg-info"],
  ["info-subtle", "bg-info-subtle"],
  ["info-ink", "bg-info-ink"],
  ["plain-subtle", "bg-plain-subtle"],
  ["plain-ink", "bg-plain-ink"],
];
const DEEP_SWATCHES = [
  ["deep", "bg-deep"],
  ["deep-2", "bg-deep-2"],
  ["deep-on", "bg-deep-on"],
  ["deep-on-soft", "bg-deep-on-soft"],
  ["deep-on-muted", "bg-deep-on-muted"],
];

const SAMPLE_ROWS = [
  { id: 1, file: "CBC Blood Panel.pdf", patient: "Ayesha Rahman", uploaded: "14 Sep", approved: true },
  { id: 2, file: "Chest X-ray.dcm", patient: "Bilal Ahmed", uploaded: "12 Sep", approved: false },
  { id: 3, file: "Lipid profile.pdf", patient: "Sana Malik", uploaded: "09 Sep", approved: true },
];

const SAMPLE_COLUMNS = [
  { key: "file", header: "File", primary: true, render: (r) => <span className="font-semibold text-ink">{r.file}</span> },
  { key: "patient", header: "Patient", hideBelow: "md" },
  { key: "uploaded", header: "Uploaded", className: "whitespace-nowrap" },
  {
    key: "status",
    header: "Status",
    render: (r) => <StatusPill tone={r.approved ? "ok" : "warn"}>{r.approved ? "Approved" : "Pending approval"}</StatusPill>,
  },
];

function Section({ id, title, note, children }) {
  return (
    <section aria-labelledby={id} className="mt-14">
      <h2 id={id} className="display text-3xl">{title}</h2>
      {note && <p className="mt-2 max-w-2xl text-ink-soft">{note}</p>}
      <div className="mt-6">{children}</div>
    </section>
  );
}

function Swatches({ label, items }) {
  return (
    <div>
      <div className="eyebrow mb-3">{label}</div>
      <ul className="flex flex-wrap gap-3">
        {items.map(([name, cls]) => (
          <li key={name} className="w-28">
            <div className={`h-14 rounded-xl border border-line ${cls}`} />
            <div className="mt-1.5 text-[13px] font-semibold leading-4">{name}</div>
            <div className="font-mono text-[11px] leading-4 text-muted">{cls}</div>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function ComponentGallery() {
  const [theme, setTheme] = useState("light");
  const [name, setName] = useState("");
  const [chip, setChip] = useState("all");
  const [confirming, setConfirming] = useState(false);
  const { toast } = useToast();

  return (
    <div data-theme={theme} className="min-h-screen bg-canvas font-sans text-ink">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div>
            <div className="display text-2xl">MedLock components</div>
            <div className="text-sm text-muted">Dev only page. Sample data, nothing here is saved.</div>
          </div>
          <div role="group" aria-label="Theme" className="flex gap-2">
            <button
              type="button"
              className={`btn btn-sm ${theme === "light" ? "btn-primary" : "btn-secondary"}`}
              aria-pressed={theme === "light"}
              onClick={() => setTheme("light")}
            >
              <Sun size={16} aria-hidden="true" /> Light
            </button>
            <button
              type="button"
              className={`btn btn-sm ${theme === "dark" ? "btn-primary" : "btn-secondary"}`}
              aria-pressed={theme === "dark"}
              onClick={() => setTheme("dark")}
            >
              <Moon size={16} aria-hidden="true" /> Dark
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 pb-24">
        <Section
          id="colors"
          title="Colors"
          note="Every color is a token, so the same class works in light and dark. The class names are shown under each swatch."
        >
          <div className="grid gap-8">
            <Swatches label="Surfaces" items={SURFACE_SWATCHES} />
            <Swatches label="Text" items={TEXT_SWATCHES} />
            <Swatches label="Lines" items={LINE_SWATCHES} />
            <Swatches label="Brand" items={BRAND_SWATCHES} />
            <Swatches label="Status" items={STATUS_SWATCHES} />
            <Swatches label="Dark panel" items={DEEP_SWATCHES} />
          </div>
        </Section>

        <Section id="type" title="Type" note="Nunito Sans for the interface (16px body, 14px for secondary text), Plus Jakarta Sans for headings and numbers, JetBrains Mono for hashes.">
          <div className="card card-pad grid gap-5">
            <div>
              <div className="eyebrow">Heading, display</div>
              <p className="display mt-2 text-5xl leading-tight">
                Your health story, <em>sealed</em> and in your hands.
              </p>
            </div>
            <div>
              <div className="eyebrow">Heading scale</div>
              <p className="h1 mt-2">Page title (.h1)</p>
              <p className="h2 mt-2">Section title (.h2)</p>
              <p className="h3 mt-2">Card title (.h3)</p>
            </div>
            <div>
              <div className="eyebrow">Body, Nunito Sans</div>
              <p className="mt-2 max-w-2xl text-lg leading-relaxed text-ink-soft">
                Keep every report, scan and prescription in one place. Choose which doctor can see your
                records, and for how long.
              </p>
            </div>
            <div>
              <div className="eyebrow">Hash, mono</div>
              <p className="hash mt-2">7a3f09e2c41d8b5a6f0e93d27b1c4a58e9d0f3b2a1c6e7d8f4a5b3c2d1e0f9a8</p>
            </div>
          </div>
        </Section>

        <Section id="buttons" title="Buttons" note="Heights are 36px (small), 40px and 48px (large). Disabled buttons also set the disabled attribute.">
          <div className="card card-pad grid gap-6">
            <div className="flex flex-wrap items-center gap-3">
              <button type="button" className="btn btn-primary">Primary</button>
              <button type="button" className="btn btn-secondary">Secondary</button>
              <button type="button" className="btn btn-ghost">Ghost</button>
              <button type="button" className="btn btn-danger">Revoke access</button>
              <button type="button" className="btn btn-primary" disabled>Disabled</button>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <button type="button" className="btn btn-primary btn-sm">Small</button>
              <button type="button" className="btn btn-primary">
                <Upload size={18} aria-hidden="true" /> Add record
              </button>
              <button type="button" className="btn btn-primary btn-lg">
                Create your vault <ArrowRight size={20} aria-hidden="true" />
              </button>
              <a href="#colors" className="link">A text link</a>
            </div>
          </div>
        </Section>

        <Section id="fields" title="Form fields" note="Borders use the stronger line color so they are easy to see. Try tabbing through to check the focus ring.">
          <div className="card card-pad grid gap-6 md:grid-cols-2">
            <div>
              <label htmlFor="g-name" className="field-label">Full name</label>
              <input
                id="g-name"
                className="field"
                placeholder="Ayesha Rahman"
                value={name}
                onChange={(e) => setName(e.target.value)}
                autoComplete="name"
              />
              <p className="field-hint">As it appears on your reports.</p>
            </div>
            <div>
              <label htmlFor="g-search" className="field-label">Search records</label>
              <div className="relative">
                <Search size={18} aria-hidden="true" className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted" />
                <input id="g-search" type="search" className="field pl-10" placeholder="Search by name or hospital" />
              </div>
            </div>
            <div>
              <label htmlFor="g-email" className="field-label">Email</label>
              <input
                id="g-email"
                type="email"
                className="field"
                defaultValue="ayesha@example"
                aria-invalid="true"
                aria-describedby="g-email-error"
              />
              <p id="g-email-error" className="field-error">Enter a full email address, for example name@example.com.</p>
            </div>
            <div>
              <label htmlFor="g-type" className="field-label">Record type</label>
              <select id="g-type" className="field">
                <option>Lab result</option>
                <option>Imaging</option>
                <option>Prescription</option>
                <option>Report</option>
              </select>
            </div>
            <div className="md:col-span-2">
              <label htmlFor="g-note" className="field-label">Note</label>
              <textarea id="g-note" rows={3} className="field" placeholder="Anything the doctor should know" />
            </div>
            <label className="flex items-center gap-3 text-[15px]">
              <input type="checkbox" className="h-5 w-5 accent-brand" defaultChecked />
              Keep me signed in on this device
            </label>
          </div>
        </Section>

        <Section id="pills" title="Status badges" note="Each badge carries an icon and a text label, so color is never the only signal.">
          <div className="card card-pad flex flex-wrap items-center gap-3">
            <StatusPill tone="ok">Verified</StatusPill>
            <StatusPill tone="warn">Waiting for patient</StatusPill>
            <StatusPill tone="bad">Does not match</StatusPill>
            <StatusPill tone="info">New since last visit</StatusPill>
            <StatusPill tone="plain">Cannot verify yet</StatusPill>
            <StatusPill tone="brand">Encrypted</StatusPill>
          </div>
        </Section>

        <Section id="filters" title="Filter chips" note="Used on the admin lists. They wrap on small screens and keep a visible selected state.">
          <FilterChips
            label="Sample filter"
            options={[
              { label: "All", value: "all" },
              { label: "Pending", value: "pending" },
              { label: "Approved", value: "approved" },
            ]}
            value={chip}
            onChange={setChip}
          />
        </Section>

        <Section id="cards" title="Cards and panels">
          <div className="grid gap-6 md:grid-cols-2">
            <div className="card card-pad card-lift">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="eyebrow">Sample record</div>
                  <h3 className="display mt-1 text-2xl">CBC Blood Panel</h3>
                  <p className="mt-1 text-sm text-muted">Sample lab, 14 September</p>
                </div>
                <StatusPill tone="ok">Verified</StatusPill>
              </div>
              <dl className="card-inset mt-5 grid gap-2 p-4 text-sm">
                <div className="flex justify-between gap-4">
                  <dt className="text-muted">Storage</dt>
                  <dd>Encrypted with AES 256 before storage</dd>
                </div>
                <div className="flex justify-between gap-4">
                  <dt className="text-muted">Network</dt>
                  <dd>Recorded on Ethereum Sepolia testnet</dd>
                </div>
                <div>
                  <dt className="text-muted">Hash</dt>
                  <dd className="hash mt-1">7a3f09e2c41d8b5a6f0e93d27b1c4a58</dd>
                </div>
              </dl>
              <div className="mt-5 flex gap-3">
                <button type="button" className="btn btn-primary btn-sm">Verify again</button>
                <button type="button" className="btn btn-secondary btn-sm">Download</button>
              </div>
            </div>

            <div className="panel-deep p-8">
              <div className="flex items-center gap-2 text-sm font-bold uppercase tracking-[0.14em] text-deep-on-muted">
                <ShieldCheck size={18} aria-hidden="true" /> Integrity check
              </div>
              <h3 className="display mt-3 text-3xl">All 24 records intact</h3>
              <p className="mt-2 text-deep-on-soft">Sample panel on the dark surface. Text keeps its contrast here too.</p>
              <div className="mt-5 rounded-2xl bg-deep-2 p-4">
                <div className="flex items-center gap-2 text-sm text-deep-on-soft">
                  <Lock size={16} aria-hidden="true" /> Checked today
                </div>
                <div className="mt-1 font-mono text-[13px] text-deep-on-muted">block 6,812,440 (sample)</div>
              </div>
            </div>
          </div>
        </Section>

        <Section id="header" title="Page header" note="Title, optional subtitle, breadcrumbs for nested pages and actions on the right.">
          <div className="card card-pad">
            <PageHeader
              title="Ali Khan"
              subtitle="Reports shared with you. Access ends in 12 days."
              breadcrumbs={[{ label: "Patients", to: "/doctor/patients" }, { label: "Ali Khan" }]}
              actions={<button type="button" className="btn btn-primary"><Upload size={18} aria-hidden="true" /> Add note</button>}
            />
          </div>
        </Section>

        <Section id="stats" title="Stat tiles" note="One headline number each. The loading tile shows a placeholder, never a made up number.">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatTile icon={FileText} label="Records" value={24} />
            <StatTile icon={Clock} tone="warn" label="Awaiting review" value={2} to="/patient/reports" />
            <StatTile icon={Users} tone="info" label="Doctors with access" value={3} hint="1 ends in 4 days" />
            <StatTile icon={Activity} tone="ok" label="Latest lab" value="Normal" loading />
          </div>
        </Section>

        <Section id="attention" title="Attention cards" note="Amber for things to do, blue for information, red only for emergencies. Each has an icon and a title too.">
          <div className="grid gap-3">
            <AttentionCard
              title="Dr. Sara asked to see your records"
              action={<Link to="/patient/access-requests" className="btn btn-primary btn-sm">Review request</Link>}
            >
              Reason: follow-up visit
            </AttentionCard>
            <AttentionCard tone="info" title="Your licence check is in progress">
              An admin will review it within 2 working days.
            </AttentionCard>
            <AttentionCard
              tone="bad"
              role="alert"
              title="Emergency access was used on your record"
              action={<button type="button" className="btn btn-secondary btn-sm">See details</button>}
            >
              Dr. Imran opened it at Shifa International on 14 Sep.
            </AttentionCard>
          </div>
        </Section>

        <Section id="card-section" title="Card and section" note="A Card with a header row and a list that reaches its edges, inside a Section.">
          <CardSection id="g-sec" title="Recent records" action={<a href="#colors" className="link text-sm">See all</a>}>
            <Card padded={false}>
              <ul className="divide-y divide-line">
                {SAMPLE_ROWS.map((r) => (
                  <li key={r.id} className="flex items-center gap-3 px-4 py-3">
                    <Avatar name={r.patient} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-base font-semibold text-ink">{r.file}</span>
                      <span className="block truncate text-sm text-muted">{r.patient} · {r.uploaded}</span>
                    </span>
                    <StatusPill tone={r.approved ? "ok" : "warn"}>{r.approved ? "Approved" : "Pending"}</StatusPill>
                  </li>
                ))}
              </ul>
            </Card>
          </CardSection>
        </Section>

        <Section id="table" title="Data table" note="A table on wide screens and a list of cards on phones. Narrow the window to see it switch.">
          <DataTable caption="Sample uploaded reports" columns={SAMPLE_COLUMNS} rows={SAMPLE_ROWS} />
        </Section>

        <Section id="empty" title="Empty state" note="Say what will appear here and offer the next step.">
          <EmptyState
            icon={FileText}
            title="No records yet"
            action={<button type="button" className="btn btn-primary"><Upload size={18} aria-hidden="true" /> Upload a record</button>}
          >
            Reports you upload will appear here, newest first.
          </EmptyState>
        </Section>

        <Section id="loading" title="Loading placeholders" note="They hold the layout steady while data loads, and pulse only when motion is allowed.">
          <div className="grid gap-4 md:grid-cols-2">
            <Card padded={false}>
              <SkeletonRows rows={3} />
            </Card>
            <Card>
              <Skeleton className="h-6 w-1/3" />
              <SkeletonText lines={3} className="mt-4" />
            </Card>
          </div>
        </Section>

        <Section id="avatars" title="Avatars">
          <div className="card card-pad flex flex-wrap items-center gap-4">
            <Avatar name="Ayesha Rahman" size="sm" />
            <Avatar name="Bilal Ahmed" />
            <Avatar name="Sana Malik" size="lg" tone="info" />
            <Avatar name="Dr. Imran Qureshi" size="lg" tone="plain" />
          </div>
        </Section>

        <Section id="feedback" title="Messages and confirmation" note="Toasts confirm an action. The confirm dialog explains what will happen before something hard to undo.">
          <div className="card card-pad flex flex-wrap items-center gap-3">
            <button type="button" className="btn btn-secondary" onClick={() => toast("Access approved for 30 days")}>
              Show a message
            </button>
            <button type="button" className="btn btn-secondary" onClick={() => toast("Could not save. Try again.", { tone: "bad" })}>
              Show an error
            </button>
            <button type="button" className="btn btn-danger" onClick={() => setConfirming(true)}>
              Revoke access
            </button>
          </div>
          <ConfirmDialog
            open={confirming}
            title="Revoke Dr. Sara's access?"
            confirmLabel="Revoke access"
            tone="danger"
            onConfirm={() => {
              setConfirming(false);
              toast("Access revoked");
            }}
            onCancel={() => setConfirming(false)}
          >
            Dr. Sara will lose access to your records straight away. You can approve a new request later.
          </ConfirmDialog>
        </Section>
      </main>
    </div>
  );
}
