"""Executable path resolution and non-destructive MCP config format adapters."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tomllib
from pathlib import Path
from typing import Any

from . import PYTHON_LAYERS


def is_ephemeral_uvx_env() -> bool:
    """Return True when running inside a temporary uvx archive/build environment."""
    exe = str(Path(sys.executable).resolve()).replace("\\", "/").lower()
    return "/uv/cache/archive-v" in exe or "/uv/cache/builds-v" in exe


def resolve_local_mcp_executable(command: str) -> str | None:
    """Resolve an installed console script to an absolute path when non-ephemeral."""
    if is_ephemeral_uvx_env():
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


def resolve_uvx_executable(home: Path | None = None) -> str | None:
    """Resolve `uvx` to an absolute path so GUI apps with stripped PATH can launch it."""
    found = shutil.which("uvx")
    if found:
        return str(Path(found).resolve())
    h = home or Path.home()
    if os.name == "nt":
        candidates = [
            h / ".local" / "bin" / "uvx.exe",
            h / ".cargo" / "bin" / "uvx.exe",
        ]
    else:
        candidates = [
            h / ".local" / "bin" / "uvx",
            h / ".cargo" / "bin" / "uvx",
            Path("/opt/homebrew/bin/uvx"),
            Path("/usr/local/bin/uvx"),
        ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def resolve_server_commands(
    mode: str,
    *,
    home: Path | None = None,
    resolve_paths: bool = True,
) -> dict[str, tuple[str, list[str]]]:
    """Return `{server_key: (command, args)}` for all 4 Exergy Lab MCP servers."""
    if mode not in {"uvx", "local"}:
        raise ValueError(f"Unsupported mode {mode!r}; expected 'uvx' or 'local'.")
    uvx_cmd = (
        resolve_uvx_executable(home=home) if (mode == "uvx" and resolve_paths) else None
    )
    resolved: dict[str, tuple[str, list[str]]] = {}
    for layer in PYTHON_LAYERS:
        assert layer.mcp_server_key is not None
        assert layer.mcp_command is not None
        assert layer.pypi is not None
        if mode == "uvx":
            resolved[layer.mcp_server_key] = (
                uvx_cmd or "uvx",
                ["--from", layer.pypi, layer.mcp_command],
            )
        else:
            local_cmd = (
                resolve_local_mcp_executable(layer.mcp_command)
                if resolve_paths
                else None
            )
            resolved[layer.mcp_server_key] = (local_cmd or layer.mcp_command, [])
    return resolved


def _read_json_object(target_path: Path) -> tuple[dict[str, Any], bool]:
    existed = target_path.exists()
    if not existed:
        return {}, False
    raw = target_path.read_text(encoding="utf-8").strip()
    existing = json.loads(raw) if raw else {}
    if not isinstance(existing, dict):
        raise TypeError(f"Expected JSON object in {target_path}")
    return existing, True


def merge_json_servers_file(
    target_path: Path,
    *,
    config_format: str,
    mode: str,
    home: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Non-destructively merge into `mcpServers` (claude/cursor) or `servers` (vscode)."""
    root_key = "servers" if config_format == "vscode" else "mcpServers"
    commands = resolve_server_commands(mode, home=home, resolve_paths=True)
    incoming_section: dict[str, dict[str, Any]] = {}
    for key, (cmd, args) in commands.items():
        entry: dict[str, Any] = {"command": cmd, "args": args}
        if config_format == "vscode":
            entry = {"type": "stdio", **entry}
        incoming_section[key] = entry

    existing, existed = _read_json_object(target_path)
    section = existing.get(root_key)
    if section is None:
        section = {}
    if not isinstance(section, dict):
        raise TypeError(f"Expected JSON object at {root_key!r} in {target_path}")

    merged_section = dict(section)
    merged_section.update(incoming_section)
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
        "servers_written": sorted(incoming_section.keys()),
        "total_servers_in_file": len(merged_section),
        "dry_run": dry_run,
    }


