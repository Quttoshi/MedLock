import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronRight, ShieldCheck, Users, UserCheck, Building2, Search, Clock, CheckCircle2, XCircle, UserPlus, BadgeCheck } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { getMyPatients, getMyAccessRequests, getMyVerification } from "../../api/doctor";
import PageHeader from "../../components/ui/PageHeader";
import StatTile from "../../components/ui/StatTile";
import AttentionCard from "../../components/ui/AttentionCard";
import EmptyState from "../../components/ui/EmptyState";
import DataTable from "../../components/ui/DataTable";
import Avatar from "../../components/ui/Avatar";
import Card, { Section } from "../../components/ui/Card";
import { parseServerDate } from "../../utils/dates";

const SHORTLIST = 6;

function shortDate(value) {
  if (!value) return null;
  return parseServerDate(value).toLocaleDateString(undefined, { day: "2-digit", month: "short" });
}

function DoctorDashboardHome() {
  const { token, user } = useAuth();
  const [patients, setPatients] = useState(null);
  const [requests, setRequests] = useState(null);
  // null means we do not know yet, so nothing is claimed about the licence.
  const [verified, setVerified] = useState(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!token) return;
    Promise.all([getMyPatients(token), getMyAccessRequests(token)])
      .then(([p, r]) => {
        setPatients(p.data);
        setRequests(r.data);
      })
      .catch(() => {
        setPatients([]);
        setRequests([]);
      });
    getMyVerification(token)
      .then((res) => setVerified(Boolean(res.data.is_verified)))
      .catch(() => setVerified(null));
  }, [token]);

  const allRequests = requests ?? [];
  const byStatus = (s) => allRequests.filter((r) => r.status === s);
  const pending = byStatus("pending");
  const loadingRequests = requests === null;

  // The search filters the list that is already loaded, by name or email.
  const q = query.trim().toLowerCase();
  const matches = (patients ?? []).filter(
    (p) => !q || p.name?.toLowerCase().includes(q) || p.email?.toLowerCase().includes(q)
  );
  const shown = q ? matches : matches.slice(0, SHORTLIST);

  const columns = [
    {
      key: "patient",
      header: "Patient",
      primary: true,
      render: (p) => (
        <span className="flex min-w-0 items-center gap-3">
          <Avatar name={p.name} size="sm" />
          <span className="min-w-0">
            <span className="block truncate font-semibold text-ink">{p.name}</span>
            <span className="block truncate text-xs text-muted">{p.email}</span>
          </span>
        </span>
      ),
    },
    {
      key: "blood",
      header: "Blood group",
      hideBelow: "md",
      render: (p) => (p.blood_group ? <span className="pill pill-plain">{p.blood_group}</span> : <span className="text-muted">Not shared</span>),
    },
    {
      key: "open",
      header: "Records",
      render: (p) => (
        <Link to={`/doctor/patients/${p.id}/reports`} className="btn btn-secondary btn-sm">
          View reports
          <ChevronRight aria-hidden="true" size={14} />
        </Link>
      ),
    },
  ];

  const actions = [
    { label: "Your patients", description: "Patients who approved your access", path: "/doctor/patients", Icon: Users },
    { label: "Access requests", description: "Send a request or track the ones you sent", path: "/doctor/access-requests", Icon: UserCheck },
    { label: "Affiliation", description: "Your medical center and licence verification", path: "/doctor/affiliation", Icon: Building2 },
  ];

  const firstName = user?.name?.replace(/^dr\.?\s+/i, "").split(" ")[0];

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <PageHeader
        title={firstName ? `Dr. ${firstName}` : "Your account"}
        subtitle={user?.email}
        actions={
          <>
            {verified === true && (
              <span className="pill pill-ok">
                <ShieldCheck aria-hidden="true" size={14} />
                Licence verified
              </span>
            )}
            <Link to="/doctor/access-requests" className="btn btn-primary">
              <UserPlus aria-hidden="true" size={16} />
              Request access
            </Link>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatTile icon={Users} label="Patients with access" value={patients?.length} loading={patients === null} to="/doctor/patients" />
        <StatTile
          icon={Clock}
          tone={pending.length > 0 ? "warn" : "plain"}
          label="Waiting on the patient"
          value={pending.length}
          loading={loadingRequests}
          to="/doctor/access-requests"
        />
        <StatTile icon={CheckCircle2} tone="ok" label="Approved" value={byStatus("approved").length} loading={loadingRequests} />
        <StatTile icon={XCircle} tone="plain" label="Denied" value={byStatus("denied").length} loading={loadingRequests} />
      </div>

      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="grid grid-cols-[minmax(0,1fr)] content-start gap-6">
          {(verified === false || pending.length > 0) && (
            <Section id="sec-attention" title="Needs your attention">
              <div className="grid gap-3">
                {verified === false && (
                  <AttentionCard
                    tone="warn"
                    icon={BadgeCheck}
                    title="Your licence is not verified yet"
                    action={
                      <Link to="/doctor/affiliation" className="btn btn-primary btn-sm">
                        Get verified
                      </Link>
                    }
                  >
                    A hospital or clinic you work at can verify it, or you can send it to a MedLock admin.
                  </AttentionCard>
                )}
                {pending.length > 0 && (
                  <AttentionCard
                    tone="info"
                    icon={Clock}
                    title={pending.length === 1 ? "1 request is waiting on the patient" : `${pending.length} requests are waiting on patients`}
                    action={
                      <Link to="/doctor/access-requests" className="btn btn-secondary btn-sm">
                        See requests
                      </Link>
                    }
                  >
                    You can open their records once they approve.
                  </AttentionCard>
                )}
              </div>
            </Section>
          )}

          <Section id="sec-patients" title="Your patients">
            <div className="mb-3">
              <label htmlFor="patient-search" className="sr-only">
                Search your patients by name or email
              </label>
              <div className="relative">
                <Search aria-hidden="true" size={18} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted" />
                <input
                  id="patient-search"
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search your patients by name or email"
                  autoComplete="off"
                  className="field !pl-10"
                />
              </div>
            </div>
            <DataTable
              caption="Patients who approved your access"
              columns={columns}
              rows={shown}
              loading={patients === null}
              empty={
                q ? (
                  <EmptyState icon={Search} title="No patient matches your search">
                    Try a different name or email.
                  </EmptyState>
                ) : (
                  <EmptyState
                    icon={Users}
                    title="No patient has approved your access yet"
                    action={
                      <Link to="/doctor/access-requests" className="btn btn-primary btn-sm">
                        Send a request
                      </Link>
                    }
                  >
                    Send an access request to get started.
                  </EmptyState>
                )
              }
            />
            {!q && patients && patients.length > shown.length && (
              <p className="mt-2 text-right text-sm">
                <Link to="/doctor/patients" className="link">
                  All {patients.length} patients
                </Link>
              </p>
            )}
            {q && matches.length > 0 && (
              <p className="mt-2 text-sm text-muted" role="status">
                {matches.length === 1 ? "1 patient found" : `${matches.length} patients found`}
              </p>
            )}
          </Section>

          {pending.length > 0 && (
            <Section id="sec-pending" title="Waiting on the patient">
              <Card padded={false}>
                <ul className="divide-y divide-line">
                  {pending.slice(0, 5).map((r) => (
                    <li key={r.id} className="flex items-center gap-3 px-4 py-3">
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-semibold text-ink">
                          {r.patient_name || r.patient_email || "Patient"}
                        </span>
                        {r.reason && <span className="block truncate text-xs text-muted">{r.reason}</span>}
                      </span>
                      {shortDate(r.requested_at || r.created_at) && (
                        <span className="flex-shrink-0 text-xs text-muted">
                          Sent {shortDate(r.requested_at || r.created_at)}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              </Card>
            </Section>
          )}
        </div>

        <aside className="grid content-start gap-6" aria-label="Shortcuts">
          <Section id="sec-actions" title="Shortcuts">
            <Card padded={false}>
              <ul className="divide-y divide-line">
                {actions.map((a) => {
                  const ActionIcon = a.Icon;
                  return (
                    <li key={a.path}>
                      <Link to={a.path} className="focus-ring flex items-center gap-3 px-4 py-3 transition-colors hover:bg-inset">
                        <span className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-control bg-brand-subtle text-brand">
                          <ActionIcon aria-hidden="true" size={18} />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block text-sm font-semibold text-ink">{a.label}</span>
                          <span className="block text-xs text-muted">{a.description}</span>
                        </span>
                        <ChevronRight aria-hidden="true" size={16} className="flex-shrink-0 text-muted" />
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </Card>
          </Section>

          <div className="panel-deep flex gap-3 p-4">
            <ShieldCheck aria-hidden="true" size={20} className="mt-0.5 flex-shrink-0 text-deep-on-muted" />
            <div>
              <p className="text-sm font-bold">Patient consent required</p>
              <p className="mt-1 text-sm text-deep-on-soft">
                You can open a patient's records only after you send an access request and the patient approves it.
                Approved access lasts 30 days, and the patient can take it back at any time.
              </p>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}

export default DoctorDashboardHome;
