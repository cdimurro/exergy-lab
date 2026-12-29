"""Global + optional project-scoped layered SQLite memory store."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ..release import __version__
from .store import MemoryStore, default_memory_db_path, discover_project_memory_db


def is_memory_disabled() -> bool:
    """Return True when EXERGY_LAB_MEMORY explicitly disables memory."""
    val = os.environ.get("EXERGY_LAB_MEMORY", "").strip().lower()
    return val in {"0", "false", "off", "no", "disabled"}


class LayeredMemoryStore:
    """Merges an optional project memory DB over the user's global memory DB."""

    def __init__(
        self,
        global_store: MemoryStore,
        project_store: MemoryStore | None = None,
        *,
        project_dir: Path | None = None,
        pkg_version: str = __version__,
    ) -> None:
        self.global_store = global_store
        self.project_store = project_store
        self._project_dir = project_dir
        self._pkg_version = pkg_version

    def _stores(self) -> tuple[MemoryStore, ...]:
        if self.project_store is not None:
            return (self.project_store, self.global_store)
        return (self.global_store,)

    def _target(self, scope: str | None = None) -> MemoryStore:
        if scope == "project":
            if self.project_store is None and self._project_dir is not None:
                p_path = self._project_dir / ".exergy-lab" / "memory.db"
                self.project_store = MemoryStore(
                    p_path, scope="project", pkg_version=self._pkg_version
                )
            if self.project_store is not None:
                return self.project_store
        return self.global_store

    def close(self) -> None:
        if self.project_store is not None:
            self.project_store.close()
        self.global_store.close()

    def record_episode(self, **kwargs: Any) -> str:
        target = self.project_store or self.global_store
        return target.record_episode(**kwargs)

    def upsert_constraint(
        self, *, scope: str | None = None, **kwargs: Any
    ) -> dict[str, Any]:
        target = self._target(scope)
        return target.upsert_constraint(scope=target.scope, **kwargs)

    def list_constraints(
        self,
        *,
        tool_id: str | None = None,
        status: str | None = None,
        scope: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        merged: list[dict[str, Any]] = []
        seen: set[str] = set()
        for st in self._stores():
            if scope and scope != "all" and st.scope != scope:
                continue
            for item in st.list_constraints(
                tool_id=tool_id, status=status, limit=limit
            ):
                if item["id"] not in seen:
                    seen.add(item["id"])
                    merged.append(item)
        return merged[:limit]

    def record_constraint_hit(self, constraint_id: str) -> None:
        for st in self._stores():
            st.record_constraint_hit(constraint_id)

    def record_override_success(self, constraint_id: str) -> dict[str, Any] | None:
        for st in self._stores():
            res = st.record_override_success(constraint_id)
            if res is not None:
                return res
        return None

    def update_transfer_weight(self, **kwargs: Any) -> None:
        target = self.project_store or self.global_store
        target.update_transfer_weight(**kwargs)

    def query_transfer_weights(self, buckets: list[str]) -> list[dict[str, Any]]:
        by_pair: dict[tuple[str, str], dict[str, Any]] = {}
        for st in self._stores():
            for row in st.query_transfer_weights(buckets):
                pair = (row["src_bucket"], row["dst_tool_or_pipeline"])
                if pair not in by_pair:
                    by_pair[pair] = row
        return sorted(by_pair.values(), key=lambda r: (-r["weight"], -r["n_obs"]))

    def add_lesson(self, *, scope: str | None = None, **kwargs: Any) -> dict[str, Any]:
        target = self._target(scope)
        return target.add_lesson(scope=target.scope, **kwargs)

    def list_lessons(
        self,
        *,
        active_only: bool = True,
        scope: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        merged: list[dict[str, Any]] = []
        for st in self._stores():
            if scope and scope != "all" and st.scope != scope:
                continue
            merged.extend(st.list_lessons(active_only=active_only, limit=limit))
        return merged[:limit]

    def record_lesson_hit(self, lesson_id: str) -> None:
        for st in self._stores():
            st.record_lesson_hit(lesson_id)

    def list_episodes(
        self, *, only_failures: bool = False, limit: int = 50
    ) -> list[dict[str, Any]]:
        merged: list[dict[str, Any]] = []
        for st in self._stores():
            merged.extend(st.list_episodes(only_failures=only_failures, limit=limit))
        merged.sort(key=lambda e: e["ts_utc"], reverse=True)
        return merged[:limit]

    def delete_item(self, item_id: str) -> bool:
        return any(st.delete_item(item_id) for st in self._stores())

    def reset(self, *, scope: str = "all") -> None:
        for st in self._stores():
            if scope == "all" or st.scope == scope:
                st.reset()

    def stats(self) -> dict[str, Any]:
        g = self.global_store.stats()
        if self.project_store is None:
            return {**g, "project_db_path": None}
        p = self.project_store.stats()
        return {
            "db_path": g["db_path"],
            "project_db_path": p["db_path"],
            "scope": "layered",
            "episodes_total": g["episodes_total"] + p["episodes_total"],
            "episodes_failed": g["episodes_failed"] + p["episodes_failed"],
            "recoveries_paired": g["recoveries_paired"] + p["recoveries_paired"],
            "constraints_active": g["constraints_active"] + p["constraints_active"],
            "constraints_probation": g["constraints_probation"]
            + p["constraints_probation"],
            "constraints_retired": g["constraints_retired"] + p["constraints_retired"],
            "mistakes_prevented": g["mistakes_prevented"] + p["mistakes_prevented"],
            "lessons_active": g["lessons_active"] + p["lessons_active"],
            "transfer_weights": g["transfer_weights"] + p["transfer_weights"],
        }

    def export_all(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "global": self.global_store.export_all(),
            "project": self.project_store.export_all() if self.project_store else None,
        }
        return payload

    def import_export(
        self, payload: dict[str, Any], *, scope: str | None = None
    ) -> dict[str, Any]:
        """Import lessons and constraints from a JSON export dict (layered or flat)."""
        if not isinstance(payload, dict):
            raise ValueError("Import payload must be a JSON object.")
        lessons: list[dict[str, Any]] = []
        constraints: list[dict[str, Any]] = []

        if "global" in payload or "project" in payload:
            for section_key in ("global", "project"):
                sec = payload.get(section_key)
                if isinstance(sec, dict):
                    lessons.extend(sec.get("lessons") or [])
                    constraints.extend(sec.get("constraints") or [])
        else:
            lessons.extend(payload.get("lessons") or [])
            constraints.extend(payload.get("constraints") or [])

        target = self._target(scope)
        counts = target.import_items(lessons=lessons, constraints=constraints)
        return {"scope": target.scope, **counts}


def open_memory_store(
    *,
    db_path: str | Path | None = None,
    project_dir: str | Path | None = None,
    create_project: bool = False,
    pkg_version: str = __version__,
) -> LayeredMemoryStore:
    """Open the global (+ optional project) SQLite memory store safely."""
    if db_path is not None:
        g_store = MemoryStore(db_path, scope="global", pkg_version=pkg_version)
        p_store = None
        p_root = Path(project_dir) if project_dir is not None else None
        if p_root is not None:
            p_path = p_root / ".exergy-lab" / "memory.db"
            if create_project or p_path.is_file():
                p_store = MemoryStore(p_path, scope="project", pkg_version=pkg_version)
        return LayeredMemoryStore(
            g_store, p_store, project_dir=p_root, pkg_version=pkg_version
        )

    env_path = os.environ.get("EXERGY_LAB_MEMORY_DB", "").strip()
    if env_path:
        g_store = MemoryStore(
            Path(env_path).expanduser(), scope="global", pkg_version=pkg_version
        )
    elif os.environ.get("PYTEST_CURRENT_TEST"):
        # Keep unit tests isolated from the developer's home ~/.exergy-lab/memory.db.
        g_store = MemoryStore(":memory:", scope="global", pkg_version=pkg_version)
    else:
        try:
            resolved_path: str | Path = default_memory_db_path()
        except (RuntimeError, OSError):
            resolved_path = ":memory:"
        g_store = MemoryStore(resolved_path, scope="global", pkg_version=pkg_version)

    p_store = None
    p_root = Path(project_dir) if project_dir is not None else None
    if p_root is not None:
        p_path = p_root / ".exergy-lab" / "memory.db"
        if create_project or p_path.is_file():
            p_store = MemoryStore(p_path, scope="project", pkg_version=pkg_version)
    elif not os.environ.get("PYTEST_CURRENT_TEST"):
        found = discover_project_memory_db()
        if found is not None and str(found.resolve()) != str(
            Path(g_store.db_path).resolve()
        ):
            p_store = MemoryStore(found, scope="project", pkg_version=pkg_version)
            p_root = found.parent.parent

    return LayeredMemoryStore(
        g_store, p_store, project_dir=p_root, pkg_version=pkg_version
    )
