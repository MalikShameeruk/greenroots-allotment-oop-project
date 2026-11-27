"""People in the system: the Person base class, plot holders and site managers.

Inheritance hierarchy::

    Person
    ├── SiteManager
    └── PlotHolder
        ├── StandardMember
        └── ConcessionaryMember

``PlotHolder`` defines the polymorphic operations ``membership_type``,
``plot_discount_rate`` and ``max_plots``. Each subclass supplies its own
behaviour, so the billing and allocation services never need ``if/else``
checks on the member type. A new membership category can be added by
writing one new subclass.
"""

from greenroots.exceptions import ValidationError
from greenroots.models.enums import ConcessionReason, MembershipType
from greenroots.utils.simple_date import SimpleDate
from greenroots.utils.validators import optional_text, require_email, require_name, require_phone


class Person:
    """Base class holding the identity and contact details shared by all people."""

    def __init__(self, person_id: str, first_name: str, last_name: str, email: str, phone: str):
        if not person_id:
            raise ValidationError("A person must have an identifier.")
        self._person_id = person_id
        self.first_name = first_name
        self.last_name = last_name
        self.email = email
        self.phone = phone

    # Identity is read-only once created.
    @property
    def person_id(self) -> str:
        return self._person_id

    @property
    def first_name(self) -> str:
        return self._first_name

    @first_name.setter
    def first_name(self, value: str) -> None:
        self._first_name = require_name(value, "First name")

    @property
    def last_name(self) -> str:
        return self._last_name

    @last_name.setter
    def last_name(self, value: str) -> None:
        self._last_name = require_name(value, "Last name")

    @property
    def email(self) -> str:
        return self._email

    @email.setter
    def email(self, value: str) -> None:
        self._email = require_email(value)

    @property
    def phone(self) -> str:
        return self._phone

    @phone.setter
    def phone(self, value: str) -> None:
        self._phone = require_phone(value)

    @property
    def full_name(self) -> str:
        return f"{self._first_name} {self._last_name}"

    def role(self) -> str:
        """Return a human-readable role name. Subclasses must override this."""
        raise NotImplementedError("Subclasses must describe their role.")

    def to_dict(self) -> dict:
        return {
            "person_id": self._person_id,
            "first_name": self._first_name,
            "last_name": self._last_name,
            "email": self._email,
            "phone": self._phone,
        }

    def __str__(self) -> str:
        return f"{self.full_name} ({self._person_id})"


class SiteManager(Person):
    """A designated manager who oversees the day-to-day running of one or more sites."""

    def role(self) -> str:
        return "Site Manager"

    def to_dict(self) -> dict:
        data = super().to_dict()
        data["type"] = "SITE_MANAGER"
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "SiteManager":
        return cls(data["person_id"], data["first_name"], data["last_name"], data["email"], data["phone"])


