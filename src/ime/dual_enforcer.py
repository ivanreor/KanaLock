from .types import Mode
from .imm32_enforcer import Imm32Enforcer

try:
    from .tsf_enforcer import TsfEnforcer
except ModuleNotFoundError:
    TsfEnforcer = None  # type: ignore[assignment]


class DualImeEnforcer:
    """
    Try TSF first (best for Google IME / modern apps),
    then IMM32 (legacy / compatibility).
    """

    def __init__(self):
        self._tsf = TsfEnforcer() if TsfEnforcer is not None else None
        self._imm = Imm32Enforcer()

    def enforce(self, mode: Mode, hwnd: int | None = None) -> bool:
        ok_tsf = self._tsf.enforce(mode) if self._tsf is not None else False
        ok_imm = self._imm.enforce(mode, hwnd=hwnd)
        return ok_tsf or ok_imm
