"""Post-call session tracker and automatic (failure -> recovery) diff compiler."""

from __future__ import annotations

import json
import threading
import uuid
from collections import deque
from dataclasses import dataclass
from typing import Any

from .gate import evaluate_predicate
from .layered import LayeredMemoryStore
from .signature import (
    CallContext,
    classify_error,
    extract_call_context,
    extract_task_buckets,
    sanitize_arguments,
)

# Error classes that produce deterministic, scoped constraints automatically.
_AUTO_CONSTRAINT_ERRORS: frozenset[str] = frozenset(
    {
        "fluid_alias",
        "eos_domain",
        "unit_range",
        "f0_guard",
        "schema",
        "schema_enum",
        "schema_unknown_arg",
        "schema_missing_arg",
        "schema_type",
    }
)

# Error classes whose predicate is intrinsically valid across all regimes/optional-arg
# combinations of the same tool (e.g., bad fluid alias, unknown arg, invalid enum,
# negative pressure or Kelvin < 100 K).
_TOOL_WIDE_ERRORS: frozenset[str] = frozenset(
    {
        "fluid_alias",
        "schema_enum",
        "schema_unknown_arg",
        "unit_range",
    }
)


def _constraint_context_key(ctx: CallContext, error_class: str) -> str:
    return "*" if error_class in _TOOL_WIDE_ERRORS else ctx.context_key


@dataclass
class _PendingFailure:
    episode_id: str
    tool_id: str
    ctx: CallContext
    args: dict[str, Any]
    error_class: str
    error_text: str
    predicate: dict[str, Any]
    constraint_id: str | None = None


def _extract_error_info(
    result: dict[str, Any],
) -> tuple[bool, str, dict[str, Any] | None]:
    is_err = bool(result.get("isError", False))
    sc = result.get("structuredContent")
    sc_dict = sc if isinstance(sc, dict) else None
    if sc_dict and sc_dict.get("ok") is False:
        is_err = True
    if not is_err:
        return False, "", sc_dict
    if sc_dict and sc_dict.get("error"):
        return True, str(sc_dict["error"]), sc_dict
    content = result.get("content") or []
    if isinstance(content, list) and content and isinstance(content[0], dict):
        raw = str(content[0].get("text") or "")
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and parsed.get("error"):
                return True, str(parsed["error"]), parsed
        except Exception:
            pass
        return True, raw[:300], sc_dict
    return True, "Tool execution error", sc_dict


