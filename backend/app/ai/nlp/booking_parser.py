"""Reads a booking request typed in Georgian or English: when, how long, where and which spot.

Rule-based: regular expressions over the normalized text, in a fixed order (dates before
numbers, ranges before single times, durations before times), each one consuming what it
matched. What is left over and is not a filler word lowers the confidence.

AI area: NLP
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from enum import StrEnum

from app.ai.nlp.numbers import words_to_digits


class Intent(StrEnum):
    BOOK = "book"
    PRICE = "price"


class Part(StrEnum):
    """Part of the day, which decides between 9 in the morning and 9 in the evening."""

    MORNING = "morning"
    DAY = "day"
    EVENING = "evening"
    NIGHT = "night"


#: Fields a booking needs; a price question only needs the duration.
REQUIRED = {Intent.BOOK: ("date", "start_time", "duration"), Intent.PRICE: ("duration",)}


@dataclass(frozen=True)
class Found:
    """A piece of the request and the field it filled, for showing what was understood."""

    field: str
    text: str


@dataclass
class ParsedBooking:
    text: str
    language: str
    intent: Intent = Intent.BOOK
    date: date | None = None
    start_time: time | None = None
    duration_minutes: int | None = None
    #: A section code or its letter as typed ("W1", "C", "B"), upper case.
    zone: str | None = None
    #: A lot named in words: "west", "central" or "north_east".
    lot: str | None = None
    spot_type: str | None = None
    starts_now: bool = False
    #: Guesses: "date" (no day given), "pm" (3 means 15:00), "time" (a bare number).
    assumed: list[str] = field(default_factory=list)
    found: list[Found] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    confidence: float = 0.0
    #: Words that were neither understood nor filler.
    unknown: list[str] = field(default_factory=list)


# --- language ---

_GEORGIAN = re.compile(r"[\u10a0-\u10ff\u1c90-\u1cbf]")
_LATIN = re.compile(r"[a-zA-Z]")


def detect_language(text: str) -> str:
    """ "ka" if most letters are Georgian, otherwise "en". "VIP ადგილი" is Georgian."""
    georgian, latin = len(_GEORGIAN.findall(text)), len(_LATIN.findall(text))
    return "ka" if georgian and georgian >= latin / 2 else "en"


# --- patterns ---

_H = r"(\d{1,2})(?:[:.](\d{2}))?"  # hour and optional minutes
_AMPM = r"(a\.?m\.?|p\.?m\.?)"
_DURATION_AHEAD = r"(?!\s*-?\s*(?:hours?|hrs?|h\b|mins?\b|minutes?|საათ(?:ით|ი|ის|ს)?\b|სთ|წუთ))"

_PRICE = [
    r"\bhow\s+much(?:\s+(?:is|does|would|will)\s+(?:it|that)(?:\s+(?:cost|be))?)?",
    r"\bwhat(?:'s|\s+is|\s+does|\s+would)?\s+(?:the\s+)?(?:price|cost)\b",
    r"\b(?:price|prices|cost|costs|fee|tariff)\b",
    r"\b(?:რა|რამდენი?)\s+(?:ღირს|ჯდება|დაჯდება|დამიჯდება)",
    r"\b(?:ღირს|ჯდება|დაჯდება|დამიჯდება)\b",
    r"\b(?:ფას[ა-ჰ]*|ღირებულ[ა-ჰ]*|ტარიფ[ა-ჰ]*)",
]

_SPOT_TYPES = [
    ("vip", r"\bvip\b|\bვიპ[ა-ჰ]*"),
    (
        "disabled",
        r"\b(?:disabled|accessible|wheelchair|handicap\w*)\b|\bშშმ[ა-ჰ]*"
        r"|\bშეზღუდული\s+შესაძლებლობ[ა-ჰ]*|\bინვალიდ[ა-ჰ]*",
    ),
    (
        "ev",
        r"\b(?:ev(?:\s+(?:charger|charging))?|electric|charging|charger)\b|\bელექტრო[ა-ჰ]*|\bდამტენ[ა-ჰ]*|\bდატენვ[ა-ჰ]*",
    ),
    ("staff", r"\bstaff\b|\bთანამშრომ[ა-ჰ]*|\bპერსონალ[ა-ჰ]*"),
    ("regular", r"\b(?:regular|normal|standard|ordinary)\b|\bჩვეულებრივ[ა-ჰ]*"),
]

_LOT_TAIL = (
    r"(?:\s+(?:lot|parking|zone|section|area"
    r"|ეზო[ა-ჰ]*|პარკინგ[ა-ჰ]*|ავტოსადგომ[ა-ჰ]*|ზონ[ა-ჰ]*|სექცი[ა-ჰ]*))?"
)
_LOTS = [
    ("north_east", r"\bnorth[- ]?east(?:ern)?\b|\bჩრდილო-?აღმოსავლეთ[ა-ჰ]*"),
    ("west", r"\bwest(?:ern)?\b|\bდასავლეთ[ა-ჰ]*|\bდასავლურ[ა-ჰ]*"),
    ("central", r"\bcent(?:ral|er|re)\b|\bცენტრ[ა-ჰ]*"),
]
_ZONE_WORD = r"(?:zone|section|sector|area)"
_KA_ZONE_WORD = r"(?:ზონ|სექცი|სექტორ)[ა-ჰ]*"
# Not a short English word in front of "zone": "in zone C".
_CODE = r"(?!(?:in|at|on|an|to|of|my|or|by|is|it|am|pm|no|any)\b)([a-z]{1,2}[1-9]?)"
_ZONES = [
    rf"\b{_ZONE_WORD}\s+{_CODE}\b",
    rf"\b{_CODE}\s+{_ZONE_WORD}\b",
    rf"\b{_CODE}\s*-?\s*{_KA_ZONE_WORD}",
    rf"\b{_KA_ZONE_WORD}\s+{_CODE}\b",
    r"\b([a-z]{1,2}[1-9])\b",  # a section code on its own: "W1", "NE2"
]

_RELATIVE_DAYS = [
    (r"\bday\s+after\s+tomorrow\b", 2, None),
    (r"\b(?:tomorrow|tmrw|tmr)\b", 1, None),
    (r"\btonight\b", 0, Part.EVENING),
    (r"\bthis\s+(morning|afternoon|evening)\b", 0, "group"),
    (r"\btoday\b", 0, None),
    (r"\bზეგ\b", 2, None),
    (r"\bხვალ(?:ე|ინდელ[ა-ჰ]*)?\b", 1, None),
    (r"\bამაღამ\b", 0, Part.EVENING),
    (r"\bდღეს(?:ვე)?\b", 0, None),
]
_NOW = r"\b(?:right\s+now|now|asap|immediately)\b|\bახლა(?:ვე)?\b|\bეხლა\b|\bახლავე\b"

_EN_WEEKDAYS = {
    "mon": 0, "monday": 0, "tue": 1, "tues": 1, "tuesday": 1, "wed": 2, "wednesday": 2,
    "thu": 3, "thur": 3, "thurs": 3, "thursday": 3, "fri": 4, "friday": 4, "sat": 5,
    "saturday": 5, "sun": 6, "sunday": 6,
}  # fmt: skip
_KA_WEEKDAYS = {
    "ორშაბათ": 0, "სამშაბათ": 1, "ოთხშაბათ": 2, "ხუთშაბათ": 3, "პარასკევ": 4, "შაბათ": 5,
    "კვირ": 6,
}  # fmt: skip
_EN_WEEKDAY = (
    r"\b(?:(next|this|on|coming)\s+)?("
    + "|".join(sorted(_EN_WEEKDAYS, key=len, reverse=True))
    + r")\b"
)
_KA_WEEKDAY = (
    r"\b(?:(მომავალ|შემდეგ|მომდევნო|ამ)\s+)?("
    + "|".join(sorted(_KA_WEEKDAYS, key=len, reverse=True))
    + r")(?:ი|ს|ა|ას|ის|იდან)?\b"
)
_NEXT_WORDS = {"next", "მომავალ", "შემდეგ", "მომდევნო"}

_EN_MONTHS = [
    "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec",
]  # fmt: skip
_KA_MONTHS = [
    "იანვარ", "თებერვალ", "მარტ", "აპრილ", "მაის", "ივნის", "ივლის", "აგვისტო", "სექტემბერ",
    "ოქტომბერ", "ნოემბერ", "დეკემბერ",
]  # fmt: skip
_EN_MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_KA_MONTH = "(" + "|".join(_KA_MONTHS) + ")[ა-ჰ]*"

_PARTS = [
    (r"\bდილ(?:ის|ით|ას)\b|\b(?:in\s+the\s+)?morning\b", Part.MORNING),
    (r"\bშუადღ(?:ის|ით|ისას)\b|\bნაშუადღევ[ა-ჰ]*|\b(?:in\s+the\s+)?afternoon\b", Part.DAY),
    (r"\bდღის\b", Part.DAY),
    (r"\bსაღამო(?:ს|თი|ისას)\b|\b(?:in\s+the\s+)?evening\b", Part.EVENING),
    (r"\bღამ(?:ის|ით)\b|\bat\s+night\b", Part.NIGHT),
]

#: Words that carry no field and do not lower the confidence.
FILLER = set(
    """i want need would like to a an the spot place space parking park book reserve please
    for at on in me can get from some my car it is will be and of 'd i'd let let's lets a.m
    could you find have there any free just around about starting until till hi hello
    მინდა მინდოდა ადგილი ადგილს ადგილის ადგილზე ადგილისთვის დაჯავშნა დამიჯავშნე დაჯავშნე
    დავჯავშნო ჯავშანი მჭირდება გთხოვთ გთხოვ თუ შეიძლება და პარკინგი პარკირება მანქანის
    მანქანა ჩემთვის რა სადმე თავისუფალი გამარჯობა ერთ-ერთი ზე ით დან მდე საათზე
    """.split()
)


class _Text:
    """The request, from which each pattern cuts out what it matched."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.found: list[Found] = []

    def take(self, pattern: str, field: str) -> re.Match[str] | None:
        match = re.search(pattern, self.text)
        if match:
            start, end = match.span()
            self.found.append(Found(field, match[0].strip()))
            self.text = self.text[:start] + " " * (end - start) + self.text[end:]
        return match

    def take_first(self, patterns: list[tuple[str, object]], field: str):
        for pattern, value in patterns:
            if match := self.take(pattern, field):
                return value, match
        return None, None

    def leftover_words(self) -> list[str]:
        return re.findall(r"[\w'.]+", self.text)


