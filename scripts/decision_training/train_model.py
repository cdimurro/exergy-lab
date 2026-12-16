"""Train the Exergy Lab Multi-Task Neural Decision Model on GPU and export pure-NumPy weights (v2)."""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from scipy.optimize import minimize_scalar

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from exergy_lab.decision.catalog import (  # noqa: E402
    load_tool_profiles,
    tool_id_order,
    tool_prototype_text,
)
from exergy_lab.decision.features import (  # noqa: E402
    FEATURE_DIM,
    compute_corpus_idf,
    extract_features,
)
from exergy_lab.decision.schema import ABSTENTION_MODES, RISK_FLAGS, WORKFLOW_MODES  # noqa: E402

DATA_DIR = Path(tempfile.gettempdir()) / "exergy_decision_data"
MODEL_OUT = REPO_ROOT / "src" / "exergy_lab" / "data" / "decision_model.npz"
REPORT_OUT = Path(tempfile.gettempdir()) / "exergy_decision_train_report.json"


class ExergyDecisionNet(nn.Module):
    def __init__(
        self,
        in_dim: int = FEATURE_DIM,
        h1_dim: int = 320,
        z_dim: int = 192,
        n_tools: int = 60,
        n_workflows: int = len(WORKFLOW_MODES),
        n_abstentions: int = len(ABSTENTION_MODES),
        n_risks: int = len(RISK_FLAGS),
    ) -> None:
        super().__init__()
        self.fc1 = nn.Linear(in_dim, h1_dim)
        self.ln1 = nn.LayerNorm(h1_dim)
        self.fc2 = nn.Linear(h1_dim, h1_dim)
        self.ln2 = nn.LayerNorm(h1_dim)
        self.fc3 = nn.Linear(h1_dim, z_dim)
        self.ln3 = nn.LayerNorm(z_dim)

        self.tool_head = nn.Linear(z_dim, n_tools)
        self.proto_scale = nn.Parameter(torch.tensor(5.0))
        self.workflow_head = nn.Linear(z_dim, n_workflows)
        self.abstention_head = nn.Linear(z_dim, n_abstentions)
        self.risk_head = nn.Linear(z_dim, n_risks)

    def encode(self, x: torch.Tensor, *, dropout: bool = False) -> torch.Tensor:
        h1 = F.gelu(self.ln1(self.fc1(x)))
        if dropout:
            h1 = F.dropout(h1, p=0.35, training=True)
        h2 = h1 + F.gelu(self.ln2(self.fc2(h1)))
        if dropout:
            h2 = F.dropout(h2, p=0.30, training=True)
        z = F.gelu(self.ln3(self.fc3(h2)))
        if dropout:
            z = F.dropout(z, p=0.15, training=True)
        return z

    def forward(
        self,
        x: torch.Tensor,
        x_proto: torch.Tensor,
        *,
        dropout: bool = False,
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        z = self.encode(x, dropout=dropout)
        p = F.normalize(self.encode(x_proto, dropout=False), dim=-1)
        z_norm = F.normalize(z, dim=-1)
        proto_logits = self.proto_scale.clamp(0.5, 14.0) * (z_norm @ p.T)
        tool_logits = self.tool_head(z) + proto_logits
        return (
            tool_logits,
            self.workflow_head(z),
            self.abstention_head(z),
            self.risk_head(z),
            p,
        )


def _featurize_split(
    rows: list[dict[str, Any]],
    word_idf: np.ndarray,
    char_idf: np.ndarray,
    tool_idx: dict[str, int],
) -> dict[str, np.ndarray]:
    n = len(rows)
    x = np.zeros((n, FEATURE_DIM), dtype=np.float32)
    y_tool = np.zeros((n, len(tool_idx)), dtype=np.float32)
    y_wf = np.zeros(n, dtype=np.int64)
    y_abs = np.zeros(n, dtype=np.int64)
    y_risk = np.zeros((n, len(RISK_FLAGS)), dtype=np.float32)

    wf_idx = {k: i for i, k in enumerate(WORKFLOW_MODES)}
    abs_idx = {k: i for i, k in enumerate(ABSTENTION_MODES)}
    risk_idx = {k: i for i, k in enumerate(RISK_FLAGS)}

    for i, rec in enumerate(rows):
        x[i] = extract_features(rec["text"], word_idf=word_idf, char_idf=char_idf)
        for tid in rec["tools"]:
            y_tool[i, tool_idx[tid]] = 1.0
        y_wf[i] = wf_idx[rec["workflow"]]
        y_abs[i] = abs_idx[rec["abstention"]]
        for rk in rec["risks"]:
            y_risk[i, risk_idx[rk]] = 1.0
    return {"x": x, "y_tool": y_tool, "y_wf": y_wf, "y_abs": y_abs, "y_risk": y_risk}


def _focal_bce_and_ranking_loss(logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
    probs = torch.sigmoid(logits)
    pt = targets * probs + (1.0 - targets) * (1.0 - probs)
    pos_weight = torch.where(targets > 0.5, 7.0, 1.0)
    bce = F.binary_cross_entropy_with_logits(logits, targets, reduction="none")
    focal = ((1.0 - pt).pow(1.5) * pos_weight * bce).mean()

    has_pos = targets.sum(dim=1) > 0.5
    if has_pos.any():
        pos_logits = logits[has_pos]
        pos_mask = targets[has_pos] > 0.5
        neg_mask = ~pos_mask
        min_pos = pos_logits.masked_fill(~pos_mask, 1e4).min(dim=1).values
        hardest_neg = pos_logits.masked_fill(~neg_mask, -1e4).max(dim=1).values
        top3_neg = pos_logits.masked_fill(~neg_mask, -1e4).topk(k=3, dim=1).values.mean(dim=1)
        rank_loss = 0.5 * F.relu(1.5 - (min_pos - hardest_neg)).mean() + 0.5 * F.relu(1.5 - (min_pos - top3_neg)).mean()
    else:
        rank_loss = logits.new_tensor(0.0)
    return focal + 0.55 * rank_loss


def _calibrate_binary_temp(logits: np.ndarray, targets: np.ndarray) -> float:
    def nll(t: float) -> float:
        s = logits / t
        loss = np.maximum(s, 0.0) - s * targets + np.log1p(np.exp(-np.abs(s)))
        return float(loss.mean())

    res = minimize_scalar(nll, bounds=(0.15, 5.0), method="bounded")
    return float(res.x)


def _calibrate_multiclass_temp(logits: np.ndarray, targets: np.ndarray) -> float:
    def nll(t: float) -> float:
        s = logits / t
        s = s - s.max(axis=1, keepdims=True)
        log_probs = s - np.log(np.exp(s).sum(axis=1, keepdims=True))
        return float(-log_probs[np.arange(len(targets)), targets].mean())

    res = minimize_scalar(nll, bounds=(0.15, 5.0), method="bounded")
    return float(res.x)


def _compute_metrics(
    tool_probs: np.ndarray,
    wf_probs: np.ndarray,
    abs_probs: np.ndarray,
    risk_probs: np.ndarray,
    split: dict[str, np.ndarray],
) -> dict[str, float]:
    y_tool = split["y_tool"]
    has_pos = y_tool.sum(axis=1) > 0.5
    top1_hits, top3_hits, top5_recall, mrr_list = [], [], [], []
    for i in np.where(has_pos)[0]:
        pos_set = set(np.where(y_tool[i] > 0.5)[0].tolist())
        order = np.argsort(-tool_probs[i])
        top1_hits.append(1.0 if order[0] in pos_set else 0.0)
        top3_hits.append(1.0 if any(idx in pos_set for idx in order[:3]) else 0.0)
        top5_recall.append(len(pos_set & set(order[:5].tolist())) / len(pos_set))
        for rank, idx in enumerate(order, start=1):
            if idx in pos_set:
                mrr_list.append(1.0 / rank)
                break

    abs_pred = abs_probs.argmax(axis=1)
    abs_conf = abs_probs.max(axis=1)
    abs_correct = (abs_pred == split["y_abs"]).astype(np.float64)
    ece = 0.0
    bins = np.linspace(0.0, 1.0, 11)
    for lo, hi in zip(bins[:-1], bins[1:]):
        mask = (abs_conf >= lo) & (abs_conf < hi + 1e-9)
        if mask.any():
            ece += abs(abs_correct[mask].mean() - abs_conf[mask].mean()) * mask.mean()

    wf_acc = float((wf_probs.argmax(axis=1) == split["y_wf"]).mean())
    abs_acc = float(abs_correct.mean())
    risk_pred = (risk_probs >= 0.5).astype(np.float32)
    tp = float(((risk_pred == 1) & (split["y_risk"] == 1)).sum())
    fp = float(((risk_pred == 1) & (split["y_risk"] == 0)).sum())
    fn = float(((risk_pred == 0) & (split["y_risk"] == 1)).sum())
    risk_f1 = (2 * tp) / max(1.0, 2 * tp + fp + fn)
    no_pos = ~has_pos
    abstain_max_tool_p = float(tool_probs[no_pos].max(axis=1).mean()) if no_pos.any() else 0.0

    return {
        "tool_top1": float(np.mean(top1_hits)),
        "tool_top3": float(np.mean(top3_hits)),
        "tool_top5_recall": float(np.mean(top5_recall)),
        "tool_mrr": float(np.mean(mrr_list)),
        "workflow_acc": wf_acc,
        "abstention_acc": abs_acc,
        "abstention_ece": float(ece),
        "risk_f1": risk_f1,
        "abstain_mean_max_tool_prob": abstain_max_tool_p,
    }


def main() -> None:
    t0 = time.perf_counter()
    torch.manual_seed(20261216)
    np.random.seed(20261216)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Training on device: {device} ({torch.cuda.get_device_name(0) if device.type == 'cuda' else 'CPU'})")

    train_rows = json.loads((DATA_DIR / "train.json").read_text(encoding="utf-8"))
    val_rows = json.loads((DATA_DIR / "val.json").read_text(encoding="utf-8"))
    test_rows = json.loads((DATA_DIR / "test.json").read_text(encoding="utf-8"))

    profiles = load_tool_profiles()
    tool_ids = tool_id_order()
    tool_idx = {tid: i for i, tid in enumerate(tool_ids)}

    proto_texts = [tool_prototype_text(p) for p in profiles]
    word_idf, char_idf = compute_corpus_idf([r["text"] for r in train_rows] + proto_texts)

    x_proto_np = np.stack(
        [extract_features(t, word_idf=word_idf, char_idf=char_idf) for t in proto_texts],
        axis=0,
    )
    train_sp = _featurize_split(train_rows, word_idf, char_idf, tool_idx)
    val_sp = _featurize_split(val_rows, word_idf, char_idf, tool_idx)
    test_sp = _featurize_split(test_rows, word_idf, char_idf, tool_idx)
    print(f"Featurized train={len(train_rows)}, val={len(val_rows)}, test={len(test_rows)} in {time.perf_counter()-t0:.2f}s")

    x_tr = torch.from_numpy(train_sp["x"]).to(device)
    yt_tr = torch.from_numpy(train_sp["y_tool"]).to(device)
    yw_tr = torch.from_numpy(train_sp["y_wf"]).to(device)
    ya_tr = torch.from_numpy(train_sp["y_abs"]).to(device)
    yr_tr = torch.from_numpy(train_sp["y_risk"]).to(device)
    x_proto = torch.from_numpy(x_proto_np).to(device)

    x_val = torch.from_numpy(val_sp["x"]).to(device)
    x_test = torch.from_numpy(test_sp["x"]).to(device)

    abs_counts = np.bincount(train_sp["y_abs"], minlength=len(ABSTENTION_MODES)).astype(np.float32)
    abs_weights = np.sqrt(abs_counts.max() / np.maximum(abs_counts, 1.0))
    abs_weights = torch.from_numpy(abs_weights / abs_weights.mean()).to(device)

    wf_counts = np.bincount(train_sp["y_wf"], minlength=len(WORKFLOW_MODES)).astype(np.float32)
    wf_weights = np.sqrt(wf_counts.max() / np.maximum(wf_counts, 1.0))
    wf_weights = torch.from_numpy(wf_weights / wf_weights.mean()).to(device)

    model = ExergyDecisionNet(n_tools=len(tool_ids)).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=2.5e-3, weight_decay=2.5e-2)
    epochs = 56
    batch_size = 128
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs, eta_min=1e-4)

    best_score = -1.0
    best_state: dict[str, torch.Tensor] | None = None
    n_train = len(train_rows)

    for epoch in range(1, epochs + 1):
        model.train()
        perm = torch.randperm(n_train, device=device)
        for start in range(0, n_train, batch_size):
            idx = perm[start : start + batch_size]
            xb = x_tr[idx]
            if epoch <= epochs - 8:
                xb = xb + 0.015 * torch.randn_like(xb)
            t_log, w_log, a_log, r_log, _ = model(xb, x_proto, dropout=True)
            loss_t = _focal_bce_and_ranking_loss(t_log, yt_tr[idx])
            loss_w = F.cross_entropy(w_log, yw_tr[idx], weight=wf_weights, label_smoothing=0.03)
            loss_a = F.cross_entropy(a_log, ya_tr[idx], weight=abs_weights, label_smoothing=0.03)
            loss_r = F.binary_cross_entropy_with_logits(r_log, yr_tr[idx], pos_weight=torch.tensor(1.5, device=device))
            loss = 2.6 * loss_t + 1.0 * loss_w + 1.2 * loss_a + 0.6 * loss_r

            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            optimizer.step()
        scheduler.step()

        model.eval()
        with torch.no_grad():
            vt, vw, va, vr, _ = model(x_val, x_proto, dropout=False)
            val_m = _compute_metrics(
                torch.sigmoid(vt).cpu().numpy(),
                F.softmax(vw, dim=-1).cpu().numpy(),
                F.softmax(va, dim=-1).cpu().numpy(),
                torch.sigmoid(vr).cpu().numpy(),
                val_sp,
            )
            composite = (
                0.42 * val_m["tool_top1"]
                + 0.18 * val_m["tool_top3"]
                + 0.16 * val_m["abstention_acc"]
                + 0.14 * val_m["workflow_acc"]
                + 0.10 * val_m["risk_f1"]
            )
            if composite > best_score:
                best_score = composite
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        if epoch in (1, 15, 30, 45, epochs):
            print(
                f"epoch {epoch:2d} | val top1={val_m['tool_top1']:.3f} top3={val_m['tool_top3']:.3f} "
                f"wf={val_m['workflow_acc']:.3f} abs={val_m['abstention_acc']:.3f} "
                f"risk_f1={val_m['risk_f1']:.3f} score={composite:.4f}"
            )

    assert best_state is not None
    model.load_state_dict(best_state)
    model.eval()

    with torch.no_grad():
        vt, vw, va, vr, proto_emb = model(x_val, x_proto, dropout=False)
        tt, tw, ta, tr, _ = model(x_test, x_proto, dropout=False)
        vt_np, vw_np, va_np, vr_np = vt.cpu().numpy(), vw.cpu().numpy(), va.cpu().numpy(), vr.cpu().numpy()
        tt_np, tw_np, ta_np, tr_np = tt.cpu().numpy(), tw.cpu().numpy(), ta.cpu().numpy(), tr.cpu().numpy()
        proto_np = proto_emb.cpu().numpy().astype(np.float32)

    temp_tool = _calibrate_binary_temp(vt_np, val_sp["y_tool"])
    temp_wf = _calibrate_multiclass_temp(vw_np, val_sp["y_wf"])
    temp_abs = _calibrate_multiclass_temp(va_np, val_sp["y_abs"])
    temp_risk = _calibrate_binary_temp(vr_np, val_sp["y_risk"])
    print(f"Calibrated temps: tool={temp_tool:.3f}, wf={temp_wf:.3f}, abs={temp_abs:.3f}, risk={temp_risk:.3f}")

    def _softmax(a: np.ndarray) -> np.ndarray:
        s = a - a.max(axis=1, keepdims=True)
        e = np.exp(s)
        return e / e.sum(axis=1, keepdims=True)

    def _sigmoid(a: np.ndarray) -> np.ndarray:
        return 1.0 / (1.0 + np.exp(-np.clip(a, -30.0, 30.0)))

    val_cal = _compute_metrics(
        _sigmoid(vt_np / temp_tool),
        _softmax(vw_np / temp_wf),
        _softmax(va_np / temp_abs),
        _sigmoid(vr_np / temp_risk),
        val_sp,
    )
    test_cal = _compute_metrics(
        _sigmoid(tt_np / temp_tool),
        _softmax(tw_np / temp_wf),
        _softmax(ta_np / temp_abs),
        _sigmoid(tr_np / temp_risk),
        test_sp,
    )

    sd = model.state_dict()
    arrays = {
        "word_idf": word_idf.astype(np.float32),
        "char_idf": char_idf.astype(np.float32),
        "fc1_w": sd["fc1.weight"].cpu().numpy().T.astype(np.float16),
        "fc1_b": sd["fc1.bias"].cpu().numpy().astype(np.float32),
        "ln1_w": sd["ln1.weight"].cpu().numpy().astype(np.float32),
        "ln1_b": sd["ln1.bias"].cpu().numpy().astype(np.float32),
        "fc2_w": sd["fc2.weight"].cpu().numpy().T.astype(np.float16),
        "fc2_b": sd["fc2.bias"].cpu().numpy().astype(np.float32),
        "ln2_w": sd["ln2.weight"].cpu().numpy().astype(np.float32),
        "ln2_b": sd["ln2.bias"].cpu().numpy().astype(np.float32),
        "fc3_w": sd["fc3.weight"].cpu().numpy().T.astype(np.float16),
        "fc3_b": sd["fc3.bias"].cpu().numpy().astype(np.float32),
        "ln3_w": sd["ln3.weight"].cpu().numpy().astype(np.float32),
        "ln3_b": sd["ln3.bias"].cpu().numpy().astype(np.float32),
        "tool_w": sd["tool_head.weight"].cpu().numpy().T.astype(np.float32),
        "tool_b": sd["tool_head.bias"].cpu().numpy().astype(np.float32),
        "proto_emb": proto_np.astype(np.float32),
        "proto_scale": np.array([float(sd["proto_scale"].clamp(0.5, 14.0).item())], dtype=np.float32),
        "wf_w": sd["workflow_head.weight"].cpu().numpy().T.astype(np.float32),
        "wf_b": sd["workflow_head.bias"].cpu().numpy().astype(np.float32),
        "abs_w": sd["abstention_head.weight"].cpu().numpy().T.astype(np.float32),
        "abs_b": sd["abstention_head.bias"].cpu().numpy().astype(np.float32),
        "risk_w": sd["risk_head.weight"].cpu().numpy().T.astype(np.float32),
        "risk_b": sd["risk_head.bias"].cpu().numpy().astype(np.float32),
        "temps": np.array([temp_tool, temp_wf, temp_abs, temp_risk], dtype=np.float32),
    }
    np.savez_compressed(MODEL_OUT, **arrays)
    size_mb = MODEL_OUT.stat().st_size / (1024 * 1024)

    report = {
        "device": str(device),
        "train_time_s": round(time.perf_counter() - t0, 2),
        "artifact_path": str(MODEL_OUT),
        "artifact_size_mb": round(size_mb, 3),
        "train_examples": len(train_rows),
        "val_examples": len(val_rows),
        "test_examples": len(test_rows),
        "temperatures": {
            "tool": round(temp_tool, 4),
            "workflow": round(temp_wf, 4),
            "abstention": round(temp_abs, 4),
            "risk": round(temp_risk, 4),
        },
        "val_metrics": {k: round(v, 4) for k, v in val_cal.items()},
        "test_metrics": {k: round(v, 4) for k, v in test_cal.items()},
    }
    REPORT_OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\n=== HELD-OUT TEST METRICS (UNSEEN FAMILIES) ===")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
