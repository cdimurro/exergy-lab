"""Tests for the exergy-lab umbrella package and unified CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from exergy_lab import (
    EXERGY_FACTOR_URL,
    PYTHON_LAYERS,
    STACK_LAYERS,
    __version__,
    build_mcp_config,
    installed_versions,
)
from exergy_lab.cli import main as cli_main


def test_stack_metadata_covers_all_five_layers():
    assert len(STACK_LAYERS) == 5
    assert [layer.layer for layer in STACK_LAYERS] == [1, 2, 3, 4, 5]
    assert len(PYTHON_LAYERS) == 4
    assert STACK_LAYERS[0].website == EXERGY_FACTOR_URL
    assert [layer.pypi for layer in PYTHON_LAYERS] == [
        "quantity-and-quality",
        "exergy-ledger",
        "exergy-imperative",
        "information-physics",
    ]


@pytest.mark.parametrize("client", ["claude", "cursor", "vscode", "raw"])
@pytest.mark.parametrize("mode", ["uvx", "local"])
def test_build_mcp_config_variants(client: str, mode: str):
    cfg = build_mcp_config(mode=mode, client=client)
    if client in {"claude", "cursor"}:
        assert set(cfg.keys()) == {"mcpServers"}
        servers = cfg["mcpServers"]
    elif client == "vscode":
        assert set(cfg.keys()) == {"servers"}
        servers = cfg["servers"]
    else:
        servers = cfg

    assert set(servers.keys()) == {
        "quantity-and-quality",
        "exergy-ledger",
        "exergy-imperative",
        "information-physics",
    }
    for entry in servers.values():
        if client == "vscode":
            assert entry["type"] == "stdio"
        if mode == "uvx":
            assert entry["command"] == "uvx"
            assert entry["args"][0] == "--from"
        else:
            assert entry["command"].endswith("-mcp")
            assert entry["args"] == []


def test_build_mcp_config_rejects_invalid_options():
    with pytest.raises(ValueError, match="Unsupported mode"):
        build_mcp_config(mode="docker")
    with pytest.raises(ValueError, match="Unsupported client"):
        build_mcp_config(client="unknown")


def test_cli_version_and_mcp_config_and_demo_prompt(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    assert cli_main(["version", "--json"]) == 0
    ver_out = json.loads(capsys.readouterr().out)
    assert ver_out["exergy_lab"] == __version__
    assert ver_out["web_standard"] == EXERGY_FACTOR_URL
    assert len(ver_out["layers"]) == 5

    assert cli_main(["version"]) == 0
    plain = capsys.readouterr().out
    assert "exergy-lab" in plain
    assert "exergyfactor.com" in plain

    assert cli_main(["mcp-config", "--format", "claude", "--mode", "uvx"]) == 0
    mc_out = json.loads(capsys.readouterr().out)
    assert len(mc_out["mcpServers"]) == 4

    out_file = tmp_path / "mcp.json"
    assert (
        cli_main(
            [
                "mcp-config",
                "--format",
                "vscode",
                "--mode",
                "local",
                "--write",
                str(out_file),
            ]
        )
        == 0
    )
    written = json.loads(out_file.read_text(encoding="utf-8"))
    assert len(written["servers"]) == 4

    assert cli_main(["demo-prompt"]) == 0
    assert "exergy-ledger" in capsys.readouterr().out


def test_cli_doctor_and_download_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    # Verify installed_versions always returns all expected keys
    versions = installed_versions()
    assert versions["exergy-lab"] == __version__
    assert set(versions.keys()) == {
        "exergy-lab",
        "quantity-and-quality",
        "exergy-ledger",
        "exergy-imperative",
        "information-physics",
    }

    import exergy_ledger.db_cache as db_cache

    fake_db = tmp_path / "exergy_ledger.sqlite"

    def fake_download(dest=None, **_kwargs):
        target = Path(dest) if dest is not None else fake_db
        target.write_bytes(b"sqlite-placeholder")
        return target

    monkeypatch.setattr(db_cache, "download_published_db", fake_download)
    assert cli_main(["download-db", "--output", str(fake_db), "--json"]) == 0
    dl_out = json.loads(capsys.readouterr().out)
    assert dl_out["ok"] is True
    assert dl_out["bytes"] == len(b"sqlite-placeholder")

    rc = cli_main(["doctor", "--json"])
    doc_out = json.loads(capsys.readouterr().out)
    assert len(doc_out["packages"]) == 4
    assert isinstance(rc, int)
