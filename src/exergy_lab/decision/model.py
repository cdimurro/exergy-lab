"""Pure-NumPy instantaneous inference engine for the Exergy Lab Decision Model."""

from __future__ import annotations

import time
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from .catalog import load_tool_profiles, profile_by_id, tool_id_order
from .features import FEATURE_DIM, extract_features
from .schema import (
    ABSTENTION_GUIDANCE,
    ABSTENTION_MODES,
    RISK_FLAGS,
    RISK_WARNINGS,
    WORKFLOW_MODES,
)

MODEL_VERSION = "2.1.0"
_MODEL_PATH = Path(__file__).resolve().parents[1] / "data" / "decision_model.npz"
_CHAIN_LAYER_ORDER = {3: 0, 2: 1, 4: 2, 5: 3}


def _gelu(x: np.ndarray) -> np.ndarray:
    return 0.5 * x * (1.0 + np.tanh(np.sqrt(2.0 / np.pi) * (x + 0.044715 * (x**3))))


def _layernorm(
    x: np.ndarray, weight: np.ndarray, bias: np.ndarray, eps: float = 1e-5
) -> np.ndarray:
    mean = x.mean()
    var = ((x - mean) ** 2).mean()
    return (x - mean) / np.sqrt(var + eps) * weight + bias


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30.0, 30.0)))


def _softmax(x: np.ndarray) -> np.ndarray:
    shifted = x - float(x.max())
    ex = np.exp(shifted)
    return ex / float(ex.sum())


