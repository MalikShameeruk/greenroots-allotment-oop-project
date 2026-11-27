"""Colour theme for the Tkinter GUI.

Palette (each colour has one job, so colour always carries meaning):

* Dark blue  - structure: header bar, selected tab, table headings, section titles
* Teal       - main actions: standard buttons, selected table row
* Dark maroon - destructive or irreversible actions (delete, remove, cancel,
                anonymise) and overdue charges
* Zinc greys - window background, panels, borders, secondary buttons, text

All styling is done through ``ttk.Style`` on the built-in 'clam' theme, so no
extra libraries are needed.
"""

import tkinter as tk
from tkinter import ttk

# ----- Palette ----- #
DARK_BLUE = "#1E3A5F"
DARK_BLUE_HOVER = "#2B4C7E"
TEAL = "#0F766E"
TEAL_HOVER = "#115E59"
TEAL_PRESSED = "#134E4A"
MAROON = "#7F1D1D"
MAROON_HOVER = "#991B1B"
MAROON_PRESSED = "#651616"
WHITE = "#FFFFFF"
ZINC_50 = "#FAFAFA"
ZINC_100 = "#F4F4F5"
ZINC_200 = "#E4E4E7"
ZINC_300 = "#D4D4D8"
ZINC_400 = "#A1A1AA"
ZINC_500 = "#71717A"
ZINC_700 = "#3F3F46"
ZINC_800 = "#27272A"
ZINC_900 = "#18181B"

FONT = ("TkDefaultFont", 10)
FONT_BOLD = ("TkDefaultFont", 10, "bold")
FONT_TITLE = ("TkDefaultFont", 15, "bold")
FONT_MONO = ("Courier", 10)

# Words at the start of a button label that mark a destructive action.
DANGER_WORDS = ("Delete", "Remove", "Anonymise", "Cancel charge", "Clear data")


def button_style_for(label: str) -> str:
    """Pick the button style from its label: maroon for destructive actions, teal otherwise."""
    return "Danger.TButton" if label.startswith(DANGER_WORDS) else "TButton"


def _button(style: ttk.Style, name: str, background: str, hover: str, pressed: str, foreground: str) -> None:
    style.configure(
        name,
        background=background,
        foreground=foreground,
        bordercolor=background,
        lightcolor=background,
        darkcolor=background,
        focuscolor=background,
        font=FONT,
        padding=(12, 6),
        relief="flat",
    )
    style.map(
        name,
        background=[("disabled", ZINC_300), ("pressed", pressed), ("active", hover)],
        foreground=[("disabled", ZINC_500)],
        bordercolor=[("pressed", pressed), ("active", hover)],
        lightcolor=[("pressed", pressed), ("active", hover)],
        darkcolor=[("pressed", pressed), ("active", hover)],
    )


