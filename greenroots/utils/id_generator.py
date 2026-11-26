"""Sequential, prefixed identifier generation.

The ``uuid`` module is not on the permitted module list, so identifiers are
produced from per-prefix counters (e.g. SITE-001, PLOT-0001). Counters can be
advanced past imported identifiers so that newly created records never clash
with records loaded from a JSON file.
"""


class IdGenerator:
    """Generates unique identifiers such as ``PLOT-0007`` for each record type."""

    def __init__(self):
        self._counters: dict[str, int] = {}

    def next_id(self, prefix: str, width: int = 4) -> str:
        """Return the next identifier for ``prefix``."""
        self._counters[prefix] = self._counters.get(prefix, 0) + 1
        return f"{prefix}-{self._counters[prefix]:0{width}d}"

    def register_existing(self, identifier: str) -> None:
        """Make sure future identifiers are higher than an existing one."""
        if "-" not in identifier:
            return
        prefix, _, number = identifier.rpartition("-")
        if number.isdigit():
            self._counters[prefix] = max(self._counters.get(prefix, 0), int(number))

    def reset(self) -> None:
        self._counters.clear()
