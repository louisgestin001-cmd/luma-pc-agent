from __future__ import annotations

import threading
from typing import Callable


class TrayController:
    """Optional system tray support. Luma remains fully usable without pystray/Pillow."""

    def __init__(self, name: str, show: Callable[[], None], sleep_now: Callable[[], None], pause: Callable[[], None], quit_app: Callable[[], None]):
        self.name = name
        self.show_callback = show
        self.sleep_callback = sleep_now
        self.pause_callback = pause
        self.quit_callback = quit_app
        self.icon = None
        self.available = False
        self._thread: threading.Thread | None = None

    def start(self) -> bool:
        try:
            import pystray
            from PIL import Image, ImageDraw
        except ImportError:
            return False

        image = Image.new("RGBA", (64, 64), (13, 20, 38, 255))
        draw = ImageDraw.Draw(image)
        draw.ellipse((8, 8, 56, 56), fill=(124, 108, 255, 255))
        draw.ellipse((24, 16, 50, 44), fill=(13, 20, 38, 255))
        draw.ellipse((18, 21, 23, 26), fill=(244, 247, 255, 255))

        def call(callback):
            def wrapped(_icon=None, _item=None):
                callback()
            return wrapped

        menu = pystray.Menu(
            pystray.MenuItem("Ouvrir Luma", call(self.show_callback), default=True),
            pystray.MenuItem("Dormir maintenant", call(self.sleep_callback)),
            pystray.MenuItem("Pause / reprise observation", call(self.pause_callback)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quitter Luma", call(self.quit_callback)),
        )
        self.icon = pystray.Icon("luma_pc_agent", image, self.name, menu)
        self._thread = threading.Thread(target=self.icon.run, daemon=True)
        self._thread.start()
        self.available = True
        return True

    def stop(self):
        if self.icon is not None:
            try:
                self.icon.stop()
            except Exception:
                pass
        self.icon = None
        self.available = False
