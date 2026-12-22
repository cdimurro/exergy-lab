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


def dedupe_shared_schemas(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Replace array items that repeat another exposed tool's whole argument object.

    Information Physics allocate_portfolio embeds the full evaluate_case schema,
    about 2,000 tokens that the same tool list already carries.
    """
    by_props = {
        json.dumps(t["inputSchema"]["properties"], sort_keys=True): t["name"]
        for t in tools
        if len(t.get("inputSchema", {}).get("properties", {})) >= 8
    }
    for tool in tools:
        for prop in tool.get("inputSchema", {}).get("properties", {}).values():
            items = prop.get("items") if isinstance(prop, dict) else None
            if not isinstance(items, dict) or "properties" not in items:
                continue
            twin = by_props.get(json.dumps(items["properties"], sort_keys=True))
            if twin and twin != tool["name"]:
                prop["items"] = {
                    "type": "object",
                    "required": items.get("required", []),
                    "description": f"Same object as the {twin} arguments.",
                }
    return tools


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
        summary="Active 5-tool gateway (~94% fewer tokens) routing, invoking, and pipelining all 60 tools.",
        instructions=(
            "Exergy Lab Virtual MCP Router Gateway v2. Call recommend_exergy_tools first to "
            "rank tools and get verified example_args, inspect_exergy_tool_profile for schemas, "
            "then call_exergy_tool (offline), call_open_world_exergy_tool (live APIs), or "
            "run_exergy_pipeline to chain multiple cross-layer steps in one call via $steps/$prev."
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
        summary="10 evidence-audit, case-decision, check-pricing, allocation, capture-gap, brief, passport, and economics tools.",
        instructions=(
            "Exergy Lab Capital Decision vMCP. Use audit_evidence to check what current "
            "data can distinguish, evaluate_case for single decisions, allocate_portfolio "
            "for budgets, price_measurement/rank_measurements to price checks, render_decision_brief to write up results, audit_capture_gap for claimed value, and seal_passport/"
            "verify_passport for records. Show decision_record.display verbatim and never "
            "offset a breached or unverified safety/permit limit with money."
        ),
        passthrough=(
            "information-physics/audit_evidence",
            "information-physics/evaluate_case",
            "information-physics/price_measurement",
            "information-physics/rank_measurements",
            "information-physics/allocate_portfolio",
            "information-physics/audit_capture_gap",
            "information-physics/render_decision_brief",
            "information-physics/seal_passport",
            "information-physics/verify_passport",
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
    "datacenter-cooling": VmcpProfile(
        name="datacenter-cooling",
        summary="8 AI data-center liquid cooling, psychrometrics, thermal stack & decision tools.",
        instructions=(
            "Exergy Lab Data Center & HVAC Cooling vMCP (canonical T0 = 20.0 C). Use "
            "calculate_stream for humid_air HAPropsSI psychrometrics and coolant states, "
            "optimize_system_design with datacenter_liquid_cooling or hvac_psychrometric_ahu, "
            "optimize_material_design (mode='thermal_stack') for chip-to-coolant interfaces, "
            "and evaluate_case for PUE/heat-reuse capex decisions."
        ),
        passthrough=(
            "quantity-and-quality/calculate_stream",
            "quantity-and-quality/cooling_exergy",
            "quantity-and-quality/thermal_exergy",
            "quantity-and-quality/assess_exergy_match",
            "exergy-imperative/optimize_system_design",
            "exergy-imperative/optimize_thermal_pinch",
            "exergy-imperative/optimize_material_design",
            "information-physics/evaluate_case",
        ),
        compact_schemas=True,
    ),
    "steam-cycles": VmcpProfile(
        name="steam-cycles",
        summary="7 real-fluid CoolProp (P,h)/(P,s)/(h,s) steam/power cycle & pinch tools.",
        instructions=(
            "Exergy Lab Steam & Power Cycles vMCP. Use calculate_stream with native 2-of-6 "
            "CoolProp state pairs ((P,h), (P,s), (h,s), (T,s)) and isentropic component_type "
            "(turbine/compressor/pump/valve), plus optimize_system_design (including "
            "mode='combustion') and optimize_thermal_pinch (piecewise/phase-change + HEN)."
        ),
        passthrough=(
            "quantity-and-quality/calculate_stream",
            "quantity-and-quality/thermal_exergy",
            "quantity-and-quality/assess_exergy_match",
            "quantity-and-quality/thermal_cascade_match",
            "exergy-imperative/optimize_system_design",
            "exergy-imperative/optimize_thermal_pinch",
            "exergy-imperative/analyze_system",
        ),
        offline_only=True,
        compact_schemas=True,
    ),
    "hydrogen-ccs": VmcpProfile(
        name="hydrogen-ccs",
        summary="7 hydrogen, DAC/CCS, syn/biofuel, gas-mixture & separation work tools.",
        instructions=(
            "Exergy Lab Hydrogen, CCS & Synthetic Fuels vMCP. Use calculate_stream with "
            "mixture_components and isentropic compression/liquefaction, minimum_separation_work "
            "(multi-component/wt%), optimize_system_design (hydrogen_compression_liquefaction, "
            "direct_air_capture_ccs, power_to_methane_sabatier, saf_alcohol_to_jet), and "
            "evaluate_case / evaluate_project_economics."
        ),
        passthrough=(
            "quantity-and-quality/calculate_stream",
            "quantity-and-quality/minimum_separation_work",
            "exergy-imperative/optimize_system_design",
            "exergy-imperative/screen_material_circularity_tool",
            "exergy-imperative/evaluate_project_economics",
            "information-physics/evaluate_case",
            "information-physics/allocate_portfolio",
        ),
        compact_schemas=True,
    ),
    "solar-storage": VmcpProfile(
        name="solar-storage",
        summary="8 Solar PV/PVT, BESS/Carnot/thermal storage, seasonal T0 & phased capex tools.",
        instructions=(
            "Exergy Lab Solar PV & Energy Storage vMCP. Use optimize_system_design "
            "(solar_pv_system, grid_energy_storage, carnot_battery_ptes), exergy-ledger "
            "screen_thermal_storage & recompute_t0_preview (with seasonal climate_profile), "
            "and allocate_portfolio (with multi-period phased MCKP budgets)."
        ),
        passthrough=(
            "quantity-and-quality/calculate_stream",
            "quantity-and-quality/thermal_exergy",
            "quantity-and-quality/account_energy",
            "exergy-ledger/screen_thermal_storage",
            "exergy-ledger/recompute_t0_preview",
            "exergy-imperative/optimize_system_design",
            "exergy-imperative/evaluate_project_economics",
            "information-physics/allocate_portfolio",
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


def compose_vmcp_profiles(names: list[str]) -> VmcpProfile:
    """Merge 2+ named vMCP profiles into one deduplicated composable profile."""
    parts = [VMCP_PROFILES[n] for n in names]
    passthrough: list[str] = []
    exclude: list[str] = []
    vtools: list[VirtualToolSpec] = []
    seen_vt: set[str] = set()
    for p in parts:
        for pat in p.passthrough:
            if pat not in passthrough:
                passthrough.append(pat)
        for ex in p.exclude:
            if ex not in exclude:
                exclude.append(ex)
        for vt in p.virtual_tools:
            if vt.name not in seen_vt:
                seen_vt.add(vt.name)
                vtools.append(vt)
    merged_name = "+".join(p.name for p in parts)
    return VmcpProfile(
        name=merged_name,
        summary=f"Composed profile ({merged_name}): "
        + "; ".join(p.summary for p in parts),
        instructions=" ".join(p.instructions for p in parts if p.instructions),
        passthrough=tuple(passthrough),
        exclude=tuple(exclude),
        virtual_tools=tuple(vtools),
        include_router_tools=any(p.include_router_tools for p in parts),
        active_router_dispatch=any(p.active_router_dispatch for p in parts),
        offline_only=all(p.offline_only for p in parts),
        compact_schemas=all(p.compact_schemas for p in parts),
    )


def get_vmcp_profile(name: str) -> VmcpProfile:
    raw = name.strip()
    if "+" in raw:
        parts = [p.strip() for p in raw.split("+") if p.strip()]
        if len(parts) < 2:
            raise ValueError(f"Invalid composed vMCP profile {name!r}.")
        for p in parts:
            if p not in VMCP_PROFILES:
                valid = ", ".join(sorted(VMCP_PROFILES))
                raise ValueError(
                    f"Unknown vMCP profile {p!r} in {name!r}; expected one of: {valid}."
                )
        return compose_vmcp_profiles(parts)
    if raw not in VMCP_PROFILES:
        valid = ", ".join(sorted(VMCP_PROFILES))
        raise ValueError(f"Unknown vMCP profile {name!r}; expected one of: {valid}.")
    return VMCP_PROFILES[raw]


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
