"""Number words in Georgian and English, replaced by digits before the parser reads the text.

AI area: NLP
"""

import re

# Georgian numerals lose their final -ი before a noun ("ორ საათს") and take case endings
# ("თერთმეტზე", "ცხრიდან", "ათის"), so they are matched as stems. Longest first: "ოცდაათ"
# before "ოც", "თერთმეტ" before "ერთ".
KA_STEMS: dict[str, int] = {
    "ერთ": 1,
    "ორ": 2,
    "სამ": 3,
    "ოთხ": 4,
    "ხუთ": 5,
    "ექვს": 6,
    "შვიდ": 7,
    "რვ": 8,
    "ცხრ": 9,
    "ათ": 10,
    "თერთმეტ": 11,
    "თორმეტ": 12,
    "ცამეტ": 13,
    "თოთხმეტ": 14,
    "თხუთმეტ": 15,
    "თექვსმეტ": 16,
    "ჩვიდმეტ": 17,
    "თვრამეტ": 18,
    "ცხრამეტ": 19,
    "ოც": 20,
    "ოცდახუთ": 25,
    "ოცდაათ": 30,
    "ორმოც": 40,
    "ორმოცდახუთ": 45,
    "ორმოცდაათ": 50,
    "სამოც": 60,
    "ოთხმოცდაათ": 90,
}

EN_WORDS: dict[str, int] = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "twenty-five": 25,
    "thirty": 30,
    "forty": 40,
    "forty-five": 45,
    "fifty": 50,
    "sixty": 60,
    "ninety": 90,
}

_KA_ALTERNATIVES = "|".join(sorted(KA_STEMS, key=len, reverse=True))
# Stem, then the vowel of the nominative or of a case ending, then the ending itself.
_KA_NUMBER = re.compile(rf"\b({_KA_ALTERNATIVES})([ია])?(ზე|დან|მდე|ს|თ)?\b")
# "ორნახევარი", "ერთნახევრით": a number and a half.
_KA_AND_A_HALF = re.compile(rf"\b({_KA_ALTERNATIVES})(?:ი)?ნახევ(?:არ|რ)[ა-ჰ]*")
_EN_NUMBER = re.compile(r"\b(" + "|".join(sorted(EN_WORDS, key=len, reverse=True)) + r")\b")


def _ka_number(match: re.Match[str]) -> str:
    number = KA_STEMS[match[1]]
    vowel, ending = match[2] or "", match[3] or ""
    if not vowel and not ending and match[1] in ("რვ", "ცხრ"):
        return match[0]  # not a word on its own
    # The ending stays, so that "-ზე" (at) and "-დან" (from) still mean what they meant.
    return f"{number}-{vowel}{ending}" if ending else str(number)


def words_to_digits(text: str) -> str:
    """``text`` in lower case. "თერთმეტზე" → "11-ზე", "ორი საათით" → "2 საათით",
    "ათის ნახევარზე" → "10-ის ნახევარზე", "eleven" → "11"."""
    text = _KA_AND_A_HALF.sub(lambda m: f"{KA_STEMS[m[1]]}.5", text)
    text = _KA_NUMBER.sub(_ka_number, text)
    return _EN_NUMBER.sub(lambda m: str(EN_WORDS[m[1]]), text)
