"""Zero-GPU SQLite Executable Experience Memory for Exergy Lab CLI and vMCP."""

from __future__ import annotations

from .distill import (
    RouterOverlay,
    distill_memory,
    promote_to_skill,
    query_router_overlay,
)
from .gate import ExperienceGate, GateDecision, evaluate_predicate, lesson_matches
from .layered import LayeredMemoryStore, is_memory_disabled, open_memory_store
from .signature import (
    CallContext,
    classify_error,
    extract_call_context,
    extract_task_buckets,
    sanitize_arguments,
)
from .store import MemoryStore, default_memory_db_path, discover_project_memory_db
from .tracker import ExperienceTracker

__all__ = [
    "CallContext",
    "ExperienceGate",
    "ExperienceTracker",
    "GateDecision",
    "LayeredMemoryStore",
    "MemoryStore",
    "RouterOverlay",
    "classify_error",
    "default_memory_db_path",
    "discover_project_memory_db",
    "distill_memory",
    "evaluate_predicate",
    "extract_call_context",
    "extract_task_buckets",
    "is_memory_disabled",
    "lesson_matches",
    "open_memory_store",
    "promote_to_skill",
    "query_router_overlay",
    "sanitize_arguments",
]
