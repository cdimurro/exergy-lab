"""Verified example arguments for the first six Information Physics tools (Layer 5)."""

from __future__ import annotations

from typing import Any

_ANNUAL_METER = {
    "id": "annual_mwh_meter",
    "kind": "current",
    "observes": {"mode": "blind"},
}
_PYROMETER_COST = {"amount": 18000, "currency": "USD"}


def _owner_outcome(capture_usd: float, avoided_mwh_ex: float) -> dict[str, Any]:
    return {
        "party": "plant_owner",
        "kind": "change",
        "capture": {
            "amount": capture_usd,
            "currency": "USD",
            "mechanism": "avoided_fuel_cost",
        },
        "real": [
            {
                "metric": "exergy_destruction_avoided",
                "amount": avoided_mwh_ex,
                "unit": "MWh_ex",
                "fidelity": "F1",
                "direction": "higher_is_better",
            }
        ],
        "limits": {"flue_dew_point": "pass"},
    }


def _site(
    case_id: str, capital: float, gross: float, permit: str = "pass"
) -> dict[str, Any]:
    return {
        "id": case_id,
        "currency": "USD",
        "decision_party": "operator",
        "case_limits": {"permit_approved": permit},
        "worlds": [{"id": "base", "probability": 1.0}],
        "actions": [
            {
                "id": "skip",
                "is_baseline": True,
                "capital": 0,
                "outcomes_by_world": {"base": []},
            },
            {
                "id": "retrofit",
                "capital": capital,
                "outcomes_by_world": {
                    "base": [
                        {
                            "party": "operator",
                            "kind": "change",
                            "capture": {
                                "amount": gross,
                                "currency": "USD",
                                "mechanism": "net_savings",
                            },
                        }
                    ]
                },
            },
        ],
    }


def _claim(party: str, amount: float) -> dict[str, Any]:
    return {
        "id": party,
        "party": party,
        "amount": amount,
        "unit": "MWh_ex",
        "period": "2026",
        "fidelity": "F2",
    }


_CONSEQUENCE = {
    "amount": {"low": 900, "high": 1100},
    "unit": "MWh_ex",
    "metric": "exergy_destruction_avoided",
    "period": "2026",
    "fidelity": "F2",
}
_CLAIMS = [_claim("utility", 700), _claim("host_plant", 550)]


def _money_side(low: float, high: float) -> dict[str, Any]:
    return {
        "amount": {"low": low, "high": high},
        "unit": "USD",
        "period": "2026",
        "basis": "nominal",
        "exclusivity_verified": True,
        "fidelity": "F2",
    }


_GAP_INPUT = {
    "id": "waste-heat-credit-audit",
    "capture": _money_side(40000, 55000),
    "attributed_value": _money_side(80000, 110000),
    "consequence": _CONSEQUENCE,
    "claims": _CLAIMS,
}

# A real seal_passport output, so verify_passport reproduces it exactly.
_SEALED_PASSPORT: dict[str, Any] = {
    "schema": "information-physics/passport/v2",
    "generator": "information-physics",
    "generator_version": "1.2.0",
    "kind": "audit_capture_gap",
    "title": "Overissuance check",
    "parent_passport_digest": None,
    "input": {"consequence": _CONSEQUENCE, "claims": _CLAIMS},
    "result": {
        "id": "capture-gap-audit",
        "title": "Capture Gap & Attribution Closure Audit",
        "capture_gap": None,
        "attribution_closure": {
            "comparable": True,
            "status": "overissued",
            "metric": "exergy_destruction_avoided",
            "unit": "MWh_ex",
            "period": "2026",
            "consequence_interval": {"low": 900, "high": 1100},
            "claims_sum_interval": {"low": 1250, "high": 1250},
            "excess_interval": {"low": 150, "high": 350},
            "closure_blockers": [],
            "claims": [
                {
                    "id": party,
                    "party": party,
                    "unit": "MWh_ex",
                    "fidelity": "F2",
                    "amount": {"low": amount, "high": amount},
                }
                for party, amount in (("utility", 700), ("host_plant", 550))
            ],
        },
        "shadow_prices_invented": False,
        "certifies_legal_entitlement": False,
    },
    "provenance": {},
    "scope_and_nonclaims": [
        "This passport records deterministic arithmetic over declared inputs, not a measurement.",
        "An unsigned SHA-256 digest detects edits only against an anchored or retained digest.",
        "Self-reproduction proves result == compute(input), not that input claims were true.",
        "A passport does not grant safety clearance, legal entitlement, or spending authority.",
        "Two-Ledger parties, native units, and fidelity tiers are never blended into one scalar.",
    ],
    "digest": "bcf7e0738cf352442863e5565f211ef217438dd51854e90cbb43043d50b3f155",
}

