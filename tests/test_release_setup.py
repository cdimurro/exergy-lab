"""Regression checks for pinned launchers and safe updates."""

from __future__ import annotations

import os
import runpy
import sys
import tomllib
from pathlib import Path

import pytest

from exergy_lab import (
    MCP_LAYERS,
    PYTHON_LAYERS,
    adapters,
    build_mcp_config,
    cli,
    setup_agents,
)
from exergy_lab._config_edit import _JsonDocument
from exergy_lab.release import release_manifest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def durable_uvx(tmp_path, monkeypatch):
    suffix = ".exe" if os.name == "nt" else ""
    path = tmp_path / "stable bin" / f"uvx{suffix}"
    path.parent.mkdir()
    path.touch()
    monkeypatch.setattr(adapters, "resolve_uvx_executable", lambda home=None: str(path))
    return path


def test_release_and_setup_share_exact_versions(tmp_path, durable_uvx):
    release = release_manifest()
    package = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    assert (
        release["umbrella"]
        == f"exergy-lab=={package['version']}"
        == "exergy-lab==0.3.9"
    )
    assert (
        package["dependencies"]
        == [layer.requirement for layer in PYTHON_LAYERS]
        == [
            "quantity-and-quality[fluids]==0.14.5",
            "exergy-ledger==0.4.6",
            "exergy-imperative==0.11.3",
            "information-physics==0.2.4",
        ]
    )
    assert release["ledger_data"]["release"] == "v0.4.3"
    assert release["domain_mcp_tool_count"] == 60
    assert release["router_mcp_tool_count"] == 2
    assert release["mcp_tool_count"] == 62
    assert (
        cli.main(["setup", "--project", str(tmp_path), "--mode", "uvx", "--skip-db"])
        == 0
    )
    payload = _JsonDocument(
        (tmp_path / ".mcp.json").read_text(), jsonc=False
    ).root.value
    assert payload["mcpServers"] == {
        key: {**entry, "command": str(durable_uvx)}
        for key, entry in release["uvx_servers"].items()
    }
    assert cli.main(["manifest"]) == 0
    assert release["uv_tool_install"] == [
        "uv",
        "tool",
        "install",
        "--python",
        "3.11",
        "exergy-lab==0.3.9",
    ]
    assert release["uvx_setup"] == [
        "uvx",
        "--python",
        "3.11",
        "exergy-lab==0.3.9",
        "setup",
    ]
    assert release["permissions"]["mcp_workflow_output"] == "in_response_only"


@pytest.mark.parametrize(
    ("platform", "app_data"),
    [
        ("win32", "AppData/Roaming"),
        ("darwin", "Library/Application Support"),
        ("linux", ".config"),
    ],
)
def test_explicit_home_isolates_appdata_clients(
    tmp_path, durable_uvx, monkeypatch, platform, app_data
):
    fake_home = tmp_path / "isolated-home"
    monkeypatch.setenv("APPDATA", str(tmp_path / "outside-home"))
    with monkeypatch.context() as context:
        context.setattr(sys, "platform", platform)
        result = setup_agents(
            clients=["vscode", "claude-desktop"], mode="uvx", home=fake_home
        )
    assert result["ok"] is True
    paths = [Path(item["path"]).resolve() for item in result["clients"]]
    assert len(paths) == 2
    assert all(fake_home.resolve() in path.parents for path in paths), paths
    assert (fake_home / app_data / "Code" / "User" / "mcp.json").exists()
    assert (fake_home / app_data / "Claude" / "claude_desktop_config.json").exists()
    assert not (tmp_path / "outside-home").exists()


