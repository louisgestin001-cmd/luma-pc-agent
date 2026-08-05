from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import zipfile

from .db import Database


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(slots=True)
class BackupInfo:
    path: str
    created_at: str
    size_bytes: int
    includes_secrets: bool
    database_ok: bool
    version: str


class BackupError(RuntimeError):
    pass


class BackupManager:
    """Creates inspectable local backups and schedules safe restore on next launch.

    Restoring an open SQLite database is deliberately avoided. A restore request is
    written to disk and applied by LumaCore before opening SQLite on the next launch.
    """

    FORMAT_VERSION = 1

    def __init__(
        self,
        base_dir: str | Path,
        db: Database,
        config_path: str | Path,
        secrets_path: str | Path,
        keep_count: int = 10,
    ):
        self.base_dir = Path(base_dir).resolve()
        self.db = db
        self.config_path = Path(config_path).resolve()
        self.secrets_path = Path(secrets_path).resolve()
        self.backup_dir = self.base_dir / "backups"
        self.pending_path = self.base_dir / "data" / "pending_restore.json"
        self.keep_count = max(1, int(keep_count))

    def create(self, label: str = "manuel", include_secrets: bool = False) -> BackupInfo:
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        safe_label = "".join(ch for ch in label.lower().replace(" ", "-") if ch.isalnum() or ch in "-_")[:28] or "backup"
        output = self.backup_dir / f"luma-{stamp}-{safe_label}.lumabackup"
        with tempfile.TemporaryDirectory(prefix="luma-backup-") as tmp_raw:
            tmp = Path(tmp_raw)
            db_copy = tmp / "memory.sqlite3"
            self.db.backup_to(db_copy)
            ok, detail = self._check_database(db_copy)
            if not ok:
                raise BackupError(f"La copie SQLite n'est pas saine : {detail}")
            metadata = {
                "format": "luma-backup",
                "format_version": self.FORMAT_VERSION,
                "created_at": now_iso(),
                "includes_secrets": bool(include_secrets and self.secrets_path.exists()),
                "database_file": "memory.sqlite3",
                "database_quick_check": detail,
                "config_file": "config.toml" if self.config_path.exists() else None,
            }
            (tmp / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
            if self.config_path.exists():
                shutil.copy2(self.config_path, tmp / "config.toml")
            if include_secrets and self.secrets_path.exists():
                shutil.copy2(self.secrets_path, tmp / "secrets.bin")
            with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=7) as archive:
                for item in sorted(tmp.iterdir()):
                    archive.write(item, item.name)
        self.prune()
        return self.inspect(output)

    def list(self) -> list[BackupInfo]:
        if not self.backup_dir.exists():
            return []
        infos: list[BackupInfo] = []
        for path in sorted(self.backup_dir.glob("*.lumabackup"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                infos.append(self.inspect(path, deep=False))
            except (OSError, BackupError, zipfile.BadZipFile):
                infos.append(BackupInfo(str(path), "inconnue", path.stat().st_size, False, False, "invalide"))
        return infos

    def inspect(self, path: str | Path, deep: bool = True) -> BackupInfo:
        path = Path(path).resolve()
        if not path.exists():
            raise BackupError("Sauvegarde introuvable.")
        try:
            with zipfile.ZipFile(path, "r") as archive:
                names = set(archive.namelist())
                if "metadata.json" not in names or "memory.sqlite3" not in names:
                    raise BackupError("Format de sauvegarde incomplet.")
                metadata = json.loads(archive.read("metadata.json").decode("utf-8"))
                if metadata.get("format") != "luma-backup":
                    raise BackupError("Ce fichier n'est pas une sauvegarde Luma.")
                database_ok = str(metadata.get("database_quick_check", "")).lower() == "ok"
                if deep:
                    with tempfile.TemporaryDirectory(prefix="luma-verify-") as tmp_raw:
                        db_path = Path(tmp_raw) / "memory.sqlite3"
                        with archive.open("memory.sqlite3") as source, db_path.open("wb") as target:
                            shutil.copyfileobj(source, target)
                        database_ok, _ = self._check_database(db_path)
                return BackupInfo(
                    path=str(path),
                    created_at=str(metadata.get("created_at", "inconnue")),
                    size_bytes=path.stat().st_size,
                    includes_secrets=bool(metadata.get("includes_secrets", False)),
                    database_ok=database_ok,
                    version=str(metadata.get("format_version", "?")),
                )
        except (json.JSONDecodeError, UnicodeDecodeError, zipfile.BadZipFile) as exc:
            raise BackupError(f"Sauvegarde illisible : {exc}") from exc

    def schedule_restore(self, path: str | Path) -> BackupInfo:
        info = self.inspect(path, deep=True)
        if not info.database_ok:
            raise BackupError("La base contenue dans cette sauvegarde est corrompue.")
        self.pending_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"backup_path": info.path, "requested_at": now_iso()}
        temp = self.pending_path.with_suffix(".tmp")
        temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, self.pending_path)
        return info

    def prune(self) -> int:
        paths = sorted(self.backup_dir.glob("*.lumabackup"), key=lambda p: p.stat().st_mtime, reverse=True) if self.backup_dir.exists() else []
        removed = 0
        for path in paths[self.keep_count :]:
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
        return removed

    @staticmethod
    def _check_database(path: Path) -> tuple[bool, str]:
        try:
            conn = sqlite3.connect(path)
            row = conn.execute("PRAGMA quick_check").fetchone()
            conn.close()
            detail = str(row[0]) if row else "aucun résultat"
            return detail.lower() == "ok", detail
        except sqlite3.Error as exc:
            return False, str(exc)

    @classmethod
    def apply_pending_restore(cls, base_dir: str | Path, database_path: str | Path) -> str | None:
        base_dir = Path(base_dir).resolve()
        pending = base_dir / "data" / "pending_restore.json"
        if not pending.exists():
            return None
        try:
            request = json.loads(pending.read_text(encoding="utf-8"))
            backup_path = Path(request["backup_path"]).resolve()
            if not backup_path.exists():
                raise BackupError("La sauvegarde demandée n'existe plus.")
            with zipfile.ZipFile(backup_path, "r") as archive, tempfile.TemporaryDirectory(prefix="luma-restore-") as tmp_raw:
                restored = Path(tmp_raw) / "memory.sqlite3"
                with archive.open("memory.sqlite3") as source, restored.open("wb") as target:
                    shutil.copyfileobj(source, target)
                ok, detail = cls._check_database(restored)
                if not ok:
                    raise BackupError(f"Base restaurée invalide : {detail}")
                target = Path(database_path).resolve()
                target.parent.mkdir(parents=True, exist_ok=True)
                rollback = target.with_suffix(target.suffix + ".pre_restore")
                if target.exists():
                    shutil.copy2(target, rollback)
                for suffix in ("-wal", "-shm"):
                    Path(str(target) + suffix).unlink(missing_ok=True)
                os.replace(restored, target)
            pending.unlink(missing_ok=True)
            return f"Mémoire restaurée depuis {backup_path.name}. Une copie pré-restauration a été conservée."
        except Exception as exc:
            failed = pending.with_name("pending_restore.failed.json")
            try:
                payload = {"error": str(exc), "failed_at": now_iso(), "request": pending.read_text(encoding="utf-8", errors="replace")}
                failed.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
                pending.unlink(missing_ok=True)
            except OSError:
                pass
            return f"Échec de restauration : {exc}"
