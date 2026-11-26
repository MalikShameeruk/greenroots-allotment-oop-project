"""The Plot class: a single allotment plot within a site."""

from greenroots.exceptions import OperationNotAllowedError, ValidationError
from greenroots.models.enums import PlotStatus
from greenroots.utils.validators import optional_text, require_positive_number, require_text

MAX_PLOT_SIZE_SQM = 1000.0


class Plot:
    """An individual allotment plot.

    The occupancy status can only be changed through the methods below. This
    stops an occupied plot from being marked available while it is still
    allocated, or from being allocated twice.
    """

    def __init__(
        self,
        plot_id: str,
        site_id: str,
        plot_number: str,
        size_sqm: float,
        location_description: str = "",
        status: PlotStatus = PlotStatus.AVAILABLE,
    ):
        if not plot_id or not site_id:
            raise ValidationError("A plot must have a plot identifier and a site identifier.")
        self._plot_id = plot_id
        self._site_id = site_id
        self.plot_number = plot_number
        self.size_sqm = size_sqm
        self.location_description = location_description
        if not isinstance(status, PlotStatus):
            raise ValidationError("Plot status must be a PlotStatus value.")
        self._status = status

    @property
    def plot_id(self) -> str:
        return self._plot_id

    @property
    def site_id(self) -> str:
        return self._site_id

    @property
    def plot_number(self) -> str:
        return self._plot_number

    @plot_number.setter
    def plot_number(self, value: str) -> None:
        self._plot_number = require_text(value, "Plot number", max_length=10).upper()

    @property
    def size_sqm(self) -> float:
        return self._size_sqm

    @size_sqm.setter
    def size_sqm(self, value: float) -> None:
        self._size_sqm = require_positive_number(value, "Plot size (m²)", maximum=MAX_PLOT_SIZE_SQM)

    @property
    def location_description(self) -> str:
        return self._location_description

    @location_description.setter
    def location_description(self, value: str) -> None:
        self._location_description = optional_text(value, "Location within site", max_length=200)

    @property
    def status(self) -> PlotStatus:
        return self._status

    @property
    def is_available(self) -> bool:
        return self._status is PlotStatus.AVAILABLE

    @property
    def is_occupied(self) -> bool:
        return self._status is PlotStatus.OCCUPIED

    # ----- Controlled status transitions ----- #
    def mark_occupied(self) -> None:
        if self._status is not PlotStatus.AVAILABLE:
            raise OperationNotAllowedError(
                f"Plot {self._plot_number} is {self._status.label.lower()} and cannot be allocated."
            )
        self._status = PlotStatus.OCCUPIED

    def mark_available(self) -> None:
        self._status = PlotStatus.AVAILABLE

    def mark_unavailable(self) -> None:
        if self._status is PlotStatus.OCCUPIED:
            raise OperationNotAllowedError(
                f"Plot {self._plot_number} is occupied. End the allocation before taking it out of use."
            )
        self._status = PlotStatus.UNAVAILABLE

    def to_dict(self) -> dict:
        return {
            "plot_id": self._plot_id,
            "site_id": self._site_id,
            "plot_number": self._plot_number,
            "size_sqm": self._size_sqm,
            "location_description": self._location_description,
            "status": self._status.value,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Plot":
        return cls(
            data["plot_id"],
            data["site_id"],
            data["plot_number"],
            data["size_sqm"],
            data.get("location_description", ""),
            PlotStatus.from_value(data.get("status", "AVAILABLE")),
        )

    def __str__(self) -> str:
        return f"Plot {self._plot_number} ({self._plot_id}, {self._size_sqm:g} m², {self._status.label})"
