# Exergy Lab

One-command installer and unified CLI for the open-source 5-layer **Exergy Lab**
stack: thermodynamic physics, empirical physical-state data, Exergy-Matching
optimization, material circularity, biosphere screening, and closed-loop
physical-economic capital decisions.

> **Core physical principle:** 1 MWh of 80 °C heat is not 1 MWh of electricity.
> Match the thermodynamic quality ($f_x$) of the source to the task to minimize
> Gouy–Stodola exergy destruction $X_{\text{dest}} = T_0 S_{\text{gen}}$, and
> verify physical blindness (`F0`) and safety guardrails before committing capital.

## Quick Install (60 MCP Tools + Agent Skill)

**Requires Python 3.11+** (`quantity-and-quality` and `information-physics` support Python 3.9+ standalone; `exergy-ledger`, `exergy-imperative`, and the `exergy-lab` bundle require Python 3.11+).

**Zero-install one-liner with `uvx` (handles Python 3.11+ and PEP 668 automatically on macOS, Linux, and Windows):**

```bash
uvx --python 3.11 exergy-lab
```

**Or install persistently with `uv`:**

```bash
uv tool install --python 3.11 exergy-lab
exergy-lab
```

**Or with `pip` (for Python developers importing `quantity_quality`, `exergy_ledger`, `exergy_imperative`, `information_physics`):**

```bash
pip install exergy-lab
exergy-lab
```

*(If `exergy-lab` is not on your shell `PATH`, run `python -m exergy_lab` or `py -m exergy_lab`.)*

- Running `exergy-lab` pre-warms the verified Exergy Ledger SQLite cache
  (best-effort; pass `--skip-db` for offline setup), auto-detects installed AI
  harnesses (**Claude Desktop, Claude Code, Codex, OpenCode, Cursor, Windsurf,
  VS Code, Factory Droid, Gemini CLI, Cline, Roo Code**), non-destructively
  registers all 4 MCP servers (**60 read-only tools exact**) with resolved
  absolute executable paths, and installs the bundled `exergy-lab` Agent Skill
  (`SKILL.md`).

For optional extras (CoolProp real fluids, Parquet, Excel, PDF reports, FastAPI):

```bash
pip install "exergy-lab[all]"
```

## The 5-Layer Exergy Lab Stack (60 MCP Tools Exact)

