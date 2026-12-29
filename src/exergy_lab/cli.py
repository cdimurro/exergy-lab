"""Unified command-line interface for the Exergy Lab stack."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from . import (
    DOMAIN_MCP_TOOLS,
    EXERGY_FACTOR_URL,
    ROUTER_LAYER,
    ROUTER_MCP_TOOLS,
    STACK_LAYERS,
    SUPPORTED_CLIENTS,
    TOTAL_MCP_TOOLS,
    __version__,
    installed_versions,
)
from .decision_cli import register_decision_subcommands
from .doctor import EXIT_CODES, diagnose, diagnose_vmcp
from .memory.cli import register_memory_subcommand
from .release import release_manifest
from .setup_cli import (
    _cmd_download_db,
    _cmd_mcp_config,
    _cmd_setup,
    _cmd_skill,
)
from .vmcp.profiles import VMCP_PROFILES  # noqa: F401
from .vmcp_cli import register_vmcp_subcommand

DEMO_PROMPT = """\
Use all four Exergy Lab MCP servers together on this industrial capital decision:

1. Call exergy-ledger (`query_ledger` or `find_electrification_opportunities`) to find
   a high-volume EU industrial low-temperature (<100 C) process-heat demand stream and
   flag any F0 (unstated temperature) physical blindness. If the load is F0, do not
   calculate point exergy for the record. Keep any separately stated scenarios labeled
   as assumptions, or recommend a measurement before computing a point estimate.
2. For a temperature-resolved observation or separately labeled scenario, call quantity-and-quality (`assess_exergy_match`) to compute the Gouy-Stodola exergy
   destruction (MWh_ex) and entropy generation (MJ/K) of serving that load with a
   900 C gas boiler versus an 85 C industrial heat pump at T0 = 20 C.
3. Call exergy-imperative (`optimize_exergy_matching_tool` and
   `screen_material_circularity_tool`) to rank supply candidates and screen copper
   recovery for the retrofit equipment (0.5 wt% virgin ore vs 85 wt% secondary scrap).
4. Call information-physics: `audit_evidence` to show what the current metering cannot
   distinguish about header temperature, `evaluate_case` to decide whether to commit
   now or check the temperature first (signal-by-signal playbook), with a hard
   compressor safety limit, and `allocate_portfolio` to allocate a $250,000 plant capex
   budget across projects via exact MCKP. Show each `decision_record.display` verbatim.
   Optionally `seal_passport` the case and `verify_passport` it.

