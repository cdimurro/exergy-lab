"""Durable MCP launch specs and client config adapters."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tomllib
from pathlib import Path
from typing import Any

from . import MCP_LAYERS, build_mcp_config
from ._config_edit import (
    atomic_write,
    edit_json_config,
    has_transport_conflict,
    is_cache_path,
)
from .release import uvx_args, uvx_vmcp_args

_cache_path = is_cache_path  # internal alias kept for the resolver call sites

_ROOT_KEYS = {
    "claude": "mcpServers",
    "cursor": "mcpServers",
    "vscode": "servers",
    "opencode": "mcp",
}


def is_ephemeral_uvx_env() -> bool:
    # POSIX venv interpreters may symlink out of the cache into the base install.
    return is_cache_path(sys.executable) or is_cache_path(sys.prefix)


def resolve_local_mcp_executable(command: str) -> str | None:
    """Use scripts next to this interpreter, not another installation on PATH."""
    if is_ephemeral_uvx_env():
        return None
    suffix = ".exe" if os.name == "nt" else ""
    candidate = Path(sys.executable).absolute().parent / f"{command}{suffix}"
    if candidate.is_file() and not is_cache_path(candidate.resolve()):
        return str(candidate)
    return None


def resolve_uvx_executable(home: Path | None = None) -> str | None:
    """Resolve uvx once so a GUI can run it without the installer shell's PATH."""
    h = home or Path.home()
    suffix = ".exe" if os.name == "nt" else ""
    name = f"uvx{suffix}"
    candidates = [
        h / ".local" / "bin" / name,
        h / ".cargo" / "bin" / name,
    ]
    if os.name != "nt":
        candidates.extend(
            Path(base) / name for base in ("/opt/homebrew/bin", "/usr/local/bin")
        )
    found = shutil.which("uvx")
    if found:
        candidates.insert(0, Path(found))
    for candidate in candidates:
        path = candidate.absolute()
        if path.is_file() and not _cache_path(path) and not _cache_path(path.resolve()):
            return str(path)
    return None


def resolve_server_commands(
    mode: str,
    *,
    home: Path | None = None,
    resolve_paths: bool = True,
    vmcp_profile: str | None = None,
    vmcp_manifest: str | None = None,
) -> dict[str, tuple[str, list[str]]]:
    """Return `{server_key: (command, args)}` for the release manifest or vMCP."""
    if mode not in {"uvx", "local"}:
        raise ValueError(f"Unsupported mode {mode!r}; expected 'uvx' or 'local'.")
    uvx = (
        resolve_uvx_executable(home=home) if mode == "uvx" and resolve_paths else "uvx"
    )
    if not uvx:
        raise ValueError(
            "Cannot locate a durable uvx executable. Install uv and rerun with uvx on PATH."
        )

    if vmcp_profile is not None or vmcp_manifest is not None:
        manifest_arg = (
            str(Path(vmcp_manifest).resolve()) if vmcp_manifest is not None else None
        )
        profile_arg = vmcp_profile or "router"
        if manifest_arg is None:
            from .vmcp.profiles import get_vmcp_profile

            get_vmcp_profile(profile_arg)
        if mode == "uvx":
            return {
                "exergy-lab-vmcp": (
                    uvx,
                    uvx_vmcp_args(profile=profile_arg, manifest=manifest_arg),
                )
            }
        cmd = (
            resolve_local_mcp_executable("exergy-lab-vmcp")
            if resolve_paths
            else "exergy-lab-vmcp"
        )
        if not cmd:
            raise ValueError(
                "Missing persistent exergy-lab-vmcp beside this interpreter. "
                "Install exergy-lab persistently or use --mode uvx."
            )
        tail = (
            ["--manifest", manifest_arg] if manifest_arg else ["--profile", profile_arg]
        )
        return {"exergy-lab-vmcp": (cmd, tail)}

    result = {}
    for layer in MCP_LAYERS:
        assert layer.mcp_server_key and layer.mcp_command
        if mode == "uvx":
            result[layer.mcp_server_key] = (
                uvx,
                uvx_args(layer),
            )
        else:
            cmd = (
                resolve_local_mcp_executable(layer.mcp_command)
                if resolve_paths
                else layer.mcp_command
            )
            if not cmd:
                raise ValueError(
                    f"Missing persistent {layer.mcp_command} beside this interpreter. "
                    "Install exergy-lab persistently or use --mode uvx."
                )
            result[layer.mcp_server_key] = (cmd, [])
    return result


