"""Single-tool query families for the Layer 5 check-pricing, handoff and brief tools."""

from __future__ import annotations

TOOL_TEMPLATES_L5_CHECKS: dict[str, list[tuple[str, str]]] = {
    "information-physics/price_measurement": [
        (
            "max_price",
            "What is the most we should pay for a temperature audit before deciding on the {capex_alt} USD retrofit?",
        ),
        (
            "quote_fair",
            "A vendor quoted ${audit_cost} for a flow meter. Tell me the highest price at which buying that meter still makes sense.",
        ),
        (
            "willingness",
            "Put a dollar value on one diagnostic inspection for this case: how much is it worth paying for compared with acting now?",
        ),
        (
            "price_one",
            "Price this single check for case '{case_id}' and say whether its listed cost is worth it.",
        ),
        (
            "voi_one",
            "Calculate the value of information of one candidate sensor as the maximum we would pay for it.",
        ),
        (
            "call_price",
            "Run price_measurement on the candidate channel in our decision case.",
        ),
        (
            "break_even_price",
            "At what quoted price does commissioning the site survey stop being worthwhile?",
        ),
        (
            "too_expensive",
            "Is ${audit_cost} too much to pay for the boiler tune-up test? Give the maximum justified spend.",
        ),
    ],
    "information-physics/rank_measurements": [
        (
            "rank_checks",
            "Rank the candidate checks for our retrofit decision by value after cost.",
        ),
        (
            "which_first",
            "We can buy a thermography survey, a flow meter or a lab sample. Which check should we pay for first?",
        ),
        (
            "compare_sensors",
            "Compare three candidate sensors for case '{case_id}' and order them by how much each is worth.",
        ),
        (
            "best_measurement",
            "Which of these measurement options gives the most decision value for its price?",
        ),
        (
            "call_rank",
            "Run rank_measurements over all candidate_channels in the case.",
        ),
        (
            "order_audits",
            "Order our possible audits from most to least valuable before we commit ${capex_alt}.",
        ),
        (
            "cheap_vs_precise",
            "Should the cheaper but noisier desk review come ahead of the precise field test? Rank both checks.",
        ),
        (
            "priority_list",
            "Give me a priority list of inspections for this one decision, with the maximum price for each.",
        ),
    ],
    "information-physics/value_exergy_match": [
        (
            "ledger_to_case",
            "Turn ledger record {rec_id} into a decision case with an exergy price of ${price} per MWh_ex and a sensor costing {audit_cost}.",
        ),
        (
            "match_to_vector",
            "Convert our exergy match result into a Two-Ledger value_vector for evaluate_case.",
        ),
        (
            "bridge_exergy",
            "Take the avoided exergy destruction from the supply match and make it ready for a capital decision.",
        ),
        (
            "build_case",
            "Build an evaluate_case input from this blind industrial heat record with retrofit capital of {capex_alt}.",
        ),
        (
            "call_value",
            "Call value_exergy_match on the ledger_record with exergy_price_per_mwh, retrofit_capital and sensor_cost.",
        ),
        (
            "f0_record_case",
            "Our ledger record has no stated temperature; prepare the decision case that carries that uncertainty.",
        ),
        (
            "value_recovered",
            "Translate the recovered waste-heat exergy from the match into the value entries a decision needs.",
        ),
        (
            "handoff",
            "Hand the exergy analysis over to the decision layer: produce the case input from the {energy} MWh record.",
        ),
    ],
    "information-physics/render_decision_brief": [
        (
            "markdown_brief",
            "Write a Markdown decision brief from the case evaluation we just ran.",
        ),
        (
            "html_brief",
            "Render the portfolio allocation result as an HTML brief we can send to leadership.",
        ),
        (
            "shareable",
            "Make a one-page shareable summary of the capture-gap audit result.",
        ),
        (
            "passport_brief",
            "Turn this sealed passport into a readable brief for the {party}.",
        ),
        (
            "call_brief",
            "Run render_decision_brief on the evaluate_case output in markdown format.",
        ),
        (
            "board_memo",
            "Format the funding decision as a memo for the board.",
        ),
        (
            "export_html",
            "Export the decision result for case '{case_id}' as HTML for the intranet.",
        ),
        (
            "report_out",
            "Produce the written report of our commit-or-check verdict for the lender.",
        ),
    ],
}
