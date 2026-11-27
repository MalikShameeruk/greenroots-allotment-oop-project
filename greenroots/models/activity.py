"""The ActivityEntry class: one line of the in-memory audit trail.

Every change made through the service layer is recorded with the session
date, an area (category) and a short description. The trail supports
accountability: a site manager can see who was allocated what, which
payments were taken and when personal data was exported or anonymised.
Entries hold identifiers, not personal details, so the log itself does not
become another copy of members' personal data.
"""

from greenroots.exceptions import ValidationError
from greenroots.models.enums import ActivityCategory
from greenroots.utils.simple_date import SimpleDate
from greenroots.utils.validators import require_text


class ActivityEntry:
    """An unchangeable record of one action taken in the system."""

    def __init__(self, entry_id: str, date: SimpleDate | str, category: ActivityCategory, message: str):
        if not entry_id:
            raise ValidationError("An activity entry needs an identifier.")
        if not isinstance(category, ActivityCategory):
            raise ValidationError("Activity category must be an ActivityCategory value.")
        self._entry_id = entry_id
        self._date = SimpleDate.coerce(date)
        self._category = category
        self._message = require_text(message, "Activity message", max_length=300)

    @property
    def entry_id(self) -> str:
        return self._entry_id

    @property
    def date(self) -> SimpleDate:
        return self._date

    @property
    def category(self) -> ActivityCategory:
        return self._category

    @property
    def message(self) -> str:
        return self._message

    def to_dict(self) -> dict:
        return {
            "entry_id": self._entry_id,
            "date": str(self._date),
            "category": self._category.value,
            "message": self._message,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ActivityEntry":
        return cls(data["entry_id"], data["date"], ActivityCategory.from_value(data["category"]), data["message"])

    def __str__(self) -> str:
        return f"{self._date} [{self._category.label}] {self._message}"
