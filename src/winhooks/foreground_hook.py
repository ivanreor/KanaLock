import ctypes
import threading
import time
from ctypes import wintypes
from typing import Callable, Optional

user32 = ctypes.WinDLL("user32", use_last_error=True)

EVENT_SYSTEM_FOREGROUND = 0x0003
WINEVENT_OUTOFCONTEXT = 0x0000
WINEVENT_SKIPOWNPROCESS = 0x0002

WinEventProcType = ctypes.WINFUNCTYPE(
    None,
    wintypes.HANDLE,  # hWinEventHook
    wintypes.DWORD,   # event
    wintypes.HWND,    # hwnd
    wintypes.LONG,    # idObject
    wintypes.LONG,    # idChild
    wintypes.DWORD,   # dwEventThread
    wintypes.DWORD    # dwmsEventTime
)

SetWinEventHook = user32.SetWinEventHook
SetWinEventHook.argtypes = [
    wintypes.DWORD, wintypes.DWORD,
    wintypes.HMODULE,
    WinEventProcType,
    wintypes.DWORD, wintypes.DWORD, wintypes.DWORD
]
SetWinEventHook.restype = wintypes.HANDLE

UnhookWinEvent = user32.UnhookWinEvent
UnhookWinEvent.argtypes = [wintypes.HANDLE]
UnhookWinEvent.restype = wintypes.BOOL

PeekMessageW = user32.PeekMessageW
PeekMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
PeekMessageW.restype = wintypes.BOOL

TranslateMessage = user32.TranslateMessage
DispatchMessageW = user32.DispatchMessageW

PM_REMOVE = 0x0001

class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]


class ForegroundHook:
    def __init__(self, on_foreground: Callable[[int | None], None]):
        self._on_foreground = on_foreground
        self._hook: Optional[int] = None
        self._proc = None
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._hook:
            try:
                UnhookWinEvent(self._hook)
            except Exception:
                pass
            self._hook = None

    def _run(self):
        def callback(hWinEventHook, event, hwnd, idObject, idChild, dwEventThread, dwmsEventTime):
            # Re-apply desired mode on focus change
            self._on_foreground(int(hwnd) if hwnd else None)

        self._proc = WinEventProcType(callback)
        self._hook = SetWinEventHook(
            EVENT_SYSTEM_FOREGROUND,
            EVENT_SYSTEM_FOREGROUND,
            0,
            self._proc,
            0, 0,
            WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS
        )
        if not self._hook:
            # can't raise across threads cleanly; just stop
            self._running = False
            return

        # message pump for callbacks
        msg = MSG()
        while self._running:
            while PeekMessageW(ctypes.byref(msg), 0, 0, 0, PM_REMOVE):
                TranslateMessage(ctypes.byref(msg))
                DispatchMessageW(ctypes.byref(msg))
            time.sleep(0.05)
