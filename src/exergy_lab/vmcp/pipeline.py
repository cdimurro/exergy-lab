"""Multi-step cross-layer pipeline execution with $steps.<id>.<path> / $prev.<path> bindings."""

from __future__ import annotations

import json
import time
from typing import Any, Callable

RUN_PIPELINE_TOOL_SPEC: dict[str, Any] = {
    "name": "run_exergy_pipeline",
    "description": (
        "Execute a multi-step Exergy Lab tool chain in one single MCP call (cutting "
        "agent round-trips 3-5x). Bind prior step outputs into later arguments via "
        "'$steps.<step_id>.<field>' or '$prev.<field>' (supports nested dict keys and "
        "list indices, e.g. '$steps.s1.records.0.value'). Enforces offline/open-world rules."
    ),
    "annotations": {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "inputSchema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["steps"],
        "properties": {
            "steps": {
                "type": "array",
                "minItems": 1,
                "maxItems": 20,
                "description": "Ordered pipeline steps [{id?, tool, arguments?, allow_open_world?}].",
                "items": {
                    "type": "object",
                    "required": ["tool"],
                    "properties": {
                        "id": {"type": "string"},
                        "tool": {
                            "type": "string",
                            "description": "Target tool '<server>/<tool>' or unique tool name.",
                        },
                        "arguments": {"type": "object", "default": {}},
                        "allow_open_world": {"type": "boolean", "default": False},
                    },
                },
            },
            "stop_on_error": {
                "type": "boolean",
                "default": True,
                "description": "Abort remaining steps when a step returns an error (default: true).",
            },
        },
    },
}


def _extract_payload(mcp_result: dict[str, Any]) -> Any:
    if (
        "structuredContent" in mcp_result
        and mcp_result["structuredContent"] is not None
    ):
        return mcp_result["structuredContent"]
    content = mcp_result.get("content") or []
    if (
        isinstance(content, list)
        and content
        and isinstance(content[0], dict)
        and isinstance(content[0].get("text"), str)
    ):
        try:
            return json.loads(content[0]["text"])
        except Exception:
            return content[0]["text"]
    return mcp_result


def _traverse(root: Any, path_parts: list[str], expr: str) -> Any:
    cur = root
    for part in path_parts:
        if isinstance(cur, dict):
            if part not in cur:
                raise ValueError(f"Reference {expr!r}: key {part!r} not found.")
            cur = cur[part]
        elif isinstance(cur, list):
            try:
                idx = int(part)
                cur = cur[idx]
            except (ValueError, IndexError) as exc:
                raise ValueError(
                    f"Reference {expr!r}: invalid list index {part!r}."
                ) from exc
        else:
            raise ValueError(
                f"Reference {expr!r}: cannot traverse {part!r} on {type(cur).__name__}."
            )
    return cur


def _resolve_bindings(
    value: Any, step_outputs: dict[str, Any], prev_output: Any
) -> Any:
    if isinstance(value, str):
        if value.startswith("$prev."):
            if prev_output is None:
                raise ValueError(
                    f"Reference {value!r} used with no previous step output."
                )
            return _traverse(prev_output, value[6:].split("."), value)
        if value == "$prev":
            return prev_output
        if value.startswith("$steps."):
            parts = value[7:].split(".")
            sid = parts[0]
            if sid not in step_outputs:
                raise ValueError(
                    f"Reference {value!r}: step {sid!r} has not executed yet."
                )
            return (
                _traverse(step_outputs[sid], parts[1:], value)
                if len(parts) > 1
                else step_outputs[sid]
            )
        return value
    if isinstance(value, list):
        return [_resolve_bindings(item, step_outputs, prev_output) for item in value]
    if isinstance(value, dict):
        return {
            k: _resolve_bindings(v, step_outputs, prev_output) for k, v in value.items()
        }
    return value


def execute_pipeline(
    arguments: dict[str, Any],
    *,
    dispatch_fn: Callable[[str, dict[str, Any], bool], dict[str, Any]],
    offline_only: bool,
) -> dict[str, Any]:
    """Run a sequential pipeline of Exergy Lab tools with deterministic output binding."""
    steps = arguments.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError("'steps' must be a non-empty list of step objects.")
    if len(steps) > 20:
        raise ValueError("Pipelines support at most 20 steps per call.")
    stop_on_error = bool(arguments.get("stop_on_error", True))

    started_all = time.perf_counter()
    step_outputs: dict[str, Any] = {}
    prev_output: Any = None
    step_records: list[dict[str, Any]] = []
    all_ok = True

    for idx, raw_step in enumerate(steps, start=1):
        if not isinstance(raw_step, dict):
            raise ValueError(f"Step {idx} must be a JSON object.")
        sid = str(raw_step.get("id") or f"s{idx}")
        tool_ref = str(raw_step.get("tool") or "").strip()
        if not tool_ref:
            raise ValueError(f"Step {sid!r} is missing required 'tool'.")
        allow_ow = bool(raw_step.get("allow_open_world", False))
        if allow_ow and offline_only:
            raise ValueError(
                f"Step {sid!r} requested allow_open_world=true, which is blocked in offline-only mode."
            )
        raw_args = raw_step.get("arguments") or {}
        if not isinstance(raw_args, dict):
            raise ValueError(f"Step {sid!r} 'arguments' must be a JSON object.")

        t0 = time.perf_counter()
        resolved_args = _resolve_bindings(raw_args, step_outputs, prev_output)
        res = dispatch_fn(tool_ref, resolved_args, allow_ow)
        dt_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        payload = _extract_payload(res)
        step_ok = not bool(res.get("isError", False))
        step_outputs[sid] = payload
        prev_output = payload
        step_records.append(
            {
                "id": sid,
                "tool": tool_ref,
                "ok": step_ok,
                "duration_ms": dt_ms,
                "result": payload,
            }
        )
        if not step_ok:
            all_ok = False
            if stop_on_error:
                break

    total_ms = round((time.perf_counter() - started_all) * 1000.0, 3)
    out = {
        "ok": all_ok,
        "step_count": len(step_records),
        "total_duration_ms": total_ms,
        "steps": step_records,
        "last_result": prev_output,
    }
    return {
        "content": [{"type": "text", "text": json.dumps(out)}],
        "structuredContent": out,
        "isError": not all_ok,
    }
