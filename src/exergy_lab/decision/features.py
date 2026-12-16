"""Deterministic pure-NumPy feature extraction shared by training and inference."""

from __future__ import annotations

import math
import re
from collections import Counter

import numpy as np

WORD_DIM = 2048
CHAR_DIM = 1984
CUE_DIM = 64
FEATURE_DIM = WORD_DIM + CHAR_DIM + CUE_DIM

_TOKEN_RE = re.compile(
    r"[a-z0-9]+(?:[._:/%-][a-z0-9]+)*|\$|°c|°f",
    re.IGNORECASE,
)

# Compact domain & constraint cue patterns used strictly as numeric inputs
# alongside dense word/char n-grams (never hard-coded routing rules).
_CUE_PATTERNS: tuple[re.Pattern[str], ...] = (
    # 0-7: Physical quantities & units
    re.compile(r"\b\d+(?:\.\d+)?\s*(?:°?\s*c\b|deg\s*c\b|celsius|kelvin|\bk\b)", re.I),
    re.compile(r"\b\d+(?:\.\d+)?\s*(?:pa|kpa|mpa|bar|barg|bara|psi|psig)\b", re.I),
    re.compile(r"\b(?:mwh_ex|mj/k|kj/kg|kj/\(kg|mwh|gwh|twh|gj|mj)\b", re.I),
    re.compile(r"(?:\$|usd|eur|capex|opex|npv|irr|payback|lcoe|lcoh|budget)", re.I),
    re.compile(r"\b(?:wt%|wt\s*%|mole\s*fraction|molar\s*mass|g/mol|ppm)\b", re.I),
    re.compile(
        r"\b(?:fx|exergy\s*factor|carnot|gouy|stodola|second[- ]law|entropy\s*gen)",
        re.I,
    ),
    re.compile(r"\b(?:t0|dead\s*state|ambient|sink_c|293\.15|20\s*°?\s*c)\b", re.I),
    re.compile(r"\b(?:cop|efficiency|eta|η)\b", re.I),
    # 8-15: Real fluids, cycles & ideal-gas / state-pair traps
    re.compile(
        r"\b(?:if97|coolprop|steam|water|r-?134a|r1234yf|ammonia|nh3|refrigerant|saturated)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:ideal\s*gas|air[- ]standard|constant\s*specific\s*heat|c_?p\s*=|k\s*=\s*1\.4|r\s*=\s*0\.287)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:variable\s*specific\s*heat|brayton|rankine|reheat|regenerative|otto|diesel|ccgt|vapor[- ]compression)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:isentropic|nozzle|diffuser|turbine|compressor|throttle|mixing\s*chamber)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:determine\s+the\s+phase|what\s+phase|phase\s+of\s+water|phase_name|compressed\s+liquid|superheated\s+vapor)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:sub[- ]?ambient|cooling\s+(?:exergy|capacity|load|service|carnot|fx)|chiller|refrigeration|cold\s*storage|freezer|cryogenic|evaporator|-\d+(?:\.\d+)?\s*°?\s*c)\b",
        re.I,
    ),
    re.compile(r"\b(?:cascade|cascaded|ordered\s+demands|serial\s+heating)\b", re.I),
    re.compile(
        r"\b(?:pinch|linnhoff|grand\s+composite|gcc|delta[_ ]?t[_ ]?min|heat\s+exchanger\s+network|hen)\b",
        re.I,
    ),
    # 16-23: Ledger, F0 blindness & datasets
    re.compile(
        r"\b(?:ledger|sqlite|record_id|source_id|geo_code|sector_code|iheu|eurostat|eia|ember)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:f0|blindness|not_stated|unstated\s+temp|missing\s+temp|unknown\s+temp|temperature_basis)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:summarize|aggregate|total|reconciled|canonical_leaf|double[- ]count|rank\s+countr)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:electrification|heat\s*pump|exergy\s+wedge|symbiosis|industrial\s+park|thermal\s+storage)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:resolve\s+temperature|nameplate|gauge\s+pressure|saturated\s+pressure|tsat|process_key)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:notation|verify_notation|carrier\s+suffix|fidelity\s+tier|reference_example)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:chain\s+view|primary\s*->\s*applied|recompute\s+t0|dead[- ]state\s+sensitivity)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:describe_ledger|list_sources|benchmark|capabilities|catalog)\b", re.I
    ),
    # 24-33: Engineering, circularity, biosphere, materials & live APIs
    re.compile(
        r"\b(?:circularity|virgin\s+ore|secondary\s+scrap|recycling|separation\s+work|gibbs\s+separation)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:byproduct|valorization|slag|fly\s*ash|red\s*mud|whey|digestate|moisture|drying\s+penalty|break[- ]even\s+km|tipping\s+fee)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:biosphere|thermal\s+reject|receiving\s+water|river\s+temp|dac|restoration|land\s+disturbed|npp)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:pollutant|nox|so2|pm2\.5|public\s+health|epa\s+region|monetized\s+health|ghg|emissions)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:stranded\s+asset|early\s+retirement|book\s+value|decommissioning|commissioning_year)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:material\s+design|ashby|composite|voigt|reuss|halpin|thermal\s+stack|insulation\s+layer)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:system\s+design|parametric|pareto|bottleneck|tsatsaronis|electrolyzer|fuel\s+cell|synfuel|biofuel|orc)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:live_lookup|open_sources|materials\s+project|jarvis|optimade|pubchem|nasa\s+power|open-meteo|pvgis|usgs|epa\s+tri|energy-charts|uk\s+carbon|world\s+bank|openalex)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:recipe|workflow|dry-run|validate-only|export\s+file|write\s+artifact|material\s+balance|mass\s+balance)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:supply\s+options|rank\s+(?:standard\s+)?(?:thermal\s+)?supply|supply\s+candidates|supply\s+technolog|lowest[- ]destruction|residual\s+(?:heating|thermal)\s+(?:demand|load)|matching|boiler\s+vs|heat\s+pump\s+vs)\b",
        re.I,
    ),
    # 34-43: Information physics, VoI, MCKP, guardrails & passports
    re.compile(
        r"\b(?:act\s*now|check\s*first|do\s*not\s*act|decision\s+policy|contingency\s+playbook|uncertain\s+worlds|before\s+committing|test\s+first|inconclusive|blind\s+expected|signal\s+action)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:portfolio|mckp|knapsack|allocate|capital\s+allocation|max_projects|capital_basis|worst_case_peak|multi[- ]project|multiple\s+sites|at\s+most\s+one\s+project\s+per\s+site|across\s+\d+\s+(?:independent\s+)?(?:plant\s+)?sites)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:voi|value\s+of\s+information|evpi|evsi|sensor|meter|audit|price_measurement|break[- ]even\s+\$/mwh)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:guardrail|permit|safety\s+approval|unresolved|blocked_by_guardrail|non[- ]compensatory|affected\s+part)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:channel|projection|data\s+processing\s+inequality|dpi|nats|bits|distinguishability|partial\s+observation)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:resource[- ]bounded|identifiability|compute\s+budget|value\s+of\s+computation|voc|budget_steps)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:passport|sha-?256|tamper[- ]evident|export_value_case|verify_value_case|real\s+value\s+account)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:instrumentation\s+budget|measurement\s+portfolio|max_deployments|rank_measurement)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:accounting\s+case|fuel[- ]to[- ]service|unavoidable\s+replacement|stranded\s+heat)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:compare|versus|\bvs\.?\b|rank|optimize|screen|trade[- ]off)\b", re.I
    ),
    # 44-53: Non-Exergy / software / out-of-scope & multi-step cues
    re.compile(
        r"\b(?:react|nextjs|next\.js|css|tailwind|html|javascript|typescript|dom|frontend|button|navbar|flexbox)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:git\s+rebase|git\s+merge|pull\s+request|commit|branch|dockerfile|kubernetes|ci/cd|webpack|pytest|lint)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:sql\s+join|postgres|mongodb|rest\s+api|graphql|jwt|oauth|regex|quicksort|binary\s+tree|leetcode)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:recipe\s+for\s+dinner|travel\s+itinerary|poem|haiku|limerick|sonnet|essay|cover\s+letter|workout\s+plan|translate\s+to\s+spanish|weather\s+tomorrow|movie|stock\s+ticker|email\s+draft)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:step\s*1|first\b.*\bthen\b|end[- ]to[- ]end|all\s+four\s+layers|four\s+servers|chain\s+the)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:molar\s+gibbs|equilibrium\s+constant|k_p|van\s*'?t\s*hoff|clausius[- ]clapeyron|maxwell\s+relation|partition\s+function|boltzmann)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:offline|no\s+network|air[- ]gapped|private\s+data|confidential)\b", re.I
    ),
    re.compile(
        r"\b(?:json\s*block|exact\s+keys|present\s+your\s+final\s+answers|determine:\s*\(a\))\b",
        re.I,
    ),
    re.compile(
        r"\b(?:accuracy|limitation|pitfall|caveat|when\s+not\s+to|precision|latency)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:steam\s+table|enthalpy|entropy|quality\s*x\s*=|saturated\s+vapor|saturated\s+liquid|specific\s+volume)\b",
        re.I,
    ),
)


