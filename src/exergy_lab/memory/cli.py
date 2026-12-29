"""CLI subcommands (`exergy-lab memory ...`) for Executable Experience Memory."""

from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path
from typing import Any

from ..decision.catalog import tool_id_order
from .distill import distill_memory, promote_to_skill
from .layered import LayeredMemoryStore, open_memory_store


def _validate_tool_patterns(patterns: list[str]) -> list[str]:
    """Return error strings for unknown --tool names, with closest-match suggestions."""
    known_ids = list(tool_id_order())
    known_short = {tid.split("/", 1)[-1] for tid in known_ids}
    valid_set = set(known_ids) | known_short | {"*"}
    candidates = sorted(set(known_ids) | known_short)
    errors: list[str] = []
    for pat in patterns:
        if pat in valid_set:
            continue
        near = difflib.get_close_matches(pat, candidates, n=3, cutoff=0.55)
        hint = f" Did you mean: {', '.join(near)}?" if near else ""
        errors.append(f"Unknown Exergy Lab tool {pat!r}.{hint}")
    return errors


def _add_store_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--db",
        default=argparse.SUPPRESS,
        help="Explicit path to SQLite memory DB.",
    )
    parser.add_argument(
        "--project",
        default=argparse.SUPPRESS,
        help="Project directory for .exergy-lab/memory.db layering.",
    )


def _open_cli_store(
    args: argparse.Namespace, *, create_project: bool = False
) -> LayeredMemoryStore:
    return open_memory_store(
        db_path=getattr(args, "db", None),
        project_dir=getattr(args, "project", None),
        create_project=create_project,
    )


def _cmd_status(args: argparse.Namespace) -> int:
    store = _open_cli_store(args)
    try:
        st = store.stats()
    finally:
        store.close()
    if args.json:
        print(json.dumps({"ok": True, **st}, indent=2))
        return 0
    print(f"Exergy Lab Experience Memory ({st['scope']})")
    print(f"  Global DB           : {st['db_path']}")
    if st.get("project_db_path"):
        print(f"  Project DB          : {st['project_db_path']}")
    print(
        f"  Episodes            : {st['episodes_total']} total "
        f"({st['episodes_failed']} failed, {st['recoveries_paired']} recoveries paired)"
    )
    print(
        f"  Constraints (F_C)   : {st['constraints_active']} active, "
        f"{st['constraints_probation']} probation, {st['constraints_retired']} retired"
    )
    print(f"  Mistakes Prevented  : {st['mistakes_prevented']}")
    print(f"  Active Lessons      : {st['lessons_active']}")
    print(f"  Transfer Weights (G): {st['transfer_weights']}")
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    store = _open_cli_store(args)
    try:
        payload: dict[str, Any] = {"ok": True}
        if args.kind in {"all", "constraints"}:
            payload["constraints"] = store.list_constraints(
                scope=args.scope, limit=args.limit
            )
        if args.kind in {"all", "lessons"}:
            payload["lessons"] = store.list_lessons(
                active_only=False, scope=args.scope, limit=args.limit
            )
        if args.kind in {"all", "episodes"}:
            payload["episodes"] = store.list_episodes(limit=args.limit)
    finally:
        store.close()

    if args.json:
        print(json.dumps(payload, indent=2))
        return 0
    if "constraints" in payload:
        print(f"Constraints ({len(payload['constraints'])}):")
        for c in payload["constraints"]:
            print(
                f"  - {c['id']} [{c['status']}/{c['enforcement']}] {c['tool_id']} "
                f"(fails={c['fail_count']}, hits={c['hits']}) -> {c['reason'][:100]}"
            )
    if "lessons" in payload:
        print(f"Lessons ({len(payload['lessons'])}):")
        for ls in payload["lessons"]:
            tools = ",".join((ls.get("trigger") or {}).get("tools") or ["*"])
            print(
                f"  - {ls['id']} [{ls['scope']}/{ls['enforcement']}] tools={tools}: {ls['rule_text']}"
            )
    if "episodes" in payload:
        print(f"Recent Episodes ({len(payload['episodes'])}):")
        for ep in payload["episodes"]:
            flag = "OK" if ep["ok"] else f"FAIL:{ep['error_class']}"
            print(f"  - {ep['id']} [{flag}] {ep['tool_id']} ({ep['ts_utc'][:19]})")
    return 0


