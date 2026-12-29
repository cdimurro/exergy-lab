"""CLI subcommands for the instantaneous Exergy Lab decision model and router MCP."""

from __future__ import annotations

import argparse
import json
import sys

from .decision import decide, get_model_info, lookup_tool_profiles
from .router_mcp import serve_stdio


def _cmd_decide(args: argparse.Namespace) -> int:
    task = " ".join(args.task).strip()
    if not task and not sys.stdin.isatty():
        task = sys.stdin.read().strip()
    if not task:
        print("Error: provide a task string or pipe it via stdin.", file=sys.stderr)
        return 2
    layer = None if args.layer == "all" else int(args.layer)
    result = decide(
        task,
        top_k=args.top_k,
        layer=layer,
        offline_only=args.offline_only,
        include_limitations=not args.brief,
        include_examples=not args.brief,
    )
    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    ab = result["abstention"]
    wf = result["workflow"]
    print(
        f"Exergy Lab Decision ({result['latency_ms']:.2f} ms) -> "
        f"{result['decision'].upper()} [{ab['mode']} {ab['confidence']:.0%}]"
    )
    print(f"  Workflow : {wf['mode']} ({wf['confidence']:.0%})")
    print(f"  Guidance : {ab['recommended_action']}")
    if ab["mode"] != "use_exergy_mcp":
        print(f"  Reason   : {ab['reason']}")

    if wf["recommended_chain"] and len(wf["recommended_chain"]) > 1:
        chain_str = " -> ".join(
            f"L{s['layer']}:{s['tool']}({s['confidence']:.0%})"
            for s in wf["recommended_chain"]
        )
        print(f"  Chain    : {chain_str}")

    if result["recommendations"]:
        print("\nRecommended Tools:")
        for idx, rec in enumerate(result["recommendations"], start=1):
            req = ", ".join(rec["required_args"]) if rec["required_args"] else "none"
            print(
                f"  {idx}. {rec['tool_id']}  [conf={rec['confidence']:.0%} | "
                f"{rec['accuracy_class']} | ~{rec['typical_latency_ms']} ms | {rec['network_behavior']}]"
            )
            print(f"     Summary : {rec['summary']}")
            print(f"     Required: {req}")
            if not args.brief:
                print(f"     Accuracy: {rec['accuracy_notes']}")
                for hint in rec.get("input_hints", []):
                    print(f"     Hint    : {hint}")
                if "example_args" in rec:
                    print(f"     Example : {json.dumps(rec['example_args'])}")
                for lim in rec.get("limitations", []):
                    print(f"     Limit   : {lim}")
    else:
        print("\nRecommended Tools: none (abstain from Exergy Lab MCP tools)")

    if result["warnings"]:
        print("\nWarnings:")
        for warn in result["warnings"]:
            print(f"  [!] ({warn['flag']} {warn['probability']:.0%}) {warn['message']}")
    if result.get("learned_warnings"):
        print("\nLearned Experience Hints:")
        for lw in result["learned_warnings"]:
            print(
                f"  [*] ({lw['memory_id']} {lw['scope']}/{lw['enforcement']}) {lw['message']}"
            )
    if result.get("learned_pipeline"):
        lp = result["learned_pipeline"]
        steps_str = " -> ".join(s["tool"] for s in lp.get("steps", []))
        print(
            f"\nLearned Pipeline (weight={lp['weight']:.2f}, n={lp['n_obs']}): {steps_str}"
        )
    return 0


def _cmd_profile(args: argparse.Namespace) -> int:
    profiles = lookup_tool_profiles(
        args.query,
        server=args.server,
        accuracy_class=args.accuracy_class,
        offline_only=args.offline_only,
    )
    if args.json:
        print(
            json.dumps(
                {
                    "ok": True,
                    "count": len(profiles),
                    "model": get_model_info(),
                    "profiles": profiles,
                },
                indent=2,
            )
        )
        return 0
    if not profiles:
        print("No matching tools found.", file=sys.stderr)
        return 1
    print(f"Exergy Lab Tool Profiles ({len(profiles)} matching):")
    for prof in profiles:
        req = ", ".join(prof["required_args"]) if prof["required_args"] else "none"
        print(
            f"\n- {prof['tool_id']} (Layer {prof['layer']}, {prof['accuracy_class']}, "
            f"~{prof['typical_latency_ms']} ms, {prof['network_behavior']})"
        )
        print(f"  Summary : {prof['summary']}")
        print(f"  Domain  : {prof['valid_domain']}")
        print(f"  Accuracy: {prof['accuracy_notes']}")
        print(f"  Required: {req}")
        for hint in prof.get("input_hints", []):
            print(f"  Hint    : {hint}")
        if "example_args" in prof:
            print(f"  Example : {json.dumps(prof['example_args'])}")
        for lim in prof["limitations"]:
            print(f"  Limit   : {lim}")
        for pit in prof["common_pitfalls"]:
            print(f"  Pitfall : {pit}")
    return 0


def _cmd_router_mcp(_args: argparse.Namespace) -> int:
    return serve_stdio()


def register_decision_subcommands(sub: argparse._SubParsersAction) -> None:
    """Register `decide`, `route`, `profile`, and `router-mcp` on the CLI parser."""
    dec = sub.add_parser(
        "decide",
        aliases=["route"],
        help="Run the instantaneous trained decision model to pick tools, chains, and limitations.",
    )
    dec.add_argument("task", nargs="*", help="Task prompt (or pipe via stdin).")
    dec.add_argument(
        "--top-k",
        type=int,
        default=5,
        help="Maximum tools to return (1-20; default: 5).",
    )
    dec.add_argument(
        "--layer",
        choices=("all", "2", "3", "4", "5"),
        default="all",
        help="Restrict recommendations to one stack layer (default: all).",
    )
    dec.add_argument(
        "--offline-only",
        action="store_true",
        help="Exclude tools requiring external network or SQLite download.",
    )
    dec.add_argument(
        "--brief",
        action="store_true",
        help="Omit detailed limitation lists in output.",
    )
    dec.add_argument("--json", action="store_true", help="Emit structured JSON output.")
    dec.set_defaults(func=_cmd_decide)

    prof = sub.add_parser(
        "profile",
        help="Inspect verified accuracy, latency, domain, and limitations for the 60 MCP tools.",
    )
    prof.add_argument(
        "query",
        nargs="?",
        default=None,
        help="Tool name, '<server>/<tool>' ID, or search keyword (omit to list all).",
    )
    prof.add_argument(
        "--server",
        choices=(
            "quantity-and-quality",
            "exergy-ledger",
            "exergy-imperative",
            "information-physics",
        ),
        default=None,
        help="Filter by MCP server.",
    )
    prof.add_argument(
        "--accuracy-class",
        default=None,
        help="Filter by accuracy class (e.g. reference_eos, exact_thermodynamic).",
    )
    prof.add_argument(
        "--offline-only",
        action="store_true",
        help="Show only strictly offline tools.",
    )
    prof.add_argument(
        "--json", action="store_true", help="Emit structured JSON output."
    )
    prof.set_defaults(func=_cmd_profile)

    rmcp = sub.add_parser(
        "router-mcp",
        aliases=("mcp",),
        help="Run the bundled Exergy Lab Decision Router stdio MCP server (2 advisor tools).",
    )
    rmcp.set_defaults(func=_cmd_router_mcp)
