from __future__ import annotations

import sys


class Notifier:
    def __init__(self, app_name: str = "Luma", enabled: bool = True):
        self.app_name = app_name
        self.enabled = enabled
        try:
            from plyer import notification  # type: ignore
            self._notification = notification
        except Exception:
            self._notification = None

    def send(self, title: str, message: str):
        print(f"\n[{title}] {message}", file=sys.stdout, flush=True)
        if self.enabled and self._notification is not None:
            try:
                self._notification.notify(title=title, message=message, app_name=self.app_name, timeout=10)
            except Exception:
                pass
