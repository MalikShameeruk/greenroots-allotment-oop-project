"""The Allocation class: links one plot holder to one plot from a start date.

An allocation is an association class between ``PlotHolder`` and ``Plot``.
Ended allocations are kept (with an end date) so that the allocation history
of every plot and member stays available for reporting.
"""

from greenroots.exceptions import OperationNotAllowedError, ValidationError
from greenroots.models.person import PlotHolder
from greenroots.models.plot import Plot
from greenroots.utils.simple_date import SimpleDate


class Allocation:
    """A record that a plot holder has been given the use of a plot."""

    def __init__(
        self,
        allocation_id: str,
        plot_holder: PlotHolder,
        plot: Plot,
        start_date: SimpleDate | str,
        end_date: SimpleDate | str | None = None,
    ):
        if not allocation_id:
            raise ValidationError("An allocation must have an identifier.")
        if not isinstance(plot_holder, PlotHolder):
            raise ValidationError("An allocation needs a valid plot holder.")
        if not isinstance(plot, Plot):
            raise ValidationError("An allocation needs a valid plot.")
        self._allocation_id = allocation_id
        self._plot_holder = plot_holder
        self._plot = plot
        self._start_date = SimpleDate.coerce(start_date)
        self._end_date = None
        if end_date not in (None, ""):
            self.end(SimpleDate.coerce(end_date))

    @property
    def allocation_id(self) -> str:
        return self._allocation_id

    @property
    def plot_holder(self) -> PlotHolder:
        return self._plot_holder

    @property
    def plot(self) -> Plot:
        return self._plot

    @property
    def site_id(self) -> str:
        return self._plot.site_id

    @property
    def start_date(self) -> SimpleDate:
        return self._start_date

    @start_date.setter
    def start_date(self, value: SimpleDate | str) -> None:
        new_date = SimpleDate.coerce(value)
        if self._end_date is not None and new_date > self._end_date:
            raise ValidationError("Start date cannot be after the end date.")
        self._start_date = new_date

    @property
    def end_date(self) -> SimpleDate | None:
        return self._end_date

    @property
    def is_active(self) -> bool:
        return self._end_date is None

    def end(self, end_date: SimpleDate) -> None:
        """Close the allocation. The plot itself is released by the service layer."""
        if self._end_date is not None:
            raise OperationNotAllowedError(f"Allocation {self._allocation_id} has already ended.")
        if end_date < self._start_date:
            raise ValidationError("End date cannot be before the allocation start date.")
        self._end_date = end_date

    def move_to_plot(self, new_plot: Plot) -> None:
        """Point this allocation at a different plot (used for plot transfers)."""
        if not self.is_active:
            raise OperationNotAllowedError("Only an active allocation can be moved to another plot.")
        self._plot = new_plot

    def transfer_to_holder(self, new_holder: PlotHolder) -> None:
        """Give this active allocation to a different plot holder."""
        if not self.is_active:
            raise OperationNotAllowedError("Only an active allocation can be transferred.")
        if not isinstance(new_holder, PlotHolder):
            raise ValidationError("An allocation needs a valid plot holder.")
        if new_holder.person_id == self._plot_holder.person_id:
            raise OperationNotAllowedError("The plot is already allocated to this plot holder.")
        self._plot_holder = new_holder

    def relink_holder(self, replacement: PlotHolder) -> None:
        """Point at a replacement object for the *same* person (membership change)."""
        if replacement.person_id != self._plot_holder.person_id:
            raise ValidationError("Relinking is only allowed for the same plot holder.")
        self._plot_holder = replacement

    def to_dict(self) -> dict:
        return {
            "allocation_id": self._allocation_id,
            "plot_holder_id": self._plot_holder.person_id,
            "plot_id": self._plot.plot_id,
            "start_date": str(self._start_date),
            "end_date": str(self._end_date) if self._end_date else None,
        }

    def __str__(self) -> str:
        period = f"{self._start_date} to {self._end_date}" if self._end_date else f"from {self._start_date}"
        return f"{self._allocation_id}: {self._plot_holder.full_name} -> plot {self._plot.plot_number} ({period})"
