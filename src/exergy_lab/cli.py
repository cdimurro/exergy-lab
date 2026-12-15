"""Unified command-line interface for the Exergy Lab stack."""

from __future__ import annotations

import argparse
import importlib
import json
import os
import shutil
import sqlite3
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from . import (
    EXERGY_FACTOR_URL,
    PYTHON_LAYERS,
    STACK_LAYERS,
    SUPPORTED_CLIENTS,
    TOTAL_MCP_TOOLS,
    __version__,
    build_mcp_config,
    get_skill_markdown,
    install_agent_skill,
    installed_versions,
    setup_agents,
)

DEMO_PROMPT = """\
Use all four Exergy Lab MCP servers together on this industrial capital decision:

1. Call exergy-ledger (`query_ledger` or `find_electrification_opportunities`) to find
   a high-volume EU industrial low-temperature (<100 C) process-heat demand stream and
   flag any F0 (unstated temperature) physical blindness.
2. Call quantity-and-quality (`assess_exergy_match`) to compute the Gouy-Stodola exergy
   destruction (MWh_ex) and entropy generation (MJ/K) of serving that load with a
   900 C gas boiler versus an 85 C industrial heat pump at T0 = 20 C.
3. Call exergy-imperative (`optimize_exergy_matching_tool` and
   `screen_material_circularity_tool`) to rank supply candidates and screen copper
   recovery for the retrofit equipment (0.5 wt% virgin ore vs 85 wt% secondary scrap).
4. Call information-physics (`evaluate_decision_policy` and
   `allocate_decision_portfolio`) to decide whether to ACT NOW or CHECK FIRST (with a
   calibrated header-temperature audit and signal-by-signal contingency playbook) while
   enforcing a hard compressor safety guardrail and allocating a $250,000 plant capex
   budget across projects via exact MCKP.

Keep energy quantity, exergy quality (fx, MWh_ex), emissions, safety guardrails, and
real currency strictly separate.
"""


def _find_mcp_command(command: str) -> str | None:
    found = shutil.which(command)
    if found:
        return found
    scripts_dir = Path(sys.executable).resolve().parent
    suffix = ".exe" if os.name == "nt" else ""
    candidate = scripts_dir / f"{command}{suffix}"
    return str(candidate) if candidate.exists() else None


def _check_ledger_db() -> dict[str, Any]:
    try:
        from exergy_ledger.db_cache import resolve_db_path
    except (ImportError, AttributeError) as exc:  # pragma: no cover
        return {"available": False, "path": None, "records": 0, "error": str(exc)}

    db_path = resolve_db_path()
    if not db_path.exists():
        return {"available": False, "path": str(db_path), "records": 0}
    try:
        conn = sqlite3.connect(db_path)
        try:
            count = int(conn.execute("SELECT COUNT(*) FROM records").fetchone()[0])
        finally:
            conn.close()
        return {"available": True, "path": str(db_path), "records": count}
    except (sqlite3.Error, OSError) as exc:
        return {
            "available": False,
            "path": str(db_path),
            "records": 0,
            "error": str(exc),
        }


