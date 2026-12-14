"""Zero-friction MCP client auto-configuration and Agent Skill installer."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from . import PYTHON_LAYERS, TOTAL_MCP_TOOLS, build_mcp_config

SUPPORTED_CLIENTS: tuple[str, ...] = (
    "claude-desktop",
    "claude-code",
    "cursor",
    "windsurf",
    "vscode",
    "droid",
)


def get_skill_markdown() -> str:
    """Return the packaged 4-layer Exergy Lab Agent Skill Markdown."""
    data_path = Path(__file__).resolve().parent / "data" / "SKILL.md"
    return data_path.read_text(encoding="utf-8")


def _is_ephemeral_uvx_env() -> bool:
    exe = str(Path(sys.executable).resolve()).replace("\\", "/").lower()
    return "/uv/cache/archive-v" in exe or "/uv/cache/builds-v" in exe


def _resolve_local_mcp_executable(command: str) -> str | None:
    if _is_ephemeral_uvx_env():
        return None
    scripts_dir = Path(sys.executable).resolve().parent
    suffix = ".exe" if os.name == "nt" else ""
    local_candidate = scripts_dir / f"{command}{suffix}"
    if local_candidate.exists():
        return str(local_candidate)
    found = shutil.which(command)
    if not found:
        return None
    norm = found.replace("\\", "/").lower()
    if "/uv/cache/archive-v" in norm or "/uv/cache/builds-v" in norm:
        return None
    return found


def _all_local_mcp_commands_available() -> bool:
    return all(
        _resolve_local_mcp_executable(layer.mcp_command) is not None
        for layer in PYTHON_LAYERS
        if layer.mcp_command is not None
    )


def resolve_mode(mode: str = "auto") -> str:
    """Choose 'local' when all 4 console scripts are installed, else 'uvx'."""
    if mode in {"uvx", "local"}:
        return mode
    if mode != "auto":
        raise ValueError(
            f"Unsupported mode {mode!r}; expected 'auto', 'uvx', or 'local'."
        )
    return "local" if _all_local_mcp_commands_available() else "uvx"


def _claude_desktop_config_path(home: Path) -> Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else home / "AppData" / "Roaming"
        return base / "Claude" / "claude_desktop_config.json"
    if sys.platform == "darwin":
        return (
            home
            / "Library"
            / "Application Support"
            / "Claude"
            / "claude_desktop_config.json"
        )
    return home / ".config" / "Claude" / "claude_desktop_config.json"


def client_config_target(
    client: str,
    *,
    home: Path | None = None,
    project_dir: Path | None = None,
) -> tuple[Path, str]:
    """Return (config_path, config_format) for a supported MCP client."""
    h = home or Path.home()
    if client == "claude-desktop":
        return _claude_desktop_config_path(h), "claude"
    if client == "claude-code":
        if project_dir is not None:
            return project_dir / ".mcp.json", "claude"
        return h / ".claude.json", "claude"
    if client == "cursor":
        if project_dir is not None:
            return project_dir / ".cursor" / "mcp.json", "cursor"
        return h / ".cursor" / "mcp.json", "cursor"
    if client == "windsurf":
        return h / ".codeium" / "windsurf" / "mcp_config.json", "claude"
    if client == "vscode":
        if project_dir is not None:
            return project_dir / ".vscode" / "mcp.json", "vscode"
        if sys.platform == "win32":
            appdata = os.environ.get("APPDATA")
            base = Path(appdata) if appdata else h / "AppData" / "Roaming"
            return base / "Code" / "User" / "mcp.json", "vscode"
        if sys.platform == "darwin":
            return (
                h / "Library" / "Application Support" / "Code" / "User" / "mcp.json",
                "vscode",
            )
        return h / ".config" / "Code" / "User" / "mcp.json", "vscode"
    if client == "droid":
        if project_dir is not None:
            return project_dir / ".factory" / "mcp.json", "claude"
        return h / ".factory" / "mcp.json", "claude"
    raise ValueError(
        f"Unsupported client {client!r}; expected one of {SUPPORTED_CLIENTS}."
    )


def detect_installed_clients(
    *,
    home: Path | None = None,
    project_dir: Path | None = None,
) -> list[str]:
    """Detect MCP clients already installed on this machine (or project)."""
    if project_dir is not None:
        return ["vscode", "cursor", "claude-code"]
    h = home or Path.home()
    found: list[str] = []
    for client in SUPPORTED_CLIENTS:
        path, _ = client_config_target(client, home=h)
        if client == "claude-code":
            if path.exists() or (h / ".claude").exists():
                found.append(client)
        elif path.exists() or path.parent.exists():
            found.append(client)
    return found


def merge_mcp_config_file(
    target_path: Path,
    *,
    config_format: str,
    mode: str,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Non-destructively merge the 4 Exergy Lab MCP servers into a JSON config."""
    incoming = build_mcp_config(mode=mode, client=config_format)
    root_key = "servers" if config_format == "vscode" else "mcpServers"
    if mode == "local":
        for entry in incoming[root_key].values():
            resolved = _resolve_local_mcp_executable(entry["command"])
            if resolved is not None:
                entry["command"] = resolved
    existed = target_path.exists()

    if existed:
        raw = target_path.read_text(encoding="utf-8").strip()
        existing = json.loads(raw) if raw else {}
        if not isinstance(existing, dict):
            raise ValueError(f"Expected JSON object in {target_path}")
    else:
        existing = {}

    section = existing.get(root_key)
    if section is None:
        section = {}
    if not isinstance(section, dict):
        raise ValueError(f"Expected JSON object at {root_key!r} in {target_path}")

    merged_section = dict(section)
    merged_section.update(incoming[root_key])
    merged = dict(existing)
    merged[root_key] = merged_section

    if not dry_run:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")

    return {
        "path": str(target_path),
        "format": config_format,
        "root_key": root_key,
        "existed": existed,
        "servers_written": sorted(incoming[root_key].keys()),
        "total_servers_in_file": len(merged_section),
        "dry_run": dry_run,
    }


