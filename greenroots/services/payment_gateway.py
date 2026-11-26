"""A simulated payment processor.

The brief asks for payment processing to be simulated, with no link to real
banking services. The gateway uses a few simple, predictable rules so that
both successful and declined transactions can be shown and tested:

* Card payments above the single-transaction card limit (£500) are declined.
* An optional random decline rate can mimic real-world failures. It is 0 by
  default, and a seeded ``random.Random`` instance can be injected so tests
  stay repeatable.
* Card and bank transfers get a random six-character authorisation code.
  Cash and cheque payments are recorded as 'MANUAL'.
"""

import random

from greenroots.models.enums import PaymentMethod


class GatewayResult:
    """The outcome of a simulated transaction."""

    def __init__(self, approved: bool, authorisation_code: str, message: str):
        self.approved = approved
        self.authorisation_code = authorisation_code
        self.message = message


class SimulatedPaymentGateway:
    """Approves or declines payments using simple, predictable rules."""

    CARD_LIMIT_PENCE = 50_000
    _CODE_CHARACTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

    def __init__(self, decline_rate: float = 0.0, rng: random.Random | None = None):
        if not 0.0 <= decline_rate <= 1.0:
            raise ValueError("Decline rate must be between 0 and 1.")
        self._decline_rate = decline_rate
        self._rng = rng or random.Random()

    def process(self, amount_pence: int, method: PaymentMethod) -> GatewayResult:
        if method in (PaymentMethod.DEBIT_CARD, PaymentMethod.CREDIT_CARD) and amount_pence > self.CARD_LIMIT_PENCE:
            return GatewayResult(False, "", "Declined: card payments are limited to £500 per transaction.")
        if self._decline_rate and self._rng.random() < self._decline_rate:
            return GatewayResult(False, "", "Declined by the simulated bank. Please try again or use another method.")
        if method in (PaymentMethod.CASH, PaymentMethod.CHEQUE):
            return GatewayResult(True, "MANUAL", "Recorded by site office.")
        code = "".join(self._rng.choice(self._CODE_CHARACTERS) for _ in range(6))
        return GatewayResult(True, code, "Approved.")
