"""CLI handlers for installer, skill and data operations."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import TOTAL_MCP_TOOLS, build_mcp_config
from ._config_edit import atomic_write
from ._ledger_asset import verify_ledger
from .release import LEDGER_RELEASE
from .setup import get_skill_markdown, install_agent_skill, setup_agents


def _cmd_download_db(args: argparse.Namespace) -> int:
    from exergy_ledger.db_cache import download_published_db

    version = args.version or LEDGER_RELEASE
    try:
        path = download_published_db(args.output, version=version, force=args.force)
        if version.lstrip("v") == LEDGER_RELEASE.lstrip("v"):
            status = verify_ledger(path, strict=True)
            if not status["verified"]:
                raise ValueError(
                    status["error"] + " Use --force to replace a corrupt cache."
                )
    except (OSError, RuntimeError, ValueError) as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        else:
            print(f"Ledger download failed: {exc}", file=sys.stderr)
        return 1
    payload = {
        "ok": True,
        "db_path": str(path),
        "bytes": path.stat().st_size,
        "release": version,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"Exergy Ledger SQLite ready -> {path} ({payload['bytes']:,} bytes)")
    return 0


def _prewarm_ledger_db() -> dict[str, Any]:
    """Best-effort pre-warm of the Exergy Ledger SQLite cache before writing MCP configs."""
    try:
        from exergy_ledger.db_cache import download_published_db

        db_path = download_published_db(version=LEDGER_RELEASE)
        status = verify_ledger(db_path, strict=True)
        if not status["verified"]:
            raise ValueError(
                status["error"]
                + " Use 'exergy-lab download-db --force' to repair the cache."
            )
        return {
            "ok": True,
            "path": str(db_path),
            "bytes": db_path.stat().st_size,
        }
    except Exception as exc:
        return {
            "ok": False,
            "skipped": True,
            "error": str(exc),
        }


def _cmd_setup(args: argparse.Namespace) -> int:
    project_dir = Path(args.project).resolve() if args.project else None
    clients = [args.client] if args.client else ["auto"]
    ledger_db: dict[str, Any] | None = None
    # Pre-warm before writing MCP configs so clients hot-reloading mcp.json connect immediately.
    if not args.dry_run and not args.skip_db:
        ledger_db = _prewarm_ledger_db()
    result = setup_agents(
        clients=clients,
        mode=args.mode,
        project_dir=project_dir,
        install_skills=not args.skip_skills,
        dry_run=args.dry_run,
        vmcp_profile=getattr(args, "vmcp", None),
        vmcp_manifest=getattr(args, "vmcp_manifest", None),
    )
    if ledger_db is not None:
        result["ledger_db"] = ledger_db
    if args.json:
        print(json.dumps(result, indent=2))
        return 0 if result["ok"] else 1

    prefix = "[DRY RUN] " if result["dry_run"] else ""
    vmcp_note = f", vmcp={result['vmcp_profile']}" if result.get("vmcp_profile") else ""
    print(
        f"{prefix}Exergy Lab Setup (mode={result['mode']}{vmcp_note}, "
        f"{result['total_mcp_tools']} MCP tools)"
    )
    if result["launch_error"]:
        print(f"  [FAIL] {result['launch_error']}")
    for item in result["clients"]:
        if item.get("error"):
            print(f"  [FAIL]  {item['client']}: {item['path']}: {item['error']}")
            continue
        if item["servers_written"]:
            action = "would update" if result["dry_run"] else "updated"
        else:
            action = "unchanged"
        print(f"  [MCP]   {item['client']:<15} {action} -> {item['path']}")
        for key, reason in item["conflicts"].items():
            print(f"          [CONFLICT] {key}: {reason}")
    for sk in result["skills"]:
        action = "updated" if sk["existed"] else "created"
        print(f"  [SKILL] exergy-lab      {action} -> {sk['path']}")
    if "ledger_db" in result:
        if result["ledger_db"].get("ok"):
            print(f"  [DB]    SQLite cached   -> {result['ledger_db']['path']}")
        else:
            print(
                "  [DB]    SQLite pre-warm skipped "
                f"({result['ledger_db'].get('error', 'offline')}); "
                "run 'exergy-lab download-db' later"
            )
    other = result.get("detected_other_harnesses") or []
    if other:
        print(
            "  [INFO]  Also detected SKILL.md-compatible harness(es): "
            f"{', '.join(other)} (shared ~/.agents/skills/exergy-lab/SKILL.md installed; "
            "run 'exergy-lab mcp-config' for manual MCP JSON/TOML)"
        )
    if not result["ok"]:
        print("Resolve the config conflicts or errors, then rerun setup.")
        return 1
    if not result["dry_run"]:
        print(
            f"Restart your AI client to activate the servers ({TOTAL_MCP_TOOLS} tools)."
        )
    return 0


def _cmd_skill(args: argparse.Namespace) -> int:
    if args.install is not None:
        project_dir = Path(args.install).resolve() if args.install else None
        written = install_agent_skill(project_dir=project_dir, dry_run=args.dry_run)
        if args.json:
            print(json.dumps({"ok": True, "skills": written}, indent=2))
        else:
            for item in written:
                print(f"Installed Exergy Lab SKILL.md -> {item['path']}")
        return 0
    print(get_skill_markdown(), end="")
    return 0


def _cmd_mcp_config(args: argparse.Namespace) -> int:
    vmcp_profile = getattr(args, "vmcp", None)
    vmcp_manifest = getattr(args, "vmcp_manifest", None)
    try:
        if args.format == "codex":
            from .adapters import render_codex_toml_blocks

            rendered = render_codex_toml_blocks(
                mode=args.mode,
                resolve_paths=not args.portable,
                vmcp_profile=vmcp_profile,
                vmcp_manifest=vmcp_manifest,
            )
        else:
            cfg = build_mcp_config(
                mode=args.mode,
                client=args.format,
                resolve_paths=not args.portable,
                vmcp_profile=vmcp_profile,
                vmcp_manifest=vmcp_manifest,
            )
            rendered = json.dumps(cfg, indent=2) + "\n"
        if args.write:
            target = Path(args.write)
            atomic_write(target, rendered.encode("utf-8"), None)
            print(f"Wrote MCP config ({args.format}, mode={args.mode}) -> {target}")
            return 0
    except (ValueError, OSError) as exc:
        print(f"Could not generate MCP config: {exc}", file=sys.stderr)
        return 1
    print(rendered, end="")
    return 0
