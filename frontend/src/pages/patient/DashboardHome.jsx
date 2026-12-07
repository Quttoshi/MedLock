import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Upload, ShieldCheck, ChevronRight, FileText, Clock, UserCheck, CalendarDays, FileSearch, IdCard, CheckCircle2, UserRoundCheck } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import api from "../../api/axios";
import { getMyIdentity } from "../../api/patient";
import StatusPill from "../../components/ui/StatusPill";
import PageHeader from "../../components/ui/PageHeader";
import StatTile from "../../components/ui/StatTile";
import AttentionCard from "../../components/ui/AttentionCard";
import EmptyState from "../../components/ui/EmptyState";
import Card, { Section } from "../../components/ui/Card";
import { SkeletonRows } from "../../components/ui/Skeleton";
import IdentityCard from "../../components/IdentityCard";
import EmergencyAlerts from "../../components/EmergencyAlerts";
import HealthGlance from "../../components/results/HealthGlance";
import { parseServerDate } from "../../utils/dates";
import { activeAccess, doctorLabel, groupStoryByMonth, pendingRequests } from "../../adapters/patientStory";

// Patient overview, one scrolling page. Same data calls as before (/reports/my,
// /access-requests and the identity call). Nothing the backend cannot supply is
// shown (no allergies, vitals, insurance or visits). The full timeline lives on
// Records and sharing on Sharing, so this page only summarises them.

const fmtDate = (value) =>
  parseServerDate(value).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

function RecordRow({ item }) {
  return (
    <Link
      to={item.pending ? "/patient/reports" : `/patient/reports/${item.id}`}
      className="focus-ring grid grid-cols-[3.5rem_minmax(0,1fr)_auto] items-center gap-3 px-4 py-3 transition-colors hover:bg-inset"
    >
      <span className="text-sm tabular-nums text-muted">
        {item.day} {item.month}
      </span>
      <span className="min-w-0">
        <span className="block break-words text-sm font-semibold text-ink">{item.title}</span>
        <span className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
          {item.subtitle}
          <span className="pill pill-plain">{item.type}</span>
          {item.pending && <StatusPill tone="warn">Awaiting your approval</StatusPill>}
        </span>
      </span>
      <ChevronRight aria-hidden="true" size={16} className="text-muted" />
    </Link>
  );
}

