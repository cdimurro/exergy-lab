"""CLI subcommand (`exergy-lab vmcp`) and standalone `exergy-lab-vmcp` entrypoint."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from .vmcp import (
    create_vmcp_server,
    list_vmcp_profiles,
    serve_vmcp_http,
    serve_vmcp_stdio,
)

FULL_BASELINE_TOKENS = 22_900


def _cmd_vmcp(args: argparse.Namespace) -> int:
    compact: bool | None = None
    if args.no_compact:
        compact = False
    elif args.compact:
        compact = True

    if args.list_profiles:
        rows = []
        for prof in list_vmcp_profiles():
            srv = create_vmcp_server(
                profile=prof.name,
                compact=compact,
                ledger_db_path=args.db,
                memory_enabled=False,
            )
            try:
                budget = srv.context_budget()
            finally:
                srv.close()
            savings = max(
                0.0,
                100.0 * (1.0 - budget["estimated_tokens"] / FULL_BASELINE_TOKENS),
            )
            budget["savings_vs_5_server_pct"] = round(savings, 1)
            rows.append(budget)
        if args.json:
            print(
                json.dumps(
                    {
                        "baseline_5_server_tokens": FULL_BASELINE_TOKENS,
                        "profiles": rows,
                    },
                    indent=2,
                )
            )
            return 0
        print(
            f"Exergy Lab Virtual MCP (vMCP) Profiles "
            f"(baseline 5-server 62-tool stack: ~{FULL_BASELINE_TOKENS:,} tokens):"
        )
        for row in rows:
            print(
                f"  {row['profile']:<17} | {row['tool_count']:2d} tools | "
                f"~{row['estimated_tokens']:5,} tok | "
                f"-{row['savings_vs_5_server_pct']:4.1f}% | {row['summary']}"
            )
        return 0

    try:
        srv = create_vmcp_server(
            profile=args.profile,
            manifest=args.manifest,
            compact=compact,
            ledger_db_path=args.db,
            audit_log=args.audit_log,
            memory_enabled=not args.no_memory,
            memory_db=args.memory_db,
            project_dir=args.project_dir,
            with_memory_tools=args.with_memory_tools,
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Could not initialize vMCP server: {exc}", file=sys.stderr)
        return 2
    if args.transport == "http":
        return serve_vmcp_http(
            srv, host=args.host, port=args.port, auth_token=args.auth_token
        )
    return serve_vmcp_stdio(srv)


def _add_vmcp_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--profile",
        default="router",
        help=(
            "Built-in JTBD vMCP profile or '+'-composed profile string "
            "(e.g. 'router', 'thermal-pinch+capital-decision'; default: router)."
        ),
    )
    parser.add_argument(
        "--transport",
        choices=("stdio", "http"),
        default="stdio",
        help="MCP transport: 'stdio' (default) or Streamable HTTP ('http').",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host for --transport http (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="Bind port for --transport http (default: 8765).",
    )
    parser.add_argument(
        "--auth-token",
        default=None,
        help="Optional Bearer token required on POST /mcp for --transport http.",
    )
    parser.add_argument(
        "--audit-log",
        default=None,
        help="Optional path to append JSONL tool-call audit records.",
    )
    parser.add_argument(
        "--manifest",
        default=None,
        help="Path to a custom JSON vMCP manifest (passthrough globs + virtual_tools).",
    )
    parser.add_argument(
        "--list-profiles",
        action="store_true",
        help="List built-in vMCP profiles with live measured tool counts and token savings.",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Compact verbose tool/parameter descriptions and omit Pydantic titles (default).",
    )
    parser.add_argument(
        "--no-compact",
        action="store_true",
        help="Preserve uncompacted raw tool schemas from upstream servers.",
    )
    parser.add_argument(
        "--db",
        default=None,
        help="Optional explicit SQLite path for exergy-ledger tools.",
    )
    parser.add_argument(
        "--no-memory",
        action="store_true",
        help="Disable Executable Experience Memory (stateless/air-gapped benchmark mode).",
    )
    parser.add_argument(
        "--memory-db",
        default=None,
        help="Optional explicit SQLite path for Executable Experience Memory.",
    )
    parser.add_argument(
        "--project-dir",
        default=None,
        help="Optional project directory for layered .exergy-lab/memory.db.",
    )
    parser.add_argument(
        "--with-memory-tools",
        action="store_true",
        help="Also expose opt-in record_exergy_lesson and inspect_exergy_memory MCP tools.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON output (used with --list-profiles).",
    )


def register_vmcp_subcommand(sub: argparse._SubParsersAction) -> None:
    """Register `exergy-lab vmcp` on the main CLI parser."""
    vmcp = sub.add_parser(
        "vmcp",
        help=(
            "Run a single-process Virtual MCP (vMCP) server scoped by JTBD profile "
            "or active router gateway (cuts context bloat by 78-95%%)."
        ),
    )
    _add_vmcp_arguments(vmcp)
    vmcp.set_defaults(func=_cmd_vmcp)


def main(argv: Sequence[str] | None = None) -> int:
    """Standalone console entrypoint for `exergy-lab-vmcp`."""
    parser = argparse.ArgumentParser(
        prog="exergy-lab-vmcp",
        description="Single-process Virtual MCP (vMCP) server for Exergy Lab.",
    )
    _add_vmcp_arguments(parser)
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    return _cmd_vmcp(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
