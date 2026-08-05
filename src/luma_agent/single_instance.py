from __future__ import annotations

import socket
import threading
from typing import Callable


class SingleInstance:
    """Small localhost-only IPC channel used to restore the existing GUI."""

    def __init__(self, port: int = 41987):
        self.port = port
        self.sock: socket.socket | None = None
        self.owner = False
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.bind(("127.0.0.1", port))
            sock.listen(2)
            sock.settimeout(0.8)
            self.sock = sock
            self.owner = True
        except OSError:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.8) as peer:
                    peer.sendall(b"SHOW")
            except OSError:
                pass

    def start(self, on_show: Callable[[], None]):
        if not self.owner or self.sock is None:
            return

        def listen():
            while self.sock is not None:
                try:
                    conn, _ = self.sock.accept()
                    with conn:
                        command = conn.recv(32)
                    if command.startswith(b"SHOW"):
                        on_show()
                except socket.timeout:
                    continue
                except OSError:
                    return

        threading.Thread(target=listen, daemon=True).start()

    def close(self):
        sock, self.sock = self.sock, None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
