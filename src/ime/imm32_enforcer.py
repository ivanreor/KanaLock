import ctypes
from ctypes import wintypes
from .types import Mode

user32 = ctypes.WinDLL("user32", use_last_error=True)
imm32  = ctypes.WinDLL("imm32", use_last_error=True)

GetForegroundWindow = user32.GetForegroundWindow
GetForegroundWindow.restype = wintypes.HWND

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

# IMM32 conversion mode flags
IME_CMODE_NATIVE   = 0x0001
IME_CMODE_KATAKANA = 0x0002


class Imm32Enforcer:
    def enforce(self, mode: Mode) -> bool:
        hwnd = GetForegroundWindow()
        if not hwnd:
            return False

        himc = ImmGetContext(hwnd)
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
            ImmReleaseContext(hwnd, himc)
