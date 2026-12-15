"""Local checks for the exact Ledger asset supported by this release."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from .release import LEDGER_BYTES, LEDGER_RECORDS, LEDGER_RELEASE, LEDGER_SHA256


def locate_ledger() -> Path:
    from exergy_ledger.db_cache import (
        PublishedDatabaseError,
        cached_db_path,
        resolve_db_path,
    )

    try:
        candidate = resolve_db_path()
    except PublishedDatabaseError as exc:
        raise ValueError(
            f"{exc} Run 'exergy-lab download-db --force' to re-download "
            f"and verify the pinned {LEDGER_RELEASE} asset."
        ) from exc
    if candidate.is_file() or os.environ.get("EXERGY_LEDGER_DB", "").strip():
        return candidate.resolve()
    return cached_db_path(LEDGER_RELEASE).resolve()


def verify_ledger(path: Path, *, strict: bool, timeout: float = 5) -> dict:
    data = {
        "available": False,
        "verified": False,
        "path": str(path),
        "records": 0,
        "expected_release": LEDGER_RELEASE,
    }
    deadline = time.monotonic() + timeout
    try:
        if not path.exists():
            return {**data, "missing": True, "error": "Run 'exergy-lab download-db'."}
        if not path.is_file():
            raise ValueError("Ledger path is not a regular file.")
        if strict:
            if path.stat().st_size != LEDGER_BYTES:
                raise ValueError(f"SQLite file size disagrees with {LEDGER_RELEASE}.")
            sha = hashlib.sha256()
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Ledger SHA-256 check timed out.")
                    sha.update(chunk)
            data["sha256"] = sha.hexdigest()
            if data["sha256"] != LEDGER_SHA256:
                raise ValueError(f"SQLite SHA-256 disagrees with {LEDGER_RELEASE}.")
        with closing(
            sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=1)
        ) as conn:
            conn.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
            if strict and conn.execute("PRAGMA quick_check(1)").fetchall() != [("ok",)]:
                raise ValueError("SQLite quick_check failed.")
            data["records"] = conn.execute("SELECT COUNT(*) FROM records").fetchone()[0]
        if data["records"] <= 0 or strict and data["records"] != LEDGER_RECORDS:
            raise ValueError("Unexpected number of Ledger records.")
    except (OSError, sqlite3.Error, ValueError) as exc:
        return {
            **data,
            "error": f"{exc} Download the pinned asset or fix EXERGY_LEDGER_DB.",
        }
    return {**data, "available": True, "verified": strict}
