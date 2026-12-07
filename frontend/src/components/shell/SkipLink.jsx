export default function SkipLink() {
  return (
    <a
      href="#main"
      className="sr-only rounded-control bg-deep px-4 py-2 text-sm font-semibold text-deep-on focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[70]"
    >
      Skip to content
    </a>
  );
}
