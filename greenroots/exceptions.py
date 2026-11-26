"""Custom exception hierarchy for the GreenRoots application.

Using a dedicated hierarchy lets the user interface catch every
business-rule failure with a single ``except GreenRootsError`` while the
tests can still assert on the precise type of failure.
"""


class GreenRootsError(Exception):
    """Base class for all application-specific errors."""


class ValidationError(GreenRootsError):
    """Raised when input data is missing, malformed or out of range."""


class NotFoundError(GreenRootsError):
    """Raised when a requested record does not exist."""


class DuplicateError(GreenRootsError):
    """Raised when a record would break a uniqueness rule."""


class AllocationError(GreenRootsError):
    """Raised when a plot allocation would break an allocation rule."""


class BillingError(GreenRootsError):
    """Raised when a maintenance charge operation is not permitted."""


class PaymentError(GreenRootsError):
    """Raised when a payment cannot be accepted or processed."""


class OperationNotAllowedError(GreenRootsError):
    """Raised when an operation would leave the data in an invalid state."""


class DataExchangeError(GreenRootsError):
    """Raised when a user-initiated import or export fails."""
