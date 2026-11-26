"""A reusable, data-driven console menu.

Each ``Menu`` is a list of ``MenuItem`` objects (label + handler function).
Menus can be nested by using another menu's ``run`` method as a handler.
Errors raised by handlers are caught here, so one failed action never
crashes the application.
"""

from greenroots.exceptions import GreenRootsError
from greenroots.ui.console_io import CancelledInput, ConsoleIO


class MenuItem:
    def __init__(self, label: str, handler):
        self.label = label
        self.handler = handler


class Menu:
    """A numbered menu that loops until the user chooses 0."""

    def __init__(self, io: ConsoleIO, title: str, items: list[MenuItem], exit_label: str = "Back", pause_after: bool = True):
        self._io = io
        self._title = title
        self._items = items
        self._exit_label = exit_label
        self._pause_after = pause_after

    def run(self) -> None:
        while True:
            self._io.heading(self._title)
            for number, item in enumerate(self._items, start=1):
                self._io.print(f"  {number:>2}. {item.label}")
            self._io.print(f"   0. {self._exit_label}")
            try:
                choice = self._io.ask_int("Choose an option", 0, len(self._items))
            except CancelledInput:
                return
            if choice == 0:
                return
            item = self._items[choice - 1]
            try:
                item.handler()
            except CancelledInput:
                self._io.info("Cancelled. No changes were made.")
            except GreenRootsError as error:
                self._io.error(str(error))
            except Exception as error:  # last-resort guard so one fault never crashes the app
                self._io.error(f"Unexpected problem: {error.__class__.__name__}: {error}")
            if self._pause_after and not isinstance(getattr(item.handler, "__self__", None), Menu):
                self._io.pause()