def _build_scoped_predicate(
    args: dict[str, Any],
    ctx: CallContext,
    error_class: str,
    structured: dict[str, Any] | None,
) -> dict[str, Any]:
    """Build the tightest deterministic structural predicate that explains a failure."""
    pred: dict[str, Any] = {}
    if error_class == "fluid_alias":
        for k in (
            "fluid",
            "fluid_name",
            "medium",
            "substance",
            "working_fluid",
            "refrigerant",
        ):
            if isinstance(args.get(k), str):
                pred["exact_args"] = {k: args[k]}
                return pred
    if error_class == "schema_enum" and isinstance(structured, dict):
        viols = structured.get("enum_violations") or []
        if viols and isinstance(viols[0], dict) and "argument" in viols[0]:
            arg_k = str(viols[0]["argument"])
            if arg_k in args:
                pred["exact_args"] = {arg_k: args[arg_k]}
                return pred
    if error_class == "schema_unknown_arg" and isinstance(structured, dict):
        unk = structured.get("unknown_arguments") or []
        bad_keys = [
            str(u["argument"]) for u in unk if isinstance(u, dict) and "argument" in u
        ]
        if bad_keys:
            pred["present_keys"] = sorted(bad_keys[:4])
            return pred
    if error_class == "schema_missing_arg" and isinstance(structured, dict):
        miss = structured.get("missing_required") or []
        if miss:
            pred["absent_keys"] = sorted(str(m) for m in miss[:4])
            if ctx.arg_shape:
                pred["present_keys"] = sorted(ctx.arg_shape.keys())[:4]
            return pred
    if error_class == "f0_guard":
        pred["record_tier"] = "F0_blind"
        return pred
    if error_class == "unit_range":
        for k in ("t_k", "temp_k", "temperature_k"):
            v = args.get(k)
            if (
                isinstance(v, (int, float))
                and not isinstance(v, bool)
                and float(v) < 100.0
            ):
                pred["numeric_bounds"] = {k: {"lt": 100.0}}
                return pred
        for k in ("p_kpa", "pressure_kpa", "p_bar", "pressure_bar", "p_pa"):
            v = args.get(k)
            if (
                isinstance(v, (int, float))
                and not isinstance(v, bool)
                and float(v) <= 0.0
            ):
                pred["numeric_bounds"] = {k: {"lte": 0.0}}
                return pred
    if error_class == "eos_domain":
        if ctx.state_pair != "none":
            pred["state_pair"] = ctx.state_pair
        if ctx.fluid_class != "none":
            pred["fluid_class"] = ctx.fluid_class
        if ctx.regime != "none":
            pred["regime"] = ctx.regime
        # Pin offending scalar coordinates so a saturation/boundary error for one
        # fluid or (T, P) point never bans valid calls on other fluids in the same regime.
        scalar_exact = {
            k: v
            for k, v in sorted(args.items())[:4]
            if isinstance(v, (str, int, float, bool))
        }
        if scalar_exact:
            pred["exact_args"] = scalar_exact
        return pred

    # Fallback: match exact scalar args up to 4 keys so we never create a blanket tool ban.
    exact = {
        k: v
        for k, v in sorted(args.items())[:4]
        if isinstance(v, (str, int, float, bool))
    }
    if exact:
        pred["exact_args"] = exact
    elif ctx.arg_shape:
        pred["present_keys"] = sorted(ctx.arg_shape.keys())[:4]
    return pred


def _compute_arg_diff(
    bad_args: dict[str, Any], good_args: dict[str, Any]
) -> dict[str, Any]:
    replace_args: dict[str, Any] = {}
    remove_args: list[str] = []
    for k, v in good_args.items():
        if k not in bad_args or bad_args[k] != v:
            replace_args[k] = v
    for k in bad_args:
        if k not in good_args:
            remove_args.append(k)
    fix: dict[str, Any] = {}
    if replace_args:
        fix["replace_args"] = replace_args
    if remove_args:
        fix["remove_args"] = sorted(remove_args)
    fix["example_args"] = good_args
    return fix


def _refine_predicate_against_recovery(
    predicate: dict[str, Any],
    bad_args: dict[str, Any],
    good_args: dict[str, Any],
    good_ctx: CallContext,
) -> dict[str, Any]:
    """Tighten a candidate predicate so it never falsely blocks its own verified recovery."""
    if not predicate or not evaluate_predicate(predicate, good_args, good_ctx):
        return predicate

    refined: dict[str, Any] = {
        k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v)
        for k, v in predicate.items()
    }
    exact = dict(refined.get("exact_args") or {})
    present = list(refined.get("present_keys") or [])
    absent = list(refined.get("absent_keys") or [])

    for k in sorted(bad_args):
        bv = bad_args[k]
        if k not in good_args or good_args[k] != bv:
            if isinstance(bv, (str, int, float, bool)):
                exact[k] = bv
            elif k not in good_args and k not in present:
                present.append(k)
    for k in sorted(good_args):
        if k not in bad_args and k not in absent:
            absent.append(k)

    if exact:
        refined["exact_args"] = exact
    if present:
        refined["present_keys"] = sorted(present)[:4]
    if absent:
        refined["absent_keys"] = sorted(absent)[:4]
    return refined