def _fnv1a_32(text: str) -> int:
    h = 0x811C9DC5
    for byte in text.encode("utf-8"):
        h ^= byte
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def tokenize(text: str) -> list[str]:
    """Domain-aware lowercase tokenization preserving formulas and units."""
    return _TOKEN_RE.findall(text.lower())


def extract_features(
    text: str,
    *,
    word_idf: np.ndarray | None = None,
    char_idf: np.ndarray | None = None,
) -> np.ndarray:
    """Return a deterministic float32 feature vector of shape (FEATURE_DIM,)."""
    clean = " ".join(text.strip().split())
    lower = clean.lower()
    tokens = tokenize(lower)

    word_vec = np.zeros(WORD_DIM, dtype=np.float32)
    word_counts: Counter[str] = Counter(tokens)
    for idx in range(len(tokens) - 1):
        word_counts[f"{tokens[idx]}_{tokens[idx + 1]}"] += 1
    for gram, count in word_counts.items():
        h = _fnv1a_32(gram)
        bucket = h % WORD_DIM
        sign = 1.0 if ((h >> 31) & 1) == 0 else -1.0
        word_vec[bucket] += sign * (1.0 + math.log(count))
    if word_idf is not None:
        word_vec *= word_idf
    w_norm = float(np.linalg.norm(word_vec))
    if w_norm > 1e-8:
        word_vec /= w_norm

    char_vec = np.zeros(CHAR_DIM, dtype=np.float32)
    padded = f" {lower[:1600]} "
    char_counts: Counter[str] = Counter()
    for n in (3, 4, 5):
        limit = len(padded) - n + 1
        for i in range(max(0, limit)):
            gram = padded[i : i + n]
            if not gram.isspace():
                char_counts[gram] += 1
    for gram, count in char_counts.items():
        h = _fnv1a_32(gram)
        bucket = h % CHAR_DIM
        sign = 1.0 if ((h >> 31) & 1) == 0 else -1.0
        char_vec[bucket] += sign * (1.0 + math.log(count))
    if char_idf is not None:
        char_vec *= char_idf
    c_norm = float(np.linalg.norm(char_vec))
    if c_norm > 1e-8:
        char_vec /= c_norm

    cues = np.zeros(CUE_DIM, dtype=np.float32)
    for i, pat in enumerate(_CUE_PATTERNS):
        if i >= CUE_DIM - 10:
            break
        matches = pat.findall(clean)
        if matches:
            cues[i] = min(1.0, 0.6 + 0.2 * len(matches))

    # Last 10 cues: structural query statistics
    n_tok = len(tokens)
    n_num = len(re.findall(r"\b\d+(?:\.\d+)?\b", clean))
    cues[54] = min(1.0, math.log1p(n_tok) / 5.5)
    cues[55] = min(1.0, math.log1p(n_num) / 3.5)
    cues[56] = 1.0 if "?" in clean else 0.0
    cues[57] = min(1.0, clean.count("\n") / 6.0)
    cues[58] = min(1.0, clean.count(",") / 8.0)
    cues[59] = 1.0 if ("1." in clean and "2." in clean) else 0.0
    cues[60] = (
        1.0
        if any(t in {"and", "then", "also", "plus"} for t in tokens) and n_tok > 18
        else 0.0
    )
    cues[61] = 1.0 if n_tok <= 8 else 0.0
    cues[62] = 1.0 if n_tok >= 45 else 0.0
    cues[63] = float(np.clip(np.sum(cues[:44]) / 8.0, 0.0, 1.0))

    return np.concatenate([word_vec, char_vec, cues], axis=0)


