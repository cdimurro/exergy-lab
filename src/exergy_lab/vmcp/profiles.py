"""Built-in JTBD vMCP profiles, custom JSON manifest loader, and schema compaction."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class VirtualToolSpec:
    """Port-style virtual tool wrapper: rename, narrow, hide, or lock arguments."""

    name: str
    target: str
    description: str | None = None
    locked_args: dict[str, Any] = field(default_factory=dict)
    allowed_values: dict[str, tuple[Any, ...]] = field(default_factory=dict)
    hidden_args: tuple[str, ...] = ()


@dataclass(frozen=True)
class VmcpProfile:
    """Declarative Virtual MCP (vMCP) endpoint specification."""

    name: str
    summary: str
    instructions: str
    passthrough: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    virtual_tools: tuple[VirtualToolSpec, ...] = ()
    include_router_tools: bool = False
    active_router_dispatch: bool = False
    offline_only: bool = False
    compact_schemas: bool = True


def _trim_text(text: str, max_len: int) -> str:
    clean = " ".join(text.split())
    if len(clean) <= max_len:
        return clean
    sentence = clean.split(". ")[0]
    if 20 <= len(sentence) <= max_len:
        return sentence.rstrip(".") + "."
    return clean[: max_len - 1].rstrip() + "…"


def _compact_schema_node(node: Any, *, depth: int = 0) -> Any:
    if isinstance(node, list):
        return [_compact_schema_node(item, depth=depth + 1) for item in node]
    if not isinstance(node, dict):
        return node
    out: dict[str, Any] = {}
    for key, val in node.items():
        # Pydantic/FastMCP emit redundant "title" on every field; omit to save tokens.
        if key == "title" and depth > 0:
            continue
        if key == "description" and isinstance(val, str):
            out[key] = _trim_text(val, 140 if depth <= 1 else 100)
            continue
        out[key] = _compact_schema_node(val, depth=depth + 1)
    return out


def compact_tool_schema(tool: dict[str, Any]) -> dict[str, Any]:
    """Return a compacted copy of an MCP tool spec while preserving full contract."""
    cloned = copy.deepcopy(tool)
    if isinstance(cloned.get("description"), str):
        cloned["description"] = _trim_text(cloned["description"], 260)
    if isinstance(cloned.get("inputSchema"), dict):
        cloned["inputSchema"] = _compact_schema_node(cloned["inputSchema"], depth=0)
    # Remove outputSchema if present to avoid duplicating large response schemas in context.
    cloned.pop("outputSchema", None)
    return cloned


def apply_virtual_tool_spec(
    base_tool: dict[str, Any], spec: VirtualToolSpec
) -> dict[str, Any]:
    """Shape a base MCP tool according to a VirtualToolSpec (rename/lock/narrow/hide)."""
    tool = copy.deepcopy(base_tool)
    tool["name"] = spec.name
    if spec.description:
        tool["description"] = spec.description

    schema = tool.get("inputSchema")
    if isinstance(schema, dict):
        props = dict(schema.get("properties") or {})
        required = list(schema.get("required") or [])
        to_remove = set(spec.locked_args.keys()) | set(spec.hidden_args)
        for arg in to_remove:
            props.pop(arg, None)
            if arg in required:
                required.remove(arg)
        for arg, allowed in spec.allowed_values.items():
            if arg in props and isinstance(props[arg], dict):
                props[arg] = dict(props[arg])
                props[arg]["enum"] = list(allowed)
        schema["properties"] = props
        if required:
            schema["required"] = required
        elif "required" in schema:
            schema.pop("required", None)
        tool["inputSchema"] = schema
    return tool


VMCP_PROFILES: dict[str, VmcpProfile] = {
    "router": VmcpProfile(
        name="router",
        summary="Active 4-tool gateway (~95% fewer tokens) routing and invoking all 60 tools.",
        instructions=(
            "Exergy Lab Virtual MCP Router Gateway. Call recommend_exergy_tools first to "
            "rank the right tools and get verified example_args, inspect_exergy_tool_profile "
            "for exact schema details, then call_exergy_tool (offline deterministic tools) "
            "or call_open_world_exergy_tool (live scientific API / cache tools) to execute."
        ),
        include_router_tools=True,
        active_router_dispatch=True,
        compact_schemas=True,
    ),
    "physics-core": VmcpProfile(
        name="physics-core",
        summary="10 core offline thermodynamic and notation tools (~90% fewer tokens).",
        instructions=(
            "Exergy Lab Physics Core vMCP (canonical T0 = 20.0 C). All tools are offline, "
            "read-only, and deterministic. Never guess temperatures for F0 blind streams."
        ),
        passthrough=(
            "quantity-and-quality/calculate_stream",
            "quantity-and-quality/account_energy",
            "quantity-and-quality/thermal_exergy",
            "quantity-and-quality/cooling_exergy",
            "quantity-and-quality/assess_exergy_match",
            "quantity-and-quality/thermal_cascade_match",
            "quantity-and-quality/minimum_separation_work",
            "quantity-and-quality/circularity_exergy_advantage",
            "exergy-ledger/resolve_temperature_state",
            "exergy-ledger/verify_notation",
        ),
        offline_only=True,
        compact_schemas=True,
    ),
    "thermal-pinch": VmcpProfile(
        name="thermal-pinch",
        summary="8 process-heat, electrification, storage, and pinch tools (~93% fewer tokens).",
        instructions=(
            "Exergy Lab Thermal & Pinch Audit vMCP. Chain Ledger electrification/storage "
            "screening -> Q&Q thermal/cascade exergy -> Imperative pinch & exergy matching."
        ),
        passthrough=(
            "quantity-and-quality/thermal_exergy",
            "quantity-and-quality/cooling_exergy",
            "quantity-and-quality/assess_exergy_match",
            "quantity-and-quality/thermal_cascade_match",
            "exergy-ledger/find_electrification_opportunities",
            "exergy-ledger/screen_thermal_storage",
            "exergy-imperative/optimize_thermal_pinch",
            "exergy-imperative/optimize_exergy_matching_tool",
        ),
        compact_schemas=True,
    ),
    "circularity-esg": VmcpProfile(
        name="circularity-esg",
        summary="8 circularity, industrial symbiosis, biosphere, and health tools (~90% fewer tokens).",
        instructions=(
            "Exergy Lab Circularity & ESG vMCP. Keep thermodynamic exergy, pollutant "
            "hazard screens, and circularity metrics strictly separated."
        ),
        passthrough=(
            "quantity-and-quality/minimum_separation_work",
            "quantity-and-quality/circularity_exergy_advantage",
            "exergy-ledger/query_material_circularity",
            "exergy-ledger/query_biosphere_restoration",
            "exergy-ledger/match_symbiosis",
            "exergy-imperative/screen_material_circularity_tool",
            "exergy-imperative/assess_biosphere_impact_tool",
            "exergy-imperative/estimate_public_health_benefits",
        ),
        compact_schemas=True,
    ),
    "capital-decision": VmcpProfile(
        name="capital-decision",
        summary="6 Value-of-Information, MCKP capital allocation, and economics tools (~78% fewer tokens).",
        instructions=(
            "Exergy Lab Capital Decision vMCP. Use evaluate_decision_policy for single "
            "decisions (act_now vs check_first), allocate_decision_portfolio for budgets, "
            "and preserve non-compensatory safety/permit guardrails."
        ),
        passthrough=(
            "information-physics/evaluate_decision_policy",
            "information-physics/allocate_decision_portfolio",
            "information-physics/price_measurement",
            "information-physics/export_value_case",
            "information-physics/verify_value_case",
            "exergy-imperative/evaluate_project_economics",
        ),
        offline_only=True,
        compact_schemas=True,
    ),
    "offline-strict": VmcpProfile(
        name="offline-strict",
        summary="All offline tools with open-world APIs blocked and run_workflow locked to dry-run.",
        instructions=(
            "Exergy Lab Offline-Strict vMCP. Live-network open-world tools are excluded, "
            "and run_workflow_dry_run enforces mode='dry-run' on every call."
        ),
        passthrough=(
            "quantity-and-quality/*",
            "exergy-ledger/*",
            "exergy-imperative/*",
            "information-physics/*",
        ),
        exclude=("exergy-imperative/run_workflow",),
        virtual_tools=(
            VirtualToolSpec(
                name="run_workflow_dry_run",
                target="exergy-imperative/run_workflow",
                description=(
                    "Validate and dry-run an exergy-imperative engineering recipe with "
                    "mode locked to 'dry-run' (no file writes permitted)."
                ),
                locked_args={"mode": "dry-run"},
            ),
        ),
        offline_only=True,
        compact_schemas=True,
    ),
    "full": VmcpProfile(
        name="full",
        summary="All 62 Exergy Lab tools in 1 single process with compacted schemas.",
        instructions=(
            "Exergy Lab Full Single-Process vMCP exposing all 60 domain tools and "
            "2 Decision Router tools from one stdio server."
        ),
        passthrough=(
            "quantity-and-quality/*",
            "exergy-ledger/*",
            "exergy-imperative/*",
            "information-physics/*",
        ),
        include_router_tools=True,
        compact_schemas=True,
    ),
}


def get_vmcp_profile(name: str) -> VmcpProfile:
    if name not in VMCP_PROFILES:
        valid = ", ".join(sorted(VMCP_PROFILES))
        raise ValueError(f"Unknown vMCP profile {name!r}; expected one of: {valid}.")
    return VMCP_PROFILES[name]


def list_vmcp_profiles() -> tuple[VmcpProfile, ...]:
    return tuple(VMCP_PROFILES.values())


def load_vmcp_manifest(path: str | Path) -> VmcpProfile:
    """Load a user-defined JSON vMCP manifest (passthrough globs + virtual_tools)."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("vMCP manifest must be a JSON object.")
    name = str(raw.get("name") or Path(path).stem)
    vtools: list[VirtualToolSpec] = []
    for item in raw.get("virtual_tools") or []:
        if not isinstance(item, dict) or not item.get("name") or not item.get("target"):
            raise ValueError("Each virtual_tools entry requires 'name' and 'target'.")
        allowed = {
            k: tuple(v)
            for k, v in (item.get("allowed_values") or {}).items()
            if isinstance(v, list)
        }
        vtools.append(
            VirtualToolSpec(
                name=str(item["name"]),
                target=str(item["target"]),
                description=item.get("description"),
                locked_args=dict(item.get("locked_args") or {}),
                allowed_values=allowed,
                hidden_args=tuple(item.get("hidden_args") or ()),
            )
        )
    return VmcpProfile(
        name=name,
        summary=str(raw.get("summary") or f"Custom vMCP profile '{name}'"),
        instructions=str(raw.get("instructions") or ""),
        passthrough=tuple(raw.get("passthrough") or ()),
        exclude=tuple(raw.get("exclude") or ()),
        virtual_tools=tuple(vtools),
        include_router_tools=bool(raw.get("include_router_tools", False)),
        active_router_dispatch=bool(raw.get("active_router_dispatch", False)),
        offline_only=bool(raw.get("offline_only", False)),
        compact_schemas=bool(raw.get("compact_schemas", True)),
    )