def merge_opencode_json_file(
    target_path: Path,
    *,
    mode: str,
    home: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Non-destructively merge into OpenCode's `mcp` schema (`type: local`)."""
    root_key = "mcp"
    commands = resolve_server_commands(mode, home=home, resolve_paths=True)
    incoming_section: dict[str, dict[str, Any]] = {
        key: {"type": "local", "command": [cmd, *args], "enabled": True}
        for key, (cmd, args) in commands.items()
    }

    existing, existed = _read_json_object(target_path)
    section = existing.get(root_key)
    if section is None:
        section = {}
    if not isinstance(section, dict):
        raise TypeError(f"Expected JSON object at {root_key!r} in {target_path}")

    merged_section = dict(section)
    merged_section.update(incoming_section)
    merged = dict(existing)
    merged[root_key] = merged_section

    if not dry_run:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")

    return {
        "path": str(target_path),
        "format": "opencode",
        "root_key": root_key,
        "existed": existed,
        "servers_written": sorted(incoming_section.keys()),
        "total_servers_in_file": len(merged_section),
        "dry_run": dry_run,
    }


def _toml_str(value: str) -> str:
    return json.dumps(value)


def render_codex_toml_blocks(
    mode: str = "uvx",
    *,
    home: Path | None = None,
    resolve_paths: bool = False,
) -> str:
    """Render `[mcp_servers."<key>"]` TOML blocks for Codex CLI."""
    commands = resolve_server_commands(mode, home=home, resolve_paths=resolve_paths)
    blocks: list[str] = []
    for key, (cmd, args) in commands.items():
        args_toml = ", ".join(_toml_str(a) for a in args)
        blocks.append(
            f'[mcp_servers."{key}"]\ncommand = {_toml_str(cmd)}\nargs = [{args_toml}]\n'
        )
    return "\n".join(blocks)


_TOML_HEADER_RE = re.compile(r"^\s*\[([^\[\]]+)\]\s*(?:#.*)?$")


def _strip_existing_codex_tables(raw: str, keys: set[str]) -> str:
    """Remove existing `[mcp_servers.<key>]` blocks while preserving all other TOML."""
    target_headers = set()
    for key in keys:
        target_headers.add(f"mcp_servers.{key}")
        target_headers.add(f'mcp_servers."{key}"')
        target_headers.add(f"mcp_servers.'{key}'")

    kept: list[str] = []
    skipping = False
    for line in raw.splitlines(keepends=True):
        m = _TOML_HEADER_RE.match(line)
        if m is not None:
            header = m.group(1).strip()
            skipping = header in target_headers or any(
                header.startswith(prefix + ".") for prefix in target_headers
            )
        if not skipping:
            kept.append(line)
    return "".join(kept).rstrip()


def merge_codex_toml_file(
    target_path: Path,
    *,
    mode: str,
    home: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Non-destructively merge `[mcp_servers."<name>"]` entries into Codex `config.toml`."""
    existed = target_path.exists()
    raw = target_path.read_text(encoding="utf-8") if existed else ""
    if raw.strip():
        tomllib.loads(raw)

    commands = resolve_server_commands(mode, home=home, resolve_paths=True)
    server_keys = set(commands.keys())
    prefix = _strip_existing_codex_tables(raw, server_keys)
    new_blocks = render_codex_toml_blocks(mode, home=home, resolve_paths=True)
    rendered = f"{prefix}\n\n{new_blocks}" if prefix else new_blocks
    if not rendered.endswith("\n"):
        rendered += "\n"

    parsed = tomllib.loads(rendered)
    mcp_table = parsed.get("mcp_servers", {})

    if not dry_run:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(rendered, encoding="utf-8")

    return {
        "path": str(target_path),
        "format": "codex",
        "root_key": "mcp_servers",
        "existed": existed,
        "servers_written": sorted(server_keys),
        "total_servers_in_file": len(mcp_table)
        if isinstance(mcp_table, dict)
        else len(server_keys),
        "dry_run": dry_run,
    }


def merge_mcp_config_file(
    target_path: Path,
    *,
    config_format: str,
    mode: str,
    home: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Non-destructively merge the 4 Exergy Lab MCP servers into a client config file."""
    if config_format == "codex":
        return merge_codex_toml_file(target_path, mode=mode, home=home, dry_run=dry_run)
    if config_format == "opencode":
        return merge_opencode_json_file(
            target_path, mode=mode, home=home, dry_run=dry_run
        )
    if config_format in {"claude", "cursor", "vscode"}:
        return merge_json_servers_file(
            target_path,
            config_format=config_format,
            mode=mode,
            home=home,
            dry_run=dry_run,
        )
    raise ValueError(
        f"Unsupported config_format {config_format!r}; "
        "expected 'claude', 'cursor', 'vscode', 'opencode', or 'codex'."
    )
