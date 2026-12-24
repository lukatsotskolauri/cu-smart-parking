/** Line drawings in the blue of the university, for screens without content. Decorative. */
const DRAWINGS = {
  /** A car parked between the lines of a stall. */
  parking: (
    <>
      <path d="M22 96V34M138 96V34M22 34h116" strokeDasharray="7 5" className="stroke-brand-300" />
      <path
        d="M44 82V64l9-19a7 7 0 0 1 6-4h42a7 7 0 0 1 6 4l9 19v18Z"
        className="fill-accent-soft"
      />
      <path d="M44 64h72M50 82v8h12v-8M98 82v8h12v-8" />
      <path d="M53 73h9M98 73h9M72 74h16" />
    </>
  ),
  /** A calendar page with one marked day. */
  calendar: (
    <>
      <rect x={40} y={26} width={80} height={68} rx={9} className="fill-accent-soft" />
      <path d="M40 46h80M60 18v15M100 18v15" />
      <path d="M54 60h10M75 60h10M96 60h10M54 78h10M96 78h10" className="stroke-brand-300" />
      <path d="m73 77 5 5 9-10" />
    </>
  ),
  /** A folded map with a pin. */
  map: (
    <>
      <path d="m30 38 32-12 36 12 32-12v58l-32 12-36-12-32 12Z" className="fill-accent-soft" />
      <path d="M62 26v58M98 38v58" className="stroke-brand-300" />
      <path
        d="M80 70c-10-12-15-18-15-26a15 15 0 0 1 30 0c0 8-5 14-15 26Z"
        className="fill-surface-raised"
      />
      <circle cx={80} cy={44} r={5} />
    </>
  ),
  /** An empty list under a magnifying glass. */
  search: (
    <>
      <rect x={34} y={22} width={64} height={74} rx={9} className="fill-accent-soft" />
      <path d="M48 42h36M48 57h22M48 72h16" className="stroke-brand-300" />
      <circle cx={98} cy={64} r={17} className="fill-surface-raised" />
      <path d="m111 77 15 15" />
    </>
  ),
} as const;

export type IllustrationName = keyof typeof DRAWINGS;

export function Illustration({ name }: { name: IllustrationName }) {
  return (
    <svg
      viewBox="0 0 160 110"
      aria-hidden="true"
      fill="none"
      strokeWidth={2.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      className="h-28 w-40 stroke-accent"
    >
      <path d="M12 102h136" className="stroke-line" />
      {DRAWINGS[name]}
    </svg>
  );
}