L5_INPUT_SPECS: dict[str, dict[str, Any]] = {
    "information-physics/audit_evidence": {
        "input_hints": [
            "`current_channel` is required: `observes.mode` is `blind`, `partition` (`groups`: signal -> world ids), `accuracy` (`value`), or `matrix`.",
            "Add `claim` (`value_by_world`, `threshold`, `relation` `at_least`|`at_most`) to test identification; add `authorized_budget_units` plus `budget_units` on candidate channels for a resource-bounded ladder.",
        ],
        "example_args": {
            "worlds": [
                {"id": "low_grade", "probability": 0.6},
                {"id": "high_grade", "probability": 0.4},
            ],
            "current_channel": _ANNUAL_METER,
            "candidate_channels": [
                {
                    "id": "stack_pyrometer",
                    "kind": "candidate",
                    "cost": _PYROMETER_COST,
                    "budget_units": 1,
                    "observes": {
                        "mode": "partition",
                        "groups": {"hot": ["high_grade"], "warm": ["low_grade"]},
                    },
                }
            ],
            "claim": {
                "statement": "Exhaust exergy factor is at least 0.4",
                "value_by_world": {"low_grade": 0.2, "high_grade": 0.58},
                "threshold": 0.4,
                "relation": "at_least",
            },
            "authorized_budget_units": 1,
        },
    },
    "information-physics/evaluate_case": {
        "input_hints": [
            "Requires `id` and `actions`; give one action `is_baseline: true`. Each action maps `outcomes_by_world` (`{world_id: [{party, kind: 'change', capture, real, limits}]}`); `capture.amount` is GROSS and the engine subtracts `capital`.",
            "Unresolved permits/limits are `'unverified'`, failed ones `'breach'`. Add `candidate_channels` to price a check first. Always show `decision_record.display` verbatim.",
        ],
        "example_args": {
            "id": "kiln-heat-recovery",
            "currency": "USD",
            "horizon": "5y",
            "decision_party": "plant_owner",
            "case_limits": {"permit_approved": "pass"},
            "worlds": [
                {"id": "low_t", "probability": 0.55},
                {"id": "high_t", "probability": 0.45},
            ],
            "current_channel": _ANNUAL_METER,
            "candidate_channels": [
                {
                    "id": "stack_pyrometer",
                    "kind": "candidate",
                    "cost": _PYROMETER_COST,
                    "observes": {"mode": "accuracy", "value": 0.95},
                }
            ],
            "actions": [
                {
                    "id": "keep_as_is",
                    "is_baseline": True,
                    "capital": 0,
                    "outcomes_by_world": {"low_t": [], "high_t": []},
                },
                {
                    "id": "install_heat_exchanger",
                    "capital": 120000,
                    "outcomes_by_world": {
                        "low_t": [_owner_outcome(40000, 150)],
                        "high_t": [_owner_outcome(450000, 900)],
                    },
                },
            ],
        },
    },
    "information-physics/allocate_portfolio": {
        "input_hints": [
            "`cases` holds `evaluate_case` Case objects (unique `id`, one `currency`, point `capture.amount` values); set `budget_currency` and optional `max_projects`.",
            "Use `optimizer='exact_mckp'`; limit-blocked or unverified cases are quarantined, not funded.",
        ],
        "example_args": {
            "budget_currency": 280000,
            "optimizer": "exact_mckp",
            "capital_basis": "expected",
            "cases": [
                _site("site-a", 160000, 420000),
                _site("site-b", 120000, 365000),
                _site("site-c", 150000, 300000, permit="unverified"),
            ],
        },
    },
    "information-physics/audit_capture_gap": {
        "input_hints": [
            "Send `capture` with `attributed_value` and/or `consequence` with `claims`. Every side and claim needs `fidelity` (unstated is F0 and blocks); the money sides also need matching `unit`, `period`, `basis` and `exclusivity_verified: true`.",
        ],
        "example_args": _GAP_INPUT,
    },
    "information-physics/seal_passport": {
        "input_hints": [
            "Pass `kind` (`audit_evidence`, `evaluate_case`, `allocate_portfolio`, `audit_capture_gap`) and the exact `input` of that call; the result is recomputed and sealed.",
        ],
        "example_args": {
            "kind": "audit_capture_gap",
            "input": _GAP_INPUT,
            "title": "Waste-heat credit audit 2026",
        },
    },
    "information-physics/verify_passport": {
        "input_hints": [
            "Pass the whole `seal_passport` output as `passport` (and `parent_passport` to check a chain). A valid digest and reproduction do not certify the inputs were true.",
        ],
        "example_args": {"passport": _SEALED_PASSPORT},
    },
}
