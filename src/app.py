from PIL import Image
import pystray
from pystray import MenuItem as Item

from util.resources import resource_path
from ime import Mode, DualImeEnforcer
from winhooks.foreground_hook import ForegroundHook


class KanaLockApp:
    def __init__(self, icon_path: str):
        self.icon_path = icon_path
        self.mode: Mode = Mode.HIRAGANA
        self.enforcer = DualImeEnforcer()
        self.hook = ForegroundHook(self.enforce_now)
        self.icon: pystray.Icon | None = None

    def enforce_now(self, hwnd: int | None = None):
        self.enforcer.enforce(self.mode, hwnd=hwnd)

    def set_mode(self, mode: Mode):
        def handler(icon, item):
            self.mode = mode
            self.enforce_now()
            icon.update_menu()
        return handler

    def quit(self, icon, item):
        self.hook.stop()
        icon.stop()

    def _checked(self, mode: Mode):
        return lambda item: self.mode == mode

    def _menu(self):
        return pystray.Menu(
            Item(Mode.DIRECT.value, self.set_mode(Mode.DIRECT), checked=self._checked(Mode.DIRECT)),
            Item(Mode.HIRAGANA.value, self.set_mode(Mode.HIRAGANA), checked=self._checked(Mode.HIRAGANA)),
            Item(Mode.KATAKANA.value, self.set_mode(Mode.KATAKANA), checked=self._checked(Mode.KATAKANA)),
            Item("Enforce now", lambda icon, item: self.enforce_now(None)),
            Item("Exit", self.quit),
        )

    def run(self):
        image = Image.open(self.icon_path)
        self.icon = pystray.Icon("KanaLock", image, "KanaLock", self._menu())

        # start foreground hook
        self.hook.start()

        # enforce once on startup
        self.enforce_now()

        # tray loop
        self.icon.run()


if __name__ == "__main__":
    app = KanaLockApp(icon_path=resource_path("assets/kanalock.ico"))
    app.run()
