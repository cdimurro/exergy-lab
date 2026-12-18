"""Thread-safe JSONL audit logger for Exergy Lab vMCP tool invocations."""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _sha256_json(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode(
        "utf-8"
    )
    return hashlib.sha256(raw).hexdigest()


class VmcpAuditLogger:
    """Append-only JSONL audit trail recording every vMCP tool call."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def record(
        self,
        *,
        profile: str,
        tool: str,
        target: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
        duration_ms: float,
    ) -> dict[str, Any]:
        entry = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "profile": profile,
            "tool": tool,
            "target": target,
            "ok": not bool(result.get("isError", False)),
            "duration_ms": round(duration_ms, 3),
            "args_sha256": _sha256_json(arguments),
            "result_sha256": _sha256_json(result),
        }
        if result.get("isError"):
            sc = result.get("structuredContent")
            if isinstance(sc, dict) and sc.get("error"):
                entry["error"] = str(sc["error"])[:300]
        line = json.dumps(entry, separators=(",", ":")) + "\n"
        with self._lock:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(line)
        return entry
