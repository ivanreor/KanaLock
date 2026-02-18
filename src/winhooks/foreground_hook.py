import ctypes
import threading
from ctypes import wintypes
from typing import Callable, Optional

USER32_DLL = "user32"
KERNEL32_DLL = "kernel32"

NULL_HANDLE = 0
NULL_WPARAM = 0
NULL_LPARAM = 0
ALL_PROCESSES = 0
ALL_THREADS = 0
ALL_WINDOWS = 0
MSG_MIN_FILTER = 0
MSG_MAX_FILTER = 0

STOP_THREAD_JOIN_TIMEOUT_SECONDS = 1.0

user32 = ctypes.WinDLL(USER32_DLL, use_last_error=True)

EVENT_SYSTEM_FOREGROUND = 0x0003
EVENT_OBJECT_FOCUS = 0x8005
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

GetMessageW = user32.GetMessageW
GetMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT]
GetMessageW.restype = wintypes.BOOL

TranslateMessage = user32.TranslateMessage
DispatchMessageW = user32.DispatchMessageW

PostThreadMessageW = user32.PostThreadMessageW
PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
PostThreadMessageW.restype = wintypes.BOOL

WM_QUIT = 0x0012
kernel32 = ctypes.WinDLL(KERNEL32_DLL, use_last_error=True)
GetCurrentThreadId = kernel32.GetCurrentThreadId
GetCurrentThreadId.restype = wintypes.DWORD

EVENT_HOOK_FLAGS = WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS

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
        self._hooks: list[int] = []
        self._proc = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._thread_id: Optional[int] = None

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        for hook in self._hooks:
            try:
                UnhookWinEvent(hook)
            except Exception:
                pass
        self._hooks.clear()

        if self._thread_id:
            PostThreadMessageW(wintypes.DWORD(self._thread_id), WM_QUIT, NULL_WPARAM, NULL_LPARAM)

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=STOP_THREAD_JOIN_TIMEOUT_SECONDS)
        self._thread = None

    def _run(self):
        self._thread_id = int(GetCurrentThreadId())

        def callback(hWinEventHook, event, hwnd, idObject, idChild, dwEventThread, dwmsEventTime):
            # Re-apply desired mode on focus change
            self._on_foreground(int(hwnd) if hwnd else None)

        self._proc = WinEventProcType(callback)
        hook_foreground = SetWinEventHook(
            EVENT_SYSTEM_FOREGROUND,
            EVENT_SYSTEM_FOREGROUND,
            NULL_HANDLE,
            self._proc,
            ALL_PROCESSES, ALL_THREADS,
            EVENT_HOOK_FLAGS
        )
        hook_focus = SetWinEventHook(
            EVENT_OBJECT_FOCUS,
            EVENT_OBJECT_FOCUS,
            NULL_HANDLE,
            self._proc,
            ALL_PROCESSES, ALL_THREADS,
            EVENT_HOOK_FLAGS
        )

        if not hook_foreground and not hook_focus:
            # can't raise across threads cleanly; just stop
            self._running = False
            return

        if hook_foreground:
            self._hooks.append(hook_foreground)
        if hook_focus:
            self._hooks.append(hook_focus)

        # Blocking message pump keeps idle CPU usage near zero.
        msg = MSG()
        while self._running:
            result = GetMessageW(ctypes.byref(msg), ALL_WINDOWS, MSG_MIN_FILTER, MSG_MAX_FILTER)
            if result <= 0:
                break
            TranslateMessage(ctypes.byref(msg))
            DispatchMessageW(ctypes.byref(msg))

        self._thread_id = None
