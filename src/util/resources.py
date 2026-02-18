import os
import sys

def resource_path(relative_path: str) -> str:
    """
    Works in dev and in PyInstaller onefile mode (sys._MEIPASS).
    """
    base_path = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base_path, relative_path)