import re

_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
_WORDS |= {"thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90"}
# "one" is usually a pronoun ("one of the owners"), so it proves nothing either way.
del _WORDS["one"]


def numbers(text: str) -> set[str]:
    """Every number in the text, so that "1,000", "26" and "six" can be compared."""
    digits = {n.replace(",", "").lstrip("0") or "0" for n in re.findall(r"\d+(?:[.,]\d+)*", text)}
    words = {_WORDS[w] for w in re.findall(r"[a-z]+", text.lower()) if w in _WORDS}
    return digits | words
