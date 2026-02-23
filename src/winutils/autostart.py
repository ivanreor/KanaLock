from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path
from ctypes import wintypes

APP_SHORTCUT_NAME = "KanaLock.lnk"
SHORTCUT_DESCRIPTION = "KanaLock"

COINIT_APARTMENTTHREADED = 0x2
CLSCTX_INPROC_SERVER = 0x1


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    def __init__(self, value: str):
        import uuid

        parsed = uuid.UUID(value)
        bytes_le = parsed.bytes_le
        super().__init__(
            int.from_bytes(bytes_le[0:4], "little"),
            int.from_bytes(bytes_le[4:6], "little"),
            int.from_bytes(bytes_le[6:8], "little"),
            (ctypes.c_ubyte * 8).from_buffer_copy(bytes_le[8:16]),
        )


CLSID_SHELL_LINK = GUID("{00021401-0000-0000-C000-000000000046}")
IID_ISHELL_LINK_W = GUID("{000214F9-0000-0000-C000-000000000046}")
IID_IPERSIST_FILE = GUID("{0000010B-0000-0000-C000-000000000046}")


class IShellLinkW(ctypes.Structure):
    pass


class IPersistFile(ctypes.Structure):
    pass


QueryInterfaceType = ctypes.WINFUNCTYPE(
    wintypes.HRESULT,
    ctypes.POINTER(IShellLinkW),
    ctypes.POINTER(GUID),
    ctypes.POINTER(ctypes.c_void_p),
)
AddRefType = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.POINTER(IShellLinkW))
ReleaseType = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.POINTER(IShellLinkW))
SetDescriptionType = ctypes.WINFUNCTYPE(wintypes.HRESULT, ctypes.POINTER(IShellLinkW), wintypes.LPCWSTR)
SetWorkingDirectoryType = ctypes.WINFUNCTYPE(wintypes.HRESULT, ctypes.POINTER(IShellLinkW), wintypes.LPCWSTR)
SetArgumentsType = ctypes.WINFUNCTYPE(wintypes.HRESULT, ctypes.POINTER(IShellLinkW), wintypes.LPCWSTR)
SetIconLocationType = ctypes.WINFUNCTYPE(
    wintypes.HRESULT, ctypes.POINTER(IShellLinkW), wintypes.LPCWSTR, ctypes.c_int
)
SetPathType = ctypes.WINFUNCTYPE(wintypes.HRESULT, ctypes.POINTER(IShellLinkW), wintypes.LPCWSTR)


class IShellLinkWVtbl(ctypes.Structure):
    _fields_ = [
        ("QueryInterface", QueryInterfaceType),
        ("AddRef", AddRefType),
        ("Release", ReleaseType),
        ("GetPath", ctypes.c_void_p),
        ("GetIDList", ctypes.c_void_p),
        ("SetIDList", ctypes.c_void_p),
        ("GetDescription", ctypes.c_void_p),
        ("SetDescription", SetDescriptionType),
        ("GetWorkingDirectory", ctypes.c_void_p),
        ("SetWorkingDirectory", SetWorkingDirectoryType),
        ("GetArguments", ctypes.c_void_p),
        ("SetArguments", SetArgumentsType),
        ("GetHotkey", ctypes.c_void_p),
        ("SetHotkey", ctypes.c_void_p),
        ("GetShowCmd", ctypes.c_void_p),
        ("SetShowCmd", ctypes.c_void_p),
        ("GetIconLocation", ctypes.c_void_p),
        ("SetIconLocation", SetIconLocationType),
        ("SetRelativePath", ctypes.c_void_p),
        ("Resolve", ctypes.c_void_p),
        ("SetPath", SetPathType),
    ]


IShellLinkW._fields_ = [("lpVtbl", ctypes.POINTER(IShellLinkWVtbl))]


PersistQueryInterfaceType = ctypes.WINFUNCTYPE(
    wintypes.HRESULT,
    ctypes.POINTER(IPersistFile),
    ctypes.POINTER(GUID),
    ctypes.POINTER(ctypes.c_void_p),
)
PersistAddRefType = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.POINTER(IPersistFile))
PersistReleaseType = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.POINTER(IPersistFile))
SaveType = ctypes.WINFUNCTYPE(wintypes.HRESULT, ctypes.POINTER(IPersistFile), wintypes.LPCWSTR, wintypes.BOOL)


