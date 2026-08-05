from __future__ import annotations

import argparse
from pathlib import Path
import platform
import sqlite3
import sys

from .config import load_config
from .llm import LLMError, build_llm
from .secrets import SecretStore


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--online", action="store_true", help="teste réellement le fournisseur configuré")
    args = parser.parse_args()
    cfg = load_config("config.toml")
    secrets = SecretStore("data/secrets.bin")
    print(f"Python: {sys.version.split()[0]} | OS: {platform.platform()}")
    print(f"Configuration: {'OK' if Path('config.toml').exists() else 'absente (valeurs par défaut)'}")
    print(f"Base mémoire: {cfg.memory.database_path}")
    try:
        database_path = Path(cfg.memory.database_path)
        database_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(database_path)
        detail = conn.execute("PRAGMA quick_check").fetchone()[0]
        try:
            pending_permissions = conn.execute("SELECT COUNT(*) FROM action_requests WHERE status='pending'").fetchone()[0]
        except sqlite3.Error:
            pending_permissions = 0
        conn.close()
        print(f"SQLite: {'OK' if str(detail).lower() == 'ok' else 'ERREUR'} — {detail}")
        print(f"Permissions en attente: {pending_permissions}")
    except Exception as exc:
        print(f"SQLite: ERREUR — {exc}")
    backup_dir = Path("backups")
    print(f"Sauvegardes locales: {len(list(backup_dir.glob('*.lumabackup'))) if backup_dir.exists() else 0}")
    print(f"Restauration planifiée: {'oui' if Path('data/pending_restore.json').exists() else 'non'}")
    router = build_llm(cfg.llm, secrets)
    print("Fournisseurs utilisables: " + ", ".join(router.available_names()))
    print("Clés détectées: " + (", ".join(secrets.configured_providers()) or "aucune"))
    if args.online:
        target = cfg.llm.provider if cfg.llm.provider != "auto" else next((x for x in router.available_names() if x != "heuristic"), "heuristic")
        try:
            result = router.test_provider(target)
            print(f"Test réseau: OK — {result.provider}/{result.model}, {result.latency_ms} ms")
        except LLMError as exc:
            print(f"Test réseau: ÉCHEC — {exc}")
            raise SystemExit(2)


if __name__ == "__main__":
    main()
