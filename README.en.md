<div align="center">
  <img src="assets/luma.png" width="112" alt="Luma logo">
  <h1>Luma PC Agent</h1>
  <p><strong>A persistent, local-first AI desktop companion with inspectable memory and bounded autonomy.</strong></p>
  <p>Version 0.4.0 · Alpha · Python 3.11+ · Windows 10/11</p>
</div>

> [Documentation française](README.md)

![Luma preview](LUMA_PREVIEW.png)

Luma is a desktop application that can remain active in the background, chat, build durable memories, maintain bounded projects, intervene sparingly, and consolidate memory during explicit “sleep” cycles.

Luma **does not claim to be conscious**. Its state, memories, decisions, permissions, and model calls are local, visible, and correctable.

## Highlights

- durable SQLite memory with search, corrections, and reversible archival;
- bounded autonomous projects with progress, help requests, and daily budgets;
- SomniCore memory consolidation and reversible forgetting;
- proactive interventions that learn only their preferred frequency;
- precise, expiring, single-use permissions;
- temporary private mode;
- verified `.lumabackup` backups and deferred restoration;
- Ollama plus eight cloud providers;
- Windows DPAPI-backed API-key vault;
- complete desktop UI with eight workspaces.

## Quick start on Windows

1. Download the latest archive from **Releases** and extract it completely.
2. Double-click `INSTALLER_LUMA.bat`.
3. Select local Ollama or a cloud provider.
4. Test the connection and save.

Python 3.11 or newer is required. Administrator privileges are not required.

### Developer setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
python -m pip install -e ".[desktop,test]"
python -m pytest -q
luma-gui
```

The desktop experience targets Windows. The core and tests are portable, while Linux and macOS support remain experimental.

## Privacy model

Luma does not capture keystrokes, screenshots, clipboard contents, microphone, camera, or browser history by default. High-risk actions such as purchases, installs, deletions, publishing, sending messages, and input control have no autonomous executor in this release.

Never commit `config.toml`, `data/`, `backups/`, `.lumabackup` files, or `.pre_restore` files. See [`SECURITY.md`](SECURITY.md).

## Development

```bash
python -m compileall -q src
python scripts/check_repository.py
python -m pytest -q
python -m build
```

Read [`CONTRIBUTING.md`](CONTRIBUTING.md), [`ARCHITECTURE.md`](ARCHITECTURE.md), and [`ROADMAP.md`](ROADMAP.md) before opening a large pull request.

## Project status

Luma is **alpha software**. Start with local Ollama, review permissions, and keep backups.

## License

MIT — see [`LICENSE`](LICENSE).