class IPersistFileVtbl(ctypes.Structure):
    _fields_ = [
        ("QueryInterface", PersistQueryInterfaceType),
        ("AddRef", PersistAddRefType),
        ("Release", PersistReleaseType),
        ("GetClassID", ctypes.c_void_p),
        ("IsDirty", ctypes.c_void_p),
        ("Load", ctypes.c_void_p),
        ("Save", SaveType),
        ("SaveCompleted", ctypes.c_void_p),
        ("GetCurFile", ctypes.c_void_p),
    ]


IPersistFile._fields_ = [("lpVtbl", ctypes.POINTER(IPersistFileVtbl))]


ole32 = ctypes.OleDLL("ole32")
CoInitialize = ole32.CoInitialize
CoInitialize.argtypes = [ctypes.c_void_p]
CoInitialize.restype = wintypes.HRESULT

CoUninitialize = ole32.CoUninitialize
CoUninitialize.argtypes = []
CoUninitialize.restype = None

CoCreateInstance = ole32.CoCreateInstance
CoCreateInstance.argtypes = [
    ctypes.POINTER(GUID),
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(GUID),
    ctypes.POINTER(ctypes.c_void_p),
]
CoCreateInstance.restype = wintypes.HRESULT


def _check_hresult(hr: int, action: str) -> None:
    if hr < 0:
        raise OSError(f"{action} failed with HRESULT 0x{hr & 0xFFFFFFFF:08X}")


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def get_startup_dir() -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup"


def get_shortcut_path() -> Path:
    return get_startup_dir() / APP_SHORTCUT_NAME


def is_autostart_enabled() -> bool:
    return get_shortcut_path().exists()


def enable_autostart(icon_path: str | None = None) -> None:
    startup_dir = get_startup_dir()
    startup_dir.mkdir(parents=True, exist_ok=True)
    shortcut_path = get_shortcut_path()

    if hasattr(sys, "_MEIPASS"):
        target = str(Path(sys.executable).resolve())
        args = ""
        working_dir = str(Path(sys.executable).resolve().parent)
    else:
        target = str(Path(sys.executable).resolve())
        script_path = str((_project_root() / "src" / "app.py").resolve())
        args = f'"{script_path}"'
        working_dir = str(_project_root().resolve())

    shell_link_ptr = ctypes.POINTER(IShellLinkW)()
    persist_file_ptr = ctypes.POINTER(IPersistFile)()

    hr = CoInitialize(None)
    _check_hresult(hr, "CoInitialize")
    try:
        unknown = ctypes.c_void_p()
        hr = CoCreateInstance(
            ctypes.byref(CLSID_SHELL_LINK),
            None,
            CLSCTX_INPROC_SERVER,
            ctypes.byref(IID_ISHELL_LINK_W),
            ctypes.byref(unknown),
        )
        _check_hresult(hr, "CoCreateInstance(IShellLinkW)")
        shell_link_ptr = ctypes.cast(unknown, ctypes.POINTER(IShellLinkW))

        vtbl = shell_link_ptr.contents.lpVtbl.contents
        _check_hresult(vtbl.SetPath(shell_link_ptr, target), "IShellLinkW.SetPath")
        _check_hresult(vtbl.SetArguments(shell_link_ptr, args), "IShellLinkW.SetArguments")
        _check_hresult(
            vtbl.SetWorkingDirectory(shell_link_ptr, working_dir),
            "IShellLinkW.SetWorkingDirectory",
        )
        _check_hresult(
            vtbl.SetDescription(shell_link_ptr, SHORTCUT_DESCRIPTION),
            "IShellLinkW.SetDescription",
        )
        if icon_path:
            _check_hresult(
                vtbl.SetIconLocation(shell_link_ptr, str(Path(icon_path).resolve()), 0),
                "IShellLinkW.SetIconLocation",
            )

        persist_unknown = ctypes.c_void_p()
        _check_hresult(
            vtbl.QueryInterface(shell_link_ptr, ctypes.byref(IID_IPERSIST_FILE), ctypes.byref(persist_unknown)),
            "IShellLinkW.QueryInterface(IPersistFile)",
        )
        persist_file_ptr = ctypes.cast(persist_unknown, ctypes.POINTER(IPersistFile))

        pvtbl = persist_file_ptr.contents.lpVtbl.contents
        _check_hresult(
            pvtbl.Save(persist_file_ptr, str(shortcut_path), True),
            "IPersistFile.Save",
        )
    finally:
        if persist_file_ptr:
            persist_file_ptr.contents.lpVtbl.contents.Release(persist_file_ptr)
        if shell_link_ptr:
            shell_link_ptr.contents.lpVtbl.contents.Release(shell_link_ptr)
        CoUninitialize()


def disable_autostart() -> None:
    shortcut_path = get_shortcut_path()
    if shortcut_path.exists():
        shortcut_path.unlink()
