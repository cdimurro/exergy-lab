"""Verified example arguments for the Layer 5 check-pricing, handoff and brief tools."""

from __future__ import annotations

from typing import Any

from example_args_l5 import L5_INPUT_SPECS

_CASE: dict[str, Any] = L5_INPUT_SPECS["information-physics/evaluate_case"][
    "example_args"
]
_TWO_CHECK_CASE: dict[str, Any] = {
    **_CASE,
    "candidate_channels": [
        *_CASE["candidate_channels"],
        {
            "id": "handheld_survey",
            "kind": "candidate",
            "cost": {"amount": 3000, "currency": "USD"},
            "observes": {"mode": "accuracy", "value": 0.75},
        },
    ],
}
_PASSPORT: dict[str, Any] = L5_INPUT_SPECS["information-physics/verify_passport"][
    "example_args"
]["passport"]

L5_CHECK_INPUT_SPECS: dict[str, dict[str, Any]] = {
    "information-physics/price_measurement": {
        "input_hints": [
            "`case` is the `evaluate_case` input with `candidate_channels`; add `channel_id` when there is more than one.",
            "The answer is the most the check is worth (`max_price_low`/`max_price_high`), compared with acting now.",
        ],
        "example_args": {"case": _CASE, "channel_id": "stack_pyrometer"},
    },
    "information-physics/rank_measurements": {
        "input_hints": [
            "`case` is the `evaluate_case` input; every `candidate_channels` entry is ranked by value after cost.",
        ],
        "example_args": {"case": _TWO_CHECK_CASE},
    },
    "information-physics/value_exergy_match": {
        "input_hints": [
            "Send exactly one of `match` or `ledger_record`; a record also needs `exergy_price_per_mwh`, `retrofit_capital` and `sensor_cost`.",
            "Review `case.assumptions` before passing `case` to `evaluate_case`.",
        ],
        "example_args": {
            "ledger_record": {
                "record_id": "kiln-exhaust",
                "thermal_energy_mwh": 12000,
                "source_c": 350,
                "temperature_basis": "measured",
            },
            "exergy_price_per_mwh": 60,
            "retrofit_capital": 120000,
            "sensor_cost": 18000,
        },
    },
    "information-physics/render_decision_brief": {
        "input_hints": [
            "`payload` is the result of `evaluate_case`, `allocate_portfolio` or `audit_capture_gap`, or a passport that seals one; `format` is `markdown` or `html`.",
        ],
        "example_args": {"payload": _PASSPORT, "format": "markdown"},
    },
}
