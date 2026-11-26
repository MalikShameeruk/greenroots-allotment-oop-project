"""The Announcement class: a notice published for an allotment site."""

from greenroots.exceptions import ValidationError
from greenroots.models.enums import AnnouncementCategory
from greenroots.utils.simple_date import SimpleDate
from greenroots.utils.validators import require_text


class Announcement:
    """A site notice such as maintenance work, an event or a facility closure."""

    def __init__(
        self,
        announcement_id: str,
        site_id: str,
        title: str,
        description: str,
        category: AnnouncementCategory,
        publication_date: SimpleDate | str,
        expiry_date: SimpleDate | str | None = None,
    ):
        if not announcement_id or not site_id:
            raise ValidationError("An announcement must have an identifier and a site.")
        self._announcement_id = announcement_id
        self._site_id = site_id
        self.title = title
        self.description = description
        self.category = category
        self._publication_date = SimpleDate.coerce(publication_date)
        self._expiry_date = None
        self.expiry_date = expiry_date

    @property
    def announcement_id(self) -> str:
        return self._announcement_id

    @property
    def site_id(self) -> str:
        return self._site_id

    @property
    def title(self) -> str:
        return self._title

    @title.setter
    def title(self, value: str) -> None:
        self._title = require_text(value, "Title", max_length=80)

    @property
    def description(self) -> str:
        return self._description

    @description.setter
    def description(self, value: str) -> None:
        self._description = require_text(value, "Description", max_length=1000)

    @property
    def category(self) -> AnnouncementCategory:
        return self._category

    @category.setter
    def category(self, value: AnnouncementCategory) -> None:
        if not isinstance(value, AnnouncementCategory):
            raise ValidationError("Category must be an AnnouncementCategory value.")
        self._category = value

    @property
    def publication_date(self) -> SimpleDate:
        return self._publication_date

    @publication_date.setter
    def publication_date(self, value: SimpleDate | str) -> None:
        new_date = SimpleDate.coerce(value)
        if self._expiry_date is not None and self._expiry_date < new_date:
            raise ValidationError("Publication date cannot be after the expiry date.")
        self._publication_date = new_date

    @property
    def expiry_date(self) -> SimpleDate | None:
        return self._expiry_date

    @expiry_date.setter
    def expiry_date(self, value: SimpleDate | str | None) -> None:
        if value in (None, ""):
            self._expiry_date = None
            return
        new_date = SimpleDate.coerce(value)
        if new_date < self._publication_date:
            raise ValidationError("Expiry date cannot be before the publication date.")
        self._expiry_date = new_date

    def is_active(self, on_date: SimpleDate) -> bool:
        """True if the notice is published and has not expired on ``on_date``."""
        if on_date < self._publication_date:
            return False
        return self._expiry_date is None or on_date <= self._expiry_date

    def to_dict(self) -> dict:
        return {
            "announcement_id": self._announcement_id,
            "site_id": self._site_id,
            "title": self._title,
            "description": self._description,
            "category": self._category.value,
            "publication_date": str(self._publication_date),
            "expiry_date": str(self._expiry_date) if self._expiry_date else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Announcement":
        return cls(
            data["announcement_id"],
            data["site_id"],
            data["title"],
            data["description"],
            AnnouncementCategory.from_value(data["category"]),
            data["publication_date"],
            data.get("expiry_date"),
        )

    def __str__(self) -> str:
        return f"[{self._publication_date}] {self._title} ({self._category.label})"
