import ctypes
import sys

UXTHEME_DLL = "uxtheme"

ORD_SET_PREFERRED_APP_MODE = 135
ORD_FLUSH_MENU_THEMES = 136

PREFERRED_APP_MODE_DEFAULT = 0
PREFERRED_APP_MODE_ALLOW_DARK = 1


def enable_windows_dark_menus() -> bool:
    """
    Best-effort opt-in so native Win32 popup menus can follow Windows app theme.
    Returns True when calls were made successfully, False otherwise.
    """
    if sys.platform != "win32":
        return False

    try:
        uxtheme = ctypes.WinDLL(UXTHEME_DLL, use_last_error=True)
    except Exception:
        return False

    try:
        set_preferred_app_mode = getattr(uxtheme, f"#{ORD_SET_PREFERRED_APP_MODE}")
        set_preferred_app_mode.argtypes = [ctypes.c_int]
        set_preferred_app_mode.restype = ctypes.c_int

        flush_menu_themes = getattr(uxtheme, f"#{ORD_FLUSH_MENU_THEMES}")
        flush_menu_themes.argtypes = []
        flush_menu_themes.restype = None
    except Exception:
        return False

    try:
        set_preferred_app_mode(PREFERRED_APP_MODE_ALLOW_DARK)
        flush_menu_themes()
        return True
    except Exception:
        return False
