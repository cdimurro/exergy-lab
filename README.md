# Exergy Lab

One-command installer and unified CLI for the open-source 5-layer **Exergy Lab** stack:
thermodynamic physics, empirical physical-state data, Exergy-Matching optimization,
material circularity, biosphere screening, and Information Physics.

> **Core physical principle:** 1 MWh of 80 °C heat is not 1 MWh of electricity.
> Match the thermodynamic quality ($f_x$) of the source to the task to minimize
> Gouy–Stodola exergy destruction $X_{\text{dest}} = T_0 S_{\text{gen}}$.

## Install Everything in One Command

```bash
# Core Python stack (all 4 PyPI packages + 60 MCP tools)
pip install exergy-lab

# Full stack including optional extras (CoolProp real fluids, Parquet, Excel, PDF reports, FastAPI, MCP SDK)
pip install "exergy-lab[all]"

# Core stack + MCP extras only
pip install "exergy-lab[mcp]"
```

Requires Python 3.11+.

## The 5-Layer Exergy Lab Stack

| Layer | Repository | Distribution | Role |
| :---: | :--- | :--- | :--- |
| 1 | [`cdimurro/exergy-factor`](https://github.com/cdimurro/exergy-factor) | [exergyfactor.com](https://exergyfactor.com) | Public notation standard, web calculator, and Exergy Match Meter |
| 2 | [`cdimurro/quantity-and-quality`](https://github.com/cdimurro/quantity-and-quality) | [`quantity-and-quality`](https://pypi.org/project/quantity-and-quality/) | Pure thermodynamic physics kernel (Carnot, matching, separation work) |
| 3 | [`cdimurro/exergy-ledger`](https://github.com/cdimurro/exergy-ledger) | [`exergy-ledger`](https://pypi.org/project/exergy-ledger/) | Unified 3-domain physical-state SQLite database (20,113 rows) & verifiable RL gym |
| 4 | [`cdimurro/the-exergy-imperative`](https://github.com/cdimurro/the-exergy-imperative) | [`exergy-imperative`](https://pypi.org/project/exergy-imperative/) | Exergy-Matching optimizer, circularity, biosphere screening, emissions & economics |
| 5 | [`cdimurro/information-physics`](https://github.com/cdimurro/information-physics) | [`information-physics`](https://pypi.org/project/information-physics/) | Observation channels, identifiability, Value of Information, Real-Value Accounts |

All four Python packages are also live on the official Model Context Protocol Registry (`registry.modelcontextprotocol.io`) under the `io.github.cdimurro/*` namespace.

## Unified CLI

```bash
# Inspect installed versions across all 5 layers
exergy-lab version

# Verify imports, MCP commands on PATH, and cached SQLite ledger status
exergy-lab doctor

# Pre-fetch and SHA-256-verify the published Exergy Ledger SQLite database
exergy-lab download-db

# Generate copy-pasteable MCP configuration for all 4 servers (60 tools)
exergy-lab mcp-config                          # Claude Desktop / Cursor (uvx)
exergy-lab mcp-config --format vscode          # VS Code (.vscode/mcp.json)
exergy-lab mcp-config --mode local             # Use local installed console scripts

# Print a ready-to-run prompt that chains all 4 MCP servers together
exergy-lab demo-prompt
```

## Copy-Paste MCP Configuration (Claude Desktop / Cursor)

Run `exergy-lab mcp-config` or paste directly into your MCP client config:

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

`exergy-ledger-mcp` automatically downloads and SHA-256-verifies the published `exergy_ledger.sqlite` database into your local user cache on first startup.

## License

MIT License. Copyright (c) 2026 Christopher DiMurro.
