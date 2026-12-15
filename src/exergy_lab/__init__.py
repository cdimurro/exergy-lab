"""Unified installer, auto-configurator, and MCP setup CLI for Exergy Lab."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from importlib import metadata
from typing import Any

__version__ = "0.3.1"
EXERGY_FACTOR_URL = "https://exergyfactor.com"


@dataclass(frozen=True)
class StackLayer:
    """Metadata describing one repository layer in the 5-repo Exergy Lab stack."""

    layer: int
    name: str
    pypi: str | None
    import_name: str | None
    repo: str
    website: str | None
    mcp_registry_name: str | None
    mcp_server_key: str | None
    mcp_command: str | None
    mcp_tool_count: int
    role: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


STACK_LAYERS: tuple[StackLayer, ...] = (
    StackLayer(
        layer=1,
        name="exergy-factor",
        pypi=None,
        import_name=None,
        repo="https://github.com/cdimurro/exergy-factor",
        website=EXERGY_FACTOR_URL,
        mcp_registry_name=None,
        mcp_server_key=None,
        mcp_command=None,
        mcp_tool_count=0,
        role="Public notation standard, web calculator, and Exergy Match Meter",
    ),
    StackLayer(
        layer=2,
        name="quantity-and-quality",
        pypi="quantity-and-quality",
        import_name="quantity_quality",
        repo="https://github.com/cdimurro/quantity-and-quality",
        website="https://cdimurro.github.io/quantity-and-quality/",
        mcp_registry_name="io.github.cdimurro/quantity-and-quality",
        mcp_server_key="quantity-and-quality",
        mcp_command="quantity-quality-mcp",
        mcp_tool_count=14,
        role="Deterministic thermodynamic physics kernel (Carnot, matching, separation)",
    ),
    StackLayer(
        layer=3,
        name="exergy-ledger",
        pypi="exergy-ledger",
        import_name="exergy_ledger",
        repo="https://github.com/cdimurro/exergy-ledger",
        website=None,
        mcp_registry_name="io.github.cdimurro/exergy-ledger",
        mcp_server_key="exergy-ledger",
        mcp_command="exergy-ledger-mcp",
        mcp_tool_count=18,
        role="Unified 3-domain physical-state SQLite database and verifiable RL gym",
    ),
    StackLayer(
        layer=4,
        name="the-exergy-imperative",
        pypi="exergy-imperative",
        import_name="exergy_imperative",
        repo="https://github.com/cdimurro/the-exergy-imperative",
        website=None,
        mcp_registry_name="io.github.cdimurro/exergy-imperative",
        mcp_server_key="exergy-imperative",
        mcp_command="exergy-mcp",
        mcp_tool_count=18,
        role=(
            "Material/pinch/system design optimization, 15 keyless open scientific APIs, "
            "18 byproduct valorization pathways, circularity, biosphere, and economics"
        ),
    ),
    StackLayer(
        layer=5,
        name="information-physics",
        pypi="information-physics",
        import_name="information_physics",
        repo="https://github.com/cdimurro/information-physics",
        website=None,
        mcp_registry_name="io.github.cdimurro/information-physics",
        mcp_server_key="information-physics",
        mcp_command="information-physics-mcp",
        mcp_tool_count=10,
        role=(
            "Physical-economic decision engine (act_now vs check_first, exact MCKP "
            "capital allocation, VoI, RBI & non-compensatory accounting)"
        ),
    ),
)

PYTHON_LAYERS: tuple[StackLayer, ...] = tuple(
    layer for layer in STACK_LAYERS if layer.pypi is not None
)

TOTAL_MCP_TOOLS: int = sum(layer.mcp_tool_count for layer in PYTHON_LAYERS)


def installed_versions() -> dict[str, str | None]:
    """Return installed distribution versions for exergy-lab and all 4 Python layers."""
    versions: dict[str, str | None] = {"exergy-lab": __version__}
    for layer in PYTHON_LAYERS:
        assert layer.pypi is not None
        try:
            versions[layer.pypi] = metadata.version(layer.pypi)
        except metadata.PackageNotFoundError:
            versions[layer.pypi] = None
    return versions


def build_mcp_config(*, mode: str = "uvx", client: str = "claude") -> dict[str, Any]:
    """Build a ready-to-paste MCP configuration for all 4 Exergy Lab servers."""
    if mode not in {"uvx", "local"}:
        raise ValueError(f"Unsupported mode {mode!r}; expected 'uvx' or 'local'.")
    if client not in {"claude", "cursor", "vscode", "opencode", "raw"}:
        raise ValueError(
            f"Unsupported client {client!r}; "
            "expected 'claude', 'cursor', 'vscode', 'opencode', or 'raw'."
        )

    servers: dict[str, dict[str, Any]] = {}
    for layer in PYTHON_LAYERS:
        assert layer.mcp_server_key is not None
        assert layer.mcp_command is not None
        assert layer.pypi is not None
        cmd = "uvx" if mode == "uvx" else layer.mcp_command
        args = ["--from", layer.pypi, layer.mcp_command] if mode == "uvx" else []
        if client == "opencode":
            entry: dict[str, Any] = {
                "type": "local",
                "command": [cmd, *args],
                "enabled": True,
            }
        elif client == "vscode":
            entry = {"type": "stdio", "command": cmd, "args": args}
        else:
            entry = {"command": cmd, "args": args}
        servers[layer.mcp_server_key] = entry

    if client == "raw":
        return servers
    if client == "opencode":
        return {"mcp": servers}
    if client == "vscode":
        return {"servers": servers}
    return {"mcpServers": servers}


from .setup import (  # noqa: E402
    SUPPORTED_CLIENTS,
    get_skill_markdown,
    install_agent_skill,
    setup_agents,
)

__all__ = [
    "EXERGY_FACTOR_URL",
    "PYTHON_LAYERS",
    "STACK_LAYERS",
    "SUPPORTED_CLIENTS",
    "TOTAL_MCP_TOOLS",
    "StackLayer",
    "__version__",
    "build_mcp_config",
    "get_skill_markdown",
    "install_agent_skill",
    "installed_versions",
    "setup_agents",
]