def normalize(text: str) -> str:
    text = text.lower().replace("–", "-").replace("—", "-").replace("−", "-")
    text = text.replace("’", "'").replace("`", "'")
    text = re.sub(r"[,;!?]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def to_time(hour: int, minute: int, ampm: str | None, part: Part | None) -> tuple[time, bool]:
    """The clock time, and whether a bare 1-6 was taken as the afternoon: the parking is
    busy by day, so "at 3" means 15:00."""
    if hour > 24 or minute > 59:
        raise ValueError("not a time")
    guessed = False
    if ampm and ampm.startswith("a"):
        hour = 0 if hour == 12 else hour
    elif ampm:
        hour = hour if hour == 12 else hour + 12
    elif part in (Part.EVENING, Part.DAY):
        hour = hour + 12 if hour < 12 else hour
    elif part is Part.NIGHT:
        hour = hour + 12 if 6 <= hour < 12 else (0 if hour == 12 else hour)
    elif part is Part.MORNING:
        hour = 0 if hour == 12 else hour
    elif 1 <= hour <= 6:
        hour, guessed = hour + 12, True
    return time(hour % 24, minute), guessed


def _minutes(hours: str, extra: str | None = None) -> int:
    return round(float(hours.replace(",", ".")) * 60) + int(extra or 0)


class _Parser:
    def __init__(self, text: str, now: datetime) -> None:
        self.now = now
        self.today = now.date()
        self.result = ParsedBooking(text=text, language=detect_language(text))
        self.words = _Text(words_to_digits(normalize(text)))
        self.parts: list[Part] = []

    def run(self) -> ParsedBooking:
        r, w = self.result, self.words
        if any([w.take(p, "intent") for p in _PRICE]):
            r.intent = Intent.PRICE
        r.spot_type, _ = w.take_first([(p, key) for key, p in _SPOT_TYPES], "spot_type")
        self._zone()
        self._date()
        while True:
            part, _ = w.take_first(_PARTS, "part_of_day")
            if part is None:
                break
            self.parts.append(part)
        if not self._range():
            self._half_hour_time()
            self._duration()
            self._time()
        self._finish()
        return r

    # --- the fields ---

    def _zone(self) -> None:
        w, r = self.words, self.result
        lot, _ = w.take_first([(f"(?:{p}){_LOT_TAIL}", key) for key, p in _LOTS], "zone")
        r.lot = lot
        for pattern in _ZONES:
            if match := w.take(pattern, "zone"):
                r.zone = match[1].upper()
                return

    def _date(self) -> None:
        w, r = self.words, self.result
        if w.take(_NOW, "date"):
            r.date, r.starts_now = self.today, True
            r.start_time = self.now.time().replace(second=0, microsecond=0)
            return
        for pattern, days, part in _RELATIVE_DAYS:
            if match := w.take(pattern, "date"):
                r.date = self.today + timedelta(days=days)
                if part == "group":
                    part = {"morning": Part.MORNING, "afternoon": Part.DAY}.get(
                        match[1], Part.EVENING
                    )
                if isinstance(part, Part):
                    self.parts.append(part)
                return
        if day := self._calendar_date():
            r.date = day
            return
        for pattern, names in ((_EN_WEEKDAY, _EN_WEEKDAYS), (_KA_WEEKDAY, _KA_WEEKDAYS)):
            if match := w.take(pattern, "date"):
                ahead = (names[match[2]] - self.today.weekday()) % 7
                if ahead == 0 and match[1] in _NEXT_WORDS:
                    ahead = 7
                r.date = self.today + timedelta(days=ahead)
                return

    def _calendar_date(self) -> date | None:
        w = self.words
        candidates: list[tuple[int, int, int | None]] = []
        if m := w.take(r"\b(20\d\d)-(\d{1,2})-(\d{1,2})\b", "date"):
            candidates.append((int(m[3]), int(m[2]), int(m[1])))
        elif m := w.take(r"\b(\d{1,2})[./](\d{1,2})[./](\d{2,4})\b", "date"):
            year = int(m[3])
            candidates.append((int(m[1]), int(m[2]), year + 2000 if year < 100 else year))
        elif m := w.take(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_EN_MONTH}", "date"):
            candidates.append((int(m[1]), _EN_MONTHS.index(m[2]) + 1, None))
        elif m := w.take(rf"\b{_EN_MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", "date"):
            candidates.append((int(m[2]), _EN_MONTHS.index(m[1]) + 1, None))
        elif m := w.take(rf"\b(\d{{1,2}})\s*-?\s*{_KA_MONTH}", "date"):
            candidates.append((int(m[1]), _KA_MONTHS.index(m[2]) + 1, None))
        for day, month, year in candidates:
            try:
                found = date(year or self.today.year, month, day)
            except ValueError:
                return None
            if year is None and found < self.today:
                found = found.replace(year=found.year + 1)
            return found
        return None

    def _part(self, index: int) -> Part | None:
        return self.parts[index] if self.parts else None

    def _set_time(self, hour: str, minute: str | None, ampm: str | None, part: Part | None):
        moment, guessed = to_time(int(hour), int(minute or 0), ampm, part)
        self.result.start_time = moment
        if guessed:
            self.result.assumed.append("pm")
        return moment

    def _range(self) -> bool:
        w, r = self.words, self.result
        patterns = [
            # 9-დან 11-მდე, 10:00-დან 12:30-მდე, 9 საათიდან 11 საათამდე
            rf"\b{_H}\s*-?\s*(?:საათ)?(?:იდან|დან)\s+(?:[ა-ჰ]+\s+)?{_H}\s*-?\s*(?:საათ)?(?:ამდე|მდე)\b",
            # from 9 to 11am, 14:00-16:00, 9am - 11am
            rf"\b(?:from\s+)?{_H}\s*{_AMPM}?\s*(?:-|to|until|till)\s*{_H}\s*{_AMPM}?{_DURATION_AHEAD}",
        ]
        for i, pattern in enumerate(patterns):
            match = re.search(pattern, w.text)
            if not match:
                continue
            if i == 0:
                h1, m1, h2, m2 = match.groups()
                a1 = a2 = None
            else:
                h1, m1, a1, h2, m2, a2 = match.groups()
                # A plain "9-11" without "from" is too unsure, unless it has minutes.
                if not (match[0].startswith("from") or m1 or a1 or a2 or "to" in match[0]):
                    continue
            a1 = a1 or (a2 if a2 and int(h1) <= int(h2) else None)
            try:
                start = self._set_time(h1, m1, a1, self._part(0))
                end, _ = to_time(int(h2), int(m2 or 0), a2, self._part(-1))
            except ValueError:
                continue
            w.take(re.escape(match[0]), "time")
            minutes = (
                datetime.combine(self.today, end) - datetime.combine(self.today, start)
            ).total_seconds() // 60
            if minutes <= 0:
                minutes += 24 * 60
            r.duration_minutes = int(minutes)
            r.found.append(Found("duration", match[0].strip()))
            return True
        return False

    def _half_hour_time(self) -> None:
        """ "ათის ნახევარზე" is half of the tenth hour: 9:30. "half past nine" is 9:30 too."""
        w = self.words
        if m := w.take(
            r"\b(\d{1,2})\s*-?\s*(?:ის|საათის)\s+ნახევ(?:არ|რ)(?:ზე|იდან|ისთვის)?\b", "time"
        ):
            self._set_time(str(int(m[1]) - 1 or 12), "30", None, self._part(0))
        elif m := w.take(r"\bhalf\s+past\s+(\d{1,2})\b", "time"):
            self._set_time(m[1], "30", None, self._part(0))
        elif m := w.take(r"\bquarter\s+past\s+(\d{1,2})\b", "time"):
            self._set_time(m[1], "15", None, self._part(0))
        elif m := w.take(r"\bquarter\s+to\s+(\d{1,2})\b", "time"):
            self._set_time(str(int(m[1]) - 1 or 12), "45", None, self._part(0))

    def _duration(self) -> None:
        w, r = self.words, self.result
        fixed = [
            (r"\b(?:for\s+)?(?:an?|1)\s+hour\s+and\s+a\s+half\b", 90),
            (r"\b(?:for\s+)?half\s+an?\s+hour\b|\bhalf[- ]hour\b", 30),
            (r"\b(?:for\s+)?(?:a\s+)?quarter\s+(?:of\s+)?an?\s+hour\b", 15),
            (r"\bსაათნახევ(?:არ|რ)[ა-ჰ]*|\bსაათ(?:ი|ით)?\s+(?:და\s+)?ნახევ(?:არ|რ)[ა-ჰ]*", 90),
            (r"\bნახევ(?:არ|რ)(?:ი)?\s+საათ(?:ით|ი|ის|ს)?\b", 30),
            (r"\bმეოთხედ[ა-ჰ]*\s+საათ[ა-ჰ]*", 15),
        ]
        value, _ = w.take_first(fixed, "duration")
        if value is not None:
            r.duration_minutes = value
            return
        units = [
            (r"\b(?:for\s+)?(\d+(?:[.,]\d+)?)\s+and\s+a\s+half\s+hours?\b", "half"),
            (r"\b(\d+)\s*-?\s*საათ(?:ი)?\s+და\s+ნახევ(?:არ|რ)[ა-ჰ]*", "half"),
            (
                r"\b(?:for\s+)?(\d+(?:[.,]\d+)?)\s*-?\s*(?:hours?|hrs?|h)\b"
                r"(?:\s*(?:and\s+)?(\d+)\s*(?:minutes?|mins?)\b)?",
                "hours",
            ),
            (
                r"\b(\d+(?:[.,]\d+)?)\s*-?\s*(?:საათ(?:ით|ის|ი|ს)?|სთ)\b\.?"
                r"(?:\s*(?:და\s+)?(\d+)\s*-?\s*წუთ(?:ით|ი|ის|ს)?\b)?",
                "hours",
            ),
            (r"\b(?:for\s+)?(\d+)\s*(?:minutes?|mins?|min)\b", "minutes"),
            (r"\b(\d+)\s*-?\s*წუთ(?:ით|ი|ის|ს)?\b", "minutes"),
            (r"\b(?:for\s+)?(?:an|one)\s+hour\b|\bსაათით\b", "one"),
        ]
        for pattern, kind in units:
            if m := w.take(pattern, "duration"):
                if kind == "half":
                    r.duration_minutes = _minutes(m[1]) + 30
                elif kind == "hours":
                    r.duration_minutes = _minutes(m[1], m[2])
                elif kind == "minutes":
                    r.duration_minutes = int(m[1])
                else:
                    r.duration_minutes = 60
                return

    def _time(self) -> None:
        w, r = self.words, self.result
        if r.start_time is not None:
            return
        if w.take(r"\b(?:at\s+)?(?:noon|midday)\b|\bშუადღეს\b", "time"):
            r.start_time = time(12, 0)
            return
        patterns = [
            # 11-ზე, 11 საათზე, 9-დან, 14:30-ზე
            (rf"\b{_H}\s*-?\s*(?:საათ(?:ზე|იდან|ისთვის)|ზე|იდან|დან|ისთვის)\b", False),
            (rf"\b{_H}\s*{_AMPM}", True),
            (
                rf"\b(?:at|from|by|around|after|starting(?:\s+at)?)\s+{_H}\s*(?:o'?clock|h\b)?"
                + _DURATION_AHEAD,
                False,
            ),
            (r"\b(\d{1,2}):(\d{2})\b", False),
        ]
        for pattern, has_ampm in patterns:
            match = re.search(pattern, w.text)
            if not match:
                continue
            try:
                self._set_time(match[1], match[2], match[3] if has_ampm else None, self._part(0))
            except ValueError:
                continue
            w.take(re.escape(match[0]), "time")
            return
        # A number on its own, as in "tomorrow 11 2 hours": a time, but a guess.
        match = re.search(r"\b(\d{1,2})\b(?!\s*(?:ადგილ|spots?|places?|cars?|მანქან))", w.text)
        if match and int(match[1]) <= 23:
            self._set_time(match[1], None, None, self._part(0))
            w.take(rf"\b{match[1]}\b", "time")
            r.assumed.append("time")

    # --- what is missing, and how sure we are ---

    def _finish(self) -> None:
        r = self.result
        r.found = self.words.found
        if r.intent is Intent.PRICE and r.start_time is None:
            # "How much for 2 hours?": from now.
            r.date = r.date or self.today
            r.start_time = self.now.time().replace(second=0, microsecond=0)
            r.starts_now = True
        if r.start_time is not None and r.date is None:
            later = r.start_time >= self.now.time()
            r.date = self.today if later else self.today + timedelta(days=1)
            r.assumed.append("date")
        values = {"date": r.date, "start_time": r.start_time, "duration": r.duration_minutes}
        required = REQUIRED[r.intent]
        r.missing = [name for name in REQUIRED[Intent.BOOK] if values[name] is None]
        if r.intent is Intent.PRICE:
            r.missing = [name for name in r.missing if name in required]

        all_words = normalize(r.text).split()
        r.unknown = [
            word
            for word in self.words.leftover_words()
            if word.strip(".'-") and word.strip(".'-") not in FILLER and not word.isdigit()
        ]
        known = 1 - len(r.unknown) / max(len(all_words), 1)
        filled = sum(values[name] is not None for name in required) / len(required)
        confidence = 0.6 * filled + 0.4 * known - 0.05 * len(r.assumed)
        if not r.found:
            confidence = 0.1 * known  # nothing understood, however polite
        r.confidence = round(min(max(confidence, 0.0), 1.0), 2)


def parse_booking(text: str, now: datetime) -> ParsedBooking:
    """``now`` in the local time of the parking: "tomorrow" and "at 9" are local."""
    return _Parser(text, now).run()
