from __future__ import annotations

import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FORBIDDEN_PARTS = {
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    "build",
    "dist",
    "data",
    "backups",
}
GENERATED_SKIP_PARTS = {
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    "build",
    "dist",
}
FORBIDDEN_NAMES = {
    "config.toml",
    "secrets.bin",
    "credentials.json",
    "secrets.json",
    "secrets.toml",
}
FORBIDDEN_SUFFIXES = {
    ".sqlite",
    ".sqlite3",
    ".db",
    ".lumabackup",
    ".pre_restore",
    ".pem",
    ".key",
}
TEXT_SUFFIXES = {
    ".py",
    ".md",
    ".toml",
    ".txt",
    ".yml",
    ".yaml",
    ".json",
    ".ps1",
    ".bat",
}

# Patterns are split to prevent this checker from flagging its own source.
SECRET_PATTERNS = {
    "OpenAI-like key": re.compile(r"\bsk" + r"-[A-Za-z0-9_-]{20,}\b"),
    "Anthropic key": re.compile(r"\bsk" + r"-ant-[A-Za-z0-9_-]{20,}\b"),
    "GitHub token": re.compile(r"\bgh" + r"[pousr]_[A-Za-z0-9]{20,}\b"),
    "Google API key": re.compile(r"\bAI" + r"za[0-9A-Za-z_-]{30,}\b"),
    "Private key": re.compile(r"BEGIN [A-Z ]*PRIVATE KEY"),
}

REQUIRED_FILES = {
    "README.md",
    "README.en.md",
    "LICENSE",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "CHANGELOG.md",
    "pyproject.toml",
    ".github/workflows/ci.yml",
    ".github/workflows/release.yml",
    "MISE_EN_LIGNE_GITHUB.md",
}


def visible_files() -> list[Path]:
    """Inspect tracked files in Git, or a clean working tree when Git is absent."""
    if (ROOT / ".git").exists():
        result = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
        return [ROOT / item.decode("utf-8") for item in result.stdout.split(b"\0") if item]

    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if any(part in GENERATED_SKIP_PARTS or part.endswith(".egg-info") for part in rel.parts):
            continue
        files.append(path)
    return files


def check_forbidden_paths(files: list[Path]) -> list[str]:
    errors: list[str] = []
    for path in files:
        rel = path.relative_to(ROOT)
        parts = set(rel.parts)
        if parts & FORBIDDEN_PARTS:
            errors.append(f"forbidden directory tracked: {rel}")
        if path.name in FORBIDDEN_NAMES:
            errors.append(f"forbidden local file tracked: {rel}")
        if path.suffix.lower() in FORBIDDEN_SUFFIXES:
            errors.append(f"forbidden private/generated file tracked: {rel}")
        if any(part.endswith(".egg-info") for part in rel.parts):
            errors.append(f"generated egg-info tracked: {rel}")
    return errors


def check_secrets(files: list[Path]) -> list[str]:
    errors: list[str] = []
    for path in files:
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for label, pattern in SECRET_PATTERNS.items():
            match = pattern.search(text)
            if match:
                rel = path.relative_to(ROOT)
                errors.append(f"possible {label} in {rel}:{text[:match.start()].count(chr(10)) + 1}")
    return errors


def check_versions() -> list[str]:
    errors: list[str] = []
    with (ROOT / "pyproject.toml").open("rb") as handle:
        project_version = tomllib.load(handle)["project"]["version"]
    init_text = (ROOT / "src/luma_agent/__init__.py").read_text(encoding="utf-8")
    match = re.search(r'__version__\s*=\s*["\']([^"\']+)', init_text)
    if not match:
        errors.append("src/luma_agent/__init__.py has no __version__")
    elif match.group(1) != project_version:
        errors.append(f"version mismatch: pyproject={project_version}, package={match.group(1)}")
    return errors


def main() -> int:
    errors: list[str] = []
    files = visible_files()
    missing = sorted(name for name in REQUIRED_FILES if not (ROOT / name).exists())
    errors.extend(f"missing required file: {name}" for name in missing)
    errors.extend(check_forbidden_paths(files))
    errors.extend(check_secrets(files))
    errors.extend(check_versions())

    if errors:
        print("Repository check failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print(f"Repository check passed ({len(files)} files inspected).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
