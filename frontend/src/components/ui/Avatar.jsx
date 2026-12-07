import { initials } from "../../adapters/patientStory";

const SIZES = {
  sm: "h-8 w-8 text-xs",
  md: "h-10 w-10 text-sm",
  lg: "h-14 w-14 text-lg",
};

const TONES = {
  brand: "bg-brand-subtle text-brand",
  plain: "bg-plain-subtle text-plain-ink",
  info: "bg-info-subtle text-info-ink",
};

/** Round avatar with the person's initials. Decorative, the name sits next to it. */
export default function Avatar({ name, size = "md", tone = "brand", className = "" }) {
  return (
    <span
      aria-hidden="true"
      className={`inline-flex flex-shrink-0 items-center justify-center rounded-full font-bold ${SIZES[size] ?? SIZES.md} ${TONES[tone] ?? TONES.brand} ${className}`}
    >
      {initials(name)}
    </span>
  );
}
