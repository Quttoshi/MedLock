import { Link } from "react-router-dom";
import { User, Stethoscope, Building2, ArrowRight } from "lucide-react";
import AuthShell from "../../components/shell/AuthShell";

const roles = [
  {
    key: "patient",
    title: "Patient",
    description: "Keep your medical records in one place and control who can see them.",
    Icon: User,
    badge: "Instant access",
  },
  {
    key: "doctor",
    title: "Doctor",
    description: "Request access to patient records with their consent and manage your patient list.",
    Icon: Stethoscope,
    badge: "Requires verification",
  },
  {
    key: "medical_center",
    title: "Hospital, clinic or lab",
    description: "Upload reports on behalf of patients. Hospitals and clinics also verify the doctors who work there.",
    Icon: Building2,
    badge: "Requires admin approval",
  },
];

function RoleSelectPage() {
  return (
    <AuthShell wide>
      <h1 className="h1">Join MedLock</h1>
      <p className="mt-2 text-base text-muted">Choose how you will use it. You can only pick one role per account.</p>

      <ul className="mt-8 space-y-4">
        {roles.map((role) => {
          const { key, title, description, badge } = role;
          const RoleIcon = role.Icon;
          return (
            <li key={key}>
              <Link
                to={`/register/${key}`}
                className="card card-lift focus-ring group flex transition-colors hover:border-brand motion-safe:transition-transform motion-safe:hover:-translate-y-0.5 items-start gap-4 p-5 sm:items-center sm:gap-5 sm:p-6"
              >
                <span className="flex h-14 w-14 flex-shrink-0 items-center justify-center rounded-card bg-brand-subtle text-brand">
                  <RoleIcon aria-hidden="true" size={28} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <span className="h3">{title}</span>
                    <span className="pill pill-plain">{badge}</span>
                  </span>
                  <span className="mt-1.5 block text-sm leading-6 text-muted">{description}</span>
                </span>
                <ArrowRight
                  aria-hidden="true"
                  size={20}
                  className="hidden flex-shrink-0 text-muted transition-transform group-hover:translate-x-1 group-hover:text-brand sm:block"
                />
              </Link>
            </li>
          );
        })}
      </ul>

      <p className="mt-8 text-center text-sm text-muted">
        Already have an account?{" "}
        <Link to="/login" className="link">Sign in</Link>
      </p>
    </AuthShell>
  );
}

export default RoleSelectPage;
