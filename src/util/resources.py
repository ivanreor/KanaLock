import os
import sys

MEIPASS_ATTR = "_MEIPASS"
SRC_DIR_LEVELS_UP = 3


def _project_root() -> str:
    current_file = os.path.abspath(__file__)
    root = current_file
    for _ in range(SRC_DIR_LEVELS_UP):
        root = os.path.dirname(root)
    return root


def resource_path(relative_path: str) -> str:
    """
    Works in dev and in PyInstaller onefile mode (sys._MEIPASS).
    """
    base_path = getattr(sys, MEIPASS_ATTR, _project_root())
    return os.path.join(base_path, relative_path)
