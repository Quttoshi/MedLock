import { useEffect, useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { ChevronRight, ShieldCheck, Upload, FileText, Users, Clock, UserCheck, UserPlus, FileUp } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { getMCDoctors, getMCReports, getAffiliationRequests } from "../../api/medicalCenter";
import StatusPill from "../../components/ui/StatusPill";
import PageHeader from "../../components/ui/PageHeader";
import StatTile from "../../components/ui/StatTile";
import AttentionCard from "../../components/ui/AttentionCard";
import EmptyState from "../../components/ui/EmptyState";
import DataTable from "../../components/ui/DataTable";
import Card, { Section } from "../../components/ui/Card";
import { parseServerDate } from "../../utils/dates";

const TYPE_LABELS = { hospital: "Hospital", clinic: "Clinic", lab: "Diagnostic lab" };

function shortDate(value) {
  if (!value) return "-";
  return parseServerDate(value).toLocaleDateString(undefined, { day: "2-digit", month: "short" });
}

function MCDashboardHome() {
  const { token, user } = useAuth();
  const { isLab, profile } = useOutletContext() ?? {};
  const [doctors, setDoctors] = useState(null);
  const [reports, setReports] = useState(null);
  const [affiliations, setAffiliations] = useState([]);

  useEffect(() => {
    if (!token) return;
    // Labs take no doctors, so their overview skips the doctor calls.
    Promise.all([isLab ? Promise.resolve({ data: [] }) : getMCDoctors(token), getMCReports(token)])
      .then(([d, r]) => {
        setDoctors(d.data);
        setReports(r.data);
      })
      .catch(() => {
        setDoctors([]);
        setReports([]);
      });
    if (!isLab) {
      getAffiliationRequests(token, "pending")
        .then((res) => setAffiliations(res.data))
        .catch(() => setAffiliations([]));
    }
  }, [token, isLab]);

  const loading = reports === null;
  const pendingReports = reports ? reports.filter((r) => !r.is_approved).length : 0;
  const recent = reports
    ? [...reports].sort((a, b) => parseServerDate(b.uploaded_at) - parseServerDate(a.uploaded_at)).slice(0, 5)
    : [];

  const actions = [
    { label: "Uploaded reports", description: "Everything your center has uploaded", path: "/mc/reports", Icon: FileText },
    ...(isLab ? [] : [{ label: "Your doctors", description: "Doctors affiliated with your center", path: "/mc/doctors", Icon: Users }]),
  ];

  const columns = [
    { key: "uploaded", header: "Uploaded", render: (r) => <span className="whitespace-nowrap text-muted">{shortDate(r.uploaded_at)}</span> },
    {
      key: "file",
      header: "File",
      primary: true,
      render: (r) => <span className="font-semibold text-ink">{r.original_filename || "Report"}</span>,
    },
    { key: "patient", header: "Patient", hideBelow: "md", render: (r) => r.patient_name || r.patient_email || "-" },
    {
      key: "status",
      header: "Status",
      render: (r) => (
        <StatusPill tone={r.is_approved ? "ok" : "warn"}>{r.is_approved ? "Approved" : "Pending approval"}</StatusPill>
      ),
    },
  ];

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <PageHeader
        title={user?.name ?? "Your center"}
        subtitle={`${TYPE_LABELS[profile?.center_type] ?? "Medical center"}${user?.email ? ` · ${user.email}` : ""}`}
        actions={
          profile?.licence_label && (
            <span className="pill pill-ok">
              <ShieldCheck aria-hidden="true" size={14} />
              {profile.licence_label}
            </span>
          )
        }
      />

      {/* Upload is what a center does most, so it comes first and stands out. */}
      <Link
        to="/mc/upload"
        className="focus-ring group flex flex-col items-start gap-4 rounded-card border-2 border-dashed border-brand/50 bg-brand-subtle p-5 transition-colors hover:border-brand sm:flex-row sm:items-center sm:p-6"
      >
        <span className="flex h-14 w-14 flex-shrink-0 items-center justify-center rounded-card bg-brand text-brand-on">
          <FileUp aria-hidden="true" size={28} />
        </span>
        <span className="min-w-0 flex-1">
          <span className="h3 block">Upload a report for a patient</span>
          <span className="mt-1 block text-sm text-ink-soft">
            Add a lab report, a prescription or an imaging study. The patient approves it before it joins their record.
          </span>
        </span>
        <span className="btn btn-primary">
          <Upload aria-hidden="true" size={16} />
          Upload a report
        </span>
      </Link>

      <div className={`grid grid-cols-2 gap-4 ${isLab ? "lg:grid-cols-2" : "lg:grid-cols-4"}`}>
        {!isLab && (
          <StatTile icon={Users} label="Affiliated doctors" value={doctors?.length} loading={doctors === null} to="/mc/doctors" />
        )}
        {!isLab && (
          <StatTile
            icon={UserCheck}
            tone="ok"
            label="Verified doctors"
            value={doctors?.filter((d) => d.is_verified).length}
            loading={doctors === null}
          />
        )}
        <StatTile icon={FileText} label="Reports uploaded" value={reports?.length} loading={loading} to="/mc/reports" />
        <StatTile
          icon={Clock}
          tone={pendingReports > 0 ? "warn" : "ok"}
          label="Awaiting patient approval"
          value={pendingReports}
          loading={loading}
        />
      </div>

      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="grid grid-cols-[minmax(0,1fr)] content-start gap-6">
          {affiliations.length > 0 && (
            <Section id="sec-attention" title="Needs your attention">
              <AttentionCard
                tone="warn"
                icon={UserPlus}
                title={
                  affiliations.length === 1
                    ? "1 doctor asked to join your center"
                    : `${affiliations.length} doctors asked to join your center`
                }
                action={
                  <Link to="/mc/doctors" className="btn btn-primary btn-sm">
                    Review requests
                  </Link>
                }
              >
                Check the licence number, then approve or decline.
              </AttentionCard>
            </Section>
          )}

          <Section
            id="sec-recent"
            title="Recent uploads"
            action={
              reports && reports.length > recent.length ? (
                <Link to="/mc/reports" className="link text-sm">
                  All {reports.length} reports
                </Link>
              ) : null
            }
          >
            <DataTable
              caption="Latest reports uploaded by your medical center"
              columns={columns}
              rows={recent}
              loading={loading}
              empty={
                <EmptyState icon={FileText} title="No uploads yet">
                  Reports you upload for patients will appear here.
                </EmptyState>
              }
            />
          </Section>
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
                Reports only join the patient's record after the patient approves them. Every file is encrypted with
                AES 256 before storage, and its fingerprint is recorded on the Ethereum Sepolia testnet.
              </p>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}

export default MCDashboardHome;