def _cmd_version(args: argparse.Namespace) -> int:
    versions = installed_versions()
    payload = {
        "exergy_lab": __version__,
        "python": sys.version.split()[0],
        "web_standard": EXERGY_FACTOR_URL,
        "total_mcp_tools": TOTAL_MCP_TOOLS,
        "packages": {k: v for k, v in versions.items() if k != "exergy-lab"},
        "layers": [layer.to_dict() for layer in STACK_LAYERS],
    }
    if args.json:
        print(json.dumps(payload, indent=2))
        return 0

    print(
        f"exergy-lab {__version__} "
        f"(Python {payload['python']}, {TOTAL_MCP_TOOLS} MCP tools)"
    )
    for layer in STACK_LAYERS:
        if layer.pypi is None:
            print(f"  Layer {layer.layer}: {layer.name:<22} web -> {layer.website}")
        else:
            ver = versions.get(layer.pypi) or "not installed"
            print(
                f"  Layer {layer.layer}: {layer.pypi:<22} {ver:<10} "
                f"({layer.mcp_tool_count} MCP tools)"
            )
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    versions = installed_versions()
    checks: list[dict[str, Any]] = []
    all_ok = True

    for layer in PYTHON_LAYERS:
        assert layer.pypi is not None
        assert layer.import_name is not None
        assert layer.mcp_command is not None
        import_ok = False
        import_error: str | None = None
        try:
            importlib.import_module(layer.import_name)
            import_ok = True
        except (ImportError, OSError, RuntimeError) as exc:
            import_error = str(exc)
            all_ok = False

        cmd_path = _find_mcp_command(layer.mcp_command)
        checks.append(
            {
                "layer": layer.layer,
                "package": layer.pypi,
                "version": versions.get(layer.pypi),
                "import_ok": import_ok,
                "import_error": import_error,
                "mcp_command": layer.mcp_command,
                "mcp_command_on_path": cmd_path is not None,
                "mcp_tool_count": layer.mcp_tool_count,
                "mcp_registry_name": layer.mcp_registry_name,
            }
        )

    db_status = _check_ledger_db()
    payload = {
        "ok": all_ok,
        "exergy_lab": __version__,
        "python": sys.version.split()[0],
        "total_mcp_tools": TOTAL_MCP_TOOLS,
        "uvx_available": shutil.which("uvx") is not None,
        "ledger_db": db_status,
        "packages": checks,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(
            f"Exergy Lab Doctor (v{__version__}, Python {payload['python']}, "
            f"{TOTAL_MCP_TOOLS} MCP tools)"
        )
        for item in checks:
            mark = "OK" if item["import_ok"] else "FAIL"
            ver = item["version"] or "missing"
            mcp_mark = "on PATH" if item["mcp_command_on_path"] else "not on PATH"
            print(
                f"  [{mark}] Layer {item['layer']} {item['package']}=={ver} "
                f"({item['mcp_command']}: {mcp_mark}, {item['mcp_tool_count']} tools)"
            )
        if db_status["available"]:
            print(
                f"  [OK]   SQLite Ledger cached: {db_status['path']} "
                f"({db_status['records']:,} records)"
            )
        else:
            print(
                "  [INFO] SQLite Ledger not cached locally yet "
                "(auto-downloads on first MCP run, or run 'exergy-lab download-db')"
            )
    return 0 if all_ok else 1


def _cmd_download_db(args: argparse.Namespace) -> int:
    from exergy_ledger.db_cache import download_published_db

    path = download_published_db(
        args.output,
        version=args.version,
        force=args.force,
    )
    payload = {
        "ok": True,
        "db_path": str(path),
        "bytes": path.stat().st_size,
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

        db_path = download_published_db()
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
    )
    if ledger_db is not None:
        result["ledger_db"] = ledger_db
    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    prefix = "[DRY RUN] " if result["dry_run"] else ""
    print(
        f"{prefix}Exergy Lab Setup (mode={result['mode']}, "
        f"{result['total_mcp_tools']} MCP tools)"
    )
    for item in result["clients"]:
        action = "updated" if item["existed"] else "created"
        print(f"  [MCP]   {item['client']:<15} {action} -> {item['path']}")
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
    print("Restart your AI client to activate all 60 Exergy Lab MCP tools.")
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
    if args.format == "codex":
        from .adapters import render_codex_toml_blocks

        rendered = render_codex_toml_blocks(mode=args.mode)
    else:
        cfg = build_mcp_config(mode=args.mode, client=args.format)
        rendered = json.dumps(cfg, indent=2) + "\n"
    if args.write:
        target = Path(args.write)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(rendered, encoding="utf-8")
        print(f"Wrote MCP config ({args.format}, mode={args.mode}) -> {target}")
        return 0
    print(rendered, end="")
    return 0


def _cmd_demo_prompt(_args: argparse.Namespace) -> int:
    print(DEMO_PROMPT, end="")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="exergy-lab",
        description="Unified CLI for the 5-layer open-source Exergy Lab stack.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    ver = sub.add_parser(
        "version", help="Print installed versions across all 5 Exergy Lab layers."
    )
    ver.add_argument("--json", action="store_true", help="Emit JSON output.")
    ver.set_defaults(func=_cmd_version)

    doc = sub.add_parser(
        "doctor",
        help="Verify imports, MCP entrypoints, and local SQLite ledger cache.",
    )
    doc.add_argument("--json", action="store_true", help="Emit JSON output.")
    doc.set_defaults(func=_cmd_doctor)

    dl = sub.add_parser(
        "download-db",
        help="Pre-fetch and SHA-256-verify the published Exergy Ledger SQLite DB.",
    )
    dl.add_argument("--output", default=None, help="Optional destination file path.")
    dl.add_argument("--version", default=None, help="Optional release tag version.")
    dl.add_argument("--force", action="store_true", help="Re-download even if cached.")
    dl.add_argument("--json", action="store_true", help="Emit JSON output.")
    dl.set_defaults(func=_cmd_download_db)

    st = sub.add_parser(
        "setup",
        help="Auto-configure all 4 MCP servers (60 tools) and install Agent Skill.",
    )
    st.add_argument(
        "--client",
        choices=("auto", "all", *SUPPORTED_CLIENTS),
        default="auto",
        help="Target AI client (default: auto-detect installed clients).",
    )
    st.add_argument(
        "--mode",
        choices=("auto", "uvx", "local"),
        default="auto",
        help="Server launch mode (default: auto).",
    )
    st.add_argument(
        "--project",
        default=None,
        help="Write project-scoped MCP configs & .agents/skills/ into this directory.",
    )
    st.add_argument(
        "--skip-skills",
        action="store_true",
        help="Configure MCP servers only without writing SKILL.md.",
    )
    st.add_argument(
        "--download-db",
        action="store_true",
        help="Pre-fetch the verified SQLite Exergy Ledger database (now enabled by default).",
    )
    st.add_argument(
        "--skip-db",
        action="store_true",
        help="Skip pre-warming the Exergy Ledger SQLite cache during setup (offline mode).",
    )
    st.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview target paths without modifying any files.",
    )
    st.add_argument("--json", action="store_true", help="Emit JSON output.")
    st.set_defaults(func=_cmd_setup)

    sk = sub.add_parser(
        "skill",
        help="Print or install the bundled 4-layer Exergy Lab Agent SKILL.md.",
    )
    sk.add_argument(
        "--install",
        nargs="?",
        const="",
        default=None,
        help="Install SKILL.md to user skill dirs (or pass a project directory).",
    )
    sk.add_argument("--dry-run", action="store_true", help="Preview without writing.")
    sk.add_argument("--json", action="store_true", help="Emit JSON output.")
    sk.set_defaults(func=_cmd_skill)

    mc = sub.add_parser(
        "mcp-config",
        help="Output MCP client JSON for all 4 Exergy Lab servers (60 tools).",
    )
    mc.add_argument(
        "--format",
        choices=("claude", "cursor", "vscode", "opencode", "codex", "raw"),
        default="claude",
        help="Target MCP client JSON structure (default: claude).",
    )
    mc.add_argument(
        "--mode",
        choices=("uvx", "local"),
        default="uvx",
        help="Launch servers via uvx (default) or installed local scripts.",
    )
    mc.add_argument(
        "--write",
        default=None,
        help="Write the JSON config to a file path instead of stdout.",
    )
    mc.set_defaults(func=_cmd_mcp_config)

    dp = sub.add_parser(
        "demo-prompt",
        help="Print a copy-pasteable prompt chaining all 4 Exergy Lab MCP servers.",
    )
    dp.set_defaults(func=_cmd_demo_prompt)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if not raw or (raw[0].startswith("-") and raw[0] not in {"-h", "--help"}):
        raw = ["setup", *raw]
    args = build_parser().parse_args(raw)
    return int(args.func(args))


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
