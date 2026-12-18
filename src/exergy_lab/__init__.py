"""Unified installer, auto-configurator, and MCP setup CLI for Exergy Lab."""

from __future__ import annotations

from importlib import metadata
from typing import Any

from .decision import decide, lookup_tool_profiles
from .release import (
    DOMAIN_MCP_TOOLS,
    EXERGY_FACTOR_URL,
    MCP_LAYERS,
    PYTHON_LAYERS,
    ROUTER_LAYER,
    ROUTER_MCP_TOOLS,
    STACK_LAYERS,
    TOTAL_MCP_TOOLS,
    StackLayer,
    __version__,
)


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


def build_mcp_config(
    *,
    mode: str = "uvx",
    client: str = "claude",
    resolve_paths: bool = False,
    vmcp_profile: str | None = None,
    vmcp_manifest: str | None = None,
) -> dict[str, Any]:
    """Build a ready-to-paste MCP configuration for Exergy Lab servers or vMCP."""
    if mode not in {"uvx", "local"}:
        raise ValueError(f"Unsupported mode {mode!r}; expected 'uvx' or 'local'.")
    if client not in {"claude", "cursor", "vscode", "opencode", "raw"}:
        raise ValueError(
            f"Unsupported client {client!r}; "
            "expected 'claude', 'cursor', 'vscode', 'opencode', or 'raw'."
        )

    from .adapters import resolve_server_commands

    servers: dict[str, dict[str, Any]] = {}
    for key, (cmd, args) in resolve_server_commands(
        mode,
        resolve_paths=resolve_paths,
        vmcp_profile=vmcp_profile,
        vmcp_manifest=vmcp_manifest,
    ).items():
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
        servers[key] = entry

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
    "DOMAIN_MCP_TOOLS",
    "EXERGY_FACTOR_URL",
    "MCP_LAYERS",
    "PYTHON_LAYERS",
    "ROUTER_LAYER",
    "ROUTER_MCP_TOOLS",
    "STACK_LAYERS",
    "SUPPORTED_CLIENTS",
    "TOTAL_MCP_TOOLS",
    "StackLayer",
    "__version__",
    "build_mcp_config",
    "decide",
    "get_skill_markdown",
    "install_agent_skill",
    "installed_versions",
    "lookup_tool_profiles",
    "setup_agents",
]