def test_public_docs_do_not_promise_a_stronger_boundary():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    skill = (ROOT / "src" / "exergy_lab" / "data" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    for text in (readme, skill):
        assert "read-only MCP tools" not in text
        assert "npx exergy-lab" not in text
    assert "exergy-lab manifest" in readme
    assert "rejects `execute` with output paths" in readme
    assert "never writes an artifact" in skill


@pytest.mark.parametrize(
    "parts",
    [
        ("Library", "Caches", "uv", "archive-v0"),
        (".cache", "uv", "archive-v1"),
        ("AppData", "Local", "uv", "cache", "archive-v0"),
        ("custom-uv-cache", "environments-v2"),
    ],
)
def test_disposable_prefix_never_emits_cached_launchers(
    tmp_path, durable_uvx, monkeypatch, parts
):
    scripts = tmp_path.joinpath(*parts, "random", "bin")
    scripts.mkdir(parents=True)
    executable = scripts / ("python.exe" if os.name == "nt" else "python")
    try:
        executable.symlink_to(sys.executable)
    except OSError:
        executable.touch()
    monkeypatch.setattr(sys, "executable", str(executable))
    for layer in MCP_LAYERS:
        (scripts / (layer.mcp_command + (".exe" if os.name == "nt" else ""))).touch()
    assert adapters.is_ephemeral_uvx_env()
    assert cli.main(["setup", "--project", str(tmp_path), "--skip-db"]) == 0
    raw = _JsonDocument((tmp_path / ".mcp.json").read_text(), jsonc=False).root.value
    assert all(
        entry["command"] == str(durable_uvx) for entry in raw["mcpServers"].values()
    )


def test_own_jsonc_launcher_fields_only_and_preview_conflict(
    tmp_path, durable_uvx, capsys
):
    vscode = tmp_path / ".vscode" / "mcp.json"
    vscode.parent.mkdir()
    original = """{
  "servers": { // group comment
    "exergy-ledger": {
      "type": "stdio",
      "command": "uvx", // keep the command explanation
      "args": [ /* keep the args explanation */ "--from", "exergy-ledger", "exergy-ledger-mcp", ],
      "disabled": true, "env": {"OPTION": "http://example.test/a/*"},
    },
    "information-physics": {"type": "http", "url": "https://example.test/mcp"},
  },
}
"""
    vscode.write_bytes(original.replace("\n", "\r\n").encode())
    argv = [
        "setup",
        "--project",
        str(tmp_path),
        "--client",
        "vscode",
        "--mode",
        "uvx",
        "--skip-db",
    ]
    preview = vscode.read_bytes()
    assert cli.main([*argv, "--dry-run"]) == 1
    assert "CONFLICT" in capsys.readouterr().out
    assert vscode.read_bytes() == preview

    assert cli.main(argv) == 1
    edited = vscode.read_bytes()
    assert b"\r\n" in edited
    assert b"// group comment" in edited
    assert b"// keep the command explanation" in edited
    assert b"/* keep the args explanation */" in edited
    servers = _JsonDocument(edited.decode(), jsonc=True).root.value["servers"]
    assert servers["exergy-ledger"]["command"] == str(durable_uvx)
    assert (
        servers["exergy-ledger"]["args"]
        == build_mcp_config(client="raw")["exergy-ledger"]["args"]
    )
    assert servers["exergy-ledger"]["env"] == {"OPTION": "http://example.test/a/*"}
    assert servers["exergy-ledger"]["disabled"] is True
    assert servers["information-physics"] == {
        "type": "http",
        "url": "https://example.test/mcp",
    }
    assert cli.main(argv) == 1
    assert vscode.read_bytes() == edited


def test_cursor_and_opencode_preserve_disabled_environment(tmp_path, durable_uvx):
    for name, fmt, raw, root in [
        (
            "mcp.json",
            "cursor",
            '{"mcpServers":{"exergy-ledger":{"command":"exergy-ledger-mcp","env":{"X":"1"},"disabled":true}}}',
            "mcpServers",
        ),
        (
            "opencode.jsonc",
            "opencode",
            '{"mcp":{"exergy-ledger":{"type":"local","command":["exergy-ledger-mcp"],"environment":{"X":"1"},"enabled":false}}}',
            "mcp",
        ),
    ]:
        path = tmp_path / name
        path.write_text(raw)
        out = adapters.merge_mcp_config_file(path, config_format=fmt, mode="uvx")
        assert not out["conflicts"] and out["total_servers_in_file"] == 5
        updated = _JsonDocument(path.read_text(), jsonc=True).root.value[root][
            "exergy-ledger"
        ]
        if fmt == "cursor":
            assert updated["disabled"] is True and updated["env"] == {"X": "1"}
        else:
            assert updated["enabled"] is False and updated["environment"] == {"X": "1"}


@pytest.mark.parametrize("raw", ['{"servers": [', '{"servers": {}, "servers": {}}'])
def test_malformed_config_and_manual_output_do_not_clobber(
    tmp_path, durable_uvx, capsys, raw
):
    path = tmp_path / ".vscode" / "mcp.json"
    path.parent.mkdir()
    path.write_text(raw)
    assert (
        cli.main(
            ["setup", "--project", str(tmp_path), "--client", "vscode", "--skip-db"]
        )
        == 1
    )
    assert "[FAIL]" in capsys.readouterr().out
    assert cli.main(["mcp-config", "--write", str(path)]) == 1
    assert path.read_text() == raw


def test_f0_example_withholds_point_exergy():
    example = runpy.run_path(str(ROOT / "examples" / "industrial_heat.py"))
    text = example["describe_observation"](
        {
            "record_id": "IHEU-01887",
            "energy_mwh": 31046.015,
            "source_c_min": None,
            "source_c_max": None,
            "source_c": None,
            "fidelity_tier": "F0",
            "temperature_basis": "not_stated",
        }
    )
    assert text == (
        "Empirical observation IHEU-01887: 31,046.0 MWh; "
        "temperature unknown (F0), so no point exergy estimate."
    )
    assert "MWh_ex" not in text
