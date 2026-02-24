import threading
import time
import ctypes
from ctypes import wintypes
import sys
import os
import webbrowser
import tempfile

from PIL import Image, ImageTk
import pystray
from pystray import MenuItem as Item

from util.resources import resource_path
from ime import Mode, DualImeEnforcer
from winutils.autostart import disable_autostart, enable_autostart, is_autostart_enabled
from winhooks.foreground_hook import ForegroundHook
from version import __version__ as APP_VERSION

APP_NAME = "KanaLock"
ICON_RELATIVE_PATH_ON = "assets/kanalock_on.ico"
ICON_RELATIVE_PATH_OFF = "assets/kanalock_off.ico"
MENU_LABEL_MORE = "More..."
MENU_LABEL_AUTOSTART = "Auto-Start"
MENU_LABEL_ABOUT = "About..."
MENU_LABEL_EXIT = "Exit"
ABOUT_TITLE = "About KanaLock"
ABOUT_RELEASES_URL = "https://github.com/ivanreor/KanaLock/releases"
ABOUT_LICENSE_TEXT = "MIT License\n\nCopyright (c) 2026 Ivan A. Reyes"
APP_USER_MODEL_ID = "IvanReyes.KanaLock"

DEFAULT_MODE = Mode.ON
FOCUS_RETRY_DELAYS_SECONDS = (0.04, 0.12, 0.28, 0.55)
STARTUP_EXTRA_RETRY_DELAYS_SECONDS = (1.5, 3.0, 6.0)
LAYOUT_CHANGE_RETRY_DELAYS_SECONDS = (0.03, 0.10, 0.25, 0.50)
POLL_INTERVAL_SECONDS = 0.5
MIN_LOOP_SLEEP_SECONDS = 0.01
WORKER_JOIN_TIMEOUT_SECONDS = 1.0
ENFORCER_RESET_FAILURE_THRESHOLD = 8
SINGLE_INSTANCE_MUTEX_NAME = "KanaLock.SingleInstance.Mutex"
SINGLE_INSTANCE_REPLACE_EVENT_NAME = "KanaLock.SingleInstance.ReplaceEvent"
SINGLE_INSTANCE_RETRY_ATTEMPTS = 50
SINGLE_INSTANCE_RETRY_DELAY_SECONDS = 0.1


