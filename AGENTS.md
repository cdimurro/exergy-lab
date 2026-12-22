# Agent Guide — `exergy-lab`

`exergy-lab` is the umbrella installer, auto-configurator (`exergy-lab setup`),
Agent Skill distributor (`exergy-lab skill`), and unified CLI for the 5-layer
open-source Exergy Lab stack (**60 MCP tools exact**: `14 + 18 + 18 + 10`).

## Stack Invariants

1. **Exact 60 domain tools + 2 router tools (62 total MCP tools)**:
   `quantity-and-quality` (14) + `exergy-ledger` (18) + `exergy-imperative` (18)
   + `information-physics` (10) = **60 domain tools**, plus the bundled
   `exergy-lab-router` decision model server (**2 advisor tools**:
   `recommend_exergy_tools`, `inspect_exergy_tool_profile`). Keep
   `DOMAIN_MCP_TOOLS`, `ROUTER_MCP_TOOLS`, `TOTAL_MCP_TOOLS`, `STACK_LAYERS`,
   and `MCP_LAYERS` synchronized.
2. **Non-destructive auto-configuration**: `exergy-lab setup` must never
   overwrite or delete unrelated MCP servers in a user's client config JSON.
   Preserve comments in JSONC clients, retain fields it does not own (env,
   disabled/enabled), and report customized or conflicting transports instead of
   replacing them. Support `--dry-run`, atomic writes, and no-overwrite
   `mcp-config --write`.
3. **Canonical physical & accounting boundaries**: Canonical `T0 = 20.0 C`
   (293.15 K); never invent temperatures for `F0` rows; keep energy quantity
   (`MWh`), exergy quality (`fx`, `MWh_ex`, `MJ/K`), real currency (`USD`),
   safety guardrails, and affected parties strictly separate.
4. **Bundled Skill synchronization**: Keep `src/exergy_lab/data/SKILL.md` and
   `.agents/skills/exergy-lab/SKILL.md` identical so both repo checkouts and
   PyPI/uvx installs ship the exact same 4-layer agent instructions.

## Development Checks

```bash
pytest -q
ruff check src tests
ruff format --check src tests
uv build
```
