"""The Caucasus University campus, traced from ``frontend/src/map/docs/img_6.png``.

Everything is traced in pixels of that image and turned into campus meters with its scale bar
(50 m = 144 px, so 0.347 m per pixel). The origin is the top-left corner of the image, x grows to
the east and y to the south. Spot counts are in ``config.py``.

Cars come in through the only gate on Pata Saakadze street, just west of Aspindza Turn, and drive
south along Aspindza Turn. Street-level photos (``img_1.png`` to ``img_5.png``) show the lots:

- West lot: a strip between the main building and Aspindza Turn, fenced off from the road. Cars
  enter through a barrier with a guard booth in its middle; from there the parking spots are on
  the left (north part) and on the right (south part), with marked spots on both sides of each
  aisle. Nothing is parked in the middle, by the booth.
- Central lot: a small yard behind a barrier, one aisle straight in from Aspindza Turn.
- North-east lot: along the side road that leaves the branch road to the north-west.

The spots are the stalls painted in the campus picture of the map (``stalls.py``): each lot of
the picture is mapped onto the lot traced here, so every stall becomes one spot in it.
"""

from dataclasses import dataclass

from app.datasources.mock.stalls import PICTURE_LOT_CORNERS, STALL_CENTERS

Point = tuple[float, float]

#: Meters per pixel of the traced image, from its scale bar.
SCALE = 50 / 144


def _m(*points: Point) -> tuple[Point, ...]:
    """Pixels of the traced image -> campus meters."""
    return tuple((round(x * SCALE, 2), round(y * SCALE, 2)) for x, y in points)


def _point(x: float, y: float) -> Point:
    return _m((x, y))[0]


#: The only vehicle entrance, which is also the only exit.
GATE: Point = _point(510, 176)
#: Main door of the main university building, by the guard booth of the West lot. Walking
#: distances are measured to it.
MAIN_DOOR: Point = _point(508, 405)


@dataclass(frozen=True)
class Road:
    code: str
    name_ka: str
    name_en: str
    points: tuple[Point, ...]
    width_m: float = 6.0
    #: Public streets outside of the campus are drawn, but cars do not search through them.
    is_campus: bool = True


#: Junctions of the campus roads, by code. The search graph connects them as the roads go.
JUNCTIONS: dict[str, Point] = {
    "R-PS": _point(549, 171),  # Pata Saakadze street / Aspindza Turn
    "R-WN": _point(551, 268),  # along the fence of the West lot
    "R-BR": _point(552, 372),  # the branch road going east
    "R-WG": _point(553, 400),  # the barrier and guard booth of the West lot
    "R-C": _point(554, 430),  # the barrier of the Central lot; the campus road ends here
    "R-B1": _point(660, 402),
    "R-NS": _point(757, 388),  # the side road to the North-east lot
    "R-NN": _point(687, 277),  # north end of the side road
}

#: Road segments between junctions (and the gate), driven in both directions.
CAMPUS_ROAD_SEGMENTS: tuple[tuple[str, str], ...] = (
    ("ENT-1", "R-PS"),
    ("R-PS", "R-WN"),
    ("R-WN", "R-BR"),
    ("R-BR", "R-WG"),
    ("R-WG", "R-C"),
    ("R-BR", "R-B1"),
    ("R-B1", "R-NS"),
    ("R-NS", "R-NN"),
)

ROADS: tuple[Road, ...] = (
    Road(
        "pata-saakadze",
        "პაატა საკაძის ქუჩა",
        "Pata Saakadze street",
        _m((195, 211), (510, 176), (549, 171), (700, 140), (900, 88), (1090, 12)),
        width_m=9,
        is_campus=False,
    ),
    Road(
        "aspindza",
        "ასპინძის შესახვევი",
        "Aspindza Turn",
        _m((549, 171), (551, 268), (552, 372), (553, 400), (554, 430)),
    ),
    Road(
        "aspindza-east",
        "ასპინძის შესახვევი",
        "Aspindza Turn",
        _m((552, 372), (600, 386), (660, 402), (720, 404), (757, 388)),
    ),
    Road("side-road", "გვერდითი გზა", "Side road", _m((757, 388), (687, 277)), width_m=5),
    Road(
        "aspindza-south",
        "ასპინძის შესახვევი",
        "Aspindza Turn",
        _m((554, 430), (558, 585), (420, 600), (300, 614), (200, 600), (183, 545)),
        is_campus=False,
    ),
    Road(
        "aspindza-north-east",
        "ასპინძის შესახვევი",
        "Aspindza Turn",
        _m((757, 388), (800, 370), (900, 332), (960, 345)),
        is_campus=False,
    ),
    Road(
        "akhalarsenali",
        "ახალარსენალის I ქუჩა",
        "Akhalarsenali I St",
        _m((330, 760), (540, 690), (640, 640), (760, 560), (870, 480), (960, 370)),
        is_campus=False,
    ),
)


@dataclass(frozen=True)
class Building:
    code: str
    name_ka: str
    name_en: str
    outline: tuple[Point, ...]


