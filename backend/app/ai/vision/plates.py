"""The Georgian plate format AA-123-BB, and reading it out of what an OCR saw.

AI area: Neural Networks
"""

import re
import string

PLATE = re.compile(r"^[A-Z]{2}-\d{3}-[A-Z]{2}$")
LETTERS = string.ascii_uppercase
DIGITS = string.digits
#: Positions of the letters and of the digits in the 7 characters of a plate.
LETTER_POSITIONS = (0, 1, 5, 6)
DIGIT_POSITIONS = (2, 3, 4)

# What an OCR confuses, by the kind of character the position needs.
_AS_LETTER = {"0": "O", "1": "I", "2": "Z", "4": "A", "5": "S", "6": "G", "7": "T", "8": "B"}
#: More corrections than this, and it was not a plate.
MAX_FIXES = 2
_AS_DIGIT = {
    "O": "0", "D": "0", "Q": "0", "U": "0", "I": "1", "L": "1", "J": "1", "Z": "2",
    "S": "5", "G": "6", "B": "8", "T": "7", "A": "4",
}  # fmt: skip


def format_plate(chars: str) -> str:
    """ "AA123BB" → "AA-123-BB"."""
    return f"{chars[:2]}-{chars[2:5]}-{chars[5:]}"


def normalize_plate(text: str) -> tuple[str, int] | None:
    """The plate in an OCR text, and how many characters had to be corrected. The blue band's
    "GE" and the dashes may or may not be in the text."""
    raw = re.sub(r"[^A-Z0-9]", "", text.upper())
    candidates = [raw[i : i + 7] for i in range(max(len(raw) - 6, 0))]
    # Prefer the window after a leading "GE" of the band.
    if raw.startswith("GE") and len(raw) >= 9:
        candidates.insert(0, raw[2:9])
    best: tuple[str, int] | None = None
    for window in candidates:
        fixed, fixes = [], 0
        for i, char in enumerate(window):
            if i in LETTER_POSITIONS and not char.isalpha():
                char, fixes = _AS_LETTER.get(char, "?"), fixes + 1
            elif i in DIGIT_POSITIONS and not char.isdigit():
                char, fixes = _AS_DIGIT.get(char, "?"), fixes + 1
            fixed.append(char)
        plate = format_plate("".join(fixed))
        if PLATE.match(plate) and fixes <= MAX_FIXES and (best is None or fixes < best[1]):
            best = (plate, fixes)
    return best