class PlotHolder(Person):
    """Abstract plot holder. Use StandardMember or ConcessionaryMember."""

    def __init__(
        self,
        person_id: str,
        first_name: str,
        last_name: str,
        email: str,
        phone: str,
        address: str,
        registration_date: SimpleDate | str,
    ):
        super().__init__(person_id, first_name, last_name, email, phone)
        self.address = address
        self._registration_date = SimpleDate.coerce(registration_date)
        self._anonymised = False

    # ----- Data protection ----- #
    ANONYMISED_FIRST_NAME = "Former"
    ANONYMISED_LAST_NAME = "Member"
    ANONYMISED_PHONE = "00000 000000"
    ANONYMISED_ADDRESS = "Removed under the data protection policy"

    @property
    def is_anonymised(self) -> bool:
        return self._anonymised

    def anonymise(self, placeholder_email: str) -> None:
        """Replace personal details with placeholders, keeping the ID for financial records.

        The record stays so that historical charges and payments still add up,
        but nothing in it identifies the person any more.
        """
        self.first_name = self.ANONYMISED_FIRST_NAME
        self.last_name = self.ANONYMISED_LAST_NAME
        self.email = placeholder_email
        self.phone = self.ANONYMISED_PHONE
        self.address = self.ANONYMISED_ADDRESS
        self._anonymised = True

    @property
    def address(self) -> str:
        return self._address

    @address.setter
    def address(self, value: str) -> None:
        cleaned = optional_text(value, "Address", max_length=200)
        if not cleaned:
            raise ValidationError("Address cannot be empty.")
        self._address = cleaned

    @property
    def registration_date(self) -> SimpleDate:
        return self._registration_date

    def role(self) -> str:
        return "Plot Holder"

    # ----- Polymorphic membership rules (overridden by subclasses) ----- #
    @property
    def membership_type(self) -> MembershipType:
        raise NotImplementedError("Subclasses must define their membership type.")

    def plot_discount_rate(self) -> float:
        """Fraction (0.0 - 1.0) taken off the plot rent element of a charge."""
        raise NotImplementedError("Subclasses must define their discount rate.")

    def max_plots(self) -> int:
        """Maximum number of plots this member may hold at the same time."""
        raise NotImplementedError("Subclasses must define their plot limit.")

    def membership_summary(self) -> str:
        return self.membership_type.label

    def to_dict(self) -> dict:
        data = super().to_dict()
        data.update(
            {
                "type": self.membership_type.value,
                "address": self._address,
                "registration_date": str(self._registration_date),
                "anonymised": self._anonymised,
            }
        )
        return data

    @staticmethod
    def from_dict(data: dict) -> "PlotHolder":
        """Factory that rebuilds the correct subclass from exported data."""
        common = (
            data["person_id"],
            data["first_name"],
            data["last_name"],
            data["email"],
            data["phone"],
            data["address"],
            data["registration_date"],
        )
        membership = MembershipType.from_value(data["type"])
        if membership is MembershipType.CONCESSIONARY:
            holder = ConcessionaryMember(*common, ConcessionReason.from_value(data["concession_reason"]))
        else:
            holder = StandardMember(*common)
        if data.get("anonymised"):
            holder.anonymise(holder.email)
        return holder


class StandardMember(PlotHolder):
    """A full-price member who may hold up to two plots."""

    MAX_PLOTS = 2

    @property
    def membership_type(self) -> MembershipType:
        return MembershipType.STANDARD

    def plot_discount_rate(self) -> float:
        return 0.0

    def max_plots(self) -> int:
        return self.MAX_PLOTS


class ConcessionaryMember(PlotHolder):
    """A member eligible for a reduced plot rent, limited to one plot.

    The one-plot limit keeps subsidised plots available for as many
    eligible members as possible.
    """

    DISCOUNT_RATE = 0.50
    MAX_PLOTS = 1

    def __init__(
        self,
        person_id: str,
        first_name: str,
        last_name: str,
        email: str,
        phone: str,
        address: str,
        registration_date: SimpleDate | str,
        concession_reason: ConcessionReason,
    ):
        super().__init__(person_id, first_name, last_name, email, phone, address, registration_date)
        self.concession_reason = concession_reason

    @property
    def concession_reason(self) -> ConcessionReason:
        return self._concession_reason

    @concession_reason.setter
    def concession_reason(self, value: ConcessionReason) -> None:
        if not isinstance(value, ConcessionReason):
            raise ValidationError("A valid concession reason is required for concessionary members.")
        self._concession_reason = value

    @property
    def membership_type(self) -> MembershipType:
        return MembershipType.CONCESSIONARY

    def plot_discount_rate(self) -> float:
        return self.DISCOUNT_RATE

    def max_plots(self) -> int:
        return self.MAX_PLOTS

    def membership_summary(self) -> str:
        return f"{self.membership_type.label} ({self._concession_reason.label})"

    def anonymise(self, placeholder_email: str) -> None:
        """Also remove the concession reason, which can reveal health or income details."""
        super().anonymise(placeholder_email)
        self._concession_reason = ConcessionReason.WITHHELD

    def to_dict(self) -> dict:
        data = super().to_dict()
        data["concession_reason"] = self._concession_reason.value
        return data