def install_agent_skill(
    *,
    home: Path | None = None,
    project_dir: Path | None = None,
    dry_run: bool = False,
) -> list[dict[str, Any]]:
    """Install the packaged Exergy Lab SKILL.md into cross-harness skill directories."""
    content = get_skill_markdown()
    if project_dir is not None:
        targets = [project_dir / ".agents" / "skills" / "exergy-lab" / "SKILL.md"]
    else:
        h = home or Path.home()
        targets = [h / ".agents" / "skills" / "exergy-lab" / "SKILL.md"]
        if (h / ".claude").exists():
            targets.append(h / ".claude" / "skills" / "exergy-lab" / "SKILL.md")
        if (h / ".factory").exists():
            targets.append(h / ".factory" / "skills" / "exergy-lab" / "SKILL.md")

    results: list[dict[str, Any]] = []
    for target in targets:
        existed = target.exists()
        if not dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        results.append(
            {
                "path": str(target),
                "existed": existed,
                "bytes": len(content.encode("utf-8")),
                "dry_run": dry_run,
            }
        )
    return results


def setup_agents(
    *,
    clients: list[str] | None = None,
    mode: str = "auto",
    home: Path | None = None,
    project_dir: Path | None = None,
    install_skills: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Configure MCP servers (60 tools) and Agent Skills in one call."""
    resolved_mode = resolve_mode(mode)
    if clients is None or clients == ["auto"]:
        chosen = detect_installed_clients(home=home, project_dir=project_dir)
        fallback_used = False
        if not chosen:
            chosen = ["claude-desktop"]
            fallback_used = True
    elif clients == ["all"]:
        chosen = list(SUPPORTED_CLIENTS)
        fallback_used = False
    else:
        chosen = list(clients)
        fallback_used = False

    configured: list[dict[str, Any]] = []
    for client in chosen:
        path, fmt = client_config_target(client, home=home, project_dir=project_dir)
        entry = merge_mcp_config_file(
            path, config_format=fmt, mode=resolved_mode, dry_run=dry_run
        )
        entry["client"] = client
        configured.append(entry)

    skills = (
        install_agent_skill(home=home, project_dir=project_dir, dry_run=dry_run)
        if install_skills
        else []
    )
    return {
        "ok": True,
        "mode": resolved_mode,
        "total_mcp_tools": TOTAL_MCP_TOOLS,
        "dry_run": dry_run,
        "fallback_used": fallback_used,
        "clients": configured,
        "skills": skills,
    }
