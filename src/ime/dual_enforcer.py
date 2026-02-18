from .types import Mode
from .tsf_enforcer import TsfEnforcer
from .imm32_enforcer import Imm32Enforcer

class DualImeEnforcer:
    """
    Try TSF first (best for Google IME / modern apps),
    then IMM32 (legacy / compatibility).
    """

    def __init__(self):
        self._tsf = TsfEnforcer()
        self._imm = Imm32Enforcer()

    def enforce(self, mode: Mode) -> bool:
        ok_tsf = self._tsf.enforce(mode)
        ok_imm = self._imm.enforce(mode)
        return ok_tsf or ok_imm
