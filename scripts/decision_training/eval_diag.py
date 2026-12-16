"""Diagnose held-out test errors AND run zero-shot evaluation on the 80 official benchmark tasks."""

from __future__ import annotations

import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from exergy_lab.decision.catalog import tool_id_order  # noqa: E402
from exergy_lab.decision.features import extract_features  # noqa: E402
from exergy_lab.decision.schema import ABSTENTION_MODES, WORKFLOW_MODES  # noqa: E402

DATA_DIR = Path(tempfile.gettempdir()) / "exergy_decision_data"
MODEL_PATH = REPO_ROOT / "src" / "exergy_lab" / "data" / "decision_model.npz"
OFFICIAL_TASKS = REPO_ROOT / "benchmarks" / "official_eval" / "official_tasks.json"


def _gelu(x: np.ndarray) -> np.ndarray:
    return 0.5 * x * (1.0 + np.tanh(np.sqrt(2.0 / np.pi) * (x + 0.044715 * (x ** 3))))


def _layernorm(x: np.ndarray, w: np.ndarray, b: np.ndarray, eps: float = 1e-5) -> np.ndarray:
    mean = x.mean(axis=-1, keepdims=True)
    var = ((x - mean) ** 2).mean(axis=-1, keepdims=True)
    return (x - mean) / np.sqrt(var + eps) * w + b


def forward_np(x: np.ndarray, weights: dict[str, np.ndarray]):
    h1 = _gelu(_layernorm(x @ weights["fc1_w"].astype(np.float32) + weights["fc1_b"], weights["ln1_w"], weights["ln1_b"]))
    h2 = h1 + _gelu(_layernorm(h1 @ weights["fc2_w"].astype(np.float32) + weights["fc2_b"], weights["ln2_w"], weights["ln2_b"]))
    z = _gelu(_layernorm(h2 @ weights["fc3_w"].astype(np.float32) + weights["fc3_b"], weights["ln3_w"], weights["ln3_b"]))
    z_norm = z / np.maximum(np.linalg.norm(z, axis=-1, keepdims=True), 1e-8)
    proto_logits = weights["proto_scale"][0] * (z_norm @ weights["proto_emb"].T)
    t_log = z @ weights["tool_w"] + weights["tool_b"] + proto_logits
    w_log = z @ weights["wf_w"] + weights["wf_b"]
    a_log = z @ weights["abs_w"] + weights["abs_b"]
    r_log = z @ weights["risk_w"] + weights["risk_b"]
    temps = weights["temps"]

    def sig(a): return 1.0 / (1.0 + np.exp(-np.clip(a, -30, 30)))
    def sm(a):
        s = a - a.max(axis=-1, keepdims=True)
        e = np.exp(s)
        return e / e.sum(axis=-1, keepdims=True)

    return sig(t_log / temps[0]), sm(w_log / temps[1]), sm(a_log / temps[2]), sig(r_log / temps[3])


def main() -> None:
    w = dict(np.load(MODEL_PATH))
    tool_ids = tool_id_order()
    test_rows = json.loads((DATA_DIR / "test.json").read_text(encoding="utf-8"))

    X = np.stack([extract_features(r["text"], word_idf=w["word_idf"], char_idf=w["char_idf"]) for r in test_rows])
    tp, wp, ap, rp = forward_np(X, w)

    # 1. Inspect test top-1 misses grouped by family
    fam_misses = Counter()
    abs_misses = Counter()
    wf_misses = Counter()
    for i, r in enumerate(test_rows):
        if r["tools"]:
            pred_top1 = tool_ids[int(np.argmax(tp[i]))]
            if pred_top1 not in r["tools"]:
                fam_misses[(r["family_id"], pred_top1)] += 1
        pred_abs = ABSTENTION_MODES[int(np.argmax(ap[i]))]
        if pred_abs != r["abstention"]:
            abs_misses[(r["family_id"], r["abstention"], pred_abs)] += 1
        pred_wf = WORKFLOW_MODES[int(np.argmax(wp[i]))]
        if pred_wf != r["workflow"]:
            wf_misses[(r["family_id"], r["workflow"], pred_wf)] += 1

    print("=== TOP-1 MISSES BY UNSEEN FAMILY (top 12) ===")
    for k, c in fam_misses.most_common(12):
        print(f"  {c:2d}x {k[0]} -> predicted {k[1]}")
    print("=== ABSTENTION MISSES ===")
    for k, c in abs_misses.most_common(10):
        print(f"  {c:2d}x {k[0]}: true={k[1]} pred={k[2]}")
    print("=== WORKFLOW MISSES (top 10) ===")
    for k, c in wf_misses.most_common(10):
        print(f"  {c:2d}x {k[0]}: true={k[1]} pred={k[2]}")

    # 2. Zero-shot evaluation on all 80 REAL official benchmark tasks!
    tasks = json.loads(OFFICIAL_TASKS.read_text(encoding="utf-8"))
    print(f"\n=== ZERO-SHOT OFFICIAL BENCHMARK EVALUATION ({len(tasks)} real tasks) ===")
    by_bench: dict[str, list] = {}
    for t in tasks:
        x_q = extract_features(t["prompt"], word_idf=w["word_idf"], char_idf=w["char_idf"])[None, :]
        t_p, w_p, a_p, r_p = forward_np(x_q, w)
        top3 = [tool_ids[j] for j in np.argsort(-t_p[0])[:3]]
        ab = ABSTENTION_MODES[int(np.argmax(a_p[0]))]
        wf = WORKFLOW_MODES[int(np.argmax(w_p[0]))]
        by_bench.setdefault(t["benchmark_id"], []).append((t["id"], ab, wf, top3[0], round(float(t_p[0].max()), 3)))

    for bid, items in by_bench.items():
        ab_dist = Counter(x[1] for x in items)
        top1_dist = Counter(x[3] for x in items)
        print(f"\n[{bid}] ({len(items)} tasks)")
        print("  abstention:", dict(ab_dist))
        print("  top1 tools:", dict(top1_dist.most_common(5)))
        for tid, ab, wf, top1, conf in items[:4]:
            print(f"    {tid}: abs={ab} wf={wf} top1={top1} ({conf})")


if __name__ == "__main__":
    main()
