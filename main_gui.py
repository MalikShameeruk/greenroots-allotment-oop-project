"""Start the GreenRoots allotment system with the Tkinter graphical interface.

Run from the project folder:
    python main_gui.py

Sample data is loaded on start-up so every screen has something to show.
Use 'Clear data' in the header to start with an empty system.
"""

from greenroots.ui.gui_app import run_gui

if __name__ == "__main__":
    run_gui(load_sample=True)
