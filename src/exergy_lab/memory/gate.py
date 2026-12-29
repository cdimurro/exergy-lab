"""Executable F_C constraint gate with scoped symbolic predicates and defeasible overrides."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .layered import LayeredMemoryStore
from .signature import CallContext


@dataclass(frozen=True)
class GateDecision:
    """Result of executing F_C over a candidate MCP tool call."""

    allowed: bool
    blocked_payload: dict[str, Any] | None = None
    overridden_id: str | None = None
    warnings: tuple[str, ...] = field(default_factory=tuple)


def _norm_val(val: Any) -> Any:
    if isinstance(val, str):
        return val.strip().lower()
    return val


def evaluate_predicate(
    predicate: dict[str, Any],
    arguments: dict[str, Any],
    ctx: CallContext,
    *,
    session_tools: tuple[str, ...] = (),
) -> bool:
    """Return True iff a structured constraint predicate matches the current call."""
    if not isinstance(predicate, dict) or not predicate:
        return False

    exact_args = predicate.get("exact_args")
    if isinstance(exact_args, dict):
        for k, expected in exact_args.items():
            if k not in arguments:
                return False
            if _norm_val(arguments[k]) != _norm_val(expected):
                return False

    present_keys = predicate.get("present_keys")
    if isinstance(present_keys, list):
        if any(k not in arguments for k in present_keys):
            return False

    absent_keys = predicate.get("absent_keys")
    if isinstance(absent_keys, list):
        if any(k in arguments for k in absent_keys):
            return False

    for attr in ("state_pair", "fluid_class", "regime", "record_tier"):
        expected = predicate.get(attr)
        if expected is not None and getattr(ctx, attr) != expected:
            return False

    prev_missing = predicate.get("prev_tool_missing")
    if isinstance(prev_missing, str) and prev_missing:
        if any(prev_missing in t for t in session_tools):
            return False

    numeric_bounds = predicate.get("numeric_bounds")
    if isinstance(numeric_bounds, dict):
        for k, rule in numeric_bounds.items():
            val = arguments.get(k)
            if not isinstance(val, (int, float)) or isinstance(val, bool):
                return False
            fval = float(val)
            if "lt" in rule and not (fval < float(rule["lt"])):
                return False
            if "lte" in rule and not (fval <= float(rule["lte"])):
                return False
            if "gt" in rule and not (fval > float(rule["gt"])):
                return False
            if "gte" in rule and not (fval >= float(rule["gte"])):
                return False

    return True


def lesson_matches(
    lesson: dict[str, Any],
    tool_id: str,
    ctx: CallContext,
    task_buckets: list[str] | None = None,
) -> bool:
    """Return True iff a user-correction lesson's trigger matches a call or task."""
    trig = lesson.get("trigger") or {}
    if not isinstance(trig, dict):
        return False
    tools = trig.get("tools") or []
    if tools:
        tool_match = any(
            pat == "*" or pat == tool_id or tool_id.endswith(f"/{pat}") for pat in tools
        )
        if not tool_match:
            return False
    tags = trig.get("tags") or []
    if tags:
        haystack = set(ctx.intent_tags) | set(task_buckets or ())
        if not any(t in haystack for t in tags):
            return False
    return True


class ExperienceGate:
    """Executes F_C admissibility checks before domain tool dispatch."""

    def __init__(self, store: LayeredMemoryStore) -> None:
        self.store = store

    def check_call(
        self,
        tool_id: str,
        arguments: dict[str, Any],
        ctx: CallContext,
        *,
        session_tools: tuple[str, ...] = (),
        override_id: str | None = None,
    ) -> GateDecision:
        """Evaluate active constraints and lessons for one candidate tool call."""
        warnings: list[str] = []
        overridden: str | None = None

        active_constraints = self.store.list_constraints(
            tool_id=tool_id, status="active", limit=100
        )
        for c in active_constraints:
            # Strict scoping: match context_key unless constraint is wildcard '*' or explicit predicate-only.
            if c["context_key"] not in {ctx.context_key, "*"}:
                continue
            if not evaluate_predicate(
                c["predicate"], arguments, ctx, session_tools=session_tools
            ):
                continue

            if override_id and override_id == c["id"]:
                overridden = c["id"]
                continue

            self.store.record_constraint_hit(c["id"])
            if c["enforcement"] == "block":
                payload = self._build_block_payload(tool_id, c)
                return GateDecision(
                    allowed=False,
                    blocked_payload=payload,
                    warnings=tuple(warnings),
                )
            warnings.append(f"[{c['id']}] {c['reason']}")

        # Check explicit user-correction lessons (block or warn).
        for lesson in self.store.list_lessons(active_only=True, limit=100):
            if not lesson_matches(lesson, tool_id, ctx):
                continue
            if override_id and override_id == lesson["id"]:
                overridden = lesson["id"]
                continue
            if lesson["enforcement"] == "block":
                self.store.record_lesson_hit(lesson["id"])
                payload = {
                    "ok": False,
                    "blocked_by_memory": True,
                    "memory_id": lesson["id"],
                    "scope": lesson["scope"],
                    "tool": tool_id,
                    "error": f"Blocked by recorded user lesson ({lesson['id']}): {lesson['rule_text']}",
                    "defeasible_override": (
                        f'Pass "_memory_override": "{lesson["id"]}" in arguments '
                        "only if this call intentionally supersedes the recorded rule."
                    ),
                }
                return GateDecision(
                    allowed=False,
                    blocked_payload=payload,
                    warnings=tuple(warnings),
                )
            if lesson["enforcement"] == "warn":
                self.store.record_lesson_hit(lesson["id"])
                warnings.append(f"[{lesson['id']}] {lesson['rule_text']}")

        return GateDecision(
            allowed=True,
            overridden_id=overridden,
            warnings=tuple(warnings[:3]),
        )

    @staticmethod
    def _build_block_payload(
        tool_id: str, constraint: dict[str, Any]
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "ok": False,
            "blocked_by_memory": True,
            "memory_id": constraint["id"],
            "scope": constraint["scope"],
            "tool": tool_id,
            "fail_count": constraint["fail_count"],
            "error": (
                f"Blocked by learned experience ({constraint['id']}, "
                f"failed {constraint['fail_count']}x in this context): "
                f"{constraint['reason']}"
            ),
            "defeasible_override": (
                f'Pass "_memory_override": "{constraint["id"]}" in arguments '
                "if this context genuinely differs; a successful override automatically "
                "demotes and heals this constraint."
            ),
        }
        if constraint.get("verified_fix"):
            payload["verified_fix"] = constraint["verified_fix"]
        return payload