BUILDINGS: tuple[Building, ...] = (
    Building(
        "main",
        "მთავარი კორპუსი",
        "Main building",
        _m(
            (420, 240),
            (532, 240),
            (532, 266),
            (498, 266),
            (498, 395),
            (517, 398),
            (517, 412),
            (498, 415),
            (498, 547),
            (570, 547),
            (570, 578),
            (420, 578),
            (420, 457),
            (385, 457),
            (385, 362),
            (420, 362),
        ),
    ),
    Building("shop", "მაღაზია", "Shop", _m((562, 464), (587, 464), (587, 488), (562, 488))),
    Building("south", "შენობა", "Building", _m((592, 482), (612, 482), (612, 530), (592, 530))),
    Building("north", "შენობა", "Building", _m((558, 188), (610, 190), (608, 280), (560, 278))),
    Building("east", "შენობა", "Building", _m((640, 317), (685, 317), (685, 355), (640, 355))),
)


@dataclass(frozen=True)
class Aisle:
    """The aisle of one section and where its rows lie.

    Stops follow each other along ``direction`` every spot width, starting half a spot after
    the start (or after the end of the aisle it ``follows``). ``sides`` are the rows: +1 to
    the left of the direction as drawn (screen coordinates), -1 to the right.
    """

    start: Point | None
    direction: Point
    sides: tuple[int, ...]
    #: Junctions or ends of other aisles that this aisle joins at its start and end; None
    #: at the start when it ``follows`` another aisle.
    joins_start: str | None
    joins_end: str | None = None
    #: Continue at the end of this section's aisle.
    follows: str | None = None


def _along_side_road(along_px: float, offset_px: float) -> Point:
    """A point ``along_px`` from the bottom of the side road and ``offset_px`` east of it."""
    (x0, y0), (x1, y1) = (757, 388), (687, 277)
    length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
    ux, uy = (x1 - x0) / length, (y1 - y0) / length
    return _point(x0 + ux * along_px - uy * offset_px, y0 + uy * along_px + ux * offset_px)


_SIDE_ROAD = (-0.533, -0.846)  # unit vector from R-NS to R-NN

AISLES: dict[str, Aisle] = {
    # From the guard booth the lane leads left (north) and right (south); the spots start a
    # few meters away, so the middle stays empty.
    "W1": Aisle(_point(521.5, 380), (0, -1), (1, -1), "R-WG"),
    "W2": Aisle(_point(521.5, 420), (0, 1), (1, -1), "R-WG"),
    # One aisle straight in from the barrier, a row of spots on either side.
    "C1": Aisle(_point(562, 430), (1, 0), (1, -1), "R-C"),
    # Along the side road, 11 m into the lot, joined to the road at both ends.
    "NE1": Aisle(_along_side_road(12, 32), _SIDE_ROAD, (1, -1), "R-NS"),
    "NE2": Aisle(None, _SIDE_ROAD, (1, -1), None, "R-NN", follows="NE1"),
}

#: The lots: West between the building and the road, Central the yard by the shop,
#: North-east the strip east of the side road.
LOT_OUTLINES: dict[str, tuple[Point, ...]] = {
    "W": _m((498, 268), (545, 268), (545, 545), (498, 545)),
    "C": _m((558, 398), (624, 404), (620, 462), (558, 462)),
    "NE": (
        _along_side_road(2, 8),
        _along_side_road(124, 8),
        _along_side_road(124, 56),
        _along_side_road(2, 56),
    ),
}


def _affine(source: tuple[Point, ...], target: tuple[Point, ...]):
    """The affine map that brings ``source`` closest to ``target`` (least squares)."""
    rows = [(x, y, 1.0) for x, y in source]
    # The normal equations, solved for the x and the y of the target separately.
    ata = [[sum(r[i] * r[j] for r in rows) for j in range(3)] for i in range(3)]

    def solve(values: list[float]) -> list[float]:
        m = [[*ata[i], sum(r[i] * v for r, v in zip(rows, values, strict=True))] for i in range(3)]
        for col in range(3):
            pivot = max(range(col, 3), key=lambda r: abs(m[r][col]))
            m[col], m[pivot] = m[pivot], m[col]
            for r in range(3):
                if r != col:
                    f = m[r][col] / m[col][col]
                    m[r] = [a - f * b for a, b in zip(m[r], m[col], strict=True)]
        return [m[i][3] / m[i][i] for i in range(3)]

    ax, ay = solve([x for x, _ in target]), solve([y for _, y in target])
    return lambda x, y: (ax[0] * x + ax[1] * y + ax[2], ay[0] * x + ay[1] * y + ay[2])


def stall_spots(section: str, lot: str) -> tuple[Point, ...]:
    """Centers of the section's spots in campus meters, in the order of their numbers."""
    to_campus = _affine(PICTURE_LOT_CORNERS[lot], LOT_OUTLINES[lot])
    return tuple(
        (round(x, 2), round(y, 2))
        for x, y in (to_campus(*center) for center in STALL_CENTERS[section])
    )
