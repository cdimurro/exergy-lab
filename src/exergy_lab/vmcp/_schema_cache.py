"""Version-keyed disk cache for domain MCP tool schemas (<2 ms vMCP startup)."""

from __future__ import annotations

import json
import os
from importlib import metadata
from pathlib import Path
from typing import Any

_CACHE_VERSION = "v2"


def _cache_dir() -> Path:
    base = os.environ.get("EXERGY_LAB_CACHE_DIR")
    if base:
        return Path(base)
    return Path.home() / ".cache" / "exergy-lab" / "vmcp-schemas"


def _package_version(server_key: str) -> str:
    try:
        return metadata.version(server_key)
    except metadata.PackageNotFoundError:
        return "dev"


def load_cached_schemas(server_key: str) -> list[dict[str, Any]] | None:
    """Load cached normalized tool specs for ``server_key`` if version matches."""
    if os.environ.get("EXERGY_LAB_NO_SCHEMA_CACHE") == "1":
        return None
    ver = _package_version(server_key)
    path = _cache_dir() / f"{server_key}-{ver}-{_CACHE_VERSION}.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if (
            isinstance(data, list)
            and data
            and all(isinstance(x, dict) and "name" in x for x in data)
        ):
            return data
    except Exception:
        return None
    return None


def save_cached_schemas(server_key: str, tools: list[dict[str, Any]]) -> None:
    """Persist normalized tool specs for ``server_key`` atomically."""
    if os.environ.get("EXERGY_LAB_NO_SCHEMA_CACHE") == "1":
        return
    ver = _package_version(server_key)
    try:
        cdir = _cache_dir()
        cdir.mkdir(parents=True, exist_ok=True)
        path = cdir / f"{server_key}-{ver}-{_CACHE_VERSION}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(tools, separators=(",", ":")), encoding="utf-8")
        tmp.replace(path)
    except Exception:
        # Cache write errors must never break MCP serving.
        return
