"""Application-wide settings."""

import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPORT_DIR = os.path.join(PROJECT_ROOT, "exports")
APP_TITLE = "GreenRoots Community Association - Allotment Management"
OWNER_NAME = "Shameer"  # the developer, shown in the GUI


def export_path(file_name: str) -> str:
    """Return a path inside the exports folder for a bare file name.

    Paths that already include a folder are returned unchanged.
    """
    if os.path.dirname(file_name):
        return file_name
    return os.path.join(EXPORT_DIR, file_name)
