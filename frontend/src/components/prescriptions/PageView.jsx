// The prescription page as the models saw it, with each medicine's box numbered like the
// list beside it. Box coordinates are pixels of that same image (`pageSize` = [width, height]).

const pct = (value, total) => `${(value / total) * 100}%`;

function boxStyle([x1, y1, x2, y2], [w, h]) {
  return { left: pct(x1, w), top: pct(y1, h), width: pct(x2 - x1, w), height: pct(y2 - y1, h) };
}

export default function PageView({ src, pageSize, medicines, activeId, onSelect }) {
  if (!src) {
    return (
      <div className="card-inset flex h-64 items-center justify-center text-sm text-muted">Loading the page...</div>
    );
  }
  const hasSize = Array.isArray(pageSize) && pageSize[0] > 0 && pageSize[1] > 0;
  return (
    <figure className="card-inset p-3">
      <div className="relative">
        <img
          src={src}
          alt="The prescription page, with the medicines MedLock found outlined and numbered"
          className="block h-auto w-full rounded-lg"
        />
        {hasSize &&
          medicines.map(({ item, number }) => {
            const active = item.id === activeId;
            return (
              <div key={item.id} aria-hidden="true">
                {(item.dose_boxes || []).filter(Boolean).map((b, i) => (
                  <div
                    key={i}
                    className={`pointer-events-none absolute rounded border border-dashed ${
                      active ? "border-brand bg-brand/10" : "border-info/70"
                    }`}
                    style={boxStyle(b, pageSize)}
                  />
                ))}
                {item.box && (
                  <button
                    type="button"
                    tabIndex={-1}
                    onClick={() => onSelect?.(item.id)}
                    className={`absolute rounded border-2 transition-colors ${
                      active ? "border-brand bg-brand/15" : "border-brand/60 hover:bg-brand/10"
                    }`}
                    style={boxStyle(item.box, pageSize)}
                  >
                    <span className="absolute -left-2 -top-3 flex h-5 min-w-5 items-center justify-center rounded-full bg-brand px-1 text-[11px] font-bold leading-none text-brand-on">
                      {number}
                    </span>
                  </button>
                )}
              </div>
            );
          })}
      </div>
      <figcaption className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
        <span className="inline-flex items-center gap-1.5">
          <span aria-hidden="true" className="inline-block h-3 w-4 rounded-sm border-2 border-brand/60" />
          Medicine name
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span aria-hidden="true" className="inline-block h-3 w-4 rounded-sm border border-dashed border-info/70" />
          Dose linked to it
        </span>
      </figcaption>
    </figure>
  );
}

/**
 * The part of the page a medicine name was read from, at a fixed height, so the reader can
 * compare MedLock's reading with the handwriting itself.
 */
export function BoxCrop({ src, box, pageSize, height = 40, maxWidth = 260 }) {
  if (!src || !box || !Array.isArray(pageSize)) return null;
  const [x1, y1, x2, y2] = box;
  const bw = Math.max(1, x2 - x1);
  const bh = Math.max(1, y2 - y1);
  const scale = Math.min(height / bh, maxWidth / bw);
  return (
    <span
      role="img"
      aria-label="The handwriting this name was read from"
      className="inline-block rounded-md border border-line bg-surface align-middle"
      style={{
        width: Math.round(bw * scale),
        height: Math.round(bh * scale),
        backgroundImage: `url(${src})`,
        backgroundRepeat: "no-repeat",
        backgroundSize: `${pageSize[0] * scale}px ${pageSize[1] * scale}px`,
        backgroundPosition: `${-x1 * scale}px ${-y1 * scale}px`,
      }}
    />
  );
}
