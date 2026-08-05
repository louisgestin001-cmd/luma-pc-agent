from __future__ import annotations

from importlib.resources import files
from pathlib import Path


def asset_path(name: str, base_dir: str | Path | None = None) -> Path:
    """Return a usable asset path for source checkouts and installed wheels."""
    if base_dir is not None:
        candidate = Path(base_dir).resolve() / "assets" / name
        if candidate.exists():
            return candidate
    return Path(str(files("luma_agent").joinpath("assets", name)))