Keep energy quantity, exergy quality (fx, MWh_ex), emissions, safety limits, and
real currency strictly separate.
"""


def _cmd_version(args: argparse.Namespace) -> int:
    versions = installed_versions()
    payload = {
        "exergy_lab": __version__,
        "python": sys.version.split()[0],
        "web_standard": EXERGY_FACTOR_URL,
        "domain_mcp_tools": DOMAIN_MCP_TOOLS,
        "router_mcp_tools": ROUTER_MCP_TOOLS,
        "total_mcp_tools": TOTAL_MCP_TOOLS,
        "packages": {k: v for k, v in versions.items() if k != "exergy-lab"},
        "layers": [layer.to_dict() for layer in STACK_LAYERS],
        "router_layer": ROUTER_LAYER.to_dict(),
    }
    if args.json:
        print(json.dumps(payload, indent=2))
        return 0

    print(
        f"exergy-lab {__version__} "
        f"(Python {payload['python']}, {DOMAIN_MCP_TOOLS} domain + "
        f"{ROUTER_MCP_TOOLS} router = {TOTAL_MCP_TOOLS} MCP tools)"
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


def _cmd_manifest(_args: argparse.Namespace) -> int:
    print(json.dumps(release_manifest(), indent=2))
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    if args.vmcp is not None:
        payload = diagnose_vmcp(profile=args.vmcp)
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(
                f"Exergy Lab Doctor (vMCP {payload['profile']}): {payload['status']} "
                f"({payload.get('tool_count', 0)} tools, init {payload.get('init_ms', 0)} ms, "
                f"probe={payload.get('probe', payload.get('error', 'n/a'))})"
            )
        return EXIT_CODES[payload["status"]]
    payload = diagnose(
        strict=args.strict, requested_mode=args.mode, timeout=args.timeout
    )
    payload.update(exergy_lab=__version__, python=sys.version.split()[0])
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"Exergy Lab Doctor ({payload['mode']}): {payload['status']}")
        if payload["launch_error"]:
            print(f"  [FAIL] {payload['launch_error']}")
        for pkg in payload["packages"]:
            protocol = pkg.get("protocol", {})
            if args.strict:
                detail = (
                    f"{protocol['observed_tools']} MCP tools responding"
                    if protocol.get("ok")
                    else protocol.get("error", "launchers unavailable")
                )
                version = protocol.get("runtime_version", "unknown")
            else:
                detail = pkg["import_error"] or "importable; protocol not checked"
                version = pkg["version"] or "missing"
            print(
                f"  {pkg['package']} {version} (expected {pkg['expected_version']}): {detail}"
            )
        ledger = payload["ledger_db"]
        if ledger["available"]:
            label = (
                "verified" if ledger["verified"] else "present; integrity not checked"
            )
            print(
                f"  SQLite Ledger ({label}): {ledger['path']} ({ledger['records']:,} records)"
            )
        else:
            print(f"  [DB] {ledger['error']}")
        mem = payload.get("memory") or {}
        if mem:
            if not mem.get("enabled", True):
                print("  Experience Memory   : disabled (EXERGY_LAB_MEMORY=0)")
            else:
                state = "active" if mem.get("global_exists") else "ready (empty)"
                extra = (
                    f", project={mem['project_db']}" if mem.get("project_db") else ""
                )
                print(
                    f"  Experience Memory ({state}): {mem.get('global_db') or 'n/a'}{extra}"
                )
        if payload["status"] == "unchecked":
            print("  Run 'exergy-lab doctor --strict' to check runtime readiness.")
    return EXIT_CODES[payload["status"]]


def _cmd_bench(args: argparse.Namespace) -> int:
    from .bench import run_benchmark

    payload = run_benchmark()
    if args.json:
        print(json.dumps(payload, indent=2))
        return 0 if payload["ok"] else 1
    print(
        f"Exergy Lab {payload['exergy_lab_version']} Benchmark "
        f"(router mean: {payload['router_mean_ms']} ms, "
        f"2-step pipeline: {payload['pipeline_2step_ms']} ms):"
    )
    for row in payload["profiles"]:
        print(
            f"  {row['profile']:<20} | {row['tool_count']:2d} tools | "
            f"~{row['estimated_tokens']:5,} tok (-{row['savings_vs_5_server_pct']:4.1f}%) | "
            f"init {row['init_ms']:6.2f} ms"
        )
    return 0 if payload["ok"] else 1


def _cmd_demo_prompt(_args: argparse.Namespace) -> int:
    print(DEMO_PROMPT, end="")
    return 0


def _probe_timeout(value: str) -> int:
    try:
        timeout = int(value)
    except ValueError:
        timeout = 0
    if not 1 <= timeout <= 120:
        raise argparse.ArgumentTypeError("expected 1 to 120 seconds")
    return timeout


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
    doc.add_argument(
        "--strict",
        action="store_true",
        help="Run actual bounded MCP and SQLite probes.",
    )
    doc.add_argument("--mode", choices=("auto", "local", "uvx"), default="auto")
    doc.add_argument(
        "--timeout",
        type=_probe_timeout,
        default=30,
        help="Seconds per server (1-120; default: 30).",
    )
    doc.add_argument(
        "--vmcp",
        nargs="?",
        const="router",
        default=None,
        help="Probe single-process vMCP init latency, tool count, and pipeline smoke test.",
    )
    doc.set_defaults(func=_cmd_doctor)

    sub.add_parser(
        "manifest", help="Print the candidate release manifest as JSON."
    ).set_defaults(func=_cmd_manifest)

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
        "--vmcp",
        nargs="?",
        const="router",
        default=None,
        help=(
            "Configure a single-process Virtual MCP server instead of 5 servers "
            "(supports built-in or '+'-composed profiles; default: router)."
        ),
    )
    st.add_argument(
        "--vmcp-manifest",
        default=None,
        help="Configure a single-process vMCP server using a custom JSON manifest file.",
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
        "--portable",
        action="store_true",
        help="Emit PATH-relative command names for templates.",
    )
    mc.add_argument(
        "--vmcp",
        nargs="?",
        const="router",
        default=None,
        help=(
            "Emit a single-server Virtual MCP config instead of 5 servers "
            "(supports built-in or '+'-composed profiles; default: router)."
        ),
    )
    mc.add_argument(
        "--vmcp-manifest",
        default=None,
        help="Emit a single-server vMCP config pointing to a custom JSON manifest.",
    )
    mc.add_argument(
        "--write",
        default=None,
        help="Write a new config file instead of stdout; never overwrite.",
    )
    mc.set_defaults(func=_cmd_mcp_config)

    dp = sub.add_parser(
        "demo-prompt",
        help="Print a copy-pasteable prompt chaining all 4 Exergy Lab MCP servers.",
    )
    dp.set_defaults(func=_cmd_demo_prompt)

    bn = sub.add_parser(
        "bench",
        help="Measure live router inference latency, vMCP profile init/tokens, and pipeline speed.",
    )
    bn.add_argument("--json", action="store_true", help="Emit JSON output.")
    bn.set_defaults(func=_cmd_bench)

    register_decision_subcommands(sub)
    register_vmcp_subcommand(sub)
    register_memory_subcommand(sub)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if not raw or (raw[0].startswith("-") and raw[0] not in {"-h", "--help"}):
        raw = ["setup", *raw]
    args = build_parser().parse_args(raw)
    return int(args.func(args))


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
