# exergy-lab (npx wrapper)

Run the open-source **Exergy Lab** CLI with one command to configure your AI
coding tools with 60 deterministic thermodynamic, physical-state, optimization,
and decision MCP tools plus the bundled Agent Skill.

> **Decision screening caveat:** The bundled tools are for calculation and
> screening, not authorization to clear equipment, spend money, or execute a
> decision. Third-party native chat clients (Claude Code, Codex, OpenCode) are
> not yet cleared to preserve engine decision records verbatim in free-form
> prose; inspect the actual `decision_record` or run `information-physics
> policy` / `allocate` directly for decision screening.

## Quick Start

```bash
# Check the bundled Python 3.11 + 0.3.9 runtime versions
npx -y exergy-lab version

# Configure the current project folder (.mcp.json, .cursor/, .vscode/, .codex/, opencode.json, .agents/skills/)
npx -y exergy-lab --project .

# Or configure the single-process Virtual MCP (vMCP) router gateway (95% fewer context tokens)
npx -y exergy-lab setup --vmcp router --project .
npx -y exergy-lab vmcp --list-profiles

# Verify installation health, stdio MCP startup, 60 tools, and Ledger SQLite SHA-256
npx -y exergy-lab doctor --strict
```

## How It Works

This zero-dependency `npx` wrapper installs and runs the bundled `0.3.9`
Python stack (`exergy-lab==0.3.9`, `quantity-and-quality==0.14.5`,
`exergy-ledger==0.4.6`, `exergy-imperative==0.11.3`,
`information-physics==0.2.4`) from verified wheels shipped inside the npm
package:

1. If `uv` is missing, the wrapper automatically bootstraps `uv`:
   - On Linux and macOS, Node downloads and SHA-256-verifies Astral's official
     `uv` release directly (`curl` and `wget` are not required, with shell
     fallback if available).
   - On Windows, it runs Astral's official PowerShell installer.
   Set `EXERGY_LAB_NO_AUTO_INSTALL=1` to disable automatic `uv` installation in
   air-gapped or CI environments.
2. On first run, `uv` installs the five verified wheel files into a dedicated,
   versioned Python 3.11 tool environment (downloading standalone Python 3.11 and
   third-party dependencies if needed, without requiring matching Exergy Lab
   releases on PyPI).
3. `exergy-lab setup` writes durable local launcher paths inside that runtime
   directory, so generated MCP configs keep working even if the temporary `npx`
   or `uv` caches are cleared. Set `EXERGY_LAB_NPM_HOME` before first setup to
   override the runtime directory.

## Links

- Web calculator & notation standard: [exergyfactor.com](https://exergyfactor.com)
- Source & full documentation: [github.com/cdimurro/exergy-lab](https://github.com/cdimurro/exergy-lab)
- PyPI package: [pypi.org/project/exergy-lab](https://pypi.org/project/exergy-lab/)
