"""Thread-safe SQLite WAL persistence for Exergy Lab Executable Experience Memory."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..release import __version__

_MAX_EPISODES = 20_000

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS episodes (
    id            TEXT PRIMARY KEY,
    ts_utc        TEXT NOT NULL,
    session_id    TEXT NOT NULL,
    pkg_version   TEXT NOT NULL,
    tool_id       TEXT NOT NULL,
    context_key   TEXT NOT NULL,
    context_json  TEXT NOT NULL,
    args_json     TEXT NOT NULL,
    ok            INTEGER NOT NULL,
    error_class   TEXT,
    error_excerpt TEXT,
    return_score  REAL NOT NULL,
    recovery_of   TEXT
);
CREATE INDEX IF NOT EXISTS idx_episodes_tool_ctx
    ON episodes(tool_id, context_key, ts_utc DESC);
CREATE INDEX IF NOT EXISTS idx_episodes_ts
    ON episodes(ts_utc DESC);

CREATE TABLE IF NOT EXISTS constraints (
    id                     TEXT PRIMARY KEY,
    scope                  TEXT NOT NULL,
    tool_id                TEXT NOT NULL,
    context_key            TEXT NOT NULL,
    predicate_json         TEXT NOT NULL,
    enforcement            TEXT NOT NULL,
    status                 TEXT NOT NULL,
    reason                 TEXT NOT NULL,
    verified_fix_json      TEXT,
    fail_count             INTEGER NOT NULL DEFAULT 1,
    override_success_count INTEGER NOT NULL DEFAULT 0,
    hits                   INTEGER NOT NULL DEFAULT 0,
    pkg_version            TEXT NOT NULL,
    updated_utc            TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_constraints_lookup
    ON constraints(tool_id, status);

CREATE TABLE IF NOT EXISTS transfer_weights (
    src_bucket            TEXT NOT NULL,
    dst_tool_or_pipeline  TEXT NOT NULL,
    weight                REAL NOT NULL,
    n_obs                 INTEGER NOT NULL,
    recipe_json           TEXT,
    updated_utc           TEXT NOT NULL,
    PRIMARY KEY (src_bucket, dst_tool_or_pipeline)
);
CREATE INDEX IF NOT EXISTS idx_transfer_bucket
    ON transfer_weights(src_bucket);

CREATE TABLE IF NOT EXISTS lessons (
    id           TEXT PRIMARY KEY,
    scope        TEXT NOT NULL,
    trigger_json TEXT NOT NULL,
    enforcement  TEXT NOT NULL,
    rule_text    TEXT NOT NULL,
    source       TEXT NOT NULL,
    hits         INTEGER NOT NULL DEFAULT 0,
    active       INTEGER NOT NULL DEFAULT 1,
    created_utc  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_lessons_active
    ON lessons(active);
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def default_memory_db_path() -> Path:
    """Resolve the default global memory SQLite path."""
    override = os.environ.get("EXERGY_LAB_MEMORY_DB", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".exergy-lab" / "memory.db"


def discover_project_memory_db(project_dir: str | Path | None = None) -> Path | None:
    """Return an existing project-scoped .exergy-lab/memory.db if present."""
    root = Path(project_dir) if project_dir is not None else Path.cwd()
    candidate = root / ".exergy-lab" / "memory.db"
    return candidate if candidate.is_file() else None


class MemoryStore:
    """Single SQLite WAL store backing episodes, constraints, transfer weights, and lessons."""

    def __init__(
        self,
        db_path: str | Path,
        *,
        scope: str = "global",
        pkg_version: str = __version__,
    ) -> None:
        self.db_path = str(db_path)
        self.scope = scope
        self.pkg_version = pkg_version
        self._lock = threading.RLock()
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            if self.db_path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL;")
                self._conn.execute("PRAGMA synchronous=NORMAL;")
            self._conn.execute("PRAGMA busy_timeout=3000;")
            self._conn.executescript(_SCHEMA_SQL)
            self._downgrade_stale_version_constraints()
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _downgrade_stale_version_constraints(self) -> None:
        """Downgrade active constraints from older exergy-lab versions to probation."""
        self._conn.execute(
            """
            UPDATE constraints
               SET status = 'probation', updated_utc = ?
             WHERE status = 'active' AND pkg_version != ?
            """,
            (_utc_now(), self.pkg_version),
        )

    def record_episode(
        self,
        *,
        session_id: str,
        tool_id: str,
        context_key: str,
        context: dict[str, Any],
        args: dict[str, Any],
        ok: bool,
        error_class: str | None = None,
        error_excerpt: str | None = None,
        return_score: float | None = None,
        recovery_of: str | None = None,
    ) -> str:
        eid = _new_id("ep")
        score = return_score if return_score is not None else (1.0 if ok else -1.0)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO episodes (
                    id, ts_utc, session_id, pkg_version, tool_id, context_key,
                    context_json, args_json, ok, error_class, error_excerpt,
                    return_score, recovery_of
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    eid,
                    _utc_now(),
                    session_id,
                    self.pkg_version,
                    tool_id,
                    context_key,
                    json.dumps(context, sort_keys=True, separators=(",", ":")),
                    json.dumps(args, sort_keys=True, separators=(",", ":")),
                    1 if ok else 0,
                    error_class,
                    (error_excerpt or "")[:300] if error_excerpt else None,
                    float(score),
                    recovery_of,
                ),
            )
            # Ring-buffer trim when episode count grows past cap.
            cnt = int(self._conn.execute("SELECT COUNT(*) FROM episodes").fetchone()[0])
            if cnt > _MAX_EPISODES + 500:
                self._conn.execute(
                    """
                    DELETE FROM episodes
                     WHERE id IN (
                        SELECT id FROM episodes ORDER BY ts_utc ASC LIMIT ?
                     )
                    """,
                    (cnt - _MAX_EPISODES,),
                )
            self._conn.commit()
        return eid

    def upsert_constraint(
        self,
        *,
        tool_id: str,
        context_key: str,
        predicate: dict[str, Any],
        reason: str,
        enforcement: str = "block",
        verified_fix: dict[str, Any] | None = None,
        promote_active: bool = False,
        increment_fail: bool = True,
        scope: str | None = None,
    ) -> dict[str, Any]:
        pred_str = json.dumps(predicate, sort_keys=True, separators=(",", ":"))
        fix_str = (
            json.dumps(verified_fix, sort_keys=True, separators=(",", ":"))
            if verified_fix is not None
            else None
        )
        now = _utc_now()
        use_scope = scope or self.scope
        with self._lock:
            row = self._conn.execute(
                """
                SELECT * FROM constraints
                 WHERE tool_id = ? AND context_key = ? AND predicate_json = ?
                """,
                (tool_id, context_key, pred_str),
            ).fetchone()
            if row is not None:
                cid = str(row["id"])
                new_fails = int(row["fail_count"]) + (1 if increment_fail else 0)
                cur_status = str(row["status"])
                if cur_status == "retired" and not promote_active:
                    new_status = "probation"
                elif promote_active or new_fails >= 2:
                    new_status = "active"
                else:
                    new_status = cur_status
                merged_fix = (
                    fix_str if fix_str is not None else row["verified_fix_json"]
                )
                self._conn.execute(
                    """
                    UPDATE constraints
                       SET fail_count = ?, status = ?, reason = ?,
                           verified_fix_json = ?, enforcement = ?,
                           pkg_version = ?, updated_utc = ?
                     WHERE id = ?
                    """,
                    (
                        new_fails,
                        new_status,
                        reason[:400],
                        merged_fix,
                        enforcement,
                        self.pkg_version,
                        now,
                        cid,
                    ),
                )
                self._conn.commit()
                return self._constraint_to_dict(
                    self._conn.execute(
                        "SELECT * FROM constraints WHERE id = ?", (cid,)
                    ).fetchone()
                )

            cid = _new_id("mem_c")
            status = "active" if promote_active else "probation"
            self._conn.execute(
                """
                INSERT INTO constraints (
                    id, scope, tool_id, context_key, predicate_json, enforcement,
                    status, reason, verified_fix_json, fail_count,
                    override_success_count, hits, pkg_version, updated_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, 0, ?, ?)
                """,
                (
                    cid,
                    use_scope,
                    tool_id,
                    context_key,
                    pred_str,
                    enforcement,
                    status,
                    reason[:400],
                    fix_str,
                    self.pkg_version,
                    now,
                ),
            )
            self._conn.commit()
            return self._constraint_to_dict(
                self._conn.execute(
                    "SELECT * FROM constraints WHERE id = ?", (cid,)
                ).fetchone()
            )

    def list_constraints(
        self,
        *,
        tool_id: str | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if tool_id is not None:
            clauses.append("(tool_id = ? OR tool_id = '*')")
            params.append(tool_id)
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM constraints {where} ORDER BY updated_utc DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [self._constraint_to_dict(r) for r in rows]

    def record_constraint_hit(self, constraint_id: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE constraints SET hits = hits + 1, updated_utc = ? WHERE id = ?",
                (_utc_now(), constraint_id),
            )
            self._conn.commit()

    def record_override_success(self, constraint_id: str) -> dict[str, Any] | None:
        """Self-heal a constraint after a defeasible override succeeded."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM constraints WHERE id = ?", (constraint_id,)
            ).fetchone()
            if row is None:
                return None
            new_ov = int(row["override_success_count"]) + 1
            cur_status = str(row["status"])
            if cur_status == "active":
                new_status = "probation"
            else:
                new_status = "retired"
            if new_ov >= 2:
                new_status = "retired"
            self._conn.execute(
                """
                UPDATE constraints
                   SET override_success_count = ?, status = ?, updated_utc = ?
                 WHERE id = ?
                """,
                (new_ov, new_status, _utc_now(), constraint_id),
            )
            self._conn.commit()
            return self._constraint_to_dict(
                self._conn.execute(
                    "SELECT * FROM constraints WHERE id = ?", (constraint_id,)
                ).fetchone()
            )

    def update_transfer_weight(
        self,
        *,
        src_bucket: str,
        dst_tool_or_pipeline: str,
        outcome: float,
        recipe: dict[str, Any] | None = None,
        alpha: float = 0.25,
    ) -> None:
        now = _utc_now()
        recipe_str = (
            json.dumps(recipe, sort_keys=True, separators=(",", ":"))
            if recipe is not None
            else None
        )
        clamped = max(0.0, min(1.0, float(outcome)))
        with self._lock:
            row = self._conn.execute(
                """
                SELECT weight, n_obs, recipe_json FROM transfer_weights
                 WHERE src_bucket = ? AND dst_tool_or_pipeline = ?
                """,
                (src_bucket, dst_tool_or_pipeline),
            ).fetchone()
            if row is None:
                self._conn.execute(
                    """
                    INSERT INTO transfer_weights (
                        src_bucket, dst_tool_or_pipeline, weight, n_obs, recipe_json, updated_utc
                    ) VALUES (?, ?, ?, 1, ?, ?)
                    """,
                    (src_bucket, dst_tool_or_pipeline, clamped, recipe_str, now),
                )
            else:
                n_obs = int(row["n_obs"]) + 1
                eff_alpha = max(alpha, 1.0 / n_obs)
                new_w = (1.0 - eff_alpha) * float(row["weight"]) + eff_alpha * clamped
                merged_recipe = (
                    recipe_str if recipe_str is not None else row["recipe_json"]
                )
                self._conn.execute(
                    """
                    UPDATE transfer_weights
                       SET weight = ?, n_obs = ?, recipe_json = ?, updated_utc = ?
                     WHERE src_bucket = ? AND dst_tool_or_pipeline = ?
                    """,
                    (
                        new_w,
                        n_obs,
                        merged_recipe,
                        now,
                        src_bucket,
                        dst_tool_or_pipeline,
                    ),
                )
            self._conn.commit()

    def query_transfer_weights(self, buckets: list[str]) -> list[dict[str, Any]]:
        if not buckets:
            return []
        placeholders = ",".join("?" for _ in buckets)
        sql = f"""
            SELECT * FROM transfer_weights
             WHERE src_bucket IN ({placeholders})
             ORDER BY weight DESC, n_obs DESC
        """
        with self._lock:
            rows = self._conn.execute(sql, buckets).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            out.append(
                {
                    "src_bucket": str(r["src_bucket"]),
                    "dst_tool_or_pipeline": str(r["dst_tool_or_pipeline"]),
                    "weight": float(r["weight"]),
                    "n_obs": int(r["n_obs"]),
                    "recipe": json.loads(r["recipe_json"])
                    if r["recipe_json"]
                    else None,
                    "updated_utc": str(r["updated_utc"]),
                }
            )
        return out

    def add_lesson(
        self,
        *,
        rule_text: str,
        trigger: dict[str, Any],
        enforcement: str = "warn",
        scope: str | None = None,
        source: str = "user_cli",
    ) -> dict[str, Any]:
        if enforcement not in {"block", "warn", "hint"}:
            raise ValueError("enforcement must be 'block', 'warn', or 'hint'.")
        lid = _new_id("mem_l")
        now = _utc_now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO lessons (
                    id, scope, trigger_json, enforcement, rule_text, source, hits, active, created_utc
                ) VALUES (?, ?, ?, ?, ?, ?, 0, 1, ?)
                """,
                (
                    lid,
                    scope or self.scope,
                    json.dumps(trigger, sort_keys=True, separators=(",", ":")),
                    enforcement,
                    rule_text.strip()[:500],
                    source,
                    now,
                ),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM lessons WHERE id = ?", (lid,)
            ).fetchone()
        return self._lesson_to_dict(row)

    def list_lessons(
        self, *, active_only: bool = True, limit: int = 100
    ) -> list[dict[str, Any]]:
        where = "WHERE active = 1" if active_only else ""
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM lessons {where} ORDER BY created_utc DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._lesson_to_dict(r) for r in rows]

    def record_lesson_hit(self, lesson_id: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE lessons SET hits = hits + 1 WHERE id = ?", (lesson_id,)
            )
            self._conn.commit()

    def list_episodes(
        self, *, only_failures: bool = False, limit: int = 50
    ) -> list[dict[str, Any]]:
        where = "WHERE ok = 0" if only_failures else ""
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM episodes {where} ORDER BY ts_utc DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "id": str(r["id"]),
                "ts_utc": str(r["ts_utc"]),
                "session_id": str(r["session_id"]),
                "pkg_version": str(r["pkg_version"]),
                "tool_id": str(r["tool_id"]),
                "context_key": str(r["context_key"]),
                "context": json.loads(r["context_json"]),
                "args": json.loads(r["args_json"]),
                "ok": bool(r["ok"]),
                "error_class": r["error_class"],
                "error_excerpt": r["error_excerpt"],
                "return_score": float(r["return_score"]),
                "recovery_of": r["recovery_of"],
            }
            for r in rows
        ]

    def delete_item(self, item_id: str) -> bool:
        """Delete a constraint, lesson, or episode by its ID."""
        with self._lock:
            deleted = 0
            for table in ("constraints", "lessons", "episodes"):
                cur = self._conn.execute(
                    f"DELETE FROM {table} WHERE id = ?", (item_id,)
                )
                deleted += cur.rowcount
            self._conn.commit()
        return deleted > 0

    def reset(self) -> None:
        with self._lock:
            for table in ("episodes", "constraints", "transfer_weights", "lessons"):
                self._conn.execute(f"DELETE FROM {table}")
            self._conn.commit()

    def stats(self) -> dict[str, Any]:
        with self._lock:
            ep_total = int(
                self._conn.execute("SELECT COUNT(*) FROM episodes").fetchone()[0]
            )
            ep_fail = int(
                self._conn.execute(
                    "SELECT COUNT(*) FROM episodes WHERE ok = 0"
                ).fetchone()[0]
            )
            ep_rec = int(
                self._conn.execute(
                    "SELECT COUNT(*) FROM episodes WHERE recovery_of IS NOT NULL"
                ).fetchone()[0]
            )
            c_active = int(
                self._conn.execute(
                    "SELECT COUNT(*) FROM constraints WHERE status = 'active'"
                ).fetchone()[0]
            )
            c_prob = int(
                self._conn.execute(
                    "SELECT COUNT(*) FROM constraints WHERE status = 'probation'"
                ).fetchone()[0]
            )
            c_ret = int(
                self._conn.execute(
                    "SELECT COUNT(*) FROM constraints WHERE status = 'retired'"
                ).fetchone()[0]
            )
            c_hits = int(
                self._conn.execute(
                    "SELECT COALESCE(SUM(hits), 0) FROM constraints"
                ).fetchone()[0]
            )
            l_active = int(
                self._conn.execute(
                    "SELECT COUNT(*) FROM lessons WHERE active = 1"
                ).fetchone()[0]
            )
            tw_count = int(
                self._conn.execute("SELECT COUNT(*) FROM transfer_weights").fetchone()[
                    0
                ]
            )
        return {
            "db_path": self.db_path,
            "scope": self.scope,
            "episodes_total": ep_total,
            "episodes_failed": ep_fail,
            "recoveries_paired": ep_rec,
            "constraints_active": c_active,
            "constraints_probation": c_prob,
            "constraints_retired": c_ret,
            "mistakes_prevented": c_hits,
            "lessons_active": l_active,
            "transfer_weights": tw_count,
        }

    def export_all(self) -> dict[str, Any]:
        with self._lock:
            tw_rows = self._conn.execute(
                "SELECT * FROM transfer_weights ORDER BY src_bucket, dst_tool_or_pipeline"
            ).fetchall()
        return {
            "pkg_version": self.pkg_version,
            "scope": self.scope,
            "stats": self.stats(),
            "constraints": self.list_constraints(limit=5000),
            "lessons": self.list_lessons(active_only=False, limit=5000),
            "transfer_weights": [
                {
                    "src_bucket": str(r["src_bucket"]),
                    "dst_tool_or_pipeline": str(r["dst_tool_or_pipeline"]),
                    "weight": float(r["weight"]),
                    "n_obs": int(r["n_obs"]),
                    "recipe": json.loads(r["recipe_json"])
                    if r["recipe_json"]
                    else None,
                    "updated_utc": str(r["updated_utc"]),
                }
                for r in tw_rows
            ],
            "episodes": self.list_episodes(limit=500),
        }

    def import_items(
        self,
        *,
        lessons: list[dict[str, Any]] | None = None,
        constraints: list[dict[str, Any]] | None = None,
    ) -> dict[str, int]:
        """Idempotently import lessons and constraints from a JSON export."""
        lessons_added = 0
        lessons_skipped = 0
        constraints_imported = 0

        existing_lessons: set[tuple[str, str, str]] = set()
        for ex in self.list_lessons(active_only=False, limit=5000):
            existing_lessons.add(
                (
                    ex["rule_text"].strip(),
                    json.dumps(ex["trigger"], sort_keys=True, separators=(",", ":")),
                    ex["enforcement"],
                )
            )

        for item in lessons or []:
            if not isinstance(item, dict):
                continue
            rule = str(item.get("rule_text") or item.get("rule") or "").strip()
            if not rule:
                continue
            trig = item.get("trigger")
            if not isinstance(trig, dict):
                trig = {"tools": ["*"], "tags": []}
            enf = str(item.get("enforcement") or "warn")
            if enf not in {"block", "warn", "hint"}:
                enf = "warn"
            key = (rule, json.dumps(trig, sort_keys=True, separators=(",", ":")), enf)
            if key in existing_lessons:
                lessons_skipped += 1
                continue
            self.add_lesson(
                rule_text=rule,
                trigger=trig,
                enforcement=enf,
                scope=self.scope,
                source=str(item.get("source") or "import"),
            )
            existing_lessons.add(key)
            lessons_added += 1

        for item in constraints or []:
            if not isinstance(item, dict):
                continue
            tid = str(item.get("tool_id") or "").strip()
            pred = item.get("predicate")
            reason = str(item.get("reason") or "").strip()
            if not tid or not isinstance(pred, dict) or not pred or not reason:
                continue
            ctx_key = str(item.get("context_key") or "*")
            enf = str(item.get("enforcement") or "block")
            if enf not in {"block", "warn"}:
                enf = "block"
            status = str(item.get("status") or "active")
            if status == "retired":
                continue
            vfix = item.get("verified_fix")
            self.upsert_constraint(
                tool_id=tid,
                context_key=ctx_key,
                predicate=pred,
                reason=reason,
                enforcement=enf,
                verified_fix=vfix if isinstance(vfix, dict) else None,
                promote_active=(status == "active"),
                increment_fail=False,
                scope=self.scope,
            )
            constraints_imported += 1

        return {
            "lessons_added": lessons_added,
            "lessons_skipped": lessons_skipped,
            "constraints_imported": constraints_imported,
        }

    @staticmethod
    def _constraint_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": str(row["id"]),
            "scope": str(row["scope"]),
            "tool_id": str(row["tool_id"]),
            "context_key": str(row["context_key"]),
            "predicate": json.loads(row["predicate_json"]),
            "enforcement": str(row["enforcement"]),
            "status": str(row["status"]),
            "reason": str(row["reason"]),
            "verified_fix": (
                json.loads(row["verified_fix_json"])
                if row["verified_fix_json"]
                else None
            ),
            "fail_count": int(row["fail_count"]),
            "override_success_count": int(row["override_success_count"]),
            "hits": int(row["hits"]),
            "pkg_version": str(row["pkg_version"]),
            "updated_utc": str(row["updated_utc"]),
        }

    @staticmethod
    def _lesson_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": str(row["id"]),
            "scope": str(row["scope"]),
            "trigger": json.loads(row["trigger_json"]),
            "enforcement": str(row["enforcement"]),
            "rule_text": str(row["rule_text"]),
            "source": str(row["source"]),
            "hits": int(row["hits"]),
            "active": bool(row["active"]),
            "created_utc": str(row["created_utc"]),
        }
