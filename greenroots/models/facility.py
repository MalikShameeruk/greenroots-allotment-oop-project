"""The Facility class: a shared facility at an allotment site."""

from greenroots.exceptions import ValidationError
from greenroots.models.enums import FacilityType
from greenroots.utils.validators import optional_text, require_text


class Facility:
    """A shared facility (e.g. water point, tool shed) belonging to one site."""

    def __init__(self, facility_id: str, name: str, facility_type: FacilityType, description: str = ""):
        if not facility_id:
            raise ValidationError("A facility must have an identifier.")
        self._facility_id = facility_id
        self.name = name
        self.facility_type = facility_type
        self.description = description

    @property
    def facility_id(self) -> str:
        return self._facility_id

    @property
    def name(self) -> str:
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        self._name = require_text(value, "Facility name", max_length=60)

    @property
    def facility_type(self) -> FacilityType:
        return self._facility_type

    @facility_type.setter
    def facility_type(self, value: FacilityType) -> None:
        if not isinstance(value, FacilityType):
            raise ValidationError("Facility type must be a FacilityType value.")
        self._facility_type = value

    @property
    def description(self) -> str:
        return self._description

    @description.setter
    def description(self, value: str) -> None:
        self._description = optional_text(value, "Facility description", max_length=200)

    def to_dict(self) -> dict:
        return {
            "facility_id": self._facility_id,
            "name": self._name,
            "facility_type": self._facility_type.value,
            "description": self._description,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Facility":
        return cls(
            data["facility_id"],
            data["name"],
            FacilityType.from_value(data["facility_type"]),
            data.get("description", ""),
        )

    def __str__(self) -> str:
        return f"{self._name} [{self._facility_type.label}]"
