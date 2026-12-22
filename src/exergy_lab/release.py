"""Machine-readable release manifest for installers and diagnostics."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

UV_PYTHON = "3.11"
LEDGER_RELEASE = "v0.4.3"
LEDGER_SHA256 = "932dfe814c1ce82cb9b66bee95c3bf523a41415c53cf995f808ed1b3a4579775"
LEDGER_BYTES = 32_448_512
LEDGER_RECORDS = 20_113
LEDGER_SPEC = "0.2"


__version__ = "0.6.1"
EXERGY_FACTOR_URL = "https://exergyfactor.com"


@dataclass(frozen=True)
class StackLayer:
    """Metadata describing one repository layer in the 5-repo Exergy Lab stack."""

    layer: int
    name: str
    pypi: str | None
    import_name: str | None
    repo: str
    website: str | None
    mcp_registry_name: str | None
    mcp_server_key: str | None
    mcp_command: str | None
    mcp_tool_count: int
    role: str
    version: str | None = None
    extras: str = ""
    protocol_name: str | None = None

    @property
    def server_name(self) -> str | None:
        return self.protocol_name or self.mcp_server_key

    @property
    def requirement(self) -> str:
        if self.pypi is None or self.version is None:
            raise ValueError(f"{self.name} has no Python distribution")
        return f"{self.pypi}{self.extras}=={self.version}"

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "requirement": self.requirement if self.pypi else None}


STACK_LAYERS: tuple[StackLayer, ...] = (
    StackLayer(
        layer=1,
        name="exergy-factor",
        pypi=None,
        import_name=None,
        repo="https://github.com/cdimurro/exergy-factor",
        website=EXERGY_FACTOR_URL,
        mcp_registry_name=None,
        mcp_server_key=None,
        mcp_command=None,
        mcp_tool_count=0,
        role="Public notation standard, web calculator, and Exergy Match Meter",
    ),
    StackLayer(
        layer=2,
        name="quantity-and-quality",
        pypi="quantity-and-quality",
        import_name="quantity_quality",
        repo="https://github.com/cdimurro/quantity-and-quality",
        website="https://cdimurro.github.io/quantity-and-quality/",
        mcp_registry_name="io.github.cdimurro/quantity-and-quality",
        mcp_server_key="quantity-and-quality",
        mcp_command="quantity-quality-mcp",
        mcp_tool_count=14,
        version="0.15.1",
        extras="[fluids]",
        protocol_name="Quantity and Quality",
        role="Deterministic thermodynamic physics kernel (Carnot, matching, separation)",
    ),
    StackLayer(
        layer=3,
        name="exergy-ledger",
        pypi="exergy-ledger",
        import_name="exergy_ledger",
        repo="https://github.com/cdimurro/exergy-ledger",
        website=None,
        mcp_registry_name="io.github.cdimurro/exergy-ledger",
        mcp_server_key="exergy-ledger",
        mcp_command="exergy-ledger-mcp",
        mcp_tool_count=18,
        version="0.5.2",
        role="Unified 3-domain physical-state SQLite database and verifiable RL gym",
    ),
    StackLayer(
        layer=4,
        name="the-exergy-imperative",
        pypi="exergy-imperative",
        import_name="exergy_imperative",
        repo="https://github.com/cdimurro/the-exergy-imperative",
        website=None,
        mcp_registry_name="io.github.cdimurro/exergy-imperative",
        mcp_server_key="exergy-imperative",
        mcp_command="exergy-mcp",
        mcp_tool_count=18,
        version="0.12.1",
        role=(
            "Material/pinch/system design optimization, 15 keyless open scientific APIs, "
            "18 byproduct valorization pathways, circularity, biosphere, and economics"
        ),
    ),
    StackLayer(
        layer=5,
        name="information-physics",
        pypi="information-physics",
        import_name="information_physics",
        repo="https://github.com/cdimurro/information-physics",
        website=None,
        mcp_registry_name="io.github.cdimurro/information-physics",
        mcp_server_key="information-physics",
        mcp_command="information-physics-mcp",
        mcp_tool_count=10,
        version="1.2.0",
        role=(
            "Physical-economic decision engine (evidence audits, commit/check/block "
            "case verdicts, prices for checks, exact MCKP capital allocation, "
            "capture-gap audits, decision briefs, sealed decision passports)"
        ),
    ),
)

PYTHON_LAYERS: tuple[StackLayer, ...] = tuple(
    layer for layer in STACK_LAYERS if layer.pypi is not None
)

ROUTER_LAYER = StackLayer(
    layer=0,
    name="exergy-lab-router",
    pypi="exergy-lab",
    import_name="exergy_lab",
    repo="https://github.com/cdimurro/exergy-lab",
    website=EXERGY_FACTOR_URL,
    mcp_registry_name="io.github.cdimurro/exergy-lab",
    mcp_server_key="exergy-lab-router",
    mcp_command="exergy-lab-router",
    mcp_tool_count=2,
    version=__version__,
    protocol_name="Exergy Lab Decision Router",
    role=(
        "Instant (<3 ms) trained neural decision model for 60-tool routing, "
        "multi-layer chaining, abstention guardrails, and accuracy/limitation cards"
    ),
)

MCP_LAYERS: tuple[StackLayer, ...] = (*PYTHON_LAYERS, ROUTER_LAYER)

DOMAIN_MCP_TOOLS: int = sum(layer.mcp_tool_count for layer in PYTHON_LAYERS)
ROUTER_MCP_TOOLS: int = ROUTER_LAYER.mcp_tool_count
TOTAL_MCP_TOOLS: int = sum(layer.mcp_tool_count for layer in MCP_LAYERS)


def uvx_args(layer: StackLayer) -> list[str]:
    assert layer.mcp_command
    return ["--python", UV_PYTHON, "--from", layer.requirement, layer.mcp_command]


def uvx_vmcp_args(*, profile: str = "router", manifest: str | None = None) -> list[str]:
    umbrella = f"exergy-lab=={__version__}"
    tail = ["--manifest", manifest] if manifest else ["--profile", profile]
    return ["--python", UV_PYTHON, "--from", umbrella, "exergy-lab-vmcp", *tail]


def release_manifest() -> dict[str, Any]:
    from .setup import SUPPORTED_CLIENTS
    from .vmcp.profiles import VMCP_PROFILES

    umbrella = f"exergy-lab=={__version__}"
    return {
        "schema_version": 1,
        "umbrella": umbrella,
        "uv_python": UV_PYTHON,
        "domain_mcp_tool_count": DOMAIN_MCP_TOOLS,
        "router_mcp_tool_count": ROUTER_MCP_TOOLS,
        "mcp_tool_count": TOTAL_MCP_TOOLS,
        "layers": [layer.to_dict() for layer in STACK_LAYERS],
        "router_layer": ROUTER_LAYER.to_dict(),
        "vmcp_profiles": list(VMCP_PROFILES.keys()),
        "supported_config_adapters": list(SUPPORTED_CLIENTS),
        "uv_tool_install": ["uv", "tool", "install", "--python", UV_PYTHON, umbrella],
        "uvx_setup": ["uvx", "--python", UV_PYTHON, umbrella, "setup"],
        "uvx_servers": {
            layer.mcp_server_key: {"command": "uvx", "args": uvx_args(layer)}
            for layer in MCP_LAYERS
        },
        "uvx_vmcp_router": {
            "exergy-lab-vmcp": {
                "command": "uvx",
                "args": uvx_vmcp_args(profile="router"),
            }
        },
        "ledger_data": {
            "release": LEDGER_RELEASE,
            "sha256": LEDGER_SHA256,
            "bytes": LEDGER_BYTES,
            "records": LEDGER_RECORDS,
            "spec_version": LEDGER_SPEC,
            "checksum_url": (
                "https://github.com/cdimurro/exergy-ledger/releases/download/"
                f"{LEDGER_RELEASE}/SHA256SUMS.txt"
            ),
        },
        "permissions": {
            "mcp_workflow_output": "in_response_only",
            "network_and_cache": ["exergy-ledger", "exergy-imperative"],
            "explicit_file_exports": ["imperative_python", "imperative_cli", "advisor"],
        },
    }
