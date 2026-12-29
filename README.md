# Exergy Lab

[![CI](https://github.com/cdimurro/exergy-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/cdimurro/exergy-lab/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/exergy-lab.svg)](https://pypi.org/project/exergy-lab/)
[![npm](https://img.shields.io/npm/v/exergy-lab.svg)](https://www.npmjs.com/package/exergy-lab)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-io.github.cdimurro%2Fexergy--lab-blue)](https://registry.modelcontextprotocol.io/v0.1/servers?search=io.github.cdimurro%2Fexergy-lab)
[![M8ven Score](https://m8ven.ai/badge/mcp/cdimurro/exergy-lab)](https://m8ven.ai/mcp/cdimurro/exergy-lab?s=readme)

One-command installer, Virtual MCP (vMCP v2.0) gateway, and unified CLI giving
scientists, engineers, and coding agents 60 deterministic tools across
**physics, thermodynamics, materials, economics, environmental impacts, and human health**.

> **Core physical principle:** 1 MWh of 80 °C heat is not 1 MWh of electricity.
> Match the thermodynamic quality ($f_x$) of the source to the task to minimize
> Gouy–Stodola exergy destruction $X_{\text{dest}} = T_0 S_{\text{gen}}$, and
> verify physical blindness (`F0`) and safety guardrails before committing capital.

## Quick Install (60 MCP Tools + Agent Skill)

**Requires Python 3.11+** (`quantity-and-quality` and `information-physics` support Python 3.9+ standalone; `exergy-ledger`, `exergy-imperative`, and the `exergy-lab` bundle require Python 3.11+).

**Recommended: install persistently with `uv`.** These commands install the
`0.7.0` release.

```bash
uv tool install --python 3.11 "exergy-lab==0.7.0"
exergy-lab setup --dry-run
exergy-lab setup
exergy-lab doctor --strict
```

For a one-shot setup instead, run `uvx --python 3.11 "exergy-lab==0.7.0" setup`.
It writes an absolute `uvx` path with version-pinned server arguments, not
temporary executables from the uv cache. Evicting that cache may require
downloading packages again. If you move or uninstall uv, rerun setup with the
new uv location. Python developers can instead run
`python -m pip install "exergy-lab==0.7.0"` in their persistent environment and use
`python -m exergy_lab setup` (Windows: `py -m exergy_lab setup` when the launcher
selects that environment).

Setup can generate configuration for Claude Desktop, Claude Code, Codex,
OpenCode, Cursor, Windsurf, VS Code, Factory Droid, Gemini CLI, Cline, and Roo
Code. These are config generators, not certifications of native client support.
Use `--client` to upgrade one client at a time. Setup installs the bundled
agent skill and makes a best-effort attempt to pre-cache the Ledger database.
`--skip-db` avoids that fetch during setup; it does not put uvx or a running
server offline. To diagnose missing data, run `exergy-lab download-db`, or set
`EXERGY_LEDGER_DB` to the absolute path to a verified offline copy.

CoolProp fluid calculations are included in the base and the pinned uvx
config. Optional file/data features are available through `exergy-lab[all]`.

## The 5-Layer Exergy Lab Stack (60 MCP Tools Exact)

| Layer | Repository | PyPI Package | Python Import | CLI / MCP Script | MCP Tools | Python | Role |
| :---: | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| 1 | [`cdimurro/exergy-factor`](https://github.com/cdimurro/exergy-factor) | [exergyfactor.com](https://exergyfactor.com) | — | — | — | Web | Public notation standard, web calculator, and Exergy Match Meter |
| 2 | [`cdimurro/quantity-and-quality`](https://github.com/cdimurro/quantity-and-quality) | [`quantity-and-quality`](https://pypi.org/project/quantity-and-quality/) | `quantity_quality` | `quantity-quality` / `quantity-quality-mcp` | **14** | 3.9+ | Deterministic thermodynamic physics kernel (Carnot, matching, separation) |
| 3 | [`cdimurro/exergy-ledger`](https://github.com/cdimurro/exergy-ledger) | [`exergy-ledger`](https://pypi.org/project/exergy-ledger/) | `exergy_ledger` | `exergy-ledger` / `exergy-ledger-mcp` | **18** | 3.11+ | Unified 3-domain physical-state SQLite database (20,124 rows, explicit `F0` tiers) |
| 4 | [`cdimurro/the-exergy-imperative`](https://github.com/cdimurro/the-exergy-imperative) | [`exergy-imperative`](https://pypi.org/project/exergy-imperative/) | `exergy_imperative` | `exergy` / `exergy-imperative` / `exergy-mcp` | **18** | 3.11+ | Material/pinch/system design optimization, 15 keyless open scientific APIs, 92-element Szargut chemistry, 18 byproduct valorization pathways, circularity, biosphere & economics |
| 5 | [`cdimurro/information-physics`](https://github.com/cdimurro/information-physics) | [`information-physics`](https://pypi.org/project/information-physics/) | `information_physics` | `information-physics` / `information-physics-mcp` | **10** | 3.9+ | Physical-economic decision engine (evidence audits, commit/check/block case verdicts, what a check is worth, exact MCKP capital allocation, capture-gap audits, decision briefs & sealed decision passports) |
| **Total** | | | | | **60** | **3.11+** | **All 4 Python packages are published on PyPI and listed in the official MCP Registry (`io.github.cdimurro/*`)** |

Plus the bundled **`exergy-lab-router`** advisor MCP server (**2 read-only tools**: `recommend_exergy_tools`, `inspect_exergy_tool_profile` — **62 MCP tools total**) running a pure-NumPy trained decision model in **<3 ms** locally with live-verified `example_args`, `input_hints`, multi-layer chain recommendations, and explicit abstention/misuse guards (ideal-gas vs. CoolProp real-fluid EOS, `(P,s)`/`(P,h)` state-pair limits, and `F0` unstated-temperature boundaries).

## Virtual MCP (vMCP v2.0) Mode — Up to 94% Fewer Context Tokens

Mounting all 5 standalone servers on eager MCP clients loads **62 tool schemas (~22,900 tokens/turn)** before the user asks a question. `exergy-lab` ships an opt-in **single-process local Virtual MCP (vMCP v2.0)** gateway (`exergy-lab vmcp` / `exergy-lab-vmcp`) supporting stdio and Streamable HTTP (`--transport http`), SHA-256 audit logging (`--audit-log`), composable `+` profiles (e.g. `thermal-pinch+capital-decision`), custom JSON manifests, and an active **5-tool router gateway** including `run_exergy_pipeline` (chain multi-step workflows in one call via `$steps.<id>.<field>` / `$prev.<field>`):

| vMCP Profile | Exposed Tools | Best For |
| :--- | :---: | :--- |
| `router` (default) | **5** | Active gateway across all 60 tools (`recommend_exergy_tools`, `inspect_exergy_tool_profile`, `call_exergy_tool`, `call_open_world_exergy_tool`, `run_exergy_pipeline`) |
| `physics-core` | **10** | Offline thermodynamic physics & notation verification |
| `thermal-pinch` | **8** | Process heat, electrification, storage & Linnhoff pinch + HEN audits |
| `circularity-esg` | **8** | Material circularity, symbiosis, biosphere & human-health screening |
| `capital-decision` | **10** | Evidence audits, case verdicts, check pricing, portfolio allocation, capture gap, briefs, passports & project economics |
| `datacenter-cooling` | **8** | Liquid cooling, HAPropsSI psychrometrics & thermal-stack design |
| `steam-cycles` | **7** | Real-fluid CoolProp `(P,h)`/`(P,s)`/`(h,s)` steam/power cycles & pinch |
| `hydrogen-ccs` | **7** | Hydrogen compression/liquefaction, DAC/CCS, synfuels & separation work |
| `solar-storage` | **8** | Solar PV/PVT, BESS/Carnot/thermal storage & seasonal `T0` profiles |
| `offline-strict` | **57** | Air-gapped / strict offline mode: blocks open-world APIs & locks `run_workflow` to `dry-run` |
| `full` | **62** | All 60 domain tools + 2 router tools in 1 single process with compacted schemas |

```bash
# Inspect live measured token footprints for all built-in profiles
exergy-lab vmcp --list-profiles

# Configure any supported AI client with a single vMCP server instead of 5 servers
exergy-lab setup --vmcp router
exergy-lab setup --vmcp thermal-pinch --project .
exergy-lab mcp-config --vmcp capital-decision --format claude

# Run a custom JSON vMCP manifest with locked arguments / narrowed enums
exergy-lab vmcp --manifest ./my-plant-vmcp.json
```

## Executable Experience Memory (`exergy-lab memory`)

Running through `exergy-lab vmcp` enables a zero-GPU, local SQLite WAL **Executable Experience Memory** (`~/.exergy-lab/memory.db`, optionally layered with a project `.exergy-lab/memory.db`):

- **Automatic `(failure -> recovery)` mistake prevention (`F_C` gate):** When an agent makes a fluid-alias, unit/range, schema/enum, `F0`-blindness, or EOS-domain mistake and subsequently recovers, `exergy-lab` compiles the verified argument diff into a scoped executable guard. Repeating the mistake in future sessions is blocked before backend dispatch with the exact `verified_fix` diff.
- **Self-healing defeasible overrides:** Every memory block includes a `"_memory_override": "<id>"` escape hatch. If a legitimately changed context succeeds with an override, the guard automatically demotes (`active -> probation -> retired`) without manual cleanup.
- **Experience-weighted router overlay (`F_V`):** `recommend_exergy_tools` (`exergy-lab decide`) applies bounded probability nudges from past outcomes and surfaces up to two compact `learned_warnings` plus verified `learned_pipeline` recipes.
- **User rules, team sharing & stateless mode:** Record explicit site rules (e.g. plant $T_0$), share JSON exports across teams, promote vetted rules into `.agents/skills/exergy-lab-local/SKILL.md`, or disable memory completely via `--no-memory` / `EXERGY_LAB_MEMORY=0`.

```bash
# Inspect learned mistake guards, stats, and recent failures
exergy-lab memory status
exergy-lab memory mistakes

# Record an explicit project or global rule (validates --tool against all 60 tools)
exergy-lab memory add --scope project --tool thermal_exergy --enforcement warn \
  --rule "Site Aurora uses T0=5.0 C (278.15 K) for process heat."

# Share vetted lessons across teammates or promote to a local Agent Skill
exergy-lab memory export --output ./team-lessons.json
exergy-lab memory import ./team-lessons.json --scope project
exergy-lab memory promote

# Run vMCP with opt-in agent memory MCP tools, or stateless for benchmarks
exergy-lab vmcp --profile router --with-memory-tools
exergy-lab vmcp --profile router --no-memory
```

## Observed Benchmarks (Privacy-Safe Summary)

These results were measured on exergy-lab 0.4.x (60 domain tools, Information
Physics 0.4.1). They have not been re-run since.

Across controlled, isolated evaluations using deterministic numerical grading (no LLM-as-judge):

- **Real-fluid equations of state & empirical physical-state grounding (8 hard multi-step tasks, 60 graded outputs)**:
  - **Bare coding model (no `exergy-lab`, local code execution only)**: **0/8** full task passes (**36.7%** field accuracy; **30.0%** on reference-state-invariant real-fluid observables across supercritical CO₂, ammonia refrigeration, methane Joule-Thomson inversion, supercritical steam double inversion, R245fa ORC, and cryogenic N₂ / high-pressure H₂).
  - **60 domain MCP tools only**: **8/8 (100%)** passes, 66 domain calls, **12 failed tool calls**.
  - **Full `exergy-lab` stack (CLI + 60 MCP tools + `exergy-lab-router` + `SKILL.md`)**: **8/8 (100%)** passes, **54 domain calls (-18.2%)**, **0 failed tool calls (-100%)**, and **22.1% faster physics runtime** than bare models (**12.8% faster** than MCP-only).
- **Decision Router impact by model tier (multi-layer chains & tool selection)**:
  - **Lightweight / fast models**: Adding `exergy-lab-router` lifted full task pass rate from **2/8 to 5/8 (+37.5 pp)** and field accuracy from **65.5% to 81.0%**, while cutting tool errors by **95%** (41 -> 2), domain tool calls by **82%** (120 -> 21), and wall-clock runtime by **59%**.
  - **Frontier models**: Both arms passed **8/8**; invoking the router on multi-layer or schema-heavy tasks eliminated remaining schema/tool errors and achieved **7/7** canonical tool-chain ordering.

**Recommended router usage:** Call `recommend_exergy_tools` first on lightweight models, unfamiliar tools, and multi-layer workflows; on frontier models, use it selectively when chaining servers, verifying exact fluid/state-pair inputs, or checking whether a task falls outside CoolProp or empirical Ledger coverage.

## End-to-End Python Example (All 4 Layers)

Run [`python examples/industrial_heat.py`](examples/industrial_heat.py) from the
source checkout after installing the suite and downloading the Ledger. The
empirical output reports `IHEU-01887` with its published energy quantity and
unknown (`F0`) temperature. It reports **no point exergy for that record**.
The separate hypothetical 1,000 MWh retrofit explicitly assumes temperatures,
boiler efficiency, heat-pump COP, payoff, limits and audit accuracy; none
are observations about `IHEU-01887`. It uses the physics, engineering, and
decision layers for screening, not permission to install or commit capital.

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

# Inspect installed versions, exact launch requirements, and local readiness
exergy-lab version
exergy-lab manifest
exergy-lab doctor                        # Fast local check; does not prove MCP readiness
exergy-lab doctor --strict               # Actual stdio probes and pinned SQLite verification
exergy-lab doctor --strict --mode uvx    # Verify the generated uvx launchers
exergy-lab download-db                   # Ledger dataset v0.5.3 (same record IDs as v0.4.3)

# Instant (<3 ms) trained decision model for 60-tool routing, chains & limitations
exergy-lab decide "Compare a 900 C gas boiler vs 85 C heat pump for 500 MWh heat"
exergy-lab decide "Allocate $250k capex across 5 sites via MCKP" --json
exergy-lab profile calculate_stream      # Verified accuracy class, latency & limitations
exergy-lab router-mcp                    # Run the bundled 2-tool stdio router MCP server
exergy-lab vmcp --list-profiles          # Inspect single-process vMCP profiles & token savings
exergy-lab vmcp --profile router         # Run the 5-tool vMCP gateway over stdio (~94% fewer tokens)
exergy-lab setup --vmcp router           # Configure 1 vMCP server instead of 5 standalone servers
exergy-lab memory status                 # Inspect local Executable Experience Memory (mistake guards & lessons)
exergy-lab memory mistakes               # Review learned (failure -> recovery) guards and verified fixes

# Print MCP JSON for this machine (or --portable templates) and a 4-server demo prompt
exergy-lab mcp-config                 # Claude Desktop / Cursor (uvx)
exergy-lab mcp-config --format vscode   # VS Code (.vscode/mcp.json)
exergy-lab mcp-config --format codex    # Codex CLI (~/.codex/config.toml)
exergy-lab mcp-config --format opencode # OpenCode (opencode.json)
exergy-lab demo-prompt
```

## Manual config, upgrades and recovery

Generate the target client's config on the machine that will run it. Default
output uses a resolved executable path. Use `--portable` only for templates
where the client is known to have the executable on PATH. The Wizard/CLI
launch specs belong in `exergy-lab manifest` (`uvx_servers`, `uv_tool_install`);
any onboarding wizard or template should render those values rather than
restate them. The Physics requirement includes `[fluids]`.

```bash
exergy-lab mcp-config --format vscode
exergy-lab mcp-config --format codex
exergy-lab mcp-config --format opencode
```

0.7.0 adds **Executable Experience Memory** (`exergy-lab memory`), an automatic
zero-GPU SQLite mistake-prevention gate (`F_C`), defeasible `_memory_override`
self-healing, and bounded router overlays (`F_V`). It pins Information Physics
1.2.1, which has ten tools: the six from 0.5.0
(`audit_evidence`, `evaluate_case`, `allocate_portfolio`, `audit_capture_gap`,
`seal_passport`, `verify_passport`) plus `price_measurement`,
`rank_measurements`, `value_exergy_match` and `render_decision_brief`. If you
are coming from 0.4.x, update any custom vMCP manifest or prompt that names an
old tool (`price_measurement` now takes `{case, channel_id}`).

For an upgrade, back up your client config, run
`uv tool install --upgrade --python 3.11 "exergy-lab==0.7.0"` and preview setup.
Then run `exergy-lab download-db`, because 0.7.0 uses Ledger dataset v0.5.3.
Setup preserves comments in VS Code and OpenCode JSONC and leaves unowned
fields (such as environment settings and disabled states) in place.
Conflicting transports or customized launch commands are skipped and reported;
for existing Codex launchers with different commands/args, update those fields
manually from `mcp-config --format codex`. Malformed files are left untouched.
Setup atomically updates each changed config; if you need to roll back, restore
your saved copy or remove only the four named entries. `mcp-config --write`
creates a new file and does not overwrite an existing config.

Strict doctor runs the launch specs for the selected mode, not arbitrary
client config or user-defined launch commands. It checks runtime package pins,
MCP initialization/ping/tool counts, a saturated-steam calculation, and a
query against the exact Ledger database. Exit `0` indicates success, `1` a
broken check, and `2` a degraded check (e.g. missing database); the fast check
also returns `2` when the pinned dataset is absent. Strict mode does not
auto-download the Ledger; uncached uvx runtime packages may still need network
access. Strict success does not certify a native client or hosted Advisor.

## Calculations, data access and files

- Physics and decision tools calculate or return results in the response; a
  returned export payload is not a user-file write or authority to act.
- Ledger startup can fetch and cache the released database. Imperative live
  lookups and calculation paths that request live inputs can contact external
  sources and write cache entries; they are not offline calculations. Review
  query inputs and provenance before using live sources.
- Imperative `run_workflow` over MCP returns reports in the response. It
  accepts `outputs` only as a validate-only/dry-run preflight, never writes an
  artifact, and rejects `execute` with output paths. Explicit report export to
  a path is available through the Imperative Python API and CLI. The hosted Advisor has
  separate attachment and file-creation/editing tools with its own controls;
  installing this suite does not grant Advisor file permissions.

## License

MIT License. Copyright (c) 2026 Exergy Lab.

<!-- mcp-name: io.github.cdimurro/exergy-lab -->
