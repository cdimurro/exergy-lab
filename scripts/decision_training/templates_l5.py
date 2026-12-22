"""Single-tool query families for Layer 5 (information-physics 1.1, 8 families per tool)."""

from __future__ import annotations

TOOL_TEMPLATES_L5: dict[str, list[tuple[str, str]]] = {
    "information-physics/audit_evidence": [
        (
            "blind_channel",
            "Check whether our current {ch_id} channel can tell a low-temperature from a high-temperature waste-heat world, or cannot see the difference at all.",
        ),
        (
            "hidden_pairs",
            "Find which candidate physical states our existing disclosures cannot distinguish and which sensor or channel would separate them.",
        ),
        (
            "claim_ident",
            "Determine whether a noisy sensor channel suffices to identify a claim that savings are at least {thresh} under partial observation.",
        ),
        (
            "channel_rank",
            "Rank candidate observation channels by the indistinguishable world pairs they resolve and by EVSI for an uncertain engineering claim.",
        ),
        (
            "dpi_loss",
            "Measure how much distinguishability between distributions p and q is lost through a coarse reporting channel, in nats and bits.",
        ),
        (
            "rbi_budget",
            "Check whether a claim becomes identified within an authorized integer compute budget B*={b_star}.",
        ),
        (
            "disclosure_interval",
            "Do current facility disclosures prove the compliance threshold, or does the identified interval still straddle it?",
        ),
        (
            "compute_vs_sensor",
            "Would spending more simulation compute units (budget {b_star}) identify the threshold claim, or does it need a field measurement?",
        ),
    ],
    "information-physics/evaluate_case": [
        (
            "act_vs_check",
            "Decide whether to commit now, check first, or not commit on a {capex_alt} USD retrofit under uncertain physical worlds and a {audit_cost} USD temperature audit.",
        ),
        (
            "commit_gate",
            "Evaluate competing actions for a plant investment with candidate worlds, gross payoffs per party, and a non-compensatory safety limit.",
        ),
        (
            "limit_block",
            "Evaluate a single-project capital decision where a compressor safety permit is still unverified or has breached.",
        ),
        (
            "should_audit",
            "Should we buy a ${audit_cost} measurement audit before committing ${capex_alt} to a heat-pump retrofit, or act immediately?",
        ),
        (
            "sensor_worth",
            "Is a flow and temperature sensor costing {audit_cost} dollars worth buying before we choose between keeping the boiler and a new heat exchanger?",
        ),
        (
            "per_party",
            "Keep separate per-party accounts for the operator, the {party}, and the lender while deciding on the project, never blending cash with MWh_ex.",
        ),
        (
            "observe_update",
            "The site audit came back; record the observation and limit verification and re-evaluate whether to commit.",
        ),
        (
            "decision_display",
            "Produce a decision record whose display says whether to commit to the retrofit or that it is blocked by a limit.",
        ),
    ],
    "information-physics/allocate_portfolio": [
        (
            "mckp_budget",
            "Allocate a ${budget} plant capex budget across {n_sites} competing retrofit cases via exact MCKP.",
        ),
        (
            "max_proj_cap",
            "Solve an exact knapsack allocation under budget_currency={budget} and max_projects={max_p} while quarantining limit-blocked sites.",
        ),
        (
            "worst_case_cap",
            "Allocate a tight {budget} USD capital budget on a worst-case peak basis across multi-site energy projects.",
        ),
        (
            "multi_period",
            "Schedule funding for {n_sites} competing upgrades across several budget years with rollover of unused capital.",
        ),
        (
            "sensor_fleet",
            "Split a {budget} dollar instrumentation and audit budget across {n_sites} facilities and choose which measurement campaigns to fund.",
        ),
        (
            "which_sites",
            "Which combination of sites should we fund, and which should check first, to maximize net value within our capital budget?",
        ),
        (
            "quarantine_port",
            "Run allocate_portfolio to enforce the budget and quarantine unpermitted projects across competing plant upgrades.",
        ),
        (
            "greedy_vs_exact",
            "Compare greedy ROI ranking against the exact optimal capital allocation over our {n_sites} candidate projects.",
        ),
    ],
    "information-physics/audit_capture_gap": [
        (
            "gap_interval",
            "Compute the capture gap between the value our project captures and the value attributed to it as a conservative interval.",
        ),
        (
            "overissuance",
            "Check whether the abatement claims from the {party} and the sponsor add up to more than the measured physical reduction.",
        ),
        (
            "double_count",
            "Two parties both claim the same recovered waste-heat savings; audit attribution closure for double counting.",
        ),
        (
            "credit_audit",
            "Audit carbon or exergy credit claims against the verified consequence and flag possible overclaiming.",
        ),
        (
            "blockers",
            "Before comparing captured and attributed dollars, list the comparability blockers: unit, period, basis, fidelity, and exclusivity.",
        ),
        (
            "uncaptured",
            "The restoration creates far more value than the steward actually earns; quantify the uncaptured share.",
        ),
        (
            "call_gap",
            "Run audit_capture_gap with capture, attributed_value, consequence, and claims intervals.",
        ),
        (
            "claims_sum",
            "Add up every party's claimed tonnes, including the {party}, and compare them with the measured consequence interval.",
        ),
    ],
    "information-physics/seal_passport": [
        (
            "mint_passport",
            "Mint a new tamper-evident SHA-256 passport from this finished case evaluation, with explicit non-claims.",
        ),
        (
            "export_case",
            "Export our multi-layer Exergy Lab analysis as a new decision passport for case '{case_id}'.",
        ),
        (
            "audit_record",
            "Generate an auditable SHA-256 record of the portfolio allocation with provenance and non-claims.",
        ),
        (
            "call_seal",
            "Call seal_passport with the capture-gap audit input and result to create the record.",
        ),
        (
            "chain_parent",
            "Seal a follow-up decision passport linked to the parent passport digest.",
        ),
        (
            "archive",
            "Archive our decision analysis as a canonical JSON passport that others can reproduce.",
        ),
        (
            "seal_evidence",
            "Seal the evidence audit so its result can be re-executed and checked later.",
        ),
        (
            "non_claims",
            "Create a deterministic passport stating explicitly what it does not certify.",
        ),
    ],
    "information-physics/verify_passport": [
        (
            "verify_pass",
            "Verify the SHA-256 digest of a received decision passport and report explicit non-certifications.",
        ),
        (
            "check_tamper",
            "Check whether a passport JSON we were sent has been modified since it was issued.",
        ),
        (
            "reproduce",
            "Re-execute the input stored in this passport and confirm the result reproduces.",
        ),
        (
            "parent_chain",
            "Validate that this follow-up passport correctly chains to its parent passport.",
        ),
        ("call_verify", "Run verify_passport on the passport payload we received."),
        (
            "check_digest",
            "Confirm that an existing passport's SHA-256 digest still matches its content.",
        ),
        (
            "returned_copy",
            "The lender sent back our passport for case '{case_id}'; make sure nothing was edited.",
        ),
        (
            "rederive_hash",
            "Recompute the canonical hash of an existing passport and list what it does not certify.",
        ),
    ],
}