def apply_theme(root: tk.Tk) -> ttk.Style:
    """Configure every ttk style used by the GUI."""
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    root.configure(background=ZINC_100)
    root.option_add("*TCombobox*Listbox.background", WHITE)
    root.option_add("*TCombobox*Listbox.selectBackground", TEAL)
    root.option_add("*TCombobox*Listbox.selectForeground", WHITE)

    # Base widgets
    style.configure(".", background=ZINC_100, foreground=ZINC_800, font=FONT, bordercolor=ZINC_300)
    style.configure("TFrame", background=ZINC_100)
    style.configure("TLabel", background=ZINC_100, foreground=ZINC_800)
    style.configure("Section.TLabel", background=ZINC_100, foreground=DARK_BLUE, font=FONT_BOLD)
    style.configure("TCheckbutton", background=ZINC_100, foreground=ZINC_800)
    style.map("TCheckbutton", background=[("active", ZINC_100)], indicatorcolor=[("selected", TEAL)])
    style.configure("TLabelframe", background=ZINC_100, bordercolor=ZINC_300)
    style.configure("TLabelframe.Label", background=ZINC_100, foreground=DARK_BLUE, font=FONT_BOLD)

    # Header bar and status bar
    style.configure("Header.TFrame", background=DARK_BLUE)
    style.configure("Header.TLabel", background=DARK_BLUE, foreground=WHITE, font=FONT_TITLE)
    style.configure("HeaderInfo.TLabel", background=DARK_BLUE, foreground=ZINC_200, font=FONT)
    style.configure("Status.TLabel", background=ZINC_800, foreground=ZINC_100, padding=(8, 3))

    # Buttons
    _button(style, "TButton", TEAL, TEAL_HOVER, TEAL_PRESSED, WHITE)
    _button(style, "Danger.TButton", MAROON, MAROON_HOVER, MAROON_PRESSED, WHITE)
    _button(style, "Secondary.TButton", ZINC_200, ZINC_300, ZINC_400, ZINC_800)
    _button(style, "Header.TButton", DARK_BLUE_HOVER, TEAL, TEAL_PRESSED, WHITE)

    # Tabs
    style.configure("TNotebook", background=ZINC_100, bordercolor=ZINC_300, tabmargins=(8, 6, 8, 0))
    style.configure("TNotebook.Tab", background=ZINC_200, foreground=ZINC_700, padding=(14, 6),
                    bordercolor=ZINC_300, lightcolor=ZINC_200, font=FONT)
    style.map(
        "TNotebook.Tab",
        background=[("selected", DARK_BLUE), ("active", ZINC_300)],
        foreground=[("selected", WHITE)],
        lightcolor=[("selected", DARK_BLUE)],
        font=[("selected", FONT_BOLD)],
    )

    # Tables
    style.configure("Treeview", background=WHITE, fieldbackground=WHITE, foreground=ZINC_900,
                    rowheight=26, bordercolor=ZINC_300, font=FONT)
    style.map("Treeview", background=[("selected", TEAL)], foreground=[("selected", WHITE)])
    style.configure("Treeview.Heading", background=DARK_BLUE, foreground=WHITE, font=FONT_BOLD,
                    relief="flat", bordercolor=DARK_BLUE, lightcolor=DARK_BLUE, darkcolor=DARK_BLUE, padding=(6, 5))
    style.map("Treeview.Heading", background=[("active", DARK_BLUE_HOVER)])

    # Inputs and scrollbars
    style.configure("TEntry", fieldbackground=WHITE, foreground=ZINC_900, bordercolor=ZINC_300,
                    lightcolor=ZINC_300, insertcolor=ZINC_900, padding=4)
    style.map("TEntry", bordercolor=[("focus", TEAL)], lightcolor=[("focus", TEAL)])
    style.configure("TCombobox", fieldbackground=WHITE, foreground=ZINC_900, background=ZINC_200,
                    arrowcolor=DARK_BLUE, bordercolor=ZINC_300, padding=4)
    style.map("TCombobox", fieldbackground=[("readonly", WHITE)], foreground=[("readonly", ZINC_900)],
              bordercolor=[("focus", TEAL)], selectbackground=[("readonly", WHITE)],
              selectforeground=[("readonly", ZINC_900)])
    style.configure("TScrollbar", background=ZINC_300, troughcolor=ZINC_100, bordercolor=ZINC_200,
                    arrowcolor=ZINC_700, lightcolor=ZINC_300, darkcolor=ZINC_300)
    style.map("TScrollbar", background=[("active", ZINC_400)])
    return style


def style_text_widget(widget: tk.Text) -> None:
    """Colours for read-only report text and multi-line inputs."""
    widget.configure(background=ZINC_50, foreground=ZINC_900, insertbackground=ZINC_900,
                     selectbackground=TEAL, selectforeground=WHITE, relief="flat",
                     highlightthickness=1, highlightbackground=ZINC_300, highlightcolor=TEAL,
                     padx=8, pady=6)
