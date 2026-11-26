"""Console input/output helpers with built-in validation and re-prompting.

``ConsoleIO`` wraps ``input`` and ``print`` so that:
* every prompt re-asks until the value is valid (or the user cancels with '!'),
* the console app can be tested automatically by passing in fake input and
  output functions instead of the real keyboard and screen.
"""

from greenroots.exceptions import GreenRootsError, ValidationError
from greenroots.ui.text_format import format_heading, format_key_values, format_table
from greenroots.utils.money import to_pence
from greenroots.utils.simple_date import SimpleDate

CANCEL_KEY = "!"


class CancelledInput(Exception):
    """Raised when the user types the cancel key at any prompt."""


class ConsoleIO:
    """Validated prompts, tables and messages for the console interface."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._output = output_func

    # ----- Output ----- #
    def print(self, text: str = "") -> None:
        self._output(text)

    def heading(self, title: str) -> None:
        self._output(format_heading(title))

    def success(self, message: str) -> None:
        self._output(f"[OK] {message}")

    def error(self, message: str) -> None:
        self._output(f"[ERROR] {message}")

    def info(self, message: str) -> None:
        self._output(f"[i] {message}")

    def table(self, headers: list[str], rows: list[list]) -> None:
        self._output(format_table(headers, rows))

    def key_values(self, pairs: list[tuple[str, object]]) -> None:
        self._output(format_key_values(pairs))

    # ----- Input ----- #
    def _read(self, prompt: str) -> str:
        try:
            raw = self._input(f"{prompt} ")
        except EOFError as error:
            raise CancelledInput() from error
        if raw.strip() == CANCEL_KEY:
            raise CancelledInput()
        return raw.strip()

    def ask_text(self, prompt: str, required: bool = True, default: str | None = None) -> str:
        suffix = f" [{default}]" if default else ""
        while True:
            value = self._read(f"{prompt}{suffix}:")
            if not value and default is not None:
                return default
            if value or not required:
                return value
            self.error("A value is required (type ! to cancel).")

    def ask_optional(self, prompt: str, current) -> str | None:
        """Ask for a new value. Pressing Enter keeps the current one (returns None)."""
        value = self._read(f"{prompt} [{current}] (Enter to keep):")
        return value or None

    def ask_validated(self, prompt: str, parser, default: str | None = None):
        """Ask until ``parser(text)`` succeeds. ``parser`` raises ValidationError on bad input."""
        suffix = f" [{default}]" if default is not None else ""
        while True:
            value = self._read(f"{prompt}{suffix}:")
            if not value and default is not None:
                value = default
            try:
                return parser(value)
            except (GreenRootsError, ValueError) as error:
                self.error(f"{error} (type ! to cancel)")

    def ask_int(self, prompt: str, minimum: int, maximum: int, default: int | None = None) -> int:
        def parse(text: str) -> int:
            if not text.lstrip("-").isdigit():
                raise ValidationError("Please enter a whole number.")
            number = int(text)
            if not minimum <= number <= maximum:
                raise ValidationError(f"Please enter a number from {minimum} to {maximum}.")
            return number

        return self.ask_validated(prompt, parse, None if default is None else str(default))

    def ask_float(self, prompt: str, minimum: float = 0.0, maximum: float | None = None) -> float:
        def parse(text: str) -> float:
            try:
                number = float(text)
            except ValueError as error:
                raise ValidationError("Please enter a number.") from error
            if number <= minimum or (maximum is not None and number > maximum):
                limit = f" and at most {maximum:g}" if maximum is not None else ""
                raise ValidationError(f"Please enter a number greater than {minimum:g}{limit}.")
            return number

        return self.ask_validated(prompt, parse)

    def ask_money(self, prompt: str, default_pence: int | None = None, allow_zero: bool = False) -> int:
        default = f"{default_pence / 100:.2f}" if default_pence is not None else None

        def parse(text: str) -> int:
            pence = to_pence(text)
            if pence < 0 or (pence == 0 and not allow_zero):
                raise ValidationError("Amount must be greater than zero." if not allow_zero else "Amount cannot be negative.")
            return pence

        return self.ask_validated(f"{prompt} (£)", parse, default)

    def ask_date(self, prompt: str, default: SimpleDate | None = None) -> SimpleDate:
        return self.ask_validated(f"{prompt} (YYYY-MM-DD)", SimpleDate.from_string, str(default) if default else None)

    def ask_optional_date(self, prompt: str) -> SimpleDate | None:
        while True:
            value = self._read(f"{prompt} (YYYY-MM-DD, Enter for none):")
            if not value:
                return None
            try:
                return SimpleDate.from_string(value)
            except ValidationError as error:
                self.error(str(error))

    def ask_choice(self, prompt: str, options: list[tuple[str, str]]):
        """Show numbered options and return the key of the chosen one."""
        for index, (_, label) in enumerate(options, start=1):
            self._output(f"  {index}. {label}")
        choice = self.ask_int(prompt, 1, len(options))
        return options[choice - 1][0]

    def ask_enum(self, prompt: str, enum_class):
        return self.ask_choice(prompt, [(member, member.label) for member in enum_class])

    def confirm(self, prompt: str) -> bool:
        while True:
            value = self._read(f"{prompt} (y/n):").lower()
            if value in ("y", "yes"):
                return True
            if value in ("n", "no"):
                return False
            self.error("Please answer y or n.")

    def pause(self) -> None:
        try:
            self._input("\nPress Enter to continue...")
        except EOFError:
            pass
