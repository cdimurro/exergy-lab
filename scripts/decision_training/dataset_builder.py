"""Build grouped, leakage-free train/val/test datasets + zero-shot official benchmark eval set."""

from __future__ import annotations

import json
import random
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from templates_chains_abstain import ABSTENTION_TEMPLATES, CHAIN_TEMPLATES  # noqa: E402
from templates_l2_l3 import TOOL_TEMPLATES_L2_L3  # noqa: E402
from templates_l4_l5 import TOOL_TEMPLATES_L4_L5  # noqa: E402

from exergy_lab.decision.catalog import (  # noqa: E402
    load_tool_profiles,
    tool_id_order,
    tool_prototype_text,
)
from exergy_lab.decision.schema import ABSTENTION_MODES, RISK_FLAGS, WORKFLOW_MODES  # noqa: E402

SLOTS: dict[str, list[Any]] = {
    "mass": [1.0, 2.5, 5.0, 10.0, 25.0, 100.0],
    "fluid": ["IF97::Water", "Water", "steam"],
    "refrig": ["R134a", "R-134a", "Ammonia", "CO2"],
    "p_bar": [1, 2, 5, 10, 15, 25, 40, 60],
    "p_kpa": [100, 150, 300, 500, 800, 1200, 2600, 4000],
    "p_mpa": [0.5, 1.0, 2.0, 4.0, 6.0, 10.0],
    "p_mpa_lo": [0.1, 0.12, 0.15, 0.2],
    "p_barg": [2.5, 4.0, 6.0, 8.0, 10.0, 12.0],
    "p_psig": [30, 60, 100, 125, 150],
    "t0": [20.0, 25.0, 15.0],
    "t0_alt": [0.0, 5.0, 10.0, 30.0, 35.0],
    "t_hot": [250, 320, 400, 480, 550],
    "t_very_hot": [750, 850, 900, 1000, 1100],
    "t_mid": [140, 165, 180, 210],
    "t_low": [65, 75, 85, 95],
    "t_ret": [40, 50, 55, 60],
    "t_cold": [-25, -18, -10, -5, 2, 5],
    "t_chill": [4, 6, 8, 12],
    "t_cryo": [-160, -196, -80],
    "t_amb": [25, 30, 35, 38],
    "t_k": [620, 850, 1050, 1150, 1300],
    "t_k_lo": [290, 295, 300, 310],
    "t_rej": [35, 40, 45, 55],
    "t_riv": [15, 18, 20],
    "t_lim": [22, 24, 26],
    "flow": [5.0, 12.0, 25.0, 50.0],
    "q": [0, 1],
    "q_wet": [0.35, 0.65, 0.85, 0.92],
    "energy": [50, 250, 1000, 4500, 12000, 50000],
    "carrier": ["natural_gas", "electricity", "heat_unspecified", "steam", "biomass", "district_heat"],
    "sector": ["food_beverage", "chemicals", "pulp_paper", "metals", "cement", "textiles"],
    "geo": ["DEU", "USA", "FRA", "SWE", "FIN", "GBR", "JPN", "AUT", "PRT"],
    "src_id": ["SRC-IHEU", "SRC-EUROSTAT", "SRC-EIA", "SRC-EMBER"],
    "rec_id": ["IHEU-01887", "IHEU-00412", "EURO-01024", "EIA-00215"],
    "chain_id": ["CHN-DEU-IND-01", "CHN-USA-ELC-02", "CHN-FRA-HT-03"],
    "stage": ["primary", "final", "useful"],
    "fx": [0.18, 0.32, 0.55, 0.85, 0.932],
    "fx_hi": [0.75, 0.85, 0.95, 1.0],
    "fx_lo": [0.15, 0.2, 0.25, 0.3],
    "eta": [0.82, 0.88, 0.92],
    "eta_pct": [78, 82, 85, 88, 90, 93],
    "cop": [2.8, 3.2, 3.8, 4.5],
    "vel": [45, 60, 85, 120],
    "x_mol": [0.005, 0.01, 0.04, 0.12],
    "x_v": [0.005, 0.008, 0.015],
    "x_s": [0.75, 0.85, 0.92],
    "v_wt": [0.5, 0.8, 1.5, 2.0],
    "s_wt": [70, 80, 85, 92],
    "mm": [63.55, 58.69, 65.38, 26.98, 55.85, 44.01],
    "dg": [2.1, 4.2, 7.5, 15.6],
    "rec": [0.8, 0.85, 0.9, 0.95],
    "metal": ["copper", "nickel", "zinc", "aluminum", "steel", "lithium"],
    "mat_code": ["CU", "NI", "ZN", "AL", "FE", "LI"],
    "byprod": ["blast-furnace slag", "coal fly ash", "steel BOF slag", "red mud", "dairy whey", "anaerobic digestate"],
    "moist": [0.15, 0.35, 0.65, 0.8],
    "dist": [15, 40, 80, 150],
    "dT": [5, 10, 15, 20],
    "tons": [500, 2000, 10000, 50000],
    "land": [0.5, 2.0, 5.0, 12.0],
    "e_min": [0.14, 0.22, 0.35],
    "e_emp": [0.9, 1.4, 2.1],
    "loss_pct": [3, 5, 10, 15],
    "loss_frac": [0.03, 0.05, 0.1, 0.15],
    "price": [45, 75, 110, 160],
    "unit": ["MWh", "MMBtu", "GJ"],
    "capex_base": ["450,000", "1,200,000", "3,500,000"],
    "capex_alt": ["180,000", "650,000", "1,800,000"],
    "savings": ["65,000", "180,000", "420,000"],
    "audit_cost": ["8,500", "15,000", "25,000"],
    "budget": ["250,000", "500,000", "1,200,000"],
    "years": [10, 15, 20, 25],
    "years_early": [5, 8, 12],
    "yr_comm": [2012, 2016, 2019],
    "yr_ret": [2028, 2030, 2033],
    "disc": [6, 8, 10],
    "n_sites": [4, 5, 6, 8],
    "max_p": [2, 3, 4],
    "b_star": [3, 5, 8, 12],
    "ch_id": ["CH-METER-01", "CH-DISCLOSURE-A", "CH-AUDIT-2"],
    "thresh": [0.25, 0.5, 1000, 5000],
    "party": ["plant_operator", "local_community", "grid_operator", "regulator"],
    "case_id": ["CASE-HP-2026", "CASE-CU-001", "CASE-PINCH-04"],
    "ref_id": ["REF-STEAM-01", "REF-SOLAR-01", "REF-HP-02"],
    "topic": ["industrial steam", "heat pump", "solar", "district heating"],
    "notation": ["1.3 MWh_solar, fx = 0.932", "10 MWh_heat(150C), fx = 0.307", "5 MWh_elec, fx = 1.0"],
    "boundary": ["site_gate", "boiler_outlet", "process_header"],
    "basis": ["LHV", "HHV", "useful_thermal"],
    "group_by": ["source_id", "geo_code", "sector_code"],
    "top_n": [5, 10, 15],
    "proc_key": ["pasteurization", "drying", "sterilization", "bleaching"],
    "lat": [48.1, 37.8, 52.5, 35.7],
    "lon": [11.6, -122.4, 13.4, 139.7],
    "q_w": [500, 2500, 12000],
}

