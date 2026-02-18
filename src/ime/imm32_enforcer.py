import ctypes
from ctypes import wintypes
from .types import Mode

USER32_DLL = "user32"
IMM32_DLL = "imm32"

NULL_LPARAM = 0
IME_STATUS_CLOSED = 0
IME_STATUS_OPEN = 1

user32 = ctypes.WinDLL(USER32_DLL, use_last_error=True)
imm32  = ctypes.WinDLL(IMM32_DLL, use_last_error=True)

GetForegroundWindow = user32.GetForegroundWindow
GetForegroundWindow.restype = wintypes.HWND

SendMessageW = user32.SendMessageW
SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
try:
    _LRESULT = wintypes.LRESULT
except AttributeError:
    # Python builds without wintypes.LRESULT still need a pointer-sized signed type.
    _LRESULT = ctypes.c_ssize_t
SendMessageW.restype = _LRESULT

ImmGetContext = imm32.ImmGetContext
ImmGetContext.argtypes = [wintypes.HWND]
ImmGetContext.restype = wintypes.HANDLE

ImmReleaseContext = imm32.ImmReleaseContext
ImmReleaseContext.argtypes = [wintypes.HWND, wintypes.HANDLE]
ImmReleaseContext.restype = wintypes.BOOL

ImmSetOpenStatus = imm32.ImmSetOpenStatus
ImmSetOpenStatus.argtypes = [wintypes.HANDLE, wintypes.BOOL]
ImmSetOpenStatus.restype = wintypes.BOOL

ImmGetConversionStatus = imm32.ImmGetConversionStatus
ImmGetConversionStatus.argtypes = [
    wintypes.HANDLE,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.POINTER(wintypes.DWORD),
]
ImmGetConversionStatus.restype = wintypes.BOOL

ImmSetConversionStatus = imm32.ImmSetConversionStatus
ImmSetConversionStatus.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD]
ImmSetConversionStatus.restype = wintypes.BOOL

ImmGetDefaultIMEWnd = imm32.ImmGetDefaultIMEWnd
ImmGetDefaultIMEWnd.argtypes = [wintypes.HWND]
ImmGetDefaultIMEWnd.restype = wintypes.HWND

# IMM32 conversion mode flags
IME_CMODE_NATIVE   = 0x0001
IME_CMODE_KATAKANA = 0x0002

WM_IME_CONTROL = 0x0283
IMC_GETCONVERSIONMODE = 0x0001
IMC_SETCONVERSIONMODE = 0x0002
IMC_GETOPENSTATUS = 0x0005
IMC_SETOPENSTATUS = 0x0006

CONV_TRACKED_MASK = IME_CMODE_NATIVE | IME_CMODE_KATAKANA


class Imm32Enforcer:
    def enforce(self, mode: Mode, hwnd: int | None = None) -> bool:
        hwnd = int(hwnd or GetForegroundWindow())
        if not hwnd:
            return False

        ok_ctx = self._enforce_via_context(hwnd, mode)
        ok_wnd = self._enforce_via_ime_window(hwnd, mode)
        return ok_ctx or ok_wnd

    def _enforce_via_context(self, hwnd: int, mode: Mode) -> bool:
        himc = ImmGetContext(wintypes.HWND(hwnd))
        if not himc:
            return False

        try:
            conv = wintypes.DWORD(0)
            sent = wintypes.DWORD(0)
            ImmGetConversionStatus(himc, ctypes.byref(conv), ctypes.byref(sent))

            if mode is Mode.DIRECT:
                return bool(ImmSetOpenStatus(himc, False))

            # ensure IME open
            if not ImmSetOpenStatus(himc, True):
                return False

            if mode is Mode.HIRAGANA:
                new_conv = (conv.value | IME_CMODE_NATIVE) & ~IME_CMODE_KATAKANA
                return bool(ImmSetConversionStatus(himc, new_conv, sent.value))

            if mode is Mode.KATAKANA:
                new_conv = (conv.value | IME_CMODE_NATIVE | IME_CMODE_KATAKANA)
                return bool(ImmSetConversionStatus(himc, new_conv, sent.value))

            return False
        finally:
            ImmReleaseContext(wintypes.HWND(hwnd), himc)

    def _enforce_via_ime_window(self, hwnd: int, mode: Mode) -> bool:
        ime_hwnd = ImmGetDefaultIMEWnd(wintypes.HWND(hwnd))
        if not ime_hwnd:
            return False

        def get_conv() -> int:
            return int(SendMessageW(ime_hwnd, WM_IME_CONTROL, IMC_GETCONVERSIONMODE, NULL_LPARAM))

        def set_conv(value: int) -> bool:
            SendMessageW(ime_hwnd, WM_IME_CONTROL, IMC_SETCONVERSIONMODE, value)
            actual = get_conv()
            return (actual & CONV_TRACKED_MASK) == (value & CONV_TRACKED_MASK)

        def set_open(open_status: int) -> bool:
            SendMessageW(ime_hwnd, WM_IME_CONTROL, IMC_SETOPENSTATUS, open_status)
            actual = int(SendMessageW(ime_hwnd, WM_IME_CONTROL, IMC_GETOPENSTATUS, NULL_LPARAM))
            return actual == open_status

        if mode is Mode.DIRECT:
            return set_open(IME_STATUS_CLOSED)

        if not set_open(IME_STATUS_OPEN):
            return False

        conv = get_conv()
        if mode is Mode.HIRAGANA:
            new_conv = (conv | IME_CMODE_NATIVE) & ~IME_CMODE_KATAKANA
            return set_conv(new_conv)

        if mode is Mode.KATAKANA:
            new_conv = conv | IME_CMODE_NATIVE | IME_CMODE_KATAKANA
            return set_conv(new_conv)

        return False
