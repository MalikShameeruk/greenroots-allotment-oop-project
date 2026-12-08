"""Plot holder and site manager management (requirement c)."""

from greenroots.exceptions import AllocationError, DuplicateError, OperationNotAllowedError, ValidationError
from greenroots.models.enums import ActivityCategory, ConcessionReason, MembershipType
from greenroots.models.person import ConcessionaryMember, Person, PlotHolder, SiteManager, StandardMember
from greenroots.services.data_store import DataStore, SessionClock
from greenroots.utils.simple_date import SimpleDate
from greenroots.utils.validators import require_email


class MemberService:
    """Create, retrieve, update and remove plot holders and site managers."""

    def __init__(self, store: DataStore, clock: SessionClock):
        self._store = store
        self._clock = clock

    def _log(self, category: ActivityCategory, message: str) -> None:
        self._store.record(self._clock.today, category, message)

    # ================================================================== #
    # Plot holders
    # ================================================================== #
    def register_plot_holder(
        self,
        first_name: str,
        last_name: str,
        email: str,
        phone: str,
        address: str,
        membership_type: MembershipType = MembershipType.STANDARD,
        concession_reason: ConcessionReason | None = None,
        registration_date: SimpleDate | str | None = None,
    ) -> PlotHolder:
        self._ensure_email_free(email)
        registered = SimpleDate.coerce(registration_date) if registration_date else self._clock.today
        if registered > self._clock.today:
            raise ValidationError(f"The registration date cannot be after today ({self._clock.today}).")
        holder_id = self._store.ids.next_id("PH", width=4)
        holder = self._build_holder(
            holder_id,
            first_name,
            last_name,
            email,
            phone,
            address,
            registered,
            membership_type,
            concession_reason,
        )
        self._store.plot_holders[holder_id] = holder
        self._store.email_index[holder.email] = holder_id
        self._log(ActivityCategory.MEMBER, f"Plot holder {holder_id} registered ({holder.membership_type.label})")
        return holder

    def update_plot_holder(
        self,
        holder_id: str,
        first_name: str | None = None,
        last_name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        address: str | None = None,
    ) -> PlotHolder:
        holder = self._store.get_plot_holder(holder_id)
        self._ensure_not_anonymised(holder)
        self._update_contact_details(holder, first_name, last_name, email, phone)
        if address is not None and address.strip():
            holder.address = address
        self._log(ActivityCategory.MEMBER, f"Plot holder {holder.person_id} contact details updated")
        return holder

    def change_membership(
        self,
        holder_id: str,
        membership_type: MembershipType,
        concession_reason: ConcessionReason | None = None,
    ) -> PlotHolder:
        """Switch a member between Standard and Concessionary.

        A new object of the correct subclass replaces the old one (keeping the
        same identifier), and active allocations are re-linked to it. Charges
        already issued are not changed; the new rate applies to future charges.
        """
        old = self._store.get_plot_holder(holder_id)
        self._ensure_not_anonymised(old)
        new = self._build_holder(
            old.person_id,
            old.first_name,
            old.last_name,
            old.email,
            old.phone,
            old.address,
            old.registration_date,
            membership_type,
            concession_reason,
        )
        active = self.active_allocations_for(old.person_id)
        if len(active) > new.max_plots():
            raise AllocationError(
                f"{old.full_name} holds {len(active)} plots but a {new.membership_type.label} member may hold "
                f"only {new.max_plots()}. End an allocation first."
            )
        for allocation in self._store.allocations.values():
            if allocation.plot_holder.person_id == old.person_id:
                allocation.relink_holder(new)
        self._store.plot_holders[old.person_id] = new
        self._log(ActivityCategory.MEMBER, f"Plot holder {new.person_id} membership changed to {new.membership_type.label}")
        return new

    def delete_plot_holder(self, holder_id: str) -> PlotHolder:
        holder = self._store.get_plot_holder(holder_id)
        if self.active_allocations_for(holder.person_id):
            raise OperationNotAllowedError(f"{holder.full_name} still holds a plot. End the allocation first.")
        charges = [c for c in self._store.charges.values() if c.plot_holder_id == holder.person_id]
        if sum(charge.outstanding_pence for charge in charges) > 0:
            raise OperationNotAllowedError(f"{holder.full_name} has an outstanding balance and cannot be removed.")
        if charges:
            raise OperationNotAllowedError(
                f"{holder.full_name} has {len(charges)} charge(s) in the financial records, which must be kept. "
                "Use 'Anonymise' to remove their personal details instead."
            )
        self._store.email_index.pop(holder.email, None)
        self._log(ActivityCategory.PRIVACY, f"Plot holder {holder.person_id} deleted (no financial records)")
        return self._store.plot_holders.pop(holder.person_id)

    def anonymise_plot_holder(self, holder_id: str) -> PlotHolder:
        """Remove a former member's personal data but keep their financial history.

        Allowed only when the member holds no plot and owes nothing. Names,
        contact details and any concession reason are replaced, and the payer
        name on their receipts is redacted. The holder ID, charges and payments
        stay, so the accounts still balance.
        """
        holder = self._store.get_plot_holder(holder_id)
        self._ensure_not_anonymised(holder)
        if self.active_allocations_for(holder.person_id):
            raise OperationNotAllowedError(f"{holder.full_name} still holds a plot. End the allocation first.")
        owed = sum(c.outstanding_pence for c in self._store.charges.values() if c.plot_holder_id == holder.person_id)
        if owed > 0:
            raise OperationNotAllowedError(f"{holder.full_name} has an outstanding balance and cannot be anonymised yet.")
        old_email = holder.email
        holder.anonymise(f"removed.{holder.person_id.lower()}@anonymised.invalid")
        self._store.email_index.pop(old_email, None)
        self._store.email_index[holder.email] = holder.person_id
        for receipt in self._store.receipts.values():
            if receipt.plot_holder_id == holder.person_id:
                receipt.redact_payer(holder.full_name)
        self._log(ActivityCategory.PRIVACY, f"Plot holder {holder.person_id} anonymised; financial records kept")
        return holder

    def get_plot_holder(self, holder_id: str) -> PlotHolder:
        return self._store.get_plot_holder(holder_id)

    def list_plot_holders(self, membership_type: MembershipType | None = None) -> list[PlotHolder]:
        holders = sorted(self._store.plot_holders.values(), key=lambda holder: holder.person_id)
        if membership_type is not None:
            holders = [holder for holder in holders if holder.membership_type is membership_type]
        return holders

    def search_plot_holders(self, text: str) -> list[PlotHolder]:
        term = text.strip().lower()
        return [
            holder
            for holder in self.list_plot_holders()
            if term in holder.full_name.lower() or term in holder.email or term in holder.person_id.lower()
        ]

    def active_allocations_for(self, holder_id: str) -> list:
        return [
            allocation
            for allocation in self._store.allocations.values()
            if allocation.is_active and allocation.plot_holder.person_id == holder_id
        ]

    # ================================================================== #
    # Site managers
    # ================================================================== #
    def register_site_manager(self, first_name: str, last_name: str, email: str, phone: str) -> SiteManager:
        self._ensure_email_free(email)
        manager = SiteManager(self._store.ids.next_id("MGR", width=3), first_name, last_name, email, phone)
        self._store.site_managers[manager.person_id] = manager
        self._store.email_index[manager.email] = manager.person_id
        self._log(ActivityCategory.MEMBER, f"Site manager {manager.person_id} registered")
        return manager

    def update_site_manager(
        self,
        manager_id: str,
        first_name: str | None = None,
        last_name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
    ) -> SiteManager:
        manager = self._store.get_site_manager(manager_id)
        self._update_contact_details(manager, first_name, last_name, email, phone)
        self._log(ActivityCategory.MEMBER, f"Site manager {manager.person_id} contact details updated")
        return manager

    def delete_site_manager(self, manager_id: str) -> SiteManager:
        manager = self._store.get_site_manager(manager_id)
        managed = self.sites_managed_by(manager.person_id)
        if managed:
            names = ", ".join(site.name for site in managed)
            raise OperationNotAllowedError(f"{manager.full_name} still manages: {names}. Reassign these sites first.")
        self._store.email_index.pop(manager.email, None)
        self._log(ActivityCategory.PRIVACY, f"Site manager {manager.person_id} deleted")
        return self._store.site_managers.pop(manager.person_id)

    def get_site_manager(self, manager_id: str) -> SiteManager:
        return self._store.get_site_manager(manager_id)

    def list_site_managers(self) -> list[SiteManager]:
        return sorted(self._store.site_managers.values(), key=lambda manager: manager.person_id)

    def sites_managed_by(self, manager_id: str) -> list:
        return [
            site
            for site in self._store.sites.values()
            if site.manager is not None and site.manager.person_id == manager_id
        ]

    # ================================================================== #
    # Shared helpers
    # ================================================================== #
    @staticmethod
    def _ensure_not_anonymised(holder: PlotHolder) -> None:
        if holder.is_anonymised:
            raise OperationNotAllowedError(f"{holder.person_id} is an anonymised former member and cannot be changed.")

    def _ensure_email_free(self, email: str, ignore_person_id: str | None = None) -> None:
        cleaned = require_email(email)
        owner = self._store.email_index.get(cleaned)
        if owner is not None and owner != ignore_person_id:
            raise DuplicateError(f"The email address {cleaned} is already registered to {owner}.")

    def _update_contact_details(
        self,
        person: Person,
        first_name: str | None,
        last_name: str | None,
        email: str | None,
        phone: str | None,
    ) -> None:
        if first_name is not None and first_name.strip():
            person.first_name = first_name
        if last_name is not None and last_name.strip():
            person.last_name = last_name
        if phone is not None and phone.strip():
            person.phone = phone
        if email is not None and email.strip():
            self._ensure_email_free(email, ignore_person_id=person.person_id)
            old_email = person.email
            person.email = email
            self._store.email_index.pop(old_email, None)
            self._store.email_index[person.email] = person.person_id

    @staticmethod
    def _build_holder(
        holder_id: str,
        first_name: str,
        last_name: str,
        email: str,
        phone: str,
        address: str,
        registration_date: SimpleDate | str,
        membership_type: MembershipType,
        concession_reason: ConcessionReason | None,
    ) -> PlotHolder:
        """Factory method: create the PlotHolder subclass for the membership type."""
        if membership_type is MembershipType.CONCESSIONARY:
            if concession_reason is None:
                raise ValidationError("A concession reason is required for a concessionary member.")
            if concession_reason is ConcessionReason.WITHHELD:
                raise ValidationError("'Withheld' is reserved for anonymised records. Choose a real concession reason.")
            return ConcessionaryMember(
                holder_id, first_name, last_name, email, phone, address, registration_date, concession_reason
            )
        if membership_type is MembershipType.STANDARD:
            return StandardMember(holder_id, first_name, last_name, email, phone, address, registration_date)
        raise ValidationError("Unknown membership type.")
