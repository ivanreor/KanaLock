import threading
import time
import ctypes
from ctypes import wintypes
import sys
import os

from PIL import Image
import pystray
from pystray import MenuItem as Item

from util.resources import resource_path
from ime import Mode, DualImeEnforcer
from winhooks.foreground_hook import ForegroundHook

APP_NAME = "KanaLock"
ICON_RELATIVE_PATH_ON = "assets/kanalock_on.ico"
ICON_RELATIVE_PATH_OFF = "assets/kanalock_off.ico"
MENU_LABEL_MORE = "More..."
MENU_LABEL_AUTOSTART = "Auto-Start"
MENU_LABEL_EXIT = "Exit"

DEFAULT_MODE = Mode.ON
FOCUS_RETRY_DELAYS_SECONDS = (0.04, 0.12, 0.28, 0.55)
STARTUP_EXTRA_RETRY_DELAYS_SECONDS = (1.5, 3.0, 6.0)
POLL_INTERVAL_SECONDS = 0.5
MIN_LOOP_SLEEP_SECONDS = 0.01
WORKER_JOIN_TIMEOUT_SECONDS = 1.0
ENFORCER_RESET_FAILURE_THRESHOLD = 8
WINDOWS_RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
STARTUP_VALUE_NAME = APP_NAME


if sys.platform == "win32":
    import pystray._win32 as _pystray_win32  # type: ignore[import-not-found]
    import winreg

    class _KanaLockWinIcon(_pystray_win32.Icon):
        def _show_context_menu(self):
            if not self._menu_handle:
                return

            _pystray_win32.win32.SetForegroundWindow(self._hwnd)
            point = wintypes.POINT()
            _pystray_win32.win32.GetCursorPos(ctypes.byref(point))
            hmenu, descriptors = self._menu_handle
            index = _pystray_win32.win32.TrackPopupMenuEx(
                hmenu,
                _pystray_win32.win32.TPM_RIGHTALIGN
                | _pystray_win32.win32.TPM_BOTTOMALIGN
                | _pystray_win32.win32.TPM_RETURNCMD,
                point.x,
                point.y,
                self._menu_hwnd,
                None,
            )
            if index > 0:
                descriptors[index - 1](self)

        def _on_notify(self, wparam, lparam):
            if lparam in (_pystray_win32.win32.WM_LBUTTONUP, _pystray_win32.win32.WM_RBUTTONUP):
                self._show_context_menu()

    ICON_CLASS = _KanaLockWinIcon
else:
    ICON_CLASS = pystray.Icon


