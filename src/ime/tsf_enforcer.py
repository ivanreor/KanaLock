import ctypes
from dataclasses import dataclass
from typing import Optional

import comtypes
import comtypes.client
from comtypes import GUID
from comtypes.automation import VARIANT

from .types import Mode

MSCTF_DLL = "msctf.dll"
TSF_IME_CLOSED = 0
TSF_IME_OPEN = 1

# TSF predefined compartments
GUID_COMPARTMENT_KEYBOARD_OPENCLOSE = GUID("{58273AAD-01BB-4164-95C6-755BA0B5162D}")
GUID_COMPARTMENT_KEYBOARD_INPUTMODE_CONVERSION = GUID("{CCF05DD8-4A87-11D7-A6E2-00065B84435C}")

# TSF ThreadMgr
CLSID_TF_ThreadMgr = GUID("{529A9E6B-6587-4F23-AB9E-9C7D683E3C50}")

# Conversion flags (same bit meanings we use in IMM32)
TF_CONVERSIONMODE_NATIVE   = 0x0001
TF_CONVERSIONMODE_KATAKANA = 0x0002


@dataclass
class _TsfState:
    thread_mgr: object
    client_id: int
    comp_openclose: object
    comp_conversion: object


class TsfEnforcer:
    """
    TSF enforcer via ITfThreadMgr + ITfCompartmentMgr compartments.
    Great for Google Japanese Input and modern apps.
    COM is thread-affine, so we init per thread.
    """

    def __init__(self):
        self._state: Optional[_TsfState] = None
        self._thread_id: Optional[int] = None

    def _ensure_init_for_thread(self) -> bool:
        tid = ctypes.windll.kernel32.GetCurrentThreadId()
        if self._state is not None and self._thread_id == tid:
            return True

        # (Re)initialize COM on this thread
        try:
            comtypes.CoInitialize()
        except Exception:
            return False

        try:
            # Load MSCTF interfaces from msctf.dll
            comtypes.client.GetModule(MSCTF_DLL)
            from comtypes.gen import MSCTF  # type: ignore

            thread_mgr = comtypes.client.CreateObject(
                CLSID_TF_ThreadMgr,
                interface=MSCTF.ITfThreadMgr
            )

            client_id = MSCTF.TfClientId()
            thread_mgr.Activate(ctypes.byref(client_id))

            comp_mgr = thread_mgr.QueryInterface(MSCTF.ITfCompartmentMgr)
            comp_openclose = comp_mgr.GetCompartment(GUID_COMPARTMENT_KEYBOARD_OPENCLOSE)
            comp_conversion = comp_mgr.GetCompartment(GUID_COMPARTMENT_KEYBOARD_INPUTMODE_CONVERSION)

            self._state = _TsfState(
                thread_mgr=thread_mgr,
                client_id=int(client_id.value),
                comp_openclose=comp_openclose,
                comp_conversion=comp_conversion,
            )
            self._thread_id = tid
            return True
        except Exception:
            self._state = None
            self._thread_id = None
            return False

    def enforce(self, mode: Mode) -> bool:
        if not self._ensure_init_for_thread() or self._state is None:
            return False

        st = self._state
        try:
            if mode is Mode.DIRECT:
                st.comp_openclose.SetValue(st.client_id, VARIANT(TSF_IME_CLOSED))
                return True

            st.comp_openclose.SetValue(st.client_id, VARIANT(TSF_IME_OPEN))

            if mode is Mode.HIRAGANA:
                st.comp_conversion.SetValue(st.client_id, VARIANT(TF_CONVERSIONMODE_NATIVE))
                return True

            if mode is Mode.KATAKANA:
                st.comp_conversion.SetValue(
                    st.client_id,
                    VARIANT(TF_CONVERSIONMODE_NATIVE | TF_CONVERSIONMODE_KATAKANA)
                )
                return True

            return False
        except Exception:
            return False
