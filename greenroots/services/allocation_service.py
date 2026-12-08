"""Plot allocation and membership rules (requirement d).

Allocation rules enforced here:
1. Only an AVAILABLE plot can be allocated, so a plot is never double-booked.
2. A plot holder may not exceed their membership's plot limit
   (``PlotHolder.max_plots()``, polymorphic: Standard 2, Concessionary 1).
3. An allocation cannot start before the member registered.
4. An allocation that has charges raised against it cannot be deleted; it
   must be ended instead, so the financial history stays intact.
"""

from greenroots.exceptions import AllocationError, OperationNotAllowedError, ValidationError
from greenroots.models.allocation import Allocation
from greenroots.models.enums import ActivityCategory
from greenroots.models.person import PlotHolder
from greenroots.services.data_store import DataStore, SessionClock
from greenroots.utils.simple_date import SimpleDate


class AllocationService:
    """Create, modify, end and remove plot allocations."""

    def __init__(self, store: DataStore, clock: SessionClock):
        self._store = store
        self._clock = clock

    def _log(self, message: str) -> None:
        self._store.record(self._clock.today, ActivityCategory.ALLOCATION, message)

    # ----- Create ----- #
    def allocate_plot(self, plot_id: str, holder_id: str, start_date: SimpleDate | str | None = None) -> Allocation:
        plot = self._store.get_plot(plot_id)
        holder = self._store.get_plot_holder(holder_id)
        start = SimpleDate.coerce(start_date) if start_date else self._clock.today
        if plot.plot_id in self._store.active_allocation_by_plot:
            raise AllocationError(f"Plot {plot.plot_number} is already allocated.")
        if not plot.is_available:
            raise AllocationError(f"Plot {plot.plot_number} is {plot.status.label.lower()} and cannot be allocated.")
        self._check_holder_limit(holder)
        if start < holder.registration_date:
            raise ValidationError(
                f"The allocation cannot start before {holder.full_name} registered ({holder.registration_date})."
            )
        allocation = Allocation(self._store.ids.next_id("ALC", width=4), holder, plot, start)
        plot.mark_occupied()
        self._store.allocations[allocation.allocation_id] = allocation
        self._store.active_allocation_by_plot[plot.plot_id] = allocation.allocation_id
        self._log(f"{allocation.allocation_id}: plot {plot.plot_id} allocated to {holder.person_id} from {start}")
        return allocation

    # ----- Modify ----- #
    def change_start_date(self, allocation_id: str, new_start: SimpleDate | str) -> Allocation:
        allocation = self._store.get_allocation(allocation_id)
        start = SimpleDate.coerce(new_start)
        if start < allocation.plot_holder.registration_date:
            raise ValidationError("The allocation cannot start before the plot holder registered.")
        if self.charges_for(allocation.allocation_id):
            raise OperationNotAllowedError("The start date cannot change after charges have been raised.")
        allocation.start_date = start
        self._log(f"{allocation.allocation_id}: start date changed to {start}")
        return allocation

    def move_to_plot(self, allocation_id: str, new_plot_id: str) -> Allocation:
        """Move a member from their current plot to another available plot."""
        allocation = self._store.get_allocation(allocation_id)
        if not allocation.is_active:
            raise OperationNotAllowedError("Only an active allocation can be moved.")
        new_plot = self._store.get_plot(new_plot_id)
        if new_plot.plot_id == allocation.plot.plot_id:
            raise AllocationError("The member already holds this plot.")
        if not new_plot.is_available:
            raise AllocationError(f"Plot {new_plot.plot_number} is {new_plot.status.label.lower()}.")
        old_plot = allocation.plot
        new_plot.mark_occupied()
        allocation.move_to_plot(new_plot)
        old_plot.mark_available()
        self._store.active_allocation_by_plot.pop(old_plot.plot_id, None)
        self._store.active_allocation_by_plot[new_plot.plot_id] = allocation.allocation_id
        self._log(f"{allocation.allocation_id}: moved from plot {old_plot.plot_id} to {new_plot.plot_id}")
        return allocation

    def transfer_to_holder(self, allocation_id: str, new_holder_id: str) -> Allocation:
        """Transfer an active plot to a different registered plot holder."""
        allocation = self._store.get_allocation(allocation_id)
        new_holder = self._store.get_plot_holder(new_holder_id)
        if new_holder.person_id != allocation.plot_holder.person_id:
            self._check_holder_limit(new_holder)
        previous = allocation.plot_holder.person_id
        allocation.transfer_to_holder(new_holder)
        self._log(f"{allocation.allocation_id}: transferred from {previous} to {new_holder.person_id}")
        return allocation

    # ----- End / remove ----- #
    def end_allocation(self, allocation_id: str, end_date: SimpleDate | str | None = None) -> Allocation:
        """End an allocation (keeps the record for history) and release the plot."""
        allocation = self._store.get_allocation(allocation_id)
        end = SimpleDate.coerce(end_date) if end_date else self._clock.today
        if end > self._clock.today:
            raise ValidationError(
                f"An allocation cannot end after today ({self._clock.today}); the plot is released immediately."
            )
        allocation.end(end)
        allocation.plot.mark_available()
        self._store.active_allocation_by_plot.pop(allocation.plot.plot_id, None)
        self._log(f"{allocation.allocation_id}: ended on {end}; plot {allocation.plot.plot_id} released")
        return allocation

    def delete_allocation(self, allocation_id: str) -> Allocation:
        """Remove an allocation entered in error. Not allowed once charges exist."""
        allocation = self._store.get_allocation(allocation_id)
        if self.charges_for(allocation.allocation_id):
            raise OperationNotAllowedError(
                "This allocation has maintenance charges, so it cannot be deleted. End it instead."
            )
        if allocation.is_active:
            allocation.plot.mark_available()
            self._store.active_allocation_by_plot.pop(allocation.plot.plot_id, None)
        self._log(f"{allocation.allocation_id}: deleted (entered in error)")
        return self._store.allocations.pop(allocation.allocation_id)

    # ----- Queries ----- #
    def get_allocation(self, allocation_id: str) -> Allocation:
        return self._store.get_allocation(allocation_id)

    def list_allocations(
        self,
        active_only: bool = False,
        holder_id: str | None = None,
        site_id: str | None = None,
    ) -> list[Allocation]:
        result = list(self._store.allocations.values())
        if active_only:
            result = [a for a in result if a.is_active]
        if holder_id:
            result = [a for a in result if a.plot_holder.person_id == holder_id.strip().upper()]
        if site_id:
            result = [a for a in result if a.site_id == site_id.strip().upper()]
        return sorted(result, key=lambda a: a.allocation_id)

    def active_allocation_for_plot(self, plot_id: str) -> Allocation | None:
        allocation_id = self._store.active_allocation_by_plot.get(plot_id)
        return self._store.allocations.get(allocation_id) if allocation_id else None

    def history_for_plot(self, plot_id: str) -> list[Allocation]:
        return sorted(
            (a for a in self._store.allocations.values() if a.plot.plot_id == plot_id),
            key=lambda a: a.start_date,
        )

    def charges_for(self, allocation_id: str) -> list:
        return [c for c in self._store.charges.values() if c.allocation_id == allocation_id]

    def _check_holder_limit(self, holder: PlotHolder) -> None:
        if holder.is_anonymised:
            raise AllocationError(f"{holder.person_id} is an anonymised former member and cannot be given a plot.")
        active_count = sum(
            1 for a in self._store.allocations.values() if a.is_active and a.plot_holder.person_id == holder.person_id
        )
        if active_count >= holder.max_plots():
            raise AllocationError(
                f"{holder.full_name} already holds {active_count} plot(s). "
                f"{holder.membership_type.label} members may hold at most {holder.max_plots()}."
            )
