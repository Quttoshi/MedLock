import { AlertTriangle, ArrowDown, ArrowUp, CheckCircle2, CircleDashed } from "lucide-react";
import StatusPill from "../ui/StatusPill";
import { formatRange, rangeSourceText, resultTone } from "../../utils/results";

/**
 * Plain words for a result ("In range", "Slightly low", "Prediabetes"), with an icon
 * for the direction so the meaning never rests on colour alone.
 */
export default function ResultStatus({ label, flag, band }) {
  const tone = resultTone(flag, band);
  let icon = CheckCircle2;
  if (flag?.startsWith("critical")) icon = AlertTriangle;
  else if (flag === "low") icon = ArrowDown;
  else if (flag === "high") icon = ArrowUp;
  return (
    <StatusPill tone={tone} icon={icon}>
      {label || "In range"}
    </StatusPill>
  );
}

// Shown next to values nobody has checked yet.
export function UncheckedPill() {
  return (
    <StatusPill tone="plain" icon={CircleDashed}>
      Not yet checked
    </StatusPill>
  );
}

// Which range a result was compared with, and where it came from. Guideline tests show their
// bands instead.
export function RangeNote({ latest, decimals, bands }) {
  if (bands?.length) return null;
  const range = formatRange(latest.ref_low, latest.ref_high, decimals);
  if (!range) return null;
  const source = rangeSourceText(latest.ref_source);
  return (
    <p className="mt-1 text-xs text-muted">
      Range {range}
      {source ? `, ${source}` : ""}
    </p>
  );
}
