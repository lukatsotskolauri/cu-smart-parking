import { memo, useId, useMemo } from 'react';
import { BUILDINGS, LANES, PHOTO, toMeters } from './pictureDepth';
import { toPoints, type Box, type Point } from './geometry';
import { PICTURE } from './pictureLayout';

const path = (points: Point[]) => `M${points.map(({ x, y }) => `${x} ${y}`).join('L')}Z`;

/** Meters to the south-east. Copies on top of each other make a soft edge without a filter, which
 * would be drawn again with every movement of the map. */
const SHADOW = [0.9, 1.7, 2.5, 3.3];

/** The campus picture with a little depth: buildings that cast a shadow, and clear road markings. */
export const CampusPicture = memo(function CampusPicture({ bounds }: { bounds: Box }) {
  const id = useId();
  const at = useMemo(() => toMeters(bounds), [bounds]);
  const buildings = useMemo(() => BUILDINGS.map((b) => b.map(at)), [at]);
  const corner = at([PHOTO.x, PHOTO.y]);
  const size = at([PHOTO.width, PHOTO.height]);
  const photo = { ...corner, width: size.x, height: size.y, rx: 2.5 };
  return (
    <g aria-hidden="true" pointerEvents="none">
      <clipPath id={`${id}-photo`}>
        <rect {...photo} />
      </clipPath>
      {[1.6, 0.8].map((d) => (
        <rect
          key={d}
          {...photo}
          y={photo.y + d}
          strokeWidth={d}
          className="fill-map-shadow/15 stroke-map-shadow/15"
        />
      ))}
      <g clipPath={`url(#${id}-photo)`}>
        <image href={PICTURE.src} {...bounds} preserveAspectRatio="none" />
        {LANES.map((lane, i) => (
          <polyline
            key={i}
            points={toPoints(lane.map(at))}
            fill="none"
            strokeWidth={0.45}
            strokeDasharray="2.4 2"
            className="stroke-map-lane"
          />
        ))}
        {buildings.map((building, i) => (
          <g key={i}>
            {/* Everything but the roof: the shadow lies on the ground. */}
            <clipPath id={`${id}-${i}`}>
              <path
                clipRule="evenodd"
                d={`M0 0H${bounds.width}V${bounds.height}H0Z${path(building)}`}
              />
            </clipPath>
            <g clipPath={`url(#${id}-${i})`}>
              {SHADOW.map((d) => (
                <path
                  key={d}
                  d={path(building)}
                  transform={`translate(${d} ${d})`}
                  className="fill-map-shadow/18"
                />
              ))}
            </g>
            <path
              d={path(building)}
              strokeWidth={0.35}
              strokeLinejoin="round"
              className="fill-map-light/8 stroke-map-light/60"
            />
          </g>
        ))}
      </g>
    </g>
  );
});