PREFIXES = [
    "",
    "Please ",
    "Can you ",
    "Help me ",
    "I need to ",
    "Using Exergy Lab, ",
    "For an industrial engineering study, ",
]

SUFFIXES = [
    "",
    " Report exact units and caveats.",
    " Keep energy quantity, exergy quality, and currency separate.",
    " Return structured results.",
]


def _fill(template: str, rng: random.Random) -> str:
    class _Picker(dict):
        def __missing__(self, key: str) -> str:
            return str(rng.choice(SLOTS[key]))

    text = template.format_map(_Picker())
    prefix = rng.choice(PREFIXES)
    if prefix and text and text[0].isupper() and not text[:4].isupper():
        text = text[0].lower() + text[1:]
    return (prefix + text + rng.choice(SUFFIXES)).strip()


def _infer_single_tool_risks(profile: dict[str, Any]) -> list[str]:
    risks: list[str] = []
    net = profile["network_behavior"]
    if net in {"live_network", "optional_live_cache"} and profile["tool_id"] in {
        "exergy-imperative/inspect_catalog",
        "exergy-imperative/optimize_material_design",
    }:
        risks.append("needs_network_lookup")
    if net == "sqlite_cache_download":
        risks.append("needs_local_sqlite_db")
    if profile["tool_id"] in {
        "information-physics/evaluate_case",
        "information-physics/allocate_portfolio",
        "information-physics/audit_capture_gap",
        "information-physics/seal_passport",
        "information-physics/price_measurement",
        "information-physics/rank_measurements",
        "information-physics/value_exergy_match",
    }:
        risks.append("has_guardrail_or_capital_stakes")
    if profile["tool_id"] == "quantity-and-quality/calculate_stream":
        risks.append("has_eos_vs_ideal_gas_trap")
    return risks


def _infer_single_tool_workflow(profile: dict[str, Any]) -> str:
    return "single_tool"


