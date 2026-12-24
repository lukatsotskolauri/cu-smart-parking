import { GATE, LOT_CORNERS, PICTURE, type Percent } from '../map/pictureLayout';

const at = ([x, y]: Percent) =>
  `${((x / 100) * PICTURE.width).toFixed(0)} ${((y / 100) * PICTURE.height).toFixed(0)}`;
const lot = (corners: readonly Percent[]) => `M${corners.map(at).join('L')}Z`;

/** The streets around the campus, traced by hand in the pixels of the campus picture. */
const ROADS = [
  'M0 168C150 150 300 134 440 118S820 74 930 30',
  'M462 0c-6 70-4 180 6 330s18 260 22 480',
  'M480 400c70 10 170 62 290 72s170-70 220-88 110 0 126 40-40 110-120 190-190 160-496 190',
  'M0 832c150-14 330-24 500-28',
  'M905 352c50-20 70-60 50-100s10-70 60-86 90-30 137-46',
];

/** The three lots and the roads as a faint line drawing, for the background of the login page. */
export function CampusArt({ className }: { className: string }) {
  return (
    <svg
      viewBox={`0 0 ${PICTURE.width} ${PICTURE.height}`}
      preserveAspectRatio="xMidYMid slice"
      aria-hidden="true"
      fill="none"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`pointer-events-none absolute inset-0 size-full ${className}`}
    >
      {ROADS.map((road) => (
        <g key={road}>
          <path d={road} strokeWidth={34} strokeOpacity={0.35} />
          <path d={road} strokeWidth={2} strokeDasharray="14 14" />
        </g>
      ))}
      {Object.values(LOT_CORNERS).map((corners) => (
        <path key={lot(corners)} d={lot(corners)} strokeWidth={3} />
      ))}
      <path
        d="M264 212h180v44H380v186h30v60h-26v196h84v54H264V660h40V566h-94V416h92V312h-38Z"
        strokeWidth={2}
      />
      <circle cx={at(GATE).split(' ')[0]} cy={at(GATE).split(' ')[1]} r={12} strokeWidth={3} />
    </svg>
  );
}