class DecisionModel:
    """Compact pure-NumPy multi-task neural router over all 60 Exergy Lab MCP tools."""

    def __init__(self, weights_path: Path = _MODEL_PATH) -> None:
        raw = np.load(weights_path)
        self.weights_path = weights_path
        self.word_idf = raw["word_idf"].astype(np.float32)
        self.char_idf = raw["char_idf"].astype(np.float32)
        self.fc1_w = raw["fc1_w"].astype(np.float32)
        self.fc1_b = raw["fc1_b"].astype(np.float32)
        self.ln1_w = raw["ln1_w"].astype(np.float32)
        self.ln1_b = raw["ln1_b"].astype(np.float32)
        self.fc2_w = raw["fc2_w"].astype(np.float32)
        self.fc2_b = raw["fc2_b"].astype(np.float32)
        self.ln2_w = raw["ln2_w"].astype(np.float32)
        self.ln2_b = raw["ln2_b"].astype(np.float32)
        self.fc3_w = raw["fc3_w"].astype(np.float32)
        self.fc3_b = raw["fc3_b"].astype(np.float32)
        self.ln3_w = raw["ln3_w"].astype(np.float32)
        self.ln3_b = raw["ln3_b"].astype(np.float32)
        self.tool_w = raw["tool_w"].astype(np.float32)
        self.tool_b = raw["tool_b"].astype(np.float32)
        self.proto_emb = raw["proto_emb"].astype(np.float32)
        self.proto_scale = float(raw["proto_scale"][0])
        self.wf_w = raw["wf_w"].astype(np.float32)
        self.wf_b = raw["wf_b"].astype(np.float32)
        self.abs_w = raw["abs_w"].astype(np.float32)
        self.abs_b = raw["abs_b"].astype(np.float32)
        self.risk_w = raw["risk_w"].astype(np.float32)
        self.risk_b = raw["risk_b"].astype(np.float32)
        self.temps = raw["temps"].astype(np.float32)
        self.tool_ids = tool_id_order()
        self.profiles = profile_by_id()

    def _forward(
        self, x: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        h1 = _gelu(_layernorm(x @ self.fc1_w + self.fc1_b, self.ln1_w, self.ln1_b))
        h2 = h1 + _gelu(
            _layernorm(h1 @ self.fc2_w + self.fc2_b, self.ln2_w, self.ln2_b)
        )
        z = _gelu(_layernorm(h2 @ self.fc3_w + self.fc3_b, self.ln3_w, self.ln3_b))
        z_norm = z / max(float(np.linalg.norm(z)), 1e-8)
        proto_logits = self.proto_scale * (z_norm @ self.proto_emb.T)

        tool_probs = _sigmoid(
            (z @ self.tool_w + self.tool_b + proto_logits) / self.temps[0]
        )
        wf_probs = _softmax((z @ self.wf_w + self.wf_b) / self.temps[1])
        abs_probs = _softmax((z @ self.abs_w + self.abs_b) / self.temps[2])
        risk_probs = _sigmoid((z @ self.risk_w + self.risk_b) / self.temps[3])
        return tool_probs, wf_probs, abs_probs, risk_probs

    def _resolve_memory_overlay(
        self,
        task: str,
        initial_tool_ids: list[str],
        *,
        use_memory: bool,
        memory_store: Any | None,
    ) -> Any | None:
        if not use_memory:
            return None
        from ..memory import (
            default_memory_db_path,
            discover_project_memory_db,
            is_memory_disabled,
            open_memory_store,
            query_router_overlay,
        )

        if is_memory_disabled():
            return None
        if memory_store is not None:
            return query_router_overlay(memory_store, task, initial_tool_ids)
        # Avoid touching SQLite on read-only decide() calls if no memory DB exists yet.
        import os

        if os.environ.get("PYTEST_CURRENT_TEST") and not os.environ.get(
            "EXERGY_LAB_MEMORY_DB"
        ):
            return None
        try:
            has_global = default_memory_db_path().is_file()
            has_project = discover_project_memory_db() is not None
        except (RuntimeError, OSError):
            return None
        if not (has_global or has_project):
            return None
        try:
            tmp_store = open_memory_store()
        except (RuntimeError, OSError):
            return None
        try:
            return query_router_overlay(tmp_store, task, initial_tool_ids)
        finally:
            tmp_store.close()

    def decide(
        self,
        task: str,
        *,
        top_k: int = 5,
        layer: int | None = None,
        offline_only: bool = False,
        include_limitations: bool = True,
        include_examples: bool = True,
        use_memory: bool = True,
        memory_store: Any | None = None,
    ) -> dict[str, Any]:
        """Score a task in <3 ms and return ranked tools, chain, guardrails, and limitations."""
        if not isinstance(task, str) or not task.strip():
            raise ValueError("task must be a non-empty string.")
        if not 1 <= top_k <= 20:
            raise ValueError("top_k must be between 1 and 20.")
        if layer is not None and layer not in {2, 3, 4, 5}:
            raise ValueError("layer must be one of 2, 3, 4, or 5.")

        started = time.perf_counter()
        x = extract_features(task, word_idf=self.word_idf, char_idf=self.char_idf)
        tool_probs, wf_probs, abs_probs, risk_probs = self._forward(x)

        abs_idx = int(np.argmax(abs_probs))
        abs_mode = ABSTENTION_MODES[abs_idx]
        abs_conf = float(abs_probs[abs_idx])
        guidance = ABSTENTION_GUIDANCE[abs_mode]

        wf_idx = int(np.argmax(wf_probs))
        wf_mode = WORKFLOW_MODES[wf_idx]
        wf_conf = float(wf_probs[wf_idx])

        initial_ranked = [self.tool_ids[int(i)] for i in np.argsort(-tool_probs)[:8]]
        overlay = self._resolve_memory_overlay(
            task,
            initial_ranked,
            use_memory=use_memory,
            memory_store=memory_store,
        )
        effective_probs = tool_probs.copy()
        if (
            overlay is not None
            and overlay.tool_deltas
            and abs_mode
            not in {"abstain_out_of_scope", "abstain_ideal_gas_closed_form"}
        ):
            for idx, tid in enumerate(self.tool_ids):
                delta = overlay.tool_deltas.get(tid)
                if delta:
                    effective_probs[idx] = float(
                        np.clip(effective_probs[idx] + delta, 0.0, 0.999)
                    )

        ranked_indices = np.argsort(-effective_probs)
        recommendations: list[dict[str, Any]] = []
        if abs_mode not in {"abstain_out_of_scope", "abstain_ideal_gas_closed_form"}:
            for idx in ranked_indices:
                tid = self.tool_ids[int(idx)]
                prof = self.profiles[tid]
                if layer is not None and prof["layer"] != layer:
                    continue
                if offline_only and prof["network_behavior"] != "offline":
                    continue
                prob = float(effective_probs[int(idx)])
                if recommendations and prob < 0.05 and len(recommendations) >= 3:
                    break
                entry: dict[str, Any] = {
                    "tool_id": tid,
                    "server": prof["server"],
                    "tool": prof["name"],
                    "layer": prof["layer"],
                    "category": prof["category"],
                    "confidence": round(prob, 4),
                    "summary": prof["summary"],
                    "required_args": prof["required_args"],
                    "accuracy_class": prof["accuracy_class"],
                    "accuracy_notes": prof["accuracy_notes"],
                    "latency_class": prof["latency_class"],
                    "typical_latency_ms": prof["typical_latency_ms"],
                    "network_behavior": prof["network_behavior"],
                }
                if include_limitations:
                    entry["valid_domain"] = prof["valid_domain"]
                    entry["limitations"] = prof["limitations"]
                    entry["common_pitfalls"] = prof["common_pitfalls"]
                    entry["pairs_with"] = prof["pairs_with"]
                    if prof.get("schema_metadata"):
                        entry["schema_metadata"] = prof["schema_metadata"]
                if include_examples:
                    if prof.get("input_hints"):
                        entry["input_hints"] = prof["input_hints"]
                    if "example_args" in prof:
                        entry["example_args"] = prof["example_args"]
                    if "secondary_example_args" in prof:
                        entry["secondary_example_args"] = prof["secondary_example_args"]
                recommendations.append(entry)
                if len(recommendations) >= top_k:
                    break

        # Build physically ordered multi-layer chain (Layer 3 -> 2 -> 4 -> 5)
        if wf_mode == "single_tool" and wf_conf >= 0.60:
            chain_candidates = [r for r in recommendations if r["confidence"] >= 0.70][
                :2
            ]
        else:
            chain_candidates = [r for r in recommendations if r["confidence"] >= 0.45][
                :4
            ]
        if not chain_candidates and recommendations:
            chain_candidates = recommendations[:1]
        ordered_chain = sorted(
            chain_candidates,
            key=lambda item: (
                _CHAIN_LAYER_ORDER.get(item["layer"], 9),
                -item["confidence"],
            ),
        )
        recommended_chain = [
            {
                "step": step,
                "layer": item["layer"],
                "server": item["server"],
                "tool": item["tool"],
                "tool_id": item["tool_id"],
                "confidence": item["confidence"],
            }
            for step, item in enumerate(ordered_chain, start=1)
        ]

        # Triggered calibrated risk warnings
        risk_scores = {
            flag: round(float(risk_probs[i]), 4) for i, flag in enumerate(RISK_FLAGS)
        }
        warnings = [
            {
                "flag": flag,
                "probability": risk_scores[flag],
                "message": RISK_WARNINGS[flag],
            }
            for flag in RISK_FLAGS
            if risk_scores[flag] >= 0.45
        ]
        if offline_only and risk_scores["needs_network_lookup"] >= 0.45:
            warnings.append(
                {
                    "flag": "offline_filter_active",
                    "probability": 1.0,
                    "message": "Filtered out tools that require external network or SQLite download (--offline-only).",
                }
            )

        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
        payload: dict[str, Any] = {
            "ok": True,
            "decision": guidance["decision"],
            "abstention": {
                "mode": abs_mode,
                "confidence": round(abs_conf, 4),
                "reason": guidance["reason"],
                "recommended_action": guidance["action"],
                "scores": {
                    mode: round(float(abs_probs[i]), 4)
                    for i, mode in enumerate(ABSTENTION_MODES)
                },
            },
            "workflow": {
                "mode": wf_mode,
                "confidence": round(wf_conf, 4),
                "recommended_chain": recommended_chain,
            },
            "recommendations": recommendations,
            "warnings": warnings,
            "risk_scores": risk_scores,
            "filters": {"top_k": top_k, "layer": layer, "offline_only": offline_only},
            "latency_ms": elapsed_ms,
            "model": {
                "name": "exergy-lab-decision-router",
                "version": MODEL_VERSION,
                "feature_dim": FEATURE_DIM,
                "tool_catalog_size": len(self.tool_ids),
            },
        }
        if overlay is not None:
            if overlay.learned_warnings:
                payload["learned_warnings"] = list(overlay.learned_warnings)
            if overlay.learned_pipeline is not None:
                payload["learned_pipeline"] = overlay.learned_pipeline
        return payload


@lru_cache(maxsize=1)
def get_model() -> DecisionModel:
    """Return the cached singleton pure-NumPy DecisionModel."""
    return DecisionModel()


def decide(
    task: str,
    *,
    top_k: int = 5,
    layer: int | None = None,
    offline_only: bool = False,
    include_limitations: bool = True,
    include_examples: bool = True,
    use_memory: bool = True,
    memory_store: Any | None = None,
) -> dict[str, Any]:
    """Run instantaneous Exergy Lab tool routing, chaining, and limitation advisory."""
    return get_model().decide(
        task,
        top_k=top_k,
        layer=layer,
        offline_only=offline_only,
        include_limitations=include_limitations,
        include_examples=include_examples,
        use_memory=use_memory,
        memory_store=memory_store,
    )


def get_model_info() -> dict[str, Any]:
    """Return metadata about the bundled trained decision model artifact."""
    size_bytes = _MODEL_PATH.stat().st_size if _MODEL_PATH.exists() else 0
    return {
        "name": "exergy-lab-decision-router",
        "version": MODEL_VERSION,
        "artifact_path": str(_MODEL_PATH),
        "artifact_bytes": size_bytes,
        "feature_dim": FEATURE_DIM,
        "tool_count": len(load_tool_profiles()),
        "workflow_modes": list(WORKFLOW_MODES),
        "abstention_modes": list(ABSTENTION_MODES),
        "risk_flags": list(RISK_FLAGS),
    }
