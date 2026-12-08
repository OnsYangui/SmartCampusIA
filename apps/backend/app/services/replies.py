"""Texts the application writes itself, without the model: instant, and never invented.

They live in `app/content/templates.json`. A language absent from an entry's "validated" list is
pending review by a speaker.
"""

import json
from pathlib import Path

LANGUAGES = ("fr", "en", "ar", "derja", "arabizi")
CONTENT: dict = json.loads(
    (Path(__file__).parent.parent / "content" / "templates.json").read_text("utf-8")
)


def _all(name: str) -> dict[str, str]:
    return CONTENT[name]["texts"]


def _one(name: str) -> str:
    return next(iter(CONTENT[name]["texts"].values()))


ACK = _all("ACK")
ADMISSION_LEAD = _all("ADMISSION_LEAD")
ARABIZI_LEAD = _one("ARABIZI_LEAD")
ASK_FEES = _all("ASK_FEES")
ASK_PROGRAMME = _all("ASK_PROGRAMME")
CAPABILITY = _all("CAPABILITY")
CONTACT = _all("CONTACT")
DERJA_LEAD = _one("DERJA_LEAD")
FAREWELL = _all("FAREWELL")
FEES_NOTE = _all("FEES_NOTE")
DISPUTED_FEES_NOTE = _all("DISPUTED_FEES_NOTE")
PERIOD_NOTE = _all("PERIOD_NOTE")
GREETING = _all("GREETING")
LAUGHTER = _all("LAUGHTER")
NO_AMOUNT = _all("NO_AMOUNT")
PROGRAMMES_LEAD = _all("PROGRAMMES_LEAD")
SOURCE_NOTE = _all("SOURCE_NOTE")
THANKS = _all("THANKS")
UNCLEAR = _all("UNCLEAR")
FEES_LEAD = _all("FEES_LEAD")
PAGE_FEES_LEAD = _all("PAGE_FEES_LEAD")
PAGE_FEES_NOTE = _all("PAGE_FEES_NOTE")
CONTACT_LEAD = _all("CONTACT_LEAD")
CONTACT_PENDING_NOTE = _all("CONTACT_PENDING_NOTE")
CONTACT_CONFIRMED_NOTE = _all("CONTACT_CONFIRMED_NOTE")
PENDING_PAGE_NOTE = _all("PENDING_PAGE_NOTE")
ASK_PROFILE = _all("ASK_PROFILE")
SEVERAL_NUMBERS_NOTE = _all("SEVERAL_NUMBERS_NOTE")
