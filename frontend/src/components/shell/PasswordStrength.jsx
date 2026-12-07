// Visual hint only. The real rules stay in the register form's validation:
// at least 8 characters, one uppercase letter and one number.
function score(pw) {
  if (!pw) return 0;
  let n = 0;
  if (pw.length >= 8) n += 1;
  if (/[A-Z]/.test(pw) && /[0-9]/.test(pw)) n += 1;
  if (pw.length >= 12) n += 1;
  if (/[^A-Za-z0-9]/.test(pw)) n += 1;
  return n;
}

const LEVELS = [
  { label: "", bar: "" },
  { label: "Weak", bar: "bg-bad" },
  { label: "Fair", bar: "bg-warn" },
  { label: "Good", bar: "bg-ok" },
  { label: "Strong", bar: "bg-ok" },
];

export default function PasswordStrength({ password }) {
  const n = score(password);
  const level = LEVELS[n];
  return (
    <div className="mt-2" aria-live="polite">
      <div className="flex gap-1.5" aria-hidden="true">
        {[1, 2, 3, 4].map((i) => (
          <span key={i} className={`h-1.5 flex-1 rounded-full ${i <= n ? level.bar : "bg-line"}`} />
        ))}
      </div>
      <p className="field-hint">
        {level.label ? `Strength: ${level.label}. ` : ""}At least 8 characters, with one uppercase letter and one number.
      </p>
    </div>
  );
}