def compute_corpus_idf(texts: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """Compute smooth bucket-level IDF weights for word and char hashing buckets."""
    n_docs = max(1, len(texts))
    word_df = np.zeros(WORD_DIM, dtype=np.float64)
    char_df = np.zeros(CHAR_DIM, dtype=np.float64)
    for text in texts:
        lower = " ".join(text.strip().split()).lower()
        tokens = tokenize(lower)
        w_seen: set[int] = set()
        for t in tokens:
            w_seen.add(_fnv1a_32(t) % WORD_DIM)
        for i in range(len(tokens) - 1):
            w_seen.add(_fnv1a_32(f"{tokens[i]}_{tokens[i + 1]}") % WORD_DIM)
        for b in w_seen:
            word_df[b] += 1.0

        padded = f" {lower[:1600]} "
        c_seen: set[int] = set()
        for n in (3, 4, 5):
            for i in range(max(0, len(padded) - n + 1)):
                g = padded[i : i + n]
                if not g.isspace():
                    c_seen.add(_fnv1a_32(g) % CHAR_DIM)
        for b in c_seen:
            char_df[b] += 1.0

    word_idf = np.log((1.0 + n_docs) / (1.0 + word_df)) + 1.0
    char_idf = np.log((1.0 + n_docs) / (1.0 + char_df)) + 1.0
    return word_idf.astype(np.float32), char_idf.astype(np.float32)