def _cmd_mistakes(args: argparse.Namespace) -> int:
    store = _open_cli_store(args)
    try:
        constraints = store.list_constraints(limit=args.limit)
        failed_eps = store.list_episodes(only_failures=True, limit=args.limit)
    finally:
        store.close()
    payload = {
        "ok": True,
        "constraints": constraints,
        "recent_failures": failed_eps,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
        return 0
    print(f"Learned Mistake Guards ({len(constraints)}):")
    for c in constraints:
        fix = c.get("verified_fix") or {}
        fix_summary = (
            fix.get("use_tool") or fix.get("replace_args") or "pending recovery"
        )
        print(
            f"  - {c['id']} [{c['status']}] {c['tool_id']} "
            f"(fails={c['fail_count']}, prevented={c['hits']})"
        )
        print(f"      Cause: {c['reason'][:120]}")
        print(f"      Fix  : {fix_summary}")
    if not constraints and not failed_eps:
        print("  No recorded mistakes yet.")
    return 0


def _cmd_add(args: argparse.Namespace) -> int:
    tools = [t.strip() for t in (args.tool or ["*"]) if t.strip()]
    if not getattr(args, "force", False):
        bad = _validate_tool_patterns(tools)
        if bad:
            msg = " ".join(bad) + " Pass --force to record anyway."
            if args.json:
                print(json.dumps({"ok": False, "error": msg}, indent=2))
            else:
                print(msg, file=sys.stderr)
            return 2

    create_proj = args.scope == "project"
    raw_proj = getattr(args, "project", None)
    proj_dir = raw_proj if raw_proj else (Path.cwd() if create_proj else None)
    store = open_memory_store(
        db_path=getattr(args, "db", None),
        project_dir=proj_dir,
        create_project=create_proj,
    )
    try:
        tags = [t.strip() for t in (args.tag or []) if t.strip()]
        lesson = store.add_lesson(
            rule_text=args.rule,
            trigger={"tools": tools, "tags": tags},
            enforcement=args.enforcement,
            scope=args.scope,
            source="user_cli",
        )
    finally:
        store.close()
    if args.json:
        print(json.dumps({"ok": True, "lesson": lesson}, indent=2))
        return 0
    print(
        f"Recorded lesson {lesson['id']} [{lesson['scope']}/{lesson['enforcement']}]: "
        f"{lesson['rule_text']}"
    )
    return 0


def _cmd_forget(args: argparse.Namespace) -> int:
    store = _open_cli_store(args)
    try:
        removed = store.delete_item(args.item_id)
    finally:
        store.close()
    if args.json:
        print(
            json.dumps(
                {"ok": removed, "id": args.item_id, "deleted": removed}, indent=2
            )
        )
        return 0 if removed else 1
    if removed:
        print(f"Deleted memory item {args.item_id}.")
        return 0
    print(f"Memory item {args.item_id!r} not found.", file=sys.stderr)
    return 1


def _cmd_reset(args: argparse.Namespace) -> int:
    if not args.yes:
        print("Refusing to reset memory without --yes.", file=sys.stderr)
        return 2
    store = _open_cli_store(args)
    try:
        store.reset(scope=args.scope)
    finally:
        store.close()
    if args.json:
        print(json.dumps({"ok": True, "scope": args.scope, "reset": True}, indent=2))
        return 0
    print(f"Reset Exergy Lab experience memory (scope={args.scope}).")
    return 0


def _cmd_distill(args: argparse.Namespace) -> int:
    store = _open_cli_store(args)
    try:
        res = distill_memory(store)
    finally:
        store.close()
    if args.json:
        print(json.dumps(res, indent=2))
        return 0
    print(
        f"Distilled memory: promoted={res['promoted_to_active']}, "
        f"retired={res['retired_stale']}, active_constraints={res['stats']['constraints_active']}"
    )
    return 0


def _cmd_promote(args: argparse.Namespace) -> int:
    raw_proj = getattr(args, "project", None)
    target = Path(raw_proj) if raw_proj else Path.cwd()
    store = _open_cli_store(args)
    try:
        res = promote_to_skill(
            store,
            target_dir=target,
            item_ids=args.id or None,
            dry_run=args.dry_run,
        )
    finally:
        store.close()
    if args.json:
        print(json.dumps(res, indent=2))
        return 0
    verb = "Would write" if res["dry_run"] else "Wrote"
    print(
        f"{verb} {res['path']} "
        f"({res['lessons_exported']} lessons, {res['constraints_exported']} verified rules)."
    )
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    store = _open_cli_store(args)
    try:
        data = store.export_all()
    finally:
        store.close()
    rendered = json.dumps(data, indent=2)
    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")
        print(f"Exported memory to {args.output}")
        return 0
    print(rendered)
    return 0


def _cmd_import(args: argparse.Namespace) -> int:
    src = Path(args.input_file)
    if not src.is_file():
        msg = f"Import file not found: {src}"
        if args.json:
            print(json.dumps({"ok": False, "error": msg}, indent=2))
        else:
            print(msg, file=sys.stderr)
        return 2
    try:
        payload = json.loads(src.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        msg = f"Failed to parse JSON from {src}: {exc}"
        if args.json:
            print(json.dumps({"ok": False, "error": msg}, indent=2))
        else:
            print(msg, file=sys.stderr)
        return 2

    create_proj = args.scope == "project"
    raw_proj = getattr(args, "project", None)
    proj_dir = raw_proj if raw_proj else (Path.cwd() if create_proj else None)
    store = open_memory_store(
        db_path=getattr(args, "db", None),
        project_dir=proj_dir,
        create_project=create_proj,
    )
    try:
        res = store.import_export(payload, scope=args.scope)
    except ValueError as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        else:
            print(str(exc), file=sys.stderr)
        return 2
    finally:
        store.close()

    out = {"ok": True, "source": str(src), **res}
    if args.json:
        print(json.dumps(out, indent=2))
        return 0
    print(
        f"Imported into {res['scope']} memory: "
        f"{res['lessons_added']} lessons added ({res['lessons_skipped']} skipped), "
        f"{res['constraints_imported']} constraints imported."
    )
    return 0


def register_memory_subcommand(sub: argparse._SubParsersAction) -> None:
    """Register `exergy-lab memory` subcommands on the main CLI parser."""
    mem = sub.add_parser(
        "memory",
        help="Inspect and manage local Executable Experience Memory (mistake guards, lessons, transfers).",
    )
    mem.add_argument("--db", default=None, help="Explicit path to SQLite memory DB.")
    mem.add_argument(
        "--project",
        default=None,
        help="Project directory for .exergy-lab/memory.db layering.",
    )
    msub = mem.add_subparsers(dest="memory_command", required=True)

    st = msub.add_parser("status", help="Show memory statistics and DB paths.")
    _add_store_flags(st)
    st.add_argument("--json", action="store_true", help="Emit JSON output.")
    st.set_defaults(func=_cmd_status)

    ls = msub.add_parser("list", help="List constraints, lessons, or recent episodes.")
    _add_store_flags(ls)
    ls.add_argument(
        "--kind",
        choices=("all", "constraints", "lessons", "episodes"),
        default="all",
    )
    ls.add_argument("--scope", choices=("all", "global", "project"), default="all")
    ls.add_argument("--limit", type=int, default=20)
    ls.add_argument("--json", action="store_true", help="Emit JSON output.")
    ls.set_defaults(func=_cmd_list)

    mk = msub.add_parser(
        "mistakes", help="Show learned mistake guards and recent failures."
    )
    _add_store_flags(mk)
    mk.add_argument("--limit", type=int, default=20)
    mk.add_argument("--json", action="store_true", help="Emit JSON output.")
    mk.set_defaults(func=_cmd_mistakes)

    ad = msub.add_parser("add", help="Record an explicit user-correction lesson.")
    _add_store_flags(ad)
    ad.add_argument("--rule", required=True, help="Concise rule text to remember.")
    ad.add_argument(
        "--tool",
        action="append",
        help="Target tool name or '<server>/<tool>' (repeatable; default: '*').",
    )
    ad.add_argument(
        "--tag",
        action="append",
        help="Optional domain/intent tag filter (repeatable).",
    )
    ad.add_argument("--scope", choices=("global", "project"), default="global")
    ad.add_argument("--enforcement", choices=("warn", "block", "hint"), default="warn")
    ad.add_argument(
        "--force",
        action="store_true",
        help="Allow unrecognized --tool patterns without validation.",
    )
    ad.add_argument("--json", action="store_true", help="Emit JSON output.")
    ad.set_defaults(func=_cmd_add)

    fg = msub.add_parser(
        "forget", help="Delete one memory constraint, lesson, or episode by ID."
    )
    _add_store_flags(fg)
    fg.add_argument("item_id", help="Memory item ID (e.g. mem_c_..., mem_l_...).")
    fg.add_argument("--json", action="store_true", help="Emit JSON output.")
    fg.set_defaults(func=_cmd_forget)

    rs = msub.add_parser("reset", help="Clear stored experience memory.")
    _add_store_flags(rs)
    rs.add_argument("--scope", choices=("all", "global", "project"), default="all")
    rs.add_argument("--yes", action="store_true", help="Confirm destructive reset.")
    rs.add_argument("--json", action="store_true", help="Emit JSON output.")
    rs.set_defaults(func=_cmd_reset)

    ds = msub.add_parser(
        "distill", help="Consolidate probation rules and retire stale entries."
    )
    _add_store_flags(ds)
    ds.add_argument("--json", action="store_true", help="Emit JSON output.")
    ds.set_defaults(func=_cmd_distill)

    pr = msub.add_parser(
        "promote",
        help="Export approved lessons and verified rules to .agents/skills/exergy-lab-local/SKILL.md.",
    )
    _add_store_flags(pr)
    pr.add_argument("--id", action="append", help="Specific memory ID(s) to promote.")
    pr.add_argument("--dry-run", action="store_true", help="Preview without writing.")
    pr.add_argument("--json", action="store_true", help="Emit JSON output.")
    pr.set_defaults(func=_cmd_promote)

    ex = msub.add_parser("export", help="Export full memory store as JSON.")
    _add_store_flags(ex)
    ex.add_argument("--output", default=None, help="Optional destination JSON file.")
    ex.set_defaults(func=_cmd_export)

    im = msub.add_parser(
        "import",
        help="Idempotently import lessons and verified rules from a JSON export.",
    )
    _add_store_flags(im)
    im.add_argument("input_file", help="Path to JSON file produced by memory export.")
    im.add_argument("--scope", choices=("global", "project"), default="global")
    im.add_argument("--json", action="store_true", help="Emit JSON output.")
    im.set_defaults(func=_cmd_import)