function DashboardHome() {
  const { user, token } = useAuth();
  // null means "still loading"
  const [reports, setReports] = useState(null);
  const [requests, setRequests] = useState(null);
  const [identity, setIdentity] = useState(null);

  useEffect(() => {
    if (!token) return;
    const headers = { Authorization: `Bearer ${token}` };
    api.get("/reports/my", { headers })
      .then((res) => setReports(res.data))
      .catch(() => setReports([]));
    api.get("/access-requests", { headers })
      .then((res) => setRequests(res.data))
      .catch(() => setRequests([]));
    getMyIdentity(token)
      .then((res) => setIdentity(res.data))
      .catch(() => setIdentity(null));
  }, [token]);

  const loadingReports = reports === null;
  const loadingRequests = requests === null;
  const allReports = reports ?? [];
  const allRequests = requests ?? [];

  const awaiting = allReports.filter((r) => !r.is_approved);
  const inRecord = allReports.length - awaiting.length;
  const recent = groupStoryByMonth(allReports, "All").flatMap((g) => g.items).slice(0, 5);
  const pending = pendingRequests(allRequests);
  const access = activeAccess(allRequests);
  const latest = allReports
    .slice()
    .sort((a, b) => parseServerDate(b.uploaded_at) - parseServerDate(a.uploaded_at))[0];
  const needsCnic = identity && identity.has_cnic === false;
  const caughtUp = pending.length === 0 && awaiting.length === 0 && !needsCnic;
  const firstName = user?.name?.split(" ")[0];

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <PageHeader
        title={firstName ? `Hello, ${firstName}` : "Your records"}
        subtitle="Your records, who can see them, and what needs your decision."
        actions={
          <Link to="/patient/upload" className="btn btn-primary">
            <Upload aria-hidden="true" size={16} />
            Upload a record
          </Link>
        }
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatTile icon={FileText} label="In your record" value={inRecord} loading={loadingReports} to="/patient/reports" />
        <StatTile
          icon={Clock}
          tone={awaiting.length > 0 ? "warn" : "ok"}
          label="Awaiting your review"
          value={awaiting.length}
          loading={loadingReports}
          to="/patient/reports"
        />
        <StatTile
          icon={UserCheck}
          label="Doctors with access"
          value={access.length}
          loading={loadingRequests}
          to="/patient/access-requests"
        />
        <StatTile
          icon={CalendarDays}
          tone="info"
          label="Latest record"
          value={latest ? fmtDate(latest.uploaded_at) : "None yet"}
          hint={latest?.report_type}
          loading={loadingReports}
        />
      </div>

      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="grid grid-cols-[minmax(0,1fr)] content-start gap-6">
          <Section id="sec-attention" title="Needs your attention">
            <EmergencyAlerts token={token} />
            <div className="grid gap-3">
              {pending.map((p) => (
                <AttentionCard
                  key={p.id}
                  tone="warn"
                  icon={UserRoundCheck}
                  title={`${doctorLabel(p.doctor_name)} asked to see your records`}
                  action={
                    <Link to="/patient/access-requests" className="btn btn-primary btn-sm">
                      Review request
                    </Link>
                  }
                >
                  {p.reason ? `Reason: ${p.reason}` : null}
                </AttentionCard>
              ))}
              {awaiting.map((r) => (
                <AttentionCard
                  key={r.id}
                  tone="info"
                  icon={FileSearch}
                  title={r.original_filename}
                  action={
                    <Link to="/patient/reports" className="btn btn-primary btn-sm">
                      Review report
                    </Link>
                  }
                >
                  Review this report before it is added to your medical record.
                </AttentionCard>
              ))}
              {needsCnic && (
                <AttentionCard
                  tone="info"
                  icon={IdCard}
                  title="Add your CNIC"
                  action={
                    <a href="#sec-details" className="btn btn-primary btn-sm">
                      Add CNIC
                    </a>
                  }
                >
                  Hospitals and labs use it to send you reports.
                </AttentionCard>
              )}
              {caughtUp && !loadingReports && !loadingRequests && (
                <EmptyState icon={CheckCircle2} title="You are all caught up">
                  Nothing is waiting for you.
                </EmptyState>
              )}
              {(loadingReports || loadingRequests) && <SkeletonRows rows={1} />}
            </div>
          </Section>

          {/* Lab results card from the health trends work. It renders nothing
              until the patient has results, so no empty space appears. */}
          <div id="sec-labs">
            <HealthGlance token={token} />
          </div>

          <Section
            id="sec-recent"
            title="Recent records"
            action={
              allReports.length > recent.length ? (
                <Link to="/patient/reports" className="link text-sm">
                  See all {allReports.length} records
                </Link>
              ) : null
            }
          >
            {loadingReports ? (
              <Card padded={false}>
                <SkeletonRows rows={3} />
              </Card>
            ) : recent.length === 0 ? (
              <EmptyState
                icon={FileText}
                title="No records yet"
                action={
                  <Link to="/patient/upload" className="btn btn-primary btn-sm">
                    <Upload aria-hidden="true" size={15} />
                    Upload your first record
                  </Link>
                }
              >
                Upload a report and it will appear here.
              </EmptyState>
            ) : (
              <Card padded={false}>
                <ul className="divide-y divide-line">
                  {recent.map((item) => (
                    <li key={item.id}>
                      <RecordRow item={item} />
                    </li>
                  ))}
                </ul>
              </Card>
            )}
          </Section>
        </div>

        <aside className="grid content-start gap-6" aria-label="Sharing and details">
          <Section
            id="sec-access"
            title="Doctors with access"
            action={
              <Link to="/patient/access-requests" className="link text-sm">
                Manage sharing
              </Link>
            }
          >
            {loadingRequests ? (
              <Card padded={false}>
                <SkeletonRows rows={2} />
              </Card>
            ) : access.length === 0 ? (
              <EmptyState icon={UserCheck} title="No doctor has access">
                No doctor can see your records right now. You decide who does.
              </EmptyState>
            ) : (
              <Card padded={false}>
                <ul className="divide-y divide-line">
                  {access.slice(0, 4).map((a) => (
                    <li key={a.id} className="flex items-center justify-between gap-3 px-4 py-3">
                      <p className="min-w-0 text-sm">
                        <span className="block truncate font-semibold text-ink">{a.doctor}</span>
                        {a.specialization && <span className="block truncate capitalize text-muted">{a.specialization}</span>}
                      </p>
                      {a.endsOn && (
                        <span className={`pill flex-shrink-0 ${a.daysLeft <= 3 ? "pill-warn" : "pill-plain"}`}>
                          {a.daysLeft} {a.daysLeft === 1 ? "day" : "days"} left
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              </Card>
            )}
          </Section>

          <section id="sec-details" aria-label="Your details" className="scroll-mt-20">
            <IdentityCard token={token} />
          </section>

          <div className="panel-deep flex gap-3 p-4">
            <ShieldCheck aria-hidden="true" size={20} className="mt-0.5 flex-shrink-0 text-deep-on-muted" />
            <div>
              <p className="text-sm font-semibold">Protected by design</p>
              <p className="mt-1 text-sm leading-5 text-deep-on-soft">
                Files are encrypted with AES 256 before storage. Their fingerprints are recorded on Ethereum Sepolia
                testnet. Approving a request gives access for 30 days, and you can take it back at any time.
              </p>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}

export default DashboardHome;