class ExperienceTracker:
    """Tracks tool-call outcomes per session and compiles verified recovery rules."""

    def __init__(
        self, store: LayeredMemoryStore, *, session_id: str | None = None
    ) -> None:
        self.store = store
        self.session_id = session_id or f"sess_{uuid.uuid4().hex[:10]}"
        self._lock = threading.Lock()
        self._pending_failures: deque[_PendingFailure] = deque(maxlen=8)
        self._session_tools: list[str] = []
        self._last_task_hint: str = ""

    def note_task_hint(self, task: str) -> None:
        """Record the latest natural-language task passed to recommend_exergy_tools."""
        if isinstance(task, str) and task.strip():
            with self._lock:
                self._last_task_hint = task.strip()[:500]

    def session_tools(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(self._session_tools)

    def last_tool(self) -> str:
        with self._lock:
            return self._session_tools[-1] if self._session_tools else ""

    def on_call_complete(
        self,
        *,
        tool_id: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
        override_id: str | None = None,
    ) -> dict[str, Any]:
        """Record one completed domain tool call, pair recoveries, and self-heal overrides."""
        is_err, err_text, structured = _extract_error_info(result)
        clean_args = sanitize_arguments(arguments)
        with self._lock:
            prev_tool = self._session_tools[-1] if self._session_tools else ""
            task_hint = self._last_task_hint

        ctx = extract_call_context(
            tool_id, clean_args, prev_tool=prev_tool, task_hint=task_hint
        )
        error_class = classify_error(err_text, structured) if is_err else None

        # Do not double-record blocks emitted by our own memory gate as new failures.
        if error_class == "memory_blocked":
            return {"recorded": False, "reason": "memory_blocked"}

        # Self-healing (MemAP Appendix A.10): successful override immediately demotes/retires constraint.
        healed: dict[str, Any] | None = None
        if not is_err and override_id:
            healed = self.store.record_override_success(override_id)

        recovery_of: str | None = None
        promoted_constraint: dict[str, Any] | None = None

        if not is_err:
            # Check if this success recovers a recent failure in the session window.
            matched_fail = self._pop_matching_failure(tool_id, ctx)
            if matched_fail is not None:
                recovery_of = matched_fail.episode_id
                if matched_fail.tool_id == tool_id:
                    verified_fix = _compute_arg_diff(matched_fail.args, clean_args)
                    verified_fix["note"] = (
                        f"Recovered from {matched_fail.error_class}: "
                        f"{matched_fail.error_text[:180]}"
                    )
                else:
                    verified_fix = {
                        "use_tool": tool_id,
                        "example_args": clean_args,
                        "note": (
                            f"Switched from {matched_fail.tool_id} after "
                            f"{matched_fail.error_class} to {tool_id}."
                        ),
                    }
                if matched_fail.predicate:
                    final_pred = matched_fail.predicate
                    if matched_fail.tool_id == tool_id:
                        final_pred = _refine_predicate_against_recovery(
                            matched_fail.predicate,
                            matched_fail.args,
                            clean_args,
                            ctx,
                        )
                        if (
                            final_pred != matched_fail.predicate
                            and matched_fail.constraint_id
                        ):
                            self.store.delete_item(matched_fail.constraint_id)
                    already_counted = (
                        matched_fail.constraint_id is not None
                        and final_pred == matched_fail.predicate
                    )
                    promoted_constraint = self.store.upsert_constraint(
                        tool_id=matched_fail.tool_id,
                        context_key=_constraint_context_key(
                            matched_fail.ctx, matched_fail.error_class
                        ),
                        predicate=final_pred,
                        reason=matched_fail.error_text[:300],
                        enforcement="block",
                        verified_fix=verified_fix,
                        promote_active=True,
                        increment_fail=not already_counted,
                    )

        ep_id = self.store.record_episode(
            session_id=self.session_id,
            tool_id=tool_id,
            context_key=ctx.context_key,
            context=ctx.to_dict(),
            args=clean_args,
            ok=not is_err,
            error_class=error_class,
            error_excerpt=err_text[:300] if is_err else None,
            return_score=1.0 if not is_err else -1.0,
            recovery_of=recovery_of,
        )

        # Update structural transfer weights G for F_V router overlay.
        outcome = 0.0 if is_err else 1.0
        for bucket in self._transfer_buckets(ctx, task_hint):
            self.store.update_transfer_weight(
                src_bucket=bucket,
                dst_tool_or_pipeline=tool_id,
                outcome=outcome,
            )

        if is_err:
            pred = _build_scoped_predicate(
                clean_args, ctx, error_class or "runtime", structured
            )
            cid: str | None = None
            if (error_class in _AUTO_CONSTRAINT_ERRORS) and pred:
                c = self.store.upsert_constraint(
                    tool_id=tool_id,
                    context_key=_constraint_context_key(ctx, error_class or "runtime"),
                    predicate=pred,
                    reason=err_text[:300],
                    enforcement="block",
                    promote_active=False,  # Probation on 1st fail; active on 2nd fail or verified recovery!
                )
                cid = c["id"]
            with self._lock:
                self._pending_failures.append(
                    _PendingFailure(
                        episode_id=ep_id,
                        tool_id=tool_id,
                        ctx=ctx,
                        args=clean_args,
                        error_class=error_class or "runtime",
                        error_text=err_text,
                        predicate=pred,
                        constraint_id=cid,
                    )
                )
        else:
            with self._lock:
                self._session_tools.append(tool_id)
                if len(self._session_tools) > 30:
                    self._session_tools = self._session_tools[-30:]

        return {
            "recorded": True,
            "episode_id": ep_id,
            "recovery_of": recovery_of,
            "promoted_constraint": promoted_constraint["id"]
            if promoted_constraint
            else None,
            "healed_constraint": healed["id"] if healed else None,
        }

    def on_pipeline_complete(
        self,
        *,
        steps: list[dict[str, Any]],
        ok: bool,
    ) -> None:
        """Store a verified multi-step pipeline skeleton into transfer_weights G."""
        if not ok or len(steps) < 2:
            return
        with self._lock:
            task_hint = self._last_task_hint
        buckets = extract_task_buckets(task_hint)
        if not buckets:
            return
        skeleton = [
            {
                "id": str(s.get("id") or f"s{i}"),
                "tool": str(s.get("tool") or ""),
                "arg_keys": sorted((s.get("arguments") or {}).keys()),
            }
            for i, s in enumerate(steps, start=1)
            if isinstance(s, dict) and s.get("tool")
        ]
        if len(skeleton) < 2:
            return
        pipe_key = "pipeline:" + "->".join(s["tool"] for s in skeleton)
        recipe = {"steps": skeleton}
        for bucket in buckets[:4]:
            self.store.update_transfer_weight(
                src_bucket=bucket,
                dst_tool_or_pipeline=pipe_key,
                outcome=1.0,
                recipe=recipe,
            )

    def _pop_matching_failure(
        self, tool_id: str, ctx: CallContext
    ) -> _PendingFailure | None:
        with self._lock:
            # Prefer exact same tool_id recovery first (most recent).
            for idx in range(len(self._pending_failures) - 1, -1, -1):
                pf = self._pending_failures[idx]
                if pf.tool_id == tool_id:
                    del self._pending_failures[idx]
                    return pf
            # Otherwise match cross-tool recovery sharing a physical state/fluid/tier bucket.
            cur_shared = {
                t
                for t in ctx.intent_tags
                if t.startswith(
                    ("state_pair:", "fluid_class:", "regime:", "tier:", "domain:")
                )
            }
            if cur_shared:
                for idx in range(len(self._pending_failures) - 1, -1, -1):
                    pf = self._pending_failures[idx]
                    pf_shared = {
                        t
                        for t in pf.ctx.intent_tags
                        if t.startswith(
                            (
                                "state_pair:",
                                "fluid_class:",
                                "regime:",
                                "tier:",
                                "domain:",
                            )
                        )
                    }
                    if cur_shared & pf_shared:
                        del self._pending_failures[idx]
                        return pf
        return None

    @staticmethod
    def _transfer_buckets(ctx: CallContext, task_hint: str) -> list[str]:
        buckets = extract_task_buckets(task_hint)
        if ctx.state_pair != "none":
            buckets.append(f"state_pair:{ctx.state_pair}")
        if ctx.fluid_class != "none":
            buckets.append(f"fluid_class:{ctx.fluid_class}")
        if ctx.regime != "none":
            buckets.append(f"regime:{ctx.regime}")
        return list(dict.fromkeys(buckets))[:6]