def build_datasets(seed: int = 20261216) -> dict[str, list[dict[str, Any]]]:
    rng = random.Random(seed)
    profiles = {p["tool_id"]: p for p in load_tool_profiles()}
    all_single = {**TOOL_TEMPLATES_L2_L3, **TOOL_TEMPLATES_L4_L5}
    if set(all_single) != set(tool_id_order()):
        missing = sorted(set(tool_id_order()) - set(all_single))
        extra = sorted(set(all_single) - set(tool_id_order()))
        raise ValueError(f"Template mismatch: missing={missing}, extra={extra}")

    records: list[dict[str, Any]] = []

    # 1. Single-tool families (8 families per tool: 6 train x 11, 1 val x 8, 1 test x 8)
    # Assign 6 families -> train, 1 family -> val, 1 family -> test per tool (ZERO overlap!)
    for tool_id in tool_id_order():
        prof = profiles[tool_id]
        fams = list(all_single[tool_id])
        rng.shuffle(fams)
        risks = _infer_single_tool_risks(prof)
        wf = _infer_single_tool_workflow(prof)
        for idx, (fam_suffix, tpl) in enumerate(fams):
            if idx < len(fams) - 2:
                split = "train"
                n_samples = 11
            elif idx == len(fams) - 2:
                split = "val"
                n_samples = 8
            else:
                split = "test"
                n_samples = 8
            family_id = f"single::{tool_id}::{fam_suffix}"
            for _ in range(n_samples):
                text = _fill(tpl, rng)
                # Special check: live_lookup queries get needs_network_lookup risk
                rec_risks = list(risks)
                if tool_id == "exergy-imperative/inspect_catalog" and "live_" not in fam_suffix and "open_" not in fam_suffix:
                    rec_risks = [r for r in rec_risks if r != "needs_network_lookup"]
                records.append(
                    {
                        "text": text,
                        "tools": [tool_id],
                        "workflow": wf,
                        "abstention": "use_exergy_mcp",
                        "risks": rec_risks,
                        "family_id": family_id,
                        "split": split,
                    }
                )

        # Add 2 direct schema-grounding rows to TRAIN only (anchors rare technical words)
        records.append(
            {
                "text": tool_prototype_text(prof),
                "tools": [tool_id],
                "workflow": wf,
                "abstention": "use_exergy_mcp",
                "risks": risks,
                "family_id": f"schema::{tool_id}",
                "split": "train",
            }
        )

    # 2. Multi-step chain families (strict grouped split by family_id)
    chain_by_wf: dict[str, list] = {}
    for row in CHAIN_TEMPLATES:
        chain_by_wf.setdefault(row[3], []).append(row)
    for wf_key, fam_list in chain_by_wf.items():
        rng.shuffle(fam_list)
        for idx, (fid, tpl, tlist, wf, ab, rks) in enumerate(fam_list):
            if len(fam_list) >= 3 and idx == len(fam_list) - 1:
                split, n_samples = "test", 14
            elif len(fam_list) >= 3 and idx == len(fam_list) - 2:
                split, n_samples = "val", 14
            else:
                split, n_samples = "train", 22
            for _ in range(n_samples):
                records.append(
                    {
                        "text": _fill(tpl, rng),
                        "tools": list(tlist),
                        "workflow": wf,
                        "abstention": ab,
                        "risks": list(rks),
                        "family_id": f"chain::{fid}",
                        "split": split,
                    }
                )

    # 3. Abstention & misuse-guard families (strict grouped split per abstention mode!)
    abs_by_mode: dict[str, list] = {}
    for row in ABSTENTION_TEMPLATES:
        abs_by_mode.setdefault(row[4], []).append(row)
    for mode_key, fam_list in abs_by_mode.items():
        rng.shuffle(fam_list)
        n_test = max(1, round(len(fam_list) * 0.2))
        n_val = max(1, round(len(fam_list) * 0.15))
        for idx, (fid, tpl, tlist, wf, ab, rks) in enumerate(fam_list):
            if idx < n_test:
                split, n_samples = "test", 14
            elif idx < n_test + n_val:
                split, n_samples = "val", 14
            else:
                split, n_samples = "train", 24
            for _ in range(n_samples):
                records.append(
                    {
                        "text": _fill(tpl, rng),
                        "tools": list(tlist),
                        "workflow": wf,
                        "abstention": ab,
                        "risks": list(rks),
                        "family_id": f"abstain::{fid}",
                        "split": split,
                    }
                )

    # Verify zero family_id overlap across splits!
    by_split: dict[str, list[dict[str, Any]]] = {"train": [], "val": [], "test": []}
    fams_by_split: dict[str, set[str]] = {"train": set(), "val": set(), "test": set()}
    for rec in records:
        assert rec["workflow"] in WORKFLOW_MODES
        assert rec["abstention"] in ABSTENTION_MODES
        assert all(r in RISK_FLAGS for r in rec["risks"])
        by_split[rec["split"]].append(rec)
        fams_by_split[rec["split"]].add(rec["family_id"])

    assert not (fams_by_split["train"] & fams_by_split["val"])
    assert not (fams_by_split["train"] & fams_by_split["test"])
    assert not (fams_by_split["val"] & fams_by_split["test"])
    return by_split


def main() -> None:
    splits = build_datasets()
    out_dir = Path(tempfile.gettempdir()) / "exergy_decision_data"
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in splits.items():
        (out_dir / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")
        print(f"{name:5s}: {len(rows):5d} examples across {len({r['family_id'] for r in rows}):3d} disjoint families")


if __name__ == "__main__":
    main()
