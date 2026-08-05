from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import ctypes
import os
import platform
import re
import subprocess
import time

from .config import PrivacyConfig


@dataclass(slots=True)
class Observation:
    kind: str
    payload: str
    source: str = "system"
    importance: float = 0.15


class ActivityObserver:
    """Permission-based activity observer.

    It collects window titles and selected-folder changes only. It never records
    keystrokes, screenshots, clipboard data, microphone, camera, or browser history.
    """

    TEXT_EXTENSIONS = {".py", ".md", ".txt", ".json", ".toml", ".yaml", ".yml", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".rs", ".go", ".java", ".cpp", ".c", ".h"}
    SENSITIVE_NAMES = {".env", "secrets.json", "secrets.toml", "credentials.json", "id_rsa", "id_ed25519"}

    def __init__(self, cfg: PrivacyConfig):
        self.cfg = cfg
        self.last_window = ""
        self.last_window_started = time.monotonic()
        self.file_state: dict[str, tuple[float, int]] = {}
        self.last_file_scan = 0.0

    def _windows_active_title(self) -> str:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value.strip()

    def _linux_active_title(self) -> str:
        try:
            return subprocess.check_output(
                ["xdotool", "getactivewindow", "getwindowname"],
                text=True, timeout=1, stderr=subprocess.DEVNULL,
            ).strip()
        except Exception:
            return ""

    def _mac_active_title(self) -> str:
        script = 'tell application "System Events" to get name of first application process whose frontmost is true'
        try:
            return subprocess.check_output(["osascript", "-e", script], text=True, timeout=1).strip()
        except Exception:
            return ""

    def active_window(self) -> str:
        system = platform.system()
        try:
            if system == "Windows":
                return self._windows_active_title()
            if system == "Linux":
                return self._linux_active_title()
            if system == "Darwin":
                return self._mac_active_title()
        except Exception:
            pass
        return ""

    def idle_seconds(self) -> float | None:
        if platform.system() == "Windows":
            class LASTINPUTINFO(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
            lii = LASTINPUTINFO()
            lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
            if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
                millis = ctypes.windll.kernel32.GetTickCount() - lii.dwTime
                return max(0.0, millis / 1000.0)
        return None

    def _sensitive_window(self, title: str) -> bool:
        lowered = title.lower()
        return any(word.lower() in lowered for word in self.cfg.ignored_window_words)

    @staticmethod
    def _redact(text: str) -> str:
        patterns = [
            r"(?i)(api[_-]?key|password|passwd|token|secret)\s*[:=]\s*[^\s,;]+",
            r"\bsk-[A-Za-z0-9_-]{12,}\b",
            r"\bAIza[A-Za-z0-9_-]{20,}\b",
        ]
        for pattern in patterns:
            text = re.sub(pattern, r"\1=[MASQUÉ]" if "(" in pattern else "[CLÉ MASQUÉE]", text)
        return text

    def _safe_excerpt(self, item: Path) -> str:
        if not self.cfg.read_file_contents:
            return ""
        if item.name.lower() in self.SENSITIVE_NAMES or item.suffix.lower() not in self.TEXT_EXTENSIONS:
            return ""
        try:
            if item.stat().st_size > 1_000_000:
                return ""
            content = item.read_text(encoding="utf-8", errors="replace")[: self.cfg.max_content_chars]
            return self._redact(content).strip()
        except OSError:
            return ""

    def _iter_files(self, root: Path):
        count = 0
        ignored = {name.lower() for name in self.cfg.ignored_directories}
        for current, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d.lower() not in ignored]
            for name in files:
                if count >= self.cfg.max_watched_files:
                    return
                count += 1
                yield Path(current) / name

    def _scan_files(self) -> list[Observation]:
        current_time = time.monotonic()
        if current_time - self.last_file_scan < max(5, self.cfg.file_scan_interval_seconds):
            return []
        self.last_file_scan = current_time
        events: list[Observation] = []
        for root in self.cfg.watch_directories:
            path = Path(os.path.expanduser(root))
            if not path.exists() or not path.is_dir():
                continue
            for item in self._iter_files(path):
                try:
                    stat = item.stat()
                except OSError:
                    continue
                key = str(item.resolve())
                state = (stat.st_mtime, stat.st_size)
                previous = self.file_state.get(key)
                self.file_state[key] = state
                if previous is None or state == previous:
                    continue
                relative = str(item.relative_to(path))
                excerpt = self._safe_excerpt(item)
                payload = f"Fichier modifié dans {path.name}: {relative}"
                if excerpt:
                    payload += f"\nExtrait autorisé:\n{excerpt}"
                importance = 0.38 if excerpt else 0.24
                events.append(Observation("file_changed", payload, "filesystem", importance))
                if len(events) >= 25:
                    return events
        return events

    def _window_events(self) -> list[Observation]:
        title = self.active_window()
        if not title or self._sensitive_window(title) or title == self.last_window:
            return []
        now = time.monotonic()
        events: list[Observation] = []
        if self.last_window:
            duration = max(0, int(now - self.last_window_started))
            if duration >= 20:
                minutes = round(duration / 60, 1)
                importance = min(0.36, 0.12 + duration / 7200)
                events.append(Observation("focus_session", f"Activité pendant {minutes} min: {self.last_window}", "desktop", importance))
        self.last_window = title
        self.last_window_started = now
        events.append(Observation("active_window", f"Fenêtre active: {title}", "desktop", 0.08))
        return events

    def collect(self) -> list[Observation]:
        if self.cfg.paused:
            return []
        out: list[Observation] = []
        if self.cfg.observe_active_window:
            out.extend(self._window_events())
        out.extend(self._scan_files())
        return out
