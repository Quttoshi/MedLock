import { AlertCircle, CheckCircle2 } from "lucide-react";

const TONES = {
  ok: { box: "border-ok/40 bg-ok-subtle text-ok-ink", Icon: CheckCircle2, role: "status" },
  bad: { box: "border-bad/40 bg-bad-subtle text-bad-ink", Icon: AlertCircle, role: "alert" },
};

/** Message above a sign in or sign up form: a success note or an error. The icon and the words carry the meaning. */
export default function AuthAlert({ tone = "bad", children }) {
  const { box, Icon, role } = TONES[tone] ?? TONES.bad;
  return (
    <div role={role} className={`mt-6 flex items-start gap-3 rounded-control border p-3.5 text-sm font-semibold ${box}`}>
      <Icon aria-hidden="true" size={18} className="mt-0.5 flex-shrink-0" />
      <div className="min-w-0">{children}</div>
    </div>
  );
}
