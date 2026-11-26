"""Maintenance charge calculation rules (requirement e).

CHARGING RULES (all values held in ``ChargePolicy`` so they can be changed
without editing code):

1. Plot rent = plot size (m²) x rent rate (default £0.40 per m²).
   Larger plots use more water and need more path, hedge and boundary
   upkeep, so the cost depends on size.
2. Part-year pro-rata: if the allocation starts part-way through the charge
   year (January to December), rent is charged only for the remaining months,
   counting the start month. A member who joins in July pays for 6 months.
3. Membership discount: the member's ``plot_discount_rate()`` is taken off
   the (pro-rated) rent. It is 50% for concessionary members and 0% for
   standard members. It applies to rent only, because shared costs are used
   equally by everyone.
4. Shared facilities levy = £5 per shared facility at the site, capped at
   £30. Sites with more facilities (water, toilets, sheds) cost more to run,
   and the cap keeps the levy affordable.
5. Administration and insurance fee: a flat £10 per plot per year, covering
   public liability insurance and administration of each tenancy.

Payment terms: the charge is due 30 days after it is issued.
"""

from greenroots.exceptions import BillingError, ValidationError
from greenroots.models.allocation import Allocation
from greenroots.models.charge import ChargeLine
from greenroots.models.site import AllotmentSite
from greenroots.utils.money import format_money, round_half_up
from greenroots.utils.validators import require_int_in_range


class ChargePolicy:
    """Configurable charging rates (stored in pence)."""

    def __init__(
        self,
        rent_per_sqm_pence: int = 40,
        facility_levy_per_facility_pence: int = 500,
        facility_levy_cap_pence: int = 3000,
        admin_fee_pence: int = 1000,
        payment_terms_days: int = 30,
    ):
        self.rent_per_sqm_pence = rent_per_sqm_pence
        self.facility_levy_per_facility_pence = facility_levy_per_facility_pence
        self.facility_levy_cap_pence = facility_levy_cap_pence
        self.admin_fee_pence = admin_fee_pence
        self.payment_terms_days = payment_terms_days

    def __setattr__(self, name: str, value) -> None:
        # Validate every rate whenever it is set, including in __init__.
        limits = {
            "rent_per_sqm_pence": (1, 10_000),
            "facility_levy_per_facility_pence": (0, 100_000),
            "facility_levy_cap_pence": (0, 1_000_000),
            "admin_fee_pence": (0, 100_000),
            "payment_terms_days": (1, 365),
        }
        if name in limits:
            low, high = limits[name]
            value = require_int_in_range(value, name.replace("_", " ").capitalize(), low, high)
        super().__setattr__(name, value)

    def describe(self) -> list[str]:
        return [
            f"1. Plot rent: {format_money(self.rent_per_sqm_pence)} per m² per year.",
            "2. Part-year allocations: rent pro-rated by the months remaining in the year (incl. start month).",
            "3. Membership discount on rent: Standard 0%, Concessionary 50%.",
            f"4. Shared facilities levy: {format_money(self.facility_levy_per_facility_pence)} per facility at the "
            f"site, capped at {format_money(self.facility_levy_cap_pence)}.",
            f"5. Administration & insurance fee: {format_money(self.admin_fee_pence)} per plot per year.",
            f"Payment terms: due {self.payment_terms_days} days after the charge is issued.",
        ]

    def to_dict(self) -> dict:
        return {
            "rent_per_sqm_pence": self.rent_per_sqm_pence,
            "facility_levy_per_facility_pence": self.facility_levy_per_facility_pence,
            "facility_levy_cap_pence": self.facility_levy_cap_pence,
            "admin_fee_pence": self.admin_fee_pence,
            "payment_terms_days": self.payment_terms_days,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ChargePolicy":
        return cls(**data)


class ChargeCalculator:
    """Builds the itemised breakdown for one allocation and charge year."""

    MONTHS_IN_YEAR = 12

    def __init__(self, policy: ChargePolicy):
        self._policy = policy

    @property
    def policy(self) -> ChargePolicy:
        return self._policy

    def chargeable_months(self, allocation: Allocation, charge_year: int) -> int:
        """Number of months of the charge year covered by the allocation."""
        if allocation.start_date.year > charge_year:
            raise BillingError(
                f"Allocation {allocation.allocation_id} starts in {allocation.start_date.year}, "
                f"so it cannot be charged for {charge_year}."
            )
        if allocation.end_date is not None and allocation.end_date.year < charge_year:
            raise BillingError(
                f"Allocation {allocation.allocation_id} ended in {allocation.end_date.year}, "
                f"so it cannot be charged for {charge_year}."
            )
        first_month = allocation.start_date.month if allocation.start_date.year == charge_year else 1
        last_month = (
            allocation.end_date.month
            if allocation.end_date is not None and allocation.end_date.year == charge_year
            else self.MONTHS_IN_YEAR
        )
        return last_month - first_month + 1

    def calculate(self, allocation: Allocation, site: AllotmentSite, charge_year: int) -> list[ChargeLine]:
        if site.site_id != allocation.site_id:
            raise ValidationError("The site does not match the allocation's plot.")
        policy = self._policy
        plot = allocation.plot
        holder = allocation.plot_holder
        months = self.chargeable_months(allocation, charge_year)

        lines: list[ChargeLine] = []

        # Rule 1 & 2: size-based rent, pro-rated for part years.
        annual_rent = plot.size_sqm * policy.rent_per_sqm_pence
        rent = round_half_up(annual_rent * months / self.MONTHS_IN_YEAR)
        months_note = "" if months == self.MONTHS_IN_YEAR else f", {months}/12 months"
        lines.append(
            ChargeLine(
                f"Plot rent ({plot.size_sqm:g} m² x {format_money(policy.rent_per_sqm_pence)}{months_note})",
                rent,
                "Size-based rent reflecting water use and upkeep of larger plots.",
            )
        )

        # Rule 3: polymorphic membership discount on rent only.
        discount_rate = holder.plot_discount_rate()
        if discount_rate > 0:
            discount = round_half_up(rent * discount_rate)
            lines.append(
                ChargeLine(
                    f"{holder.membership_type.label} discount ({discount_rate:.0%} of rent)",
                    -discount,
                    "Concession to keep allotments affordable for eligible members.",
                )
            )

        # Rule 4: facilities levy, capped.
        uncapped_levy = site.facility_count * policy.facility_levy_per_facility_pence
        levy = min(uncapped_levy, policy.facility_levy_cap_pence)
        if levy > 0:
            noun = "facility" if site.facility_count == 1 else "facilities"
            cap_note = f", capped at {format_money(policy.facility_levy_cap_pence)}" if uncapped_levy > levy else ""
            lines.append(
                ChargeLine(
                    f"Facilities levy ({site.facility_count} {noun}{cap_note})",
                    levy,
                    "Contribution to running shared facilities at the site.",
                )
            )

        # Rule 5: flat administration and insurance fee.
        if policy.admin_fee_pence > 0:
            lines.append(
                ChargeLine(
                    "Administration & insurance fee",
                    policy.admin_fee_pence,
                    "Covers public liability insurance and tenancy administration.",
                )
            )
        return lines