class KanaLockApp:
    def __init__(self, icon_path_on: str, icon_path_off: str):
        self.icon_path_on = icon_path_on
        self.icon_path_off = icon_path_off
        self.mode: Mode = DEFAULT_MODE
        self.enforcer = DualImeEnforcer()
        self.hook = ForegroundHook(self.on_foreground)
        self.icon: pystray.Icon | None = None
        self._icon_by_mode: dict[Mode, Image.Image] = {}

        self._retry_delays = FOCUS_RETRY_DELAYS_SECONDS
        self._poll_interval = POLL_INTERVAL_SECONDS

        self._state_lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._enforcer_thread: threading.Thread | None = None
        self._pending_immediate = False
        self._target_hwnd: int | None = None
        self._retry_deadlines: list[float] = []
        self._consecutive_enforce_failures = 0

    def _load_icon(self, path: str) -> Image.Image:
        with Image.open(path) as image:
            return image.copy()

    def _icon_for_mode(self, mode: Mode) -> Image.Image:
        icon = self._icon_by_mode.get(mode)
        if icon is not None:
            return icon

        path = self.icon_path_on if mode is Mode.ON else self.icon_path_off
        loaded = self._load_icon(path)
        self._icon_by_mode[mode] = loaded
        return loaded

    def _apply_mode_icon(self):
        if self.icon is None:
            return
        self.icon.icon = self._icon_for_mode(self.mode)

    def enforce_now(self, hwnd: int | None = None) -> bool:
        ok = self.enforcer.enforce(self.mode, hwnd=hwnd)
        if ok:
            self._consecutive_enforce_failures = 0
            return True

        self._consecutive_enforce_failures += 1
        if self._consecutive_enforce_failures >= ENFORCER_RESET_FAILURE_THRESHOLD:
            # Recover from bad startup states by rebuilding backend state.
            self.enforcer = DualImeEnforcer()
            self._consecutive_enforce_failures = 0
            return self.enforcer.enforce(self.mode, hwnd=hwnd)

        return False

    def on_foreground(self, hwnd: int | None = None):
        self._request_enforce(hwnd=hwnd, with_retries=True)

    def _request_enforce(
        self,
        hwnd: int | None = None,
        with_retries: bool = False,
        extra_delays: tuple[float, ...] = (),
    ):
        now = time.monotonic()
        with self._state_lock:
            self._target_hwnd = int(hwnd) if hwnd else None
            self._pending_immediate = True
            if with_retries:
                delays = self._retry_delays + extra_delays
                self._retry_deadlines = [now + delay for delay in delays]
        self._wake.set()

    def _next_retry_timeout(self, now: float) -> float | None:
        with self._state_lock:
            if not self._retry_deadlines:
                return None
            return max(0.0, min(self._retry_deadlines) - now)

    def _consume_due_retries(self, now: float) -> tuple[bool, int | None]:
        with self._state_lock:
            due = [t for t in self._retry_deadlines if t <= now]
            if not due:
                return False, None
            self._retry_deadlines = [t for t in self._retry_deadlines if t > now]
            return True, self._target_hwnd

    def _consume_immediate(self) -> tuple[bool, int | None]:
        with self._state_lock:
            if not self._pending_immediate:
                return False, None
            self._pending_immediate = False
            return True, self._target_hwnd

    def _enforcer_loop(self):
        next_poll = time.monotonic()
        while not self._stop.is_set():
            now = time.monotonic()

            run_now, hwnd = self._consume_immediate()
            if run_now:
                self.enforce_now(hwnd=hwnd)
                continue

            retry_due, retry_hwnd = self._consume_due_retries(now)
            if retry_due:
                self.enforce_now(hwnd=retry_hwnd)
                continue

            if now >= next_poll:
                # Hard-lock guard: keep forcing selected mode even without focus changes.
                self.enforce_now(hwnd=None)
                next_poll = now + self._poll_interval
                continue

            retry_timeout = self._next_retry_timeout(now)
            poll_timeout = max(0.0, next_poll - now)
            timeout = poll_timeout if retry_timeout is None else min(poll_timeout, retry_timeout)
            timeout = max(MIN_LOOP_SLEEP_SECONDS, timeout)

            self._wake.wait(timeout)
            self._wake.clear()

    def _start_enforcer_thread(self):
        if self._enforcer_thread and self._enforcer_thread.is_alive():
            return
        self._stop.clear()
        self._wake.clear()
        self._enforcer_thread = threading.Thread(target=self._enforcer_loop, daemon=True)
        self._enforcer_thread.start()

    def _stop_enforcer_thread(self):
        self._stop.set()
        self._wake.set()
        if self._enforcer_thread and self._enforcer_thread.is_alive():
            self._enforcer_thread.join(timeout=WORKER_JOIN_TIMEOUT_SECONDS)
        self._enforcer_thread = None

    def set_mode(self, mode: Mode):
        def handler(icon, item):
            self.mode = mode
            self._apply_mode_icon()
            self._request_enforce(hwnd=None, with_retries=True)
            icon.update_menu()
        return handler

    def quit(self, icon, item):
        self.hook.stop()
        self._stop_enforcer_thread()
        icon.stop()

    def _checked(self, mode: Mode):
        return lambda item: self.mode == mode

    def _startup_command(self) -> str:
        if getattr(sys, "frozen", False):
            return f'"{sys.executable}"'

        python_dir = os.path.dirname(sys.executable)
        pythonw = os.path.join(python_dir, "pythonw.exe")
        python_bin = pythonw if os.path.exists(pythonw) else sys.executable
        script_path = os.path.abspath(__file__)
        return f'"{python_bin}" "{script_path}"'

    def _register_startup(self):
        if sys.platform != "win32":
            return
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                WINDOWS_RUN_REG_PATH,
                0,
                winreg.KEY_SET_VALUE,
            ) as key:
                winreg.SetValueEx(key, STARTUP_VALUE_NAME, 0, winreg.REG_SZ, self._startup_command())
        except OSError:
            # Best effort only; app still works if registry write fails.
            pass

    def _unregister_startup(self):
        if sys.platform != "win32":
            return
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                WINDOWS_RUN_REG_PATH,
                0,
                winreg.KEY_SET_VALUE,
            ) as key:
                winreg.DeleteValue(key, STARTUP_VALUE_NAME)
        except FileNotFoundError:
            pass
        except OSError:
            pass

    def _is_startup_enabled(self) -> bool:
        if sys.platform != "win32":
            return False
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                WINDOWS_RUN_REG_PATH,
                0,
                winreg.KEY_QUERY_VALUE,
            ) as key:
                value, _value_type = winreg.QueryValueEx(key, STARTUP_VALUE_NAME)
                return bool(value)
        except FileNotFoundError:
            return False
        except OSError:
            return False

    def _toggle_startup(self, icon, item):
        if self._is_startup_enabled():
            self._unregister_startup()
        else:
            self._register_startup()
        icon.update_menu()

    def _auto_start_checked(self, item):
        return self._is_startup_enabled()

    def _auto_start_enabled(self, item):
        return sys.platform == "win32"

    def _menu(self):
        return pystray.Menu(
            Item(Mode.ON.value, self.set_mode(Mode.ON), checked=self._checked(Mode.ON)),
            Item(Mode.DIRECT.value, self.set_mode(Mode.DIRECT), checked=self._checked(Mode.DIRECT)),
            Item(
                MENU_LABEL_MORE,
                pystray.Menu(
                    Item(
                        MENU_LABEL_AUTOSTART,
                        self._toggle_startup,
                        checked=self._auto_start_checked,
                        enabled=self._auto_start_enabled,
                    )
                ),
            ),
            Item(MENU_LABEL_EXIT, self.quit),
        )

    def run(self):
        image = self._icon_for_mode(self.mode)
        self.icon = ICON_CLASS(APP_NAME, image, APP_NAME, self._menu())

        self._start_enforcer_thread()
        self.hook.start()
        self._request_enforce(
            hwnd=None,
            with_retries=True,
            extra_delays=STARTUP_EXTRA_RETRY_DELAYS_SECONDS,
        )

        self.icon.run()


if __name__ == "__main__":
    app = KanaLockApp(
        icon_path_on=resource_path(ICON_RELATIVE_PATH_ON),
        icon_path_off=resource_path(ICON_RELATIVE_PATH_OFF),
    )
    app.run()
