from __future__ import annotations

import os
from pathlib import Path


def load_env_files(explicit_path: str | Path | None = None) -> list[Path]:
    """Load .env files without requiring python-dotenv.

    Existing environment variables win over values from files. The lookup order
    lets the user's current project .env take precedence over local_idp/.env.
    """
    loaded: list[Path] = []
    candidates: list[Path] = []

    if explicit_path:
        candidates.append(Path(explicit_path))

    candidates.extend(_cwd_env_candidates())
    candidates.append(_package_root() / ".env")

    seen: set[Path] = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if _load_env_file(resolved):
            loaded.append(resolved)
    return loaded


def _cwd_env_candidates() -> list[Path]:
    candidates: list[Path] = []
    current = Path.cwd().resolve()
    candidates.append(current / ".env")
    candidates.extend(parent / ".env" for parent in current.parents)
    return candidates


def _package_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _load_env_file(path: Path) -> bool:
    if not path.exists() or not path.is_file():
        return False

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
    return True
