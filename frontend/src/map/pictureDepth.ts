import type { Point } from './geometry';
import { PICTURE } from './pictureLayout';

/**
 * What the map draws on the campus picture to give it depth: the buildings that cast a shadow and
 * the middle lines of the roads. Traced by hand, in pixels of the picture.
 */
type Pixel = readonly [number, number];

export const BUILDINGS: readonly (readonly Pixel[])[] = [
  // The main building.
  [
    [263, 215],
    [335, 212],
    [446, 215],
    [446, 259],
    [371, 259],
    [372, 366],
    [381, 368],
    [381, 396],
    [378, 452],
    [411, 451],
    [411, 502],
    [384, 503],
    [391, 525],
    [391, 553],
    [385, 555],
    [385, 701],
    [466, 703],
    [466, 756],
    [357, 758],
    [353, 765],
    [315, 763],
    [265, 756],
    [266, 658],
    [307, 659],
    [306, 566],
    [209, 566],
    [211, 416],
    [303, 416],
    [303, 325],
    [263, 325],
  ],
  // The large house north of the Central lot.
  [
    [482, 125],
    [535, 124],
    [539, 152],
    [567, 151],
    [572, 196],
    [597, 191],
    [592, 175],
    [625, 157],
    [659, 252],
    [627, 266],
    [612, 236],
    [595, 240],
    [599, 287],
    [555, 282],
    [535, 255],
    [537, 280],
    [497, 284],
    [489, 206],
    [507, 205],
    [506, 172],
    [485, 172],
  ],
  // The houses around the North-east lot.
  [
    [625, 157],
    [687, 136],
    [710, 194],
    [649, 216],
  ],
  [
    [717, 149],
    [755, 135],
    [792, 226],
    [749, 242],
  ],
  [
    [780, 125],
    [842, 102],
    [862, 155],
    [802, 179],
  ],
  [
    [835, 281],
    [930, 242],
    [947, 282],
    [854, 321],
  ],
  [
    [617, 362],
    [671, 336],
    [692, 379],
    [639, 406],
  ],
];

export const LANES: readonly (readonly Pixel[])[] = [
  // Paata Saakadze street, east of the crossing.
  [
    [515, 104],
    [560, 100],
    [605, 92],
    [650, 85],
    [705, 74],
    [760, 61],
    [810, 50],
    [860, 39],
    [890, 29],
  ],
  // Aspindza turn along the West lot…
  [
    [479, 505],
    [487, 700],
  ],
  // …and its way to the east.
  [
    [910, 395],
    [950, 385],
    [985, 377],
    [1020, 371],
    [1050, 370],
  ],
];

/** The picture without its paper margin. */
export const PHOTO = { x: 23, y: 22, width: 1107, height: 820 } as const;

export const toMeters =
  (bounds: { width: number }) =>
  ([x, y]: Pixel): Point => ({
    x: (x / PICTURE.width) * bounds.width,
    y: (y / PICTURE.width) * bounds.width,
  });
