"""Start the GreenRoots allotment system with the menu-driven console interface.

Run from the project folder:
    python main.py
"""

from greenroots.services.system import GreenRootsSystem
from greenroots.ui.cli_app import ConsoleApp


def main() -> None:
    app = ConsoleApp(GreenRootsSystem())
    try:
        app.run()
    except KeyboardInterrupt:
        print("\nExiting GreenRoots. All in-memory data has been discarded.")


if __name__ == "__main__":
    main()
