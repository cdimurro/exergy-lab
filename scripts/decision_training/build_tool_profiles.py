"""Build and schema-verify src/exergy_lab/data/tool_profiles.json for all 60 MCP tools."""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path
from typing import Any

from example_args import TOOL_INPUT_SPECS
from profiles_l2_l3 import PROFILES_L2_L3
from profiles_l4_l5 import PROFILES_L4_L5

REPO_ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT_PATH = Path(tempfile.gettempdir()) / "exergy_60_tools_snapshot.json"
OUTPUT_PATH = REPO_ROOT / "src" / "exergy_lab" / "data" / "tool_profiles.json"

SERVER_ORDER = (
    "quantity-and-quality",
    "exergy-ledger",
    "exergy-imperative",
    "information-physics",
)

_UNIT_SUFFIX_RE = re.compile(
    r"_(?:c|k|pa|bar_abs|bar_gauge|bar_g|psi_g|mwh|kwh|kw|w|mj|kj|kg|tonnes|km|m2|m3_per_s|"
    r"wt_pct|g_per_mol|mj_per_kg|mwh_ex|mwh_per_t|usd|usd_per_t|usd_per_yr|years|km2|kw_per_k|"
    r"w_m2k|tco2e_per_mwh|mwh_ex_per_t_km|usd_per_t_km|tco2e_per_t_km)$",
    re.IGNORECASE,
)


def _extract_schema_metadata(schema: dict[str, Any]) -> dict[str, Any]:
    """Extract declared enums, numeric bounds, defaults, and unit-bearing arg names."""
    props = schema.get("properties") or {}
    enums: dict[str, list[Any]] = {}
    bounds: dict[str, dict[str, Any]] = {}
    unit_args: list[str] = []
    for name, spec in props.items():
        if not isinstance(spec, dict):
            continue
        if isinstance(spec.get("enum"), list) and spec["enum"]:
            enums[name] = list(spec["enum"])
        bnd: dict[str, Any] = {}
        if "minimum" in spec:
            bnd["min"] = spec["minimum"]
        if "maximum" in spec:
            bnd["max"] = spec["maximum"]
        if bnd:
            bounds[name] = bnd
        if _UNIT_SUFFIX_RE.search(name):
            unit_args.append(name)
    out: dict[str, Any] = {}
    if enums:
        out["enums"] = enums
    if bounds:
        out["bounds"] = bounds
    if unit_args:
        out["unit_args"] = unit_args
    return out


def main() -> None:
    snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    metadata = {**PROFILES_L2_L3, **PROFILES_L4_L5}

    live_ids: list[str] = []
    profiles: list[dict[str, Any]] = []
    for server in SERVER_ORDER:
        for spec in snapshot[server]:
            name = spec["name"]
            tool_id = f"{server}/{name}"
            live_ids.append(tool_id)
            if tool_id not in metadata:
                raise KeyError(f"Missing profile metadata for live MCP tool {tool_id!r}")
            schema = spec.get("inputSchema") or {}
            req = list(schema.get("required") or [])
            props = list((schema.get("properties") or {}).keys())
            opt = [p for p in props if p not in req]
            desc = " ".join((spec.get("description") or "").split())
            first_sentence = desc.split(". ")[0].rstrip(".") + "." if desc else ""
            meta = metadata[tool_id]
            input_spec = TOOL_INPUT_SPECS.get(tool_id, {})
            schema_meta = _extract_schema_metadata(schema)
            entry: dict[str, Any] = {
                "tool_id": tool_id,
                "server": server,
                "name": name,
                "layer": meta["layer"],
                "category": meta["category"],
                "summary": first_sentence,
                "description": desc,
                "required_args": req,
                "optional_args": opt,
                "accuracy_class": meta["accuracy_class"],
                "accuracy_notes": meta["accuracy_notes"],
                "latency_class": meta["latency_class"],
                "typical_latency_ms": meta["typical_latency_ms"],
                "network_behavior": meta["network_behavior"],
                "valid_domain": meta["valid_domain"],
                "limitations": meta["limitations"],
                "common_pitfalls": meta["common_pitfalls"],
                "pairs_with": meta["pairs_with"],
                "schema_metadata": schema_meta,
                "input_hints": list(input_spec.get("input_hints") or []),
            }
            if "example_args" in input_spec:
                entry["example_args"] = input_spec["example_args"]
            if "secondary_example_args" in input_spec:
                entry["secondary_example_args"] = input_spec["secondary_example_args"]
            profiles.append(entry)

    extra = set(metadata) - set(live_ids)
    if extra:
        raise ValueError(f"Metadata contains unknown tools not in live snapshot: {sorted(extra)}")
    extra_examples = set(TOOL_INPUT_SPECS) - set(live_ids)
    if extra_examples:
        raise ValueError(f"TOOL_INPUT_SPECS has unknown tools: {sorted(extra_examples)}")
    if len(profiles) != 60:
        raise ValueError(f"Expected exactly 60 tool profiles, got {len(profiles)}")

    # Verify all pairs_with references point to valid tool_ids
    valid_set = set(live_ids)
    for prof in profiles:
        bad = [ref for ref in prof["pairs_with"] if ref not in valid_set]
        if bad:
            raise ValueError(f"{prof['tool_id']} has invalid pairs_with refs: {bad}")

    payload = {
        "schema_version": 2,
        "tool_count": len(profiles),
        "servers": {srv: len(snapshot[srv]) for srv in SERVER_ORDER},
        "tools": profiles,
    }
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    n_ex = sum(1 for p in profiles if "example_args" in p)
    print(f"Wrote {OUTPUT_PATH} ({len(profiles)} tools, {n_ex} with verified example_args)")


if __name__ == "__main__":
    main()
