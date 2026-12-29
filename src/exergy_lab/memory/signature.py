"""Deterministic symbolic context u(x) extraction and error classification for Exergy Lab memory."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

from ..decision.features import _CUE_PATTERNS

# Sensitive argument names redacted before persisting any episode or fix example.
_SECRET_KEY_RE = re.compile(
    r"(?:api[_-]?key|token|secret|password|passwd|auth|cookie|credential|private[_-]?key)",
    re.IGNORECASE,
)

# Canonical CoolProp / real-fluid names and common agent-misused aliases.
_COOLPROP_FLUIDS: frozenset[str] = frozenset(
    {
        "water",
        "steam",
        "carbondioxide",
        "co2",
        "ammonia",
        "nh3",
        "methane",
        "ch4",
        "nitrogen",
        "n2",
        "hydrogen",
        "h2",
        "oxygen",
        "o2",
        "air",
        "argon",
        "helium",
        "propane",
        "butane",
        "isobutane",
        "pentane",
        "r134a",
        "r1234yf",
        "r1234ze(e)",
        "r245fa",
        "r32",
        "r410a",
        "r717",
        "r744",
        "toluene",
        "ethanol",
        "methanol",
    }
)

_HUMID_AIR_FLUIDS: frozenset[str] = frozenset(
    {"humid_air", "moist_air", "psychrometric", "wet_air"}
)

# Compact structural cue bucket labels aligned with decision/features.py _CUE_PATTERNS.
_CUE_BUCKET_LABELS: dict[int, str] = {
    0: "units:temperature",
    1: "units:pressure",
    3: "domain:economics",
    4: "domain:composition",
    5: "domain:exergy_quality",
    6: "domain:dead_state_t0",
    8: "domain:real_fluid",
    9: "domain:ideal_gas",
    10: "domain:power_cycle",
    11: "domain:turbomachinery",
    12: "domain:phase_check",
    13: "domain:sub_ambient_cooling",
    14: "domain:thermal_cascade",
    15: "domain:thermal_pinch",
    16: "domain:ledger_db",
    17: "domain:f0_blindness",
    18: "domain:ledger_aggregate",
    19: "domain:electrification",
    24: "domain:circularity",
    25: "domain:byproduct",
    26: "domain:biosphere",
    27: "domain:public_health",
    28: "domain:stranded_asset",
    29: "domain:material_design",
    30: "domain:system_design",
    31: "domain:open_world_api",
    33: "domain:supply_matching",
    34: "domain:decision_policy",
    35: "domain:capital_mckp",
    36: "domain:voi_audit",
}

_STATE_KEY_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "T",
        (
            "t_c",
            "t_k",
            "temp_c",
            "temp_k",
            "temperature_c",
            "temperature_k",
            "source_c",
            "t1_c",
            "t",
        ),
    ),
    (
        "P",
        (
            "p_kpa",
            "p_pa",
            "p_bar",
            "p_mpa",
            "pressure_kpa",
            "pressure_pa",
            "pressure_bar",
            "p",
        ),
    ),
    ("Q", ("q", "quality", "vapor_quality", "x")),
    ("h", ("h_kj_kg", "h_j_kg", "enthalpy", "h")),
    ("s", ("s_kj_kg_k", "s_j_kg_k", "entropy", "s")),
    ("rho", ("rho", "density")),
)

_MAX_STR_LEN = 400


@dataclass(frozen=True)
class CallContext:
    """Deterministic symbolic context u(x) for one Exergy Lab MCP tool call."""

    tool_id: str
    context_key: str
    arg_shape: dict[str, str]
    state_pair: str
    fluid_class: str
    regime: str
    record_tier: str
    prev_tool: str
    intent_tags: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool_id": self.tool_id,
            "context_key": self.context_key,
            "arg_shape": self.arg_shape,
            "state_pair": self.state_pair,
            "fluid_class": self.fluid_class,
            "regime": self.regime,
            "record_tier": self.record_tier,
            "prev_tool": self.prev_tool,
            "intent_tags": list(self.intent_tags),
        }


def _json_type(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "bool"
    if isinstance(val, int):
        return "int"
    if isinstance(val, float):
        return "float"
    if isinstance(val, str):
        return "str"
    if isinstance(val, list):
        return "list"
    if isinstance(val, dict):
        return "dict"
    return type(val).__name__


def sanitize_value(val: Any, *, key_name: str = "", depth: int = 0) -> Any:
    """Redact secrets and bound payload sizes before SQLite persistence."""
    if key_name and _SECRET_KEY_RE.search(key_name):
        return "[REDACTED]"
    if depth > 5:
        return "[TRUNCATED]"
    if isinstance(val, str):
        return (
            val if len(val) <= _MAX_STR_LEN else f"{val[:_MAX_STR_LEN]}...[truncated]"
        )
    if isinstance(val, dict):
        return {
            str(k): sanitize_value(v, key_name=str(k), depth=depth + 1)
            for k, v in list(val.items())[:40]
            if str(k) != "_memory_override"
        }
    if isinstance(val, list):
        return [sanitize_value(item, depth=depth + 1) for item in val[:30]]
    if isinstance(val, (int, float, bool)) or val is None:
        return val
    return str(val)[:_MAX_STR_LEN]


def sanitize_arguments(arguments: dict[str, Any] | None) -> dict[str, Any]:
    """Return a clean, secret-redacted copy of tool arguments."""
    if not isinstance(arguments, dict):
        return {}
    cleaned = sanitize_value(arguments, depth=0)
    return cleaned if isinstance(cleaned, dict) else {}


def _detect_state_pair(arguments: dict[str, Any]) -> str:
    low_keys = {str(k).lower() for k in arguments if str(k) != "_memory_override"}
    found: list[str] = []
    for sym, aliases in _STATE_KEY_GROUPS:
        if any(alias in low_keys for alias in aliases):
            found.append(sym)
    if len(found) >= 2:
        return f"({','.join(found[:2])})"
    if len(found) == 1:
        return f"({found[0]})"
    # Check explicit state pair arguments like input_pair="PT" or pair="PS"
    for key in ("input_pair", "state_pair", "pair"):
        raw = arguments.get(key)
        if isinstance(raw, str) and 2 <= len(raw.strip()) <= 6:
            return f"({raw.strip().upper()})"
    return "none"


def _detect_fluid_class(arguments: dict[str, Any]) -> str:
    for key in (
        "fluid",
        "fluid_name",
        "medium",
        "substance",
        "working_fluid",
        "refrigerant",
    ):
        raw = arguments.get(key)
        if isinstance(raw, str) and raw.strip():
            norm = raw.strip().lower().replace(" ", "_").replace("-", "")
            if norm in _HUMID_AIR_FLUIDS or "humid" in norm or "moist" in norm:
                return "humid_air"
            if "ideal" in norm:
                return "ideal_gas"
            if norm in _COOLPROP_FLUIDS:
                return "real_fluid_coolprop"
            return "custom_fluid"
    return "none"


def _extract_temp_c(arguments: dict[str, Any]) -> float | None:
    for key in ("t_c", "temp_c", "temperature_c", "source_c", "t1_c", "inlet_c"):
        val = arguments.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return float(val)
    for key in ("t_k", "temp_k", "temperature_k", "t1_k"):
        val = arguments.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return float(val) - 273.15
    return None


def _extract_pressure_kpa(arguments: dict[str, Any]) -> float | None:
    for key, scale in (
        ("p_kpa", 1.0),
        ("pressure_kpa", 1.0),
        ("p_bar", 100.0),
        ("pressure_bar", 100.0),
        ("p_mpa", 1000.0),
        ("pressure_mpa", 1000.0),
        ("p_pa", 0.001),
        ("pressure_pa", 0.001),
    ):
        val = arguments.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return float(val) * scale
    return None


def _detect_regime(arguments: dict[str, Any], fluid_class: str) -> str:
    temp_c = _extract_temp_c(arguments)
    p_kpa = _extract_pressure_kpa(arguments)
    if p_kpa is not None and p_kpa >= 7_400.0 and fluid_class == "real_fluid_coolprop":
        return "supercritical"
    if temp_c is None:
        return "none"
    if temp_c < -50.0:
        return "cryogenic"
    if temp_c < 15.0:
        return "sub_ambient"
    if temp_c <= 100.0:
        return "low_temp"
    if temp_c <= 400.0:
        return "medium_temp"
    return "high_temp"


def _detect_record_tier(arguments: dict[str, Any]) -> str:
    for key in ("temperature_basis", "fidelity", "fidelity_tier", "tier"):
        raw = arguments.get(key)
        if isinstance(raw, str):
            low = raw.strip().lower()
            if low in {"not_stated", "f0", "unknown", "blind"}:
                return "F0_blind"
            if low in {"f1", "f2", "f3", "stated", "measured"}:
                return "F1_F3_stated"
    return "none"


def extract_task_buckets(task: str) -> list[str]:
    """Extract deterministic structural domain buckets from a natural-language task."""
    if not isinstance(task, str) or not task.strip():
        return []
    buckets: list[str] = []
    for idx, label in _CUE_BUCKET_LABELS.items():
        if idx < len(_CUE_PATTERNS) and _CUE_PATTERNS[idx].search(task):
            buckets.append(label)
    return buckets[:8]


def extract_call_context(
    tool_id: str,
    arguments: dict[str, Any] | None,
    *,
    prev_tool: str = "",
    task_hint: str = "",
) -> CallContext:
    """Compute the deterministic symbolic context u(x) for an MCP tool invocation."""
    args = arguments if isinstance(arguments, dict) else {}
    arg_shape = {
        str(k): _json_type(v)
        for k, v in sorted(args.items())
        if str(k) != "_memory_override"
    }
    state_pair = _detect_state_pair(args)
    fluid_class = _detect_fluid_class(args)
    regime = _detect_regime(args, fluid_class)
    record_tier = _detect_record_tier(args)

    tags: list[str] = [f"tool:{tool_id}"]
    if "/" in tool_id:
        tags.append(f"server:{tool_id.split('/', 1)[0]}")
    if state_pair != "none":
        tags.append(f"state_pair:{state_pair}")
    if fluid_class != "none":
        tags.append(f"fluid_class:{fluid_class}")
    if regime != "none":
        tags.append(f"regime:{regime}")
    if record_tier != "none":
        tags.append(f"tier:{record_tier}")
    if task_hint:
        for b in extract_task_buckets(task_hint):
            if b not in tags:
                tags.append(b)

    key_payload = {
        "tool_id": tool_id,
        "arg_keys": sorted(arg_shape.keys()),
        "state_pair": state_pair,
        "fluid_class": fluid_class,
        "regime": regime,
        "record_tier": record_tier,
    }
    digest = hashlib.sha256(
        json.dumps(key_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:16]

    return CallContext(
        tool_id=tool_id,
        context_key=digest,
        arg_shape=arg_shape,
        state_pair=state_pair,
        fluid_class=fluid_class,
        regime=regime,
        record_tier=record_tier,
        prev_tool=prev_tool,
        intent_tags=tuple(tags),
    )


def classify_error(
    error_text: str,
    structured: dict[str, Any] | None = None,
) -> str:
    """Classify an MCP tool failure into a canonical deterministic error class."""
    if isinstance(structured, dict):
        if structured.get("blocked_by_memory"):
            return "memory_blocked"
        if structured.get("preflight_failed"):
            if structured.get("enum_violations"):
                return "schema_enum"
            if structured.get("unknown_arguments"):
                return "schema_unknown_arg"
            if structured.get("missing_required"):
                return "schema_missing_arg"
            if structured.get("type_mismatches"):
                return "schema_type"
            return "schema"

    low = (error_text or "").lower()
    if any(
        tok in low
        for tok in (
            "unknown fluid",
            "initialize failed for backend",
            "was not found in",
            "fluid name",
            "invalid fluid",
        )
    ):
        return "fluid_alias"
    if any(
        tok in low
        for tok in (
            "two-phase",
            "saturation",
            "coolprop",
            "propssi",
            "state pair",
            "out of range",
            "subcritical",
            "supercritical",
            "phase",
        )
    ):
        return "eos_domain"
    if any(
        tok in low for tok in ("f0", "not_stated", "unstated temperature", "blindness")
    ):
        return "f0_guard"
    if any(
        tok in low
        for tok in (
            "kelvin",
            "celsius",
            "negative pressure",
            "below absolute zero",
            "must be > 0",
            "must be positive",
            "unit",
        )
    ):
        return "unit_range"
    if any(
        tok in low
        for tok in (
            "missing required",
            "unexpected keyword",
            "invalid enum",
            "validation",
        )
    ):
        return "schema"
    return "runtime"
