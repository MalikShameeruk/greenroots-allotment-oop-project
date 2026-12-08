"""Application-level tests: drive the menu-driven interface with scripted input.

``ConsoleIO`` accepts any input and output functions, so the whole console
application can be run end-to-end without a keyboard.
"""

import os

from greenroots.models.enums import PaymentStatus
from greenroots.ui.cli_app import ConsoleApp
from greenroots.ui.console_io import ConsoleIO


class ScriptedIO:
    """Feeds pre-written answers to ``input`` and records everything printed."""

    def __init__(self, answers: list[str]):
        self._answers = list(answers)
        self.output: list[str] = []

    def input(self, prompt: str = "") -> str:
        self.output.append(prompt)
        if not self._answers:
            raise EOFError("No more scripted input")
        return self._answers.pop(0)

    def print(self, text: str = "") -> None:
        self.output.append(text)

    @property
    def text(self) -> str:
        return "\n".join(self.output)


def run_app(system, answers: list[str]) -> ScriptedIO:
    script = ScriptedIO(answers)
    app = ConsoleApp(system, ConsoleIO(script.input, script.print))
    app.run(ask_date=False, offer_sample_data=False)
    return script


def test_full_member_journey(ctx):
    """Register -> allocate -> raise charge -> pay by instalment -> receipt."""
    answers = [
        "4", "4",  # Plot holders > Register
        "Priya", "Nair", "priya@example.com", "07700 900203", "88 Waldegrave Rd", "1", "2026-11-01",
        "",  # pause
        "0",
        "6", "3",  # Allocations > Allocate a plot
        "PH-0003", "PLOT-0003", "2026-11-01",
        "",
        "0",
        "7", "5",  # Charges > Raise a charge
        "ALC-0001", "2026", "2", "2",  # year, instalments, 2 of them
        "",
        "8",  # Record a payment
        "CHG-0001", "", "2", "2026-12-01", "y",
        "",
        "0",
        "0",  # exit
    ]
    script = run_app(ctx.system, answers)
    charge = ctx.system.billing.get_charge("CHG-0001")
    assert charge.plot_holder_id == "PH-0003"
    assert charge.status is PaymentStatus.PARTIALLY_PAID
    assert "Payment Receipt" in script.text
    assert "[ERROR]" not in script.text


def test_invalid_input_is_re_prompted(ctx):
    answers = [
        "99", "abc", "2",  # out of range, not a number, then Sites & facilities
        "3", "", "Meadowbank", "Meadowbank Road", "", "n", "",  # empty name is re-prompted
        "0", "0",
    ]
    script = run_app(ctx.system, answers)
    assert "Please enter a number from 0 to 11." in script.text
    assert "A value is required" in script.text
    assert ctx.system.sites.search_sites("Meadow")


def test_cancel_makes_no_changes(ctx):
    answers = ["4", "4", "Sam", "!", "", "0", "0"]
    script = run_app(ctx.system, answers)
    assert "Cancelled. No changes were made." in script.text
    assert len(ctx.system.members.list_plot_holders()) == 2


def test_business_rule_errors_are_shown_not_crashed(ctx):
    ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.concession.person_id, "2026-01-01")
    answers = [
        "6", "3",  # Allocate a plot
        ctx.concession.person_id, ctx.plot_a2.plot_id, "2026-02-01",
        "",
        "0", "0",
    ]
    script = run_app(ctx.system, answers)
    assert "[ERROR]" in script.text and "may hold at most 1" in script.text


def test_reports_render(sample_system):
    answers = ["9", "1", "", "2", "", "7", "", "0", "0"]
    script = run_app(sample_system, answers)
    assert "ORGANISATION SUMMARY" in script.text
    assert "Willow Lane Allotments" in script.text
    assert "OUTSTANDING BALANCES" in script.text


def test_overdue_and_activity_reports_from_menu(sample_system):
    answers = ["9", "10", "", "11", "5", "", "0", "0"]
    script = run_app(sample_system, answers)
    assert "OVERDUE CHARGES" in script.text and "Maryam Hussain" in script.text
    assert "ACTIVITY LOG - latest 5" in script.text


def test_gdpr_actions_from_menu(sample_system, tmp_path):
    export_file = os.path.join(str(tmp_path), "sar_ph1.json")
    answers = [
        "4", "8", "PH-0001", export_file, "",  # export personal data
        "9", "PH-0003", "y", "",  # anonymise a member with no plot and no charges
        "0", "0",
    ]
    script = run_app(sample_system, answers)
    assert os.path.isfile(export_file)
    assert "PH-0003 has been anonymised." in script.text
    assert sample_system.members.get_plot_holder("PH-0003").is_anonymised