| Layer | Repository | PyPI Package | Python Import | CLI / MCP Script | MCP Tools | Python | Role |
| :---: | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| 1 | [`cdimurro/exergy-factor`](https://github.com/cdimurro/exergy-factor) | [exergyfactor.com](https://exergyfactor.com) | — | — | — | Web | Public notation standard, web calculator, and Exergy Match Meter |
| 2 | [`cdimurro/quantity-and-quality`](https://github.com/cdimurro/quantity-and-quality) | [`quantity-and-quality`](https://pypi.org/project/quantity-and-quality/) | `quantity_quality` | `quantity-quality` / `quantity-quality-mcp` | **14** | 3.9+ | Deterministic thermodynamic physics kernel (Carnot, matching, separation) |
| 3 | [`cdimurro/exergy-ledger`](https://github.com/cdimurro/exergy-ledger) | [`exergy-ledger`](https://pypi.org/project/exergy-ledger/) | `exergy_ledger` | `exergy-ledger` / `exergy-ledger-mcp` | **18** | 3.11+ | Unified 3-domain physical-state SQLite database (20,113 rows, explicit `F0` tiers) |
| 4 | [`cdimurro/the-exergy-imperative`](https://github.com/cdimurro/the-exergy-imperative) | [`exergy-imperative`](https://pypi.org/project/exergy-imperative/) | `exergy_imperative` | `exergy` / `exergy-imperative` / `exergy-mcp` | **18** | 3.11+ | Material/pinch/system design optimization, 15 keyless open scientific APIs, 92-element Szargut chemistry, 18 byproduct valorization pathways, circularity, biosphere & economics |
| 5 | [`cdimurro/information-physics`](https://github.com/cdimurro/information-physics) | [`information-physics`](https://pypi.org/project/information-physics/) | `information_physics` | `information-physics` / `information-physics-mcp` | **10** | 3.9+ | Physical-economic decision engine (`act_now` vs `check_first`, exact MCKP capital allocation, VoI, RBI & non-compensatory accounting) |
| **Total** | | | | | **60** | **3.11+** | **All 4 Python packages are live on PyPI and the official MCP Registry (`io.github.cdimurro/*`)** |

## End-to-End Python Example (All 4 Layers)

Flow one empirical industrial heat record from `exergy_ledger` through `quantity_quality`,
`exergy_imperative`, and `information_physics`:

```python
from exergy_ledger.db_cache import ensure_published_db
from exergy_ledger.storage import query_sqlite
from quantity_quality import assess_exergy_match, thermal_exergy_factor_c
from exergy_imperative import optimize_exergy_matching
from information_physics import DecisionOption, WorldState, evaluate_decision_policy, sensor_channel

row = query_sqlite(ensure_published_db(), geo_code="DEU", carrier="heat_unspecified", limit=1)[0]
t_lo, t_hi = row["source_c_min"] or 100.0, row["source_c_max"] or 400.0
match = assess_exergy_match(
    source_fx=thermal_exergy_factor_c(900.0, 20.0),
    demand_fx=thermal_exergy_factor_c(t_lo, 20.0),
    demand_energy=1000.0,
)
plan = optimize_exergy_matching(demand_energy_mwh=1000.0, demand_temp_c=t_lo)
worlds = [WorldState("low_T", f"{t_lo:.0f} C", 0.0, 0.6), WorldState("high_T", f"{t_hi:.0f} C", 0.0, 0.4)]
policy = evaluate_decision_policy(
    case_id=row["record_id"], title="Boiler vs heat-pump retrofit", worlds=worlds,
    options=[
        DecisionOption("keep", "Keep boiler", 0.0, {"low_T": 0.0, "high_T": 0.0}, is_safe_fallback=True),
        DecisionOption(
            "heat_pump", "Install heat pump", 120_000.0, {"low_T": 280_000.0, "high_T": 40_000.0},
            exergy_avoided_by_world={"low_T": match.exergy_destroyed, "high_T": 20.0},
            guardrails_by_world={"low_T": {"compressor_limit": True}, "high_T": {"compressor_limit": False}},
        ),
    ],
    checks=[sensor_channel("thermocouple_audit", worlds, accuracy=1.0, cost=2_200.0)],
)
print(f"{row['record_id']} | destroyed={match.exergy_destroyed:.1f} MWh_ex | best={plan.best_option_name} | verdict={policy.verdict}")
# IHEU-01887 | destroyed=535.7 MWh_ex | best=waste-heat-cascade | verdict=check_first
```

## Unified CLI

```bash
# Re-run auto-setup anytime (e.g., after installing a new AI client)
exergy-lab                            # Auto-detect installed clients (same as `exergy-lab setup`)
exergy-lab --project .                # Configure current repo (.vscode/.cursor/.mcp.json + .agents/skills/)
exergy-lab --dry-run                  # Preview target files without writing
exergy-lab --skip-db                  # Skip SQLite ledger cache pre-warm (offline setup)

# Print or install the bundled 4-layer Agent Skill (SKILL.md)
exergy-lab skill
exergy-lab skill --install .

# Inspect versions and verify imports, MCP entrypoints, and SQLite ledger cache
exergy-lab version
exergy-lab doctor
exergy-lab download-db

# Print raw copy-pasteable MCP JSON or a 4-server demo prompt
exergy-lab mcp-config                 # Claude Desktop / Cursor (uvx)
exergy-lab mcp-config --format vscode   # VS Code (.vscode/mcp.json)
exergy-lab mcp-config --format codex    # Codex CLI (~/.codex/config.toml)
exergy-lab mcp-config --format opencode # OpenCode (opencode.json)
exergy-lab demo-prompt
```

## Copy-Paste MCP Configuration (Manual Option)

```json
{
  "mcpServers": {
    "quantity-and-quality": {
      "command": "uvx",
      "args": ["--from", "quantity-and-quality", "quantity-quality-mcp"]
    },
    "exergy-ledger": {
      "command": "uvx",
      "args": ["--from", "exergy-ledger", "exergy-ledger-mcp"]
    },
    "exergy-imperative": {
      "command": "uvx",
      "args": ["--from", "exergy-imperative", "exergy-mcp"]
    },
    "information-physics": {
      "command": "uvx",
      "args": ["--from", "information-physics", "information-physics-mcp"]
    }
  }
}
```

`exergy-ledger-mcp` automatically downloads and SHA-256-verifies the published
`exergy_ledger.sqlite` database into your local user cache on first startup.

## License

MIT License. Copyright (c) 2026 Exergy Lab.
