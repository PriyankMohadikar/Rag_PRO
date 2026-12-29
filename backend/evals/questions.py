"""Thirty questions with known answers.

`needs` are words that must reach the language model. `says` are patterns that must all be in the answer.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    kind: str
    question: str
    says: tuple[str, ...] = ()
    needs: tuple[str, ...] = ()


CASES = [
    # The answer is spread over two passages of one section, or its passage makes no sense without the one before.
    Case("split", "How long must a room be aired after a class B spill?", (r"\b(1|one|an) hour",),
         ("the room is aired for at least twenty minutes", "For class B fluids this is an hour")),
    Case("split", "How much may the chemicals cabinet hold, and what happens to a delivery that goes over it?", (r"\b40\b", r"outside store"),
         ("holds at most 40 litres", "the extra bottles go to the outside store")),
    Case("split", "In which months is the pump rig serviced, and how long is it out of use?", (r"March", r"September", r"\b(3|three) days"),
         ("in March and September", "out of use for three days")),
    Case("split", "May a colleague without a crane card help with a lift?", (r"guide",),
         ("A colleague", "without a card may guide the load")),
    Case("split", "How long is a room aired after an ordinary spill, and how long after a class B spill?",
         (r"\b(20|twenty) minutes", r"\b(1|one|an) hour"),
         ("the room is aired for at least twenty minutes", "For class B fluids this is an hour")),
    Case("split", "Where is the forklift battery charged, and how long does a full charge take?", (r"outside", r"\b(8|eight) hours"),
         ("at the charging point outside", "A full charge takes eight hours")),
    Case("split", "Can visitors enter the test hall, and how many may one escort take?", (r"escort", r"\b(4|four)\b"),
         ("Visitors may come in with an escort", "at most four visitors")),
    Case("split", "Where do I wait after a fire alarm, and until when?", (r"car park", r"ticked off|fire service"),
         ("The meeting point is the car park", "until your name has been ticked off")),
    Case("split", "What number do I call for a large chemical spill, and by when must it be reported on the form?", (r"\b333\b", r"\b24 hours"),
         ("call the internal number 333", "on the safety form within 24 hours")),

    # One passage of a long section holds the answer.
    Case("long", "What is the pressure limit for reinforced housings?", (r"\b18 bar",), ("it is 18 bar",)),
    Case("long", "How long does an opened bottle of class B keep?", (r"\b(6|six) weeks",), ("only six weeks",)),
    Case("long", "How much can the crane lift in winter?", (r"\b350\b",), ("reduced to 350 kilograms",)),
    Case("long", "Where is the meeting point in a strong west wind?", (r"bus stop",), ("the bus stop on Harbour Road",)),
    Case("long", "How fast may the forklift go outdoors?", (r"\b10 kilomet",), ("the limit is 10 kilometres an hour",)),
    Case("long", "How long do I wait before the rig is opened once the gauge reads zero?", (r"\b(10|ten) minutes",), ("a further ten minutes",)),
    Case("long", "How soon must an injury be reported to the insurer?", (r"\b(8|eight) days",), ("within eight days",)),

    # Short sections, where nothing is split. These must not get worse.
    Case("short", "How many days of annual leave do I get?", (r"\b26\b",), ("26 days of paid annual leave",)),
    Case("short", "What is the hotel limit?", (r"\b140\b",), ("The hotel limit is 140 euros",)),
    Case("short", "How much notice do I give during probation?", (r"\b(7|seven) days",), ("with seven days' written notice",)),
    Case("short", "What does error E7 mean?", (r"calibration", r"expired"), ("the calibration has expired",)),
    Case("short", "How much can I claim for meals?", (r"\b45\b",), ("up to 45 euros a day",)),
    Case("short", "How often should the logger be calibrated?", (r"\b90 days",), ("Calibrate the logger every 90 days",)),
    Case("short", "How long do I get full pay when I am ill?", (r"\b20 days",), ("the first 20 days of sickness",)),
    Case("short", "How much annual leave do I get and what is the hotel limit?", (r"\b26\b", r"\b140\b"),
         ("26 days of paid annual leave", "The hotel limit is 140 euros")),

    # Not in any document. The right answer is to say so.
    Case("absent", "How much does the company pay into my pension?"),
    Case("absent", "What is the name of the site manager?"),
    Case("absent", "How much does the Fathom 3 cost?"),
    Case("absent", "What is the heaviest load the forklift can carry?"),
    Case("absent", "What is the password for the guest wifi?"),
    Case("absent", "Can I claim the cost of a pet sitter while I travel?"),
]
