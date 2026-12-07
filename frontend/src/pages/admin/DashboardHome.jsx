import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronRight, ShieldCheck, Building2, Stethoscope, ScrollText, Users, Clock, Siren, CheckCircle2 } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { getAdminUsers, getAdminDoctors, getAdminMedicalCenters, getVerificationRequests } from "../../api/admin";
import PageHeader from "../../components/ui/PageHeader";
import StatTile from "../../components/ui/StatTile";
import AttentionCard from "../../components/ui/AttentionCard";
import EmptyState from "../../components/ui/EmptyState";
import Card, { Section } from "../../components/ui/Card";

const ACTIONS = [
  { label: "Medical centers", description: "Approve or reject registrations", path: "/admin/medical-centers", Icon: Building2 },
  { label: "Doctors", description: "Review licence requests and verification", path: "/admin/doctors", Icon: Stethoscope },
  { label: "Emergency access", description: "Review emergency openings by doctors", path: "/admin/emergency", Icon: Siren },
  { label: "Audit logs", description: "Monitor activity across the platform", path: "/admin/audit-logs", Icon: ScrollText },
];

function AdminDashboardHome() {
  const { token, user } = useAuth();
  const [stats, setStats] = useState(null);
  const [failed, setFailed] = useState(false);
  const [pendingDoctors, setPendingDoctors] = useState(null);

  useEffect(() => {
    if (!token) return;
    Promise.all([
      getAdminUsers(token),
      getAdminDoctors(token),
      getAdminMedicalCenters(token),
      getAdminMedicalCenters(token, false),
    ])
      .then(([users, doctors, mcs, pendingMCs]) => {
        setStats({
          totalUsers: users.data.length,
          totalDoctors: doctors.data.length,
          totalMCs: mcs.data.length,
          pendingMCs: pendingMCs.data.length,
        });
      })
      .catch(() => setFailed(true));
    getVerificationRequests(token, "pending")
      .then((res) => setPendingDoctors(res.data.length))
      .catch(() => setPendingDoctors(0));
  }, [token]);

  const loading = !stats && !failed;
  const val = (v) => (stats ? v : "Unavailable");
  const pendingMCs = stats?.pendingMCs ?? 0;
  const doctorsWaiting = pendingDoctors ?? 0;
  const attention = pendingMCs > 0 || doctorsWaiting > 0;

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <PageHeader
        title="Platform overview"
        subtitle={`Signed in as ${user?.name ?? "admin"}${user?.email ? ` · ${user.email}` : ""}`}
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatTile icon={Users} label="Total users" value={val(stats?.totalUsers)} loading={loading} to="/admin/users" />
        <StatTile icon={Stethoscope} label="Doctors" value={val(stats?.totalDoctors)} loading={loading} to="/admin/doctors" />
        <StatTile icon={Building2} label="Medical centers" value={val(stats?.totalMCs)} loading={loading} to="/admin/medical-centers" />
        <StatTile
          icon={Clock}
          tone={pendingMCs > 0 ? "warn" : "ok"}
          label="Centers not yet approved"
          value={val(stats?.pendingMCs)}
          loading={loading}
          to="/admin/medical-centers"
        />
      </div>

      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <Section id="sec-attention" title="Needs your attention" className="content-start">
          {attention ? (
            <div className="grid gap-3">
              {pendingMCs > 0 && (
                <AttentionCard
                  tone="warn"
                  icon={Building2}
                  title={pendingMCs === 1 ? "1 medical center is waiting for approval" : `${pendingMCs} medical centers are waiting for approval`}
                  action={
                    <Link to="/admin/medical-centers" className="btn btn-primary btn-sm">
                      Review centers
                    </Link>
                  }
                >
                  Check the licence details, then approve or reject.
                </AttentionCard>
              )}
              {doctorsWaiting > 0 && (
                <AttentionCard
                  tone="warn"
                  icon={Stethoscope}
                  title={doctorsWaiting === 1 ? "1 doctor verification request" : `${doctorsWaiting} doctor verification requests`}
                  action={
                    <Link to="/admin/doctors" className="btn btn-primary btn-sm">
                      Review doctors
                    </Link>
                  }
                >
                  Check the licence certificate before the doctor can request records.
                </AttentionCard>
              )}
            </div>
          ) : (
            <EmptyState icon={CheckCircle2} title="You are all caught up">
              Nothing is waiting for review.
            </EmptyState>
          )}
        </Section>

        <aside className="grid content-start gap-6" aria-label="Shortcuts">
          <Section id="sec-actions" title="Shortcuts">
            <Card padded={false}>
              <ul className="divide-y divide-line">
                {ACTIONS.map((a) => {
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
              <p className="text-sm font-bold">Governance role only</p>
              <p className="mt-1 text-sm text-deep-on-soft">
                As system admin you have no access to patient clinical data or medical records. Your role is limited
                to platform governance, medical center approvals, doctor verification and audit log monitoring.
              </p>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}

export default AdminDashboardHome;