if sys.platform == "win32":
    import pystray._win32 as _pystray_win32  # type: ignore[import-not-found]
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    WM_SETICON = 0x0080
    ICON_SMALL = 0
    ICON_BIG = 1
    IMAGE_ICON = 1
    LR_LOADFROMFILE = 0x00000010
    LR_DEFAULTSIZE = 0x00000040

    SendMessageW = user32.SendMessageW
    SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    SendMessageW.restype = wintypes.LPARAM

    LoadImageW = user32.LoadImageW
    LoadImageW.argtypes = [
        wintypes.HINSTANCE,
        wintypes.LPCWSTR,
        wintypes.UINT,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    LoadImageW.restype = wintypes.HANDLE

    SetCurrentProcessExplicitAppUserModelID = shell32.SetCurrentProcessExplicitAppUserModelID
    SetCurrentProcessExplicitAppUserModelID.argtypes = [wintypes.LPCWSTR]
    SetCurrentProcessExplicitAppUserModelID.restype = wintypes.HRESULT

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    CreateMutexW = kernel32.CreateMutexW
    CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    CreateMutexW.restype = wintypes.HANDLE

    CreateEventW = kernel32.CreateEventW
    CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    CreateEventW.restype = wintypes.HANDLE

    OpenEventW = kernel32.OpenEventW
    OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    OpenEventW.restype = wintypes.HANDLE

    SetEvent = kernel32.SetEvent
    SetEvent.argtypes = [wintypes.HANDLE]
    SetEvent.restype = wintypes.BOOL

    WaitForSingleObject = kernel32.WaitForSingleObject
    WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    WaitForSingleObject.restype = wintypes.DWORD

    CloseHandle = kernel32.CloseHandle
    CloseHandle.argtypes = [wintypes.HANDLE]
    CloseHandle.restype = wintypes.BOOL

    ERROR_ALREADY_EXISTS = 183
    EVENT_MODIFY_STATE = 0x0002
    INFINITE = 0xFFFFFFFF
    WAIT_OBJECT_0 = 0x00000000

    GetWindowThreadProcessId = user32.GetWindowThreadProcessId
    GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    GetWindowThreadProcessId.restype = wintypes.DWORD

    GetKeyboardLayout = user32.GetKeyboardLayout
    GetKeyboardLayout.argtypes = [wintypes.DWORD]
    GetKeyboardLayout.restype = wintypes.HKL

    GetForegroundWindow = user32.GetForegroundWindow
    GetForegroundWindow.argtypes = []
    GetForegroundWindow.restype = wintypes.HWND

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
        self.win_icon_path_on = self._prepare_win_icon_file(icon_path_on, "kanalock_on_runtime.ico")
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
        self._last_layout_signature: tuple[int, int] | None = None
        self._instance_mutex_handle = None
        self._replace_event_handle = None
        self._replace_listener_thread: threading.Thread | None = None

    def _prepare_win_icon_file(self, source_path: str, output_name: str) -> str:
        if sys.platform != "win32":
            return source_path

        try:
            with open(source_path, "rb") as source:
                header = source.read(4)
            if header == b"\x00\x00\x01\x00":
                return source_path
        except Exception:
            return source_path

        output_path = os.path.join(tempfile.gettempdir(), output_name)
        try:
            with Image.open(source_path) as image:
                image.convert("RGBA").save(
                    output_path,
                    format="ICO",
                    sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
                    bitmap_format="bmp",
                )
            return output_path
        except Exception:
            return source_path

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

    def _read_foreground_layout_signature(self) -> tuple[int, int] | None:
        if sys.platform != "win32":
            return None

        hwnd = int(GetForegroundWindow())
        if not hwnd:
            return None

        pid = wintypes.DWORD(0)
        thread_id = int(GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid)))
        if not thread_id:
            return None

        hkl = int(GetKeyboardLayout(thread_id))
        return hwnd, hkl

    def _on_layout_change_if_needed(self):
        signature = self._read_foreground_layout_signature()
        if signature is None:
            self._last_layout_signature = None
            return

        if self._last_layout_signature is None:
            self._last_layout_signature = signature
            return

        if signature == self._last_layout_signature:
            return

        self._last_layout_signature = signature
        hwnd, _hkl = signature
        self._request_enforce(hwnd=hwnd, with_retries=True, extra_delays=LAYOUT_CHANGE_RETRY_DELAYS_SECONDS)

    def _enforcer_loop(self):
        next_poll = time.monotonic()
        while not self._stop.is_set():
            now = time.monotonic()
            self._on_layout_change_if_needed()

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

    def _request_replace_exit(self):
        self.hook.stop()
        self._stop_enforcer_thread()
        if self.icon is not None:
            try:
                self.icon.stop()
                return
            except Exception:
                pass
        os._exit(0)

    def _replace_listener_loop(self):
        if sys.platform != "win32" or not self._replace_event_handle:
            return
        result = WaitForSingleObject(self._replace_event_handle, INFINITE)
        if result == WAIT_OBJECT_0:
            self._request_replace_exit()

    def _initialize_single_instance(self) -> bool:
        if sys.platform != "win32":
            return True

        self._replace_event_handle = CreateEventW(None, False, False, SINGLE_INSTANCE_REPLACE_EVENT_NAME)
        if not self._replace_event_handle:
            return True

        attempts_left = SINGLE_INSTANCE_RETRY_ATTEMPTS
        while attempts_left > 0:
            handle = CreateMutexW(None, False, SINGLE_INSTANCE_MUTEX_NAME)
            if not handle:
                return True

            last_error = ctypes.get_last_error()
            if last_error != ERROR_ALREADY_EXISTS:
                self._instance_mutex_handle = handle
                self._replace_listener_thread = threading.Thread(
                    target=self._replace_listener_loop,
                    daemon=True,
                )
                self._replace_listener_thread.start()
                return True

            CloseHandle(handle)

            existing_event = OpenEventW(EVENT_MODIFY_STATE, False, SINGLE_INSTANCE_REPLACE_EVENT_NAME)
            if existing_event:
                SetEvent(existing_event)
                CloseHandle(existing_event)

            attempts_left -= 1
            time.sleep(SINGLE_INSTANCE_RETRY_DELAY_SECONDS)

        return False

    def _cleanup_single_instance(self):
        if sys.platform != "win32":
            return
        if self._instance_mutex_handle:
            CloseHandle(self._instance_mutex_handle)
            self._instance_mutex_handle = None
        if self._replace_event_handle:
            CloseHandle(self._replace_event_handle)
            self._replace_event_handle = None

    def _checked(self, mode: Mode):
        return lambda item: self.mode == mode

    def toggle_autostart(self, icon, item):
        if is_autostart_enabled():
            disable_autostart()
        else:
            enable_autostart(icon_path=self.win_icon_path_on)
        icon.update_menu()

    def show_about(self, icon, item):
        def _show_about_window():
            try:
                import tkinter as tk
            except Exception:
                if self.icon:
                    self.icon.notify(
                        f"{APP_NAME} v{APP_VERSION}\n{ABOUT_RELEASES_URL}\n{ABOUT_LICENSE_TEXT}",
                        ABOUT_TITLE,
                    )
                return

            root = tk.Tk()
            root.withdraw()
            about = tk.Toplevel(root)
            about.title(ABOUT_TITLE)
            about.resizable(False, False)
            about.attributes("-topmost", True)
            try:
                # Try native .ico first; some builds/icons may fail to load.
                about.iconbitmap(default=self.win_icon_path_on)
            except Exception:
                try:
                    # Fallback: build explicit small+large icons for Tk from the ON icon.
                    icon_image = self._icon_for_mode(Mode.ON)
                    icon_small = ImageTk.PhotoImage(icon_image.resize((16, 16), Image.LANCZOS))
                    icon_large = ImageTk.PhotoImage(icon_image.resize((32, 32), Image.LANCZOS))
                    about.iconphoto(True, icon_large, icon_small)
                    about._icon_photo_large = icon_large  # keep reference alive
                    about._icon_photo_small = icon_small
                except Exception:
                    pass

            if sys.platform == "win32":
                try:
                    hwnd = wintypes.HWND(about.winfo_id())
                    hicon = LoadImageW(
                        None,
                        self.win_icon_path_on,
                        IMAGE_ICON,
                        0,
                        0,
                        LR_LOADFROMFILE | LR_DEFAULTSIZE,
                    )
                    if hicon:
                        SendMessageW(hwnd, WM_SETICON, ICON_SMALL, hicon)
                        SendMessageW(hwnd, WM_SETICON, ICON_BIG, hicon)
                        about._hicon = hicon  # keep handle alive for window lifetime
                except Exception:
                    pass

            frame = tk.Frame(about, padx=16, pady=12)
            frame.pack()

            try:
                body_icon_image = self._icon_for_mode(Mode.ON).resize((64, 64), Image.LANCZOS)
                body_icon_photo = ImageTk.PhotoImage(body_icon_image)
                tk.Label(frame, image=body_icon_photo).pack(anchor="w", pady=(0, 8))
                about._body_icon_photo = body_icon_photo  # keep reference alive
            except Exception:
                pass

            tk.Label(frame, text=APP_NAME, font=("Segoe UI", 11, "bold")).pack(anchor="w")
            tk.Label(frame, text=f"Version: {APP_VERSION}", font=("Segoe UI", 9)).pack(anchor="w", pady=(2, 0))
            tk.Label(frame, text="Check the latest version at:", font=("Segoe UI", 9)).pack(anchor="w", pady=(8, 0))

            link = tk.Label(
                frame,
                text=ABOUT_RELEASES_URL,
                fg="#1a5fb4",
                cursor="hand2",
                font=("Segoe UI", 9, "underline"),
            )
            link.pack(anchor="w")
            link.bind("<Button-1>", lambda _event: webbrowser.open_new_tab(ABOUT_RELEASES_URL))

            tk.Label(frame, text="", font=("Segoe UI", 4)).pack(anchor="w")
            tk.Label(frame, text=ABOUT_LICENSE_TEXT, justify="left", font=("Segoe UI", 9)).pack(anchor="w")

            def _close():
                root.destroy()

            about.protocol("WM_DELETE_WINDOW", _close)
            tk.Button(frame, text="Close", width=10, command=_close).pack(anchor="e", pady=(12, 0))
            about.deiconify()
            about.lift()
            about.focus_force()

            root.mainloop()

        threading.Thread(target=_show_about_window, daemon=True).start()

    def _menu(self):
        return pystray.Menu(
            Item(Mode.ON.value, self.set_mode(Mode.ON), checked=self._checked(Mode.ON)),
            Item(Mode.DIRECT.value, self.set_mode(Mode.DIRECT), checked=self._checked(Mode.DIRECT)),
            Item(
                MENU_LABEL_MORE,
                pystray.Menu(
                    Item(
                        MENU_LABEL_AUTOSTART,
                        self.toggle_autostart,
                        checked=lambda item: is_autostart_enabled(),
                        enabled=lambda item: sys.platform == "win32",
                    ),
                    Item(MENU_LABEL_ABOUT, self.show_about),
                ),
            ),
            Item(MENU_LABEL_EXIT, self.quit),
        )

    def run(self):
        if not self._initialize_single_instance():
            return

        if sys.platform == "win32":
            try:
                SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
            except Exception:
                pass

        if sys.platform == "win32" and not is_autostart_enabled():
            try:
                enable_autostart(icon_path=self.win_icon_path_on)
            except Exception:
                pass

        image = self._icon_for_mode(self.mode)
        self.icon = ICON_CLASS(APP_NAME, image, APP_NAME, self._menu())

        self._start_enforcer_thread()
        self.hook.start()
        self._request_enforce(
            hwnd=None,
            with_retries=True,
            extra_delays=STARTUP_EXTRA_RETRY_DELAYS_SECONDS,
        )

        try:
            self.icon.run()
        finally:
            self._cleanup_single_instance()


if __name__ == "__main__":
    app = KanaLockApp(
        icon_path_on=resource_path(ICON_RELATIVE_PATH_ON),
        icon_path_off=resource_path(ICON_RELATIVE_PATH_OFF),
    )
    app.run()
