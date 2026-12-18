"""Zero-friction multi-harness MCP auto-configuration and Agent Skill installer."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from . import MCP_LAYERS, TOTAL_MCP_TOOLS
from .adapters import (
    merge_mcp_config_file,
    resolve_local_mcp_executable,
    resolve_server_commands,
)

SUPPORTED_CLIENTS: tuple[str, ...] = (
    "claude-desktop",
    "claude-code",
    "cursor",
    "windsurf",
    "vscode",
    "droid",
    "codex",
    "opencode",
    "gemini-cli",
    "cline",
    "roo-code",
)

SKILL_ONLY_HARNESS_DIRS: tuple[tuple[str, str], ...] = (
    ("goose", ".config/goose"),
    ("pi", ".pi"),
    ("aider", ".aider"),
    ("continue", ".continue"),
)


def get_skill_markdown() -> str:
    """Return the packaged 4-layer Exergy Lab Agent Skill Markdown."""
    data_path = Path(__file__).resolve().parent / "data" / "SKILL.md"
    return data_path.read_text(encoding="utf-8")


def _all_local_mcp_commands_available() -> bool:
    return all(
        resolve_local_mcp_executable(layer.mcp_command) is not None
        for layer in MCP_LAYERS
        if layer.mcp_command is not None
    )


def resolve_mode(mode: str = "auto", *, vmcp: bool = False) -> str:
    """Choose 'local' when required console scripts are installed, else 'uvx'."""
    if mode in {"uvx", "local"}:
        return mode
    if mode != "auto":
        raise ValueError(
            f"Unsupported mode {mode!r}; expected 'auto', 'uvx', or 'local'."
        )
    if vmcp:
        return (
            "local"
            if resolve_local_mcp_executable("exergy-lab-vmcp") is not None
            else "uvx"
        )
    return "local" if _all_local_mcp_commands_available() else "uvx"


def _is_real_home(home: Path) -> bool:
    return home == Path.home()


def _user_app_data(home: Path) -> Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata and _is_real_home(home):
            return Path(appdata)
        return home / "AppData" / "Roaming"
    if sys.platform == "darwin":
        return home / "Library" / "Application Support"
    return home / ".config"


def _opencode_user_config_path(home: Path) -> Path:
    xdg_base = (
        Path(os.environ["XDG_CONFIG_HOME"])
        if os.environ.get("XDG_CONFIG_HOME") and _is_real_home(home)
        else home / ".config"
    )
    folders = [xdg_base / "opencode", home / ".opencode"]
    for folder in folders:
        for filename in ("opencode.jsonc", "opencode.json"):
            if (folder / filename).exists():
                return folder / filename
        if folder.exists():
            return folder / "opencode.json"
    return folders[0] / "opencode.json"


def client_config_target(
    client: str,
    *,
    home: Path | None = None,
    project_dir: Path | None = None,
) -> tuple[Path, str]:
    """Return (config_path, config_format) for a supported MCP client."""
    h = home or Path.home()
    app_data = _user_app_data(h)

    if client == "claude-desktop":
        return app_data / "Claude" / "claude_desktop_config.json", "claude"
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
        return app_data / "Code" / "User" / "mcp.json", "vscode"
    if client == "droid":
        if project_dir is not None:
            return project_dir / ".factory" / "mcp.json", "claude"
        return h / ".factory" / "mcp.json", "claude"
    if client == "codex":
        if project_dir is not None:
            return project_dir / ".codex" / "config.toml", "codex"
        return h / ".codex" / "config.toml", "codex"
    if client == "opencode":
        if project_dir is not None:
            if (project_dir / "opencode.jsonc").exists():
                return project_dir / "opencode.jsonc", "opencode"
            return project_dir / "opencode.json", "opencode"
        return _opencode_user_config_path(h), "opencode"
    if client == "gemini-cli":
        if project_dir is not None:
            return project_dir / ".gemini" / "settings.json", "claude"
        return h / ".gemini" / "settings.json", "claude"
    if client == "cline":
        return (
            app_data
            / "Code"
            / "User"
            / "globalStorage"
            / "saoudrizwan.claude-dev"
            / "settings"
            / "cline_mcp_settings.json",
            "claude",
        )
    if client == "roo-code":
        return (
            app_data
            / "Code"
            / "User"
            / "globalStorage"
            / "rooveterinaryinc.roo-cline"
            / "settings"
            / "mcp_settings.json",
            "claude",
        )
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
        elif client == "opencode":
            if path.exists() or path.parent.exists() or (h / ".opencode").exists():
                found.append(client)
        elif client in {"cline", "roo-code"}:
            # Only auto-detect VS Code extensions when their extension storage dir exists.
            if path.exists() or path.parent.parent.exists():
                found.append(client)
        elif path.exists() or path.parent.exists():
            found.append(client)
    return found


def detect_skill_only_harnesses(*, home: Path | None = None) -> list[str]:
    """Detect additional coding harnesses present on disk that use SKILL.md / manual MCP."""
    h = home or Path.home()
    detected: list[str] = []
    for name, rel in SKILL_ONLY_HARNESS_DIRS:
        if (h / rel).exists():
            detected.append(name)
    return detected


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
        for extra_dir in (".claude", ".factory", ".codex"):
            if (h / extra_dir).exists():
                targets.append(h / extra_dir / "skills" / "exergy-lab" / "SKILL.md")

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
    vmcp_profile: str | None = None,
    vmcp_manifest: str | None = None,
) -> dict[str, Any]:
    """Configure MCP servers (or single-process vMCP) and Agent Skills in one call."""
    use_vmcp = vmcp_profile is not None or vmcp_manifest is not None
    resolved_mode = resolve_mode(mode, vmcp=use_vmcp)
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
    launch_error = None
    try:
        resolve_server_commands(
            resolved_mode,
            home=home,
            vmcp_profile=vmcp_profile,
            vmcp_manifest=vmcp_manifest,
        )
    except ValueError as exc:
        launch_error = str(exc)
    for client in chosen:
        if launch_error:
            break
        path, fmt = client_config_target(client, home=home, project_dir=project_dir)
        try:
            entry = merge_mcp_config_file(
                path,
                config_format=fmt,
                mode=resolved_mode,
                home=home,
                dry_run=dry_run,
                vmcp_profile=vmcp_profile,
                vmcp_manifest=vmcp_manifest,
            )
        except (OSError, ValueError, RecursionError) as exc:
            entry = {"path": str(path), "error": str(exc), "servers_written": []}
        entry["client"] = client
        configured.append(entry)

    skills = (
        install_agent_skill(home=home, project_dir=project_dir, dry_run=dry_run)
        if install_skills and not launch_error
        else []
    )
    other_harnesses = (
        [] if project_dir is not None else detect_skill_only_harnesses(home=home)
    )
    payload: dict[str, Any] = {
        "ok": not launch_error
        and not any(
            entry.get("error") or entry.get("conflicts") for entry in configured
        ),
        "launch_error": launch_error,
        "mode": resolved_mode,
        "total_mcp_tools": TOTAL_MCP_TOOLS,
        "dry_run": dry_run,
        "fallback_used": fallback_used,
        "clients": configured,
        "skills": skills,
        "detected_other_harnesses": other_harnesses,
    }
    if use_vmcp:
        payload["vmcp_profile"] = vmcp_profile or "custom-manifest"
        payload["vmcp_manifest"] = (
            str(Path(vmcp_manifest).resolve()) if vmcp_manifest else None
        )
    return payload