def _codex_blocks(commands: dict[str, tuple[str, list[str]]]) -> str:
    return "\n".join(
        f'[mcp_servers."{key}"]\ncommand = {json.dumps(cmd, ensure_ascii=False)}\n'
        f"args = {json.dumps(args, ensure_ascii=False)}\n"
        for key, (cmd, args) in commands.items()
    )


def render_codex_toml_blocks(
    mode: str = "uvx",
    *,
    home: Path | None = None,
    resolve_paths: bool = False,
    vmcp_profile: str | None = None,
    vmcp_manifest: str | None = None,
) -> str:
    """Render `[mcp_servers."<key>"]` TOML blocks for Codex CLI."""
    return _codex_blocks(
        resolve_server_commands(
            mode,
            home=home,
            resolve_paths=resolve_paths,
            vmcp_profile=vmcp_profile,
            vmcp_manifest=vmcp_manifest,
        )
    )


def _merge_codex(
    raw: str, commands: dict[str, tuple[str, list[str]]]
) -> tuple[str, list[str], dict[str, str], int]:
    existing = tomllib.loads(raw).get("mcp_servers", {})
    if not isinstance(existing, dict):
        raise ValueError("Expected mcp_servers to be a TOML table")
    additions = {}
    conflicts = {}
    for key, (cmd, args) in commands.items():
        if key not in existing:
            additions[key] = (cmd, args)
            continue
        entry = existing[key]
        if (
            not isinstance(entry, dict)
            or has_transport_conflict(entry, expected_type="stdio")
            or entry.get("command") != cmd
            or entry.get("args", []) != args
        ):
            conflicts[key] = (
                "Existing Codex entry differs; update its command and args manually."
            )
    if not additions:
        return raw, [], conflicts, len(existing)
    rendered = raw + ("\n\n" if raw else "") + _codex_blocks(additions)
    try:
        tomllib.loads(rendered)
    except tomllib.TOMLDecodeError:
        conflicts.update(
            dict.fromkeys(
                additions, "Codex table cannot be extended in place; merge manually."
            )
        )
        return raw, [], conflicts, len(existing)
    return rendered, list(additions), conflicts, len(existing) + len(additions)


def merge_mcp_config_file(
    target_path: Path,
    *,
    config_format: str,
    mode: str,
    home: Path | None = None,
    dry_run: bool = False,
    vmcp_profile: str | None = None,
    vmcp_manifest: str | None = None,
) -> dict[str, Any]:
    """Edit only launcher values in recognized entries; leave other entries intact."""
    if config_format not in {*_ROOT_KEYS, "codex"}:
        raise ValueError(f"Unsupported config_format {config_format!r}.")
    existed = target_path.exists()
    if target_path.is_symlink():
        raise ValueError("Config is a symlink; merge the resolved target manually.")
    original = target_path.read_bytes() if existed else None
    raw = original.decode("utf-8-sig") if original is not None else ""
    commands = resolve_server_commands(
        mode,
        home=home,
        vmcp_profile=vmcp_profile,
        vmcp_manifest=vmcp_manifest,
    )
    if config_format == "codex":
        root = "mcp_servers"
        rendered, changed, conflicts, total = _merge_codex(raw, commands)
    else:
        root = _ROOT_KEYS[config_format]
        incoming = build_mcp_config(
            client=config_format,
            mode=mode,
            vmcp_profile=vmcp_profile,
            vmcp_manifest=vmcp_manifest,
        )[root]
        for key, (cmd, args) in commands.items():
            if config_format == "opencode":
                incoming[key]["command"] = [cmd, *args]
            else:
                incoming[key].update(command=cmd, args=args)
        rendered, changed, conflicts, total = edit_json_config(
            raw, root, incoming, config_format=config_format
        )
    if not dry_run and rendered != raw:
        encoding = (
            "utf-8-sig"
            if original and original.startswith(b"\xef\xbb\xbf")
            else "utf-8"
        )
        atomic_write(target_path, rendered.encode(encoding), original)
    return {
        "path": str(target_path),
        "format": config_format,
        "root_key": root,
        "existed": existed,
        "servers_written": sorted(changed),
        "total_servers_in_file": total,
        "conflicts": conflicts,
        "dry_run": dry_run,
    }
