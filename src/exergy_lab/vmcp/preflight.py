"""Lightweight zero-dependency JSON-schema preflight validator with auto-repair hints."""

from __future__ import annotations

import difflib
from typing import Any


def _matches_type(val: Any, expected: str | list[str]) -> bool:
    types = expected if isinstance(expected, list) else [expected]
    for t in types:
        if t == "null" and val is None:
            return True
        if t == "boolean" and isinstance(val, bool):
            return True
        if t == "integer" and isinstance(val, int) and not isinstance(val, bool):
            return True
        if (
            t == "number"
            and isinstance(val, (int, float))
            and not isinstance(val, bool)
        ):
            return True
        if t == "string" and isinstance(val, str):
            return True
        if t == "array" and isinstance(val, list):
            return True
        if t == "object" and isinstance(val, dict):
            return True
    return False


def preflight_validate_arguments(
    tool_id: str,
    input_schema: dict[str, Any] | None,
    arguments: dict[str, Any],
) -> dict[str, Any] | None:
    """Validate top-level arguments against a tool's inputSchema and return repair hints on error.

    Returns ``None`` when arguments pass preflight, or a structured error payload with
    ``did_you_mean``, ``missing_required``, ``enum_violations``, ``type_mismatches``,
    and verified ``example_args`` (when available in the router profile catalog).
    """
    if not isinstance(input_schema, dict):
        return None
    props = input_schema.get("properties")
    if not isinstance(props, dict):
        return None

    required = list(input_schema.get("required") or [])
    additional_ok = input_schema.get("additionalProperties", True)
    missing = [k for k in required if k not in arguments]
    unknown_hints: list[dict[str, Any]] = []
    if additional_ok is False:
        valid_keys = list(props.keys())
        for key in arguments:
            if key not in props:
                close = difflib.get_close_matches(key, valid_keys, n=2, cutoff=0.55)
                unknown_hints.append({"argument": key, "did_you_mean": close})

    type_mismatches: list[dict[str, Any]] = []
    enum_violations: list[dict[str, Any]] = []
    for key, val in arguments.items():
        spec = props.get(key)
        if not isinstance(spec, dict):
            continue
        if "type" in spec and not _matches_type(val, spec["type"]):
            type_mismatches.append(
                {
                    "argument": key,
                    "expected_type": spec["type"],
                    "got_type": type(val).__name__,
                }
            )
        if (
            "enum" in spec
            and isinstance(spec["enum"], list)
            and val not in spec["enum"]
        ):
            enum_violations.append(
                {
                    "argument": key,
                    "got": val,
                    "allowed": spec["enum"][:20],
                }
            )

    if not (missing or unknown_hints or type_mismatches or enum_violations):
        return None

    parts: list[str] = []
    if missing:
        parts.append(f"missing required: {', '.join(missing)}")
    if unknown_hints:
        bad = [
            f"{h['argument']} (did you mean {h['did_you_mean'][0]!r}?)"
            if h["did_you_mean"]
            else h["argument"]
            for h in unknown_hints
        ]
        parts.append(f"unknown arguments: {', '.join(bad)}")
    if type_mismatches:
        parts.append(
            "type mismatch: "
            + ", ".join(
                f"{m['argument']} expected {m['expected_type']} got {m['got_type']}"
                for m in type_mismatches
            )
        )
    if enum_violations:
        parts.append(
            "invalid enum: "
            + ", ".join(f"{e['argument']}={e['got']!r}" for e in enum_violations)
        )

    hint: dict[str, Any] = {
        "ok": False,
        "preflight_failed": True,
        "tool": tool_id,
        "error": f"Schema preflight failed for {tool_id}: {'; '.join(parts)}.",
        "missing_required": missing,
        "unknown_arguments": unknown_hints,
        "type_mismatches": type_mismatches,
        "enum_violations": enum_violations,
        "valid_arguments": sorted(props.keys()),
    }
    try:
        from ..decision.catalog import profile_by_id

        prof = profile_by_id().get(tool_id)
        if prof:
            if prof.get("input_hints"):
                hint["input_hints"] = prof["input_hints"]
            if "example_args" in prof:
                hint["example_args"] = prof["example_args"]
    except Exception:
        pass
    return hint


def pop_memory_override(
    arguments: dict[str, Any] | None,
) -> tuple[dict[str, Any], str | None]:
    """Strip internal `_memory_override` from arguments before schema validation/dispatch."""
    if not isinstance(arguments, dict):
        return {}, None
    if "_memory_override" not in arguments:
        return dict(arguments), None
    clean = dict(arguments)
    raw = clean.pop("_memory_override", None)
    override_id = str(raw).strip() if isinstance(raw, str) and raw.strip() else None
    return clean, override_id


def run_experience_gate(
    tool_id: str,
    arguments: dict[str, Any],
    *,
    gate: Any | None,
    prev_tool: str = "",
    session_tools: tuple[str, ...] = (),
    task_hint: str = "",
    override_id: str | None = None,
) -> Any | None:
    """Evaluate the executable F_C experience gate if memory is enabled."""
    if gate is None:
        return None
    from ..memory.signature import extract_call_context

    ctx = extract_call_context(
        tool_id, arguments, prev_tool=prev_tool, task_hint=task_hint
    )
    return gate.check_call(
        tool_id,
        arguments,
        ctx,
        session_tools=session_tools,
        override_id=override_id,
    )
