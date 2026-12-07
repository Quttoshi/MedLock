import { AlertTriangle, Info, ShieldAlert, CheckCircle2 } from "lucide-react";

const TONES = {
  warn: { bar: "border-l-warn", iconWrap: "bg-warn-subtle text-warn-ink", Icon: AlertTriangle },
  bad: { bar: "border-l-bad", iconWrap: "bg-bad-subtle text-bad-ink", Icon: ShieldAlert },
  info: { bar: "border-l-info", iconWrap: "bg-info-subtle text-info-ink", Icon: Info },
  ok: { bar: "border-l-ok", iconWrap: "bg-ok-subtle text-ok-ink", Icon: CheckCircle2 },
};

/**
 * Something that needs the person's attention: a coloured bar, an icon, a
 * title, a short line of text and one action on the right.
 *
 *   <AttentionCard title="Dr. Sara asked to see your records" action={<Link ...>Review</Link>}>
 *     Reason: follow-up visit
 *   </AttentionCard>
 *
 * Use tone="bad" only for emergencies, so it stays rare and easy to spot.
 * The icon and the title carry the meaning too, not just the colour.
 */
export default function AttentionCard({ tone = "warn", icon, title, children, action, role }) {
  const t = TONES[tone] ?? TONES.warn;
  const Icon = icon ?? t.Icon;
  return (
    <div
      role={role}
      className={`card flex flex-col gap-3 border-l-4 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between ${t.bar}`}
    >
      <div className="flex min-w-0 items-start gap-3">
        <span className={`mt-0.5 flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-control ${t.iconWrap}`}>
          <Icon aria-hidden="true" size={17} />
        </span>
        <div className="min-w-0">
          <p className="break-words text-base font-semibold text-ink">{title}</p>
          {children && <p className="mt-0.5 break-words text-sm text-muted">{children}</p>}
        </div>
      </div>
      {action && <div className="flex-shrink-0">{action}</div>}
    </div>
  );
}
