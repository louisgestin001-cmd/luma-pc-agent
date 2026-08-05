from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import platform


ENV_NAMES = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "groq": "GROQ_API_KEY",
    "mistral": "MISTRAL_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "custom": "CUSTOM_LLM_API_KEY",
}


class SecretStoreError(RuntimeError):
    pass


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _bytes_to_blob(data: bytes):
    buffer = ctypes.create_string_buffer(data)
    blob = _DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))
    return blob, buffer


def _windows_crypto():
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    blob_ptr = ctypes.POINTER(_DATA_BLOB)
    crypt32.CryptProtectData.argtypes = [blob_ptr, wintypes.LPCWSTR, blob_ptr, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, blob_ptr]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    crypt32.CryptUnprotectData.argtypes = [blob_ptr, ctypes.c_void_p, blob_ptr, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, blob_ptr]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    return crypt32, kernel32


def _dpapi_encrypt(data: bytes) -> bytes:
    in_blob, _buffer = _bytes_to_blob(data)
    out_blob = _DATA_BLOB()
    crypt32, kernel32 = _windows_crypto()
    # CRYPTPROTECT_UI_FORBIDDEN keeps background configuration non-interactive.
    if not crypt32.CryptProtectData(ctypes.byref(in_blob), "Luma secrets", None, None, None, 0x1, ctypes.byref(out_blob)):
        raise SecretStoreError("Windows n'a pas pu chiffrer les clés API.")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _dpapi_decrypt(data: bytes) -> bytes:
    in_blob, _buffer = _bytes_to_blob(data)
    out_blob = _DATA_BLOB()
    crypt32, kernel32 = _windows_crypto()
    if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0x1, ctypes.byref(out_blob)):
        raise SecretStoreError("Windows n'a pas pu déchiffrer les clés API.")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


class SecretStore:
    """Environment variables first; local store second.

    On Windows the local file is encrypted with DPAPI and can only be decrypted by
    the same Windows user. On other systems it is permission-restricted (0600).
    """

    def __init__(self, path: str | Path = "data/secrets.bin"):
        self.path = Path(path)

    def load_local(self) -> dict[str, str]:
        if not self.path.exists():
            return {}
        raw = self.path.read_bytes()
        try:
            if platform.system() == "Windows":
                raw = _dpapi_decrypt(base64.b64decode(raw))
            return json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise SecretStoreError(f"Impossible de lire {self.path}: {exc}") from exc

    def save_local(self, secrets: dict[str, str]) -> None:
        clean = {str(k): str(v).strip() for k, v in secrets.items() if str(v).strip()}
        raw = json.dumps(clean, ensure_ascii=False).encode("utf-8")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if platform.system() == "Windows":
            raw = base64.b64encode(_dpapi_encrypt(raw))
        self.path.write_bytes(raw)
        if platform.system() != "Windows":
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass

    def get(self, provider: str, custom_env: str | None = None) -> str:
        env_name = custom_env or ENV_NAMES.get(provider, "")
        if env_name and os.getenv(env_name):
            return os.environ[env_name].strip()
        return self.load_local().get(provider, "").strip()

    def set(self, provider: str, value: str) -> None:
        data = self.load_local()
        value = value.strip()
        if value:
            data[provider] = value
        else:
            data.pop(provider, None)
        self.save_local(data)

    def configured_providers(self) -> list[str]:
        local = self.load_local()
        names = []
        for provider, env in ENV_NAMES.items():
            if os.getenv(env) or local.get(provider):
                names.append(provider)
        return names

    def masked(self, provider: str, custom_env: str | None = None) -> str:
        value = self.get(provider, custom_env)
        if not value:
            return "non configurée"
        if len(value) < 9:
            return "••••••••"
        return value[:4] + "…" + value[-4:]
