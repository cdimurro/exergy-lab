"""Router F_V experience overlay, deterministic consolidation, and Agent Skill promotion."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .layered import LayeredMemoryStore
from .signature import extract_task_buckets
from .store import MemoryStore


@dataclass(frozen=True)
class RouterOverlay:
    """Experience-derived adjustments and compact hints for recommend_exergy_tools."""

    tool_deltas: dict[str, float] = field(default_factory=dict)
    learned_warnings: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    learned_pipeline: dict[str, Any] | None = None


def query_router_overlay(
    store: LayeredMemoryStore,
    task: str,
    candidate_tool_ids: list[str] | tuple[str, ...],
) -> RouterOverlay:
    """Compute bounded F_V deltas, top-2 warnings (<150 tokens), and learned pipeline."""
    buckets = extract_task_buckets(task)
    tool_deltas: dict[str, float] = {}
    best_pipeline: dict[str, Any] | None = None
    best_pipe_score = 0.0

    if buckets:
        rows = store.query_transfer_weights(buckets)
        agg: dict[str, list[tuple[float, int]]] = {}
        for row in rows:
            dst = row["dst_tool_or_pipeline"]
            w = float(row["weight"])
            n = int(row["n_obs"])
            if dst.startswith("pipeline:") and row.get("recipe"):
                score = w * min(1.0, n / 2.0)
                if w >= 0.60 and score > best_pipe_score:
                    best_pipe_score = score
                    best_pipeline = {
                        "id": dst,
                        "weight": round(w, 3),
                        "n_obs": n,
                        "steps": row["recipe"].get("steps", []),
                    }
            else:
                agg.setdefault(dst, []).append((w, n))

        for tid, pairs in agg.items():
            total_obs = sum(n for _, n in pairs)
            if total_obs < 2:
                continue  # Require >= 2 observations before nudging router ranking.
            weighted_w = sum(w * n for w, n in pairs) / float(total_obs)
            raw_delta = 0.15 * (2.0 * weighted_w - 1.0)
            delta = max(-0.10, min(0.15, raw_delta))
            if abs(delta) >= 0.01:
                tool_deltas[tid] = round(delta, 4)

    # Gather up to 2 compact warnings from matching active lessons & verified constraints.
    warnings: list[dict[str, Any]] = []
    seen_texts: set[str] = set()
    top_set = set(candidate_tool_ids[:6])
    bucket_set = set(buckets)

    for lesson in store.list_lessons(active_only=True, limit=50):
        trig = lesson.get("trigger") or {}
        l_tools = trig.get("tools") or []
        l_tags = trig.get("tags") or []
        tool_ok = (
            not l_tools
            or "*" in l_tools
            or any(
                t in top_set or any(c.endswith(f"/{t}") for c in top_set)
                for t in l_tools
            )
        )
        tag_ok = not l_tags or bool(bucket_set & set(l_tags))
        if tool_ok and tag_ok:
            txt = lesson["rule_text"][:220]
            if txt not in seen_texts:
                seen_texts.add(txt)
                warnings.append(
                    {
                        "memory_id": lesson["id"],
                        "kind": "lesson",
                        "scope": lesson["scope"],
                        "enforcement": lesson["enforcement"],
                        "message": txt,
                    }
                )
        if len(warnings) >= 2:
            break

    if len(warnings) < 2 and candidate_tool_ids:
        for tid in candidate_tool_ids[:4]:
            for c in store.list_constraints(tool_id=tid, status="active", limit=5):
                if c["tool_id"] != tid:
                    continue
                fix = c.get("verified_fix") or {}
                fix_note = ""
                if isinstance(fix, dict):
                    if fix.get("use_tool"):
                        fix_note = f" Use {fix['use_tool']} instead."
                    elif fix.get("replace_args"):
                        fix_note = f" Verified fix args: {fix['replace_args']}."
                msg = f"{tid}: {c['reason'][:140]}{fix_note}"[:220]
                if msg not in seen_texts:
                    seen_texts.add(msg)
                    warnings.append(
                        {
                            "memory_id": c["id"],
                            "kind": "constraint",
                            "scope": c["scope"],
                            "enforcement": c["enforcement"],
                            "message": msg,
                        }
                    )
                if len(warnings) >= 2:
                    break
            if len(warnings) >= 2:
                break

    return RouterOverlay(
        tool_deltas=tool_deltas,
        learned_warnings=tuple(warnings[:2]),
        learned_pipeline=best_pipeline,
    )


def _distill_single(st: MemoryStore) -> dict[str, int]:
    promoted = 0
    retired = 0
    with st._lock:
        rows = st._conn.execute("SELECT * FROM constraints").fetchall()
        for r in rows:
            cid = str(r["id"])
            status = str(r["status"])
            fails = int(r["fail_count"])
            ov = int(r["override_success_count"])
            ver = str(r["pkg_version"])
            if status == "probation" and (
                ov > 0 or (ver != st.pkg_version and fails < 2)
            ):
                st._conn.execute(
                    "UPDATE constraints SET status = 'retired' WHERE id = ?", (cid,)
                )
                retired += 1
            elif (
                status == "probation"
                and fails >= 2
                and ov == 0
                and ver == st.pkg_version
            ):
                st._conn.execute(
                    "UPDATE constraints SET status = 'active' WHERE id = ?", (cid,)
                )
                promoted += 1
        st._conn.commit()
    return {"promoted": promoted, "retired": retired}


def distill_memory(store: LayeredMemoryStore) -> dict[str, Any]:
    """Run deterministic consolidation over global and project memory stores."""
    total_promoted = 0
    total_retired = 0
    for st in store._stores():
        res = _distill_single(st)
        total_promoted += res["promoted"]
        total_retired += res["retired"]
    return {
        "ok": True,
        "promoted_to_active": total_promoted,
        "retired_stale": total_retired,
        "stats": store.stats(),
    }


def promote_to_skill(
    store: LayeredMemoryStore,
    *,
    target_dir: str | Path,
    item_ids: list[str] | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Export active lessons and verified constraints to .agents/skills/exergy-lab-local/SKILL.md."""
    id_filter = set(item_ids) if item_ids else None
    lessons = [
        ls
        for ls in store.list_lessons(active_only=True, limit=50)
        if id_filter is None or ls["id"] in id_filter
    ]
    constraints = [
        c
        for c in store.list_constraints(status="active", limit=50)
        if (id_filter is None or c["id"] in id_filter) and c.get("verified_fix")
    ]

    lines: list[str] = [
        "---",
        "name: exergy-lab-local",
        "description: Learned local Exergy Lab project lessons and verified mistake-prevention rules.",
        "---",
        "",
        "# Exergy Lab Local Experience Rules",
        "",
        "These rules were promoted from verified `exergy-lab` executable experience memory.",
        "",
    ]
    if lessons:
        lines.append("## Project & User Lessons")
        lines.append("")
        for ls in lessons:
            tools = ", ".join((ls.get("trigger") or {}).get("tools") or ["*"])
            lines.append(
                f"- **[{ls['enforcement'].upper()}]** (`{ls['id']}`, scope=`{ls['scope']}`, tools=`{tools}`): {ls['rule_text']}"
            )
        lines.append("")

    if constraints:
        lines.append("## Verified Mistake-Prevention Rules")
        lines.append("")
        for c in constraints:
            fix = c.get("verified_fix") or {}
            fix_desc = (
                fix.get("use_tool") or fix.get("replace_args") or fix.get("note") or ""
            )
            lines.append(
                f"- **`{c['tool_id']}`** (`{c['id']}`, failed {c['fail_count']}x): "
                f"Avoid `{c['predicate']}` ({c['reason']}). Verified fix: `{fix_desc}`."
            )
        lines.append("")

    if not lessons and not constraints:
        lines.append("_No active lessons or verified constraints matched._")
        lines.append("")

    content = "\n".join(lines)
    dest = Path(target_dir) / ".agents" / "skills" / "exergy-lab-local" / "SKILL.md"
    if not dry_run:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")

    return {
        "ok": True,
        "path": str(dest),
        "dry_run": dry_run,
        "lessons_exported": len(lessons),
        "constraints_exported": len(constraints),
        "content": content,
    }
