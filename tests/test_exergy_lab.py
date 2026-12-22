"""Tests for the exergy-lab umbrella package, auto-setup, and unified CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from exergy_lab import (
    DOMAIN_MCP_TOOLS,
    EXERGY_FACTOR_URL,
    MCP_LAYERS,
    PYTHON_LAYERS,
    ROUTER_MCP_TOOLS,
    STACK_LAYERS,
    TOTAL_MCP_TOOLS,
    __version__,
    build_mcp_config,
    get_skill_markdown,
    installed_versions,
    setup_agents,
)
from exergy_lab.cli import main as cli_main
from exergy_lab.release import UV_PYTHON
from exergy_lab.setup import merge_mcp_config_file


def test_stack_metadata_covers_all_five_layers_and_exact_60_tools():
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
    assert [layer.mcp_tool_count for layer in PYTHON_LAYERS] == [14, 18, 18, 10]
    assert DOMAIN_MCP_TOOLS == 60
    assert ROUTER_MCP_TOOLS == 2
    assert TOTAL_MCP_TOOLS == 62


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
        "exergy-lab-router",
    }
    for layer in MCP_LAYERS:
        entry = servers[layer.mcp_server_key]
        if client == "vscode":
            assert entry["type"] == "stdio"
        if mode == "uvx":
            assert entry["command"] == "uvx"
            assert entry["args"] == [
                "--python",
                UV_PYTHON,
                "--from",
                layer.requirement,
                layer.mcp_command,
            ]
        else:
            assert entry["command"] == layer.mcp_command
            assert entry["args"] == []


def test_build_mcp_config_rejects_invalid_options():
    with pytest.raises(ValueError, match="Unsupported mode"):
        build_mcp_config(mode="docker")
    with pytest.raises(ValueError, match="Unsupported client"):
        build_mcp_config(client="unknown")


def test_skill_markdown_is_packaged_and_synced():
    md = get_skill_markdown()
    assert "name: exergy-lab" in md
    assert "56" in md
    for tool in (
        "audit_evidence",
        "evaluate_case",
        "allocate_portfolio",
        "audit_capture_gap",
        "seal_passport",
        "verify_passport",
    ):
        assert tool in md
    assert "query_biosphere_restoration" in md
    assert "inspect_catalog" in md
    assert "evaluate_stranded_asset_tool" in md
    assert "optimize_material_design" in md
    assert "optimize_thermal_pinch" in md
    assert "optimize_system_design" in md
    assert "open_sources" in md
    assert "live_lookup" in md
    assert "byproducts" in md
    repo_skill = (
        Path(__file__).resolve().parents[1]
        / ".agents"
        / "skills"
        / "exergy-lab"
        / "SKILL.md"
    )
    assert repo_skill.read_text(encoding="utf-8") == md


def test_merge_mcp_config_preserves_existing_servers(tmp_path: Path):
    target = tmp_path / "mcp.json"
    target.write_text(
        json.dumps(
            {
                "theme": "dark",
                "mcpServers": {"my-existing-server": {"command": "node", "args": []}},
            }
        ),
        encoding="utf-8",
    )
    res = merge_mcp_config_file(target, config_format="claude", mode="uvx")
    assert res["existed"] is True
    assert res["total_servers_in_file"] == 6
    merged = json.loads(target.read_text(encoding="utf-8"))
    assert merged["theme"] == "dark"
    assert "my-existing-server" in merged["mcpServers"]
    assert "information-physics" in merged["mcpServers"]


def test_local_setup_resolves_venv_script_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    import os
    import sys

    fake_scripts = tmp_path / "venv" / "bin"
    fake_scripts.mkdir(parents=True)
    suffix = ".exe" if os.name == "nt" else ""
    fake_py = fake_scripts / f"python{suffix}"
    fake_py.write_text("", encoding="utf-8")
    for layer in MCP_LAYERS:
        assert layer.mcp_command is not None
        (fake_scripts / f"{layer.mcp_command}{suffix}").write_text("", encoding="utf-8")

    monkeypatch.setattr(sys, "executable", str(fake_py))
    proj = tmp_path / "proj"
    proj.mkdir()
    res = setup_agents(project_dir=proj, mode="auto")
    assert res["mode"] == "local"
    cfg = json.loads((proj / ".mcp.json").read_text(encoding="utf-8"))
    ip_cmd = cfg["mcpServers"]["information-physics"]["command"]
    assert Path(ip_cmd) == fake_scripts / f"information-physics-mcp{suffix}"


def test_setup_agents_dry_run_and_project_install(tmp_path: Path):
    proj = tmp_path / "my-workspace"
    proj.mkdir()

    dry = setup_agents(project_dir=proj, mode="uvx", dry_run=True)
    assert dry["ok"] is True
    assert dry["total_mcp_tools"] == 62
    assert not (proj / ".vscode" / "mcp.json").exists()
    assert not (proj / ".agents" / "skills" / "exergy-lab" / "SKILL.md").exists()

    live = setup_agents(project_dir=proj, mode="uvx", dry_run=False)
    assert live["ok"] is True
    assert (proj / ".vscode" / "mcp.json").exists()
    assert (proj / ".cursor" / "mcp.json").exists()
    assert (proj / ".mcp.json").exists()
    assert (proj / ".agents" / "skills" / "exergy-lab" / "SKILL.md").exists()
    vscode_cfg = json.loads((proj / ".vscode" / "mcp.json").read_text(encoding="utf-8"))
    assert len(vscode_cfg["servers"]) == 5


def test_setup_agents_user_home_detection(tmp_path: Path):
    fake_home = tmp_path / "home"
    (fake_home / ".cursor").mkdir(parents=True)
    (fake_home / ".claude").mkdir(parents=True)
    res = setup_agents(home=fake_home, mode="uvx")
    clients = {c["client"] for c in res["clients"]}
    assert {"cursor", "claude-code"} <= clients
    assert (fake_home / ".cursor" / "mcp.json").exists()
    assert (fake_home / ".claude.json").exists()
    assert (fake_home / ".agents" / "skills" / "exergy-lab" / "SKILL.md").exists()
    assert (fake_home / ".claude" / "skills" / "exergy-lab" / "SKILL.md").exists()


def test_cli_version_setup_skill_mcp_config_and_demo_prompt(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    assert cli_main(["version", "--json"]) == 0
    ver_out = json.loads(capsys.readouterr().out)
    assert ver_out["exergy_lab"] == __version__
    assert ver_out["domain_mcp_tools"] == 60
    assert ver_out["router_mcp_tools"] == 2
    assert ver_out["total_mcp_tools"] == 62
    assert ver_out["web_standard"] == EXERGY_FACTOR_URL
    assert len(ver_out["layers"]) == 5

    assert cli_main(["version"]) == 0
    plain = capsys.readouterr().out
    assert "exergy-lab" in plain
    assert "60 domain + 2 router = 62 MCP tools" in plain

    proj = tmp_path / "cli-proj"
    proj.mkdir()
    assert (
        cli_main(
            ["setup", "--project", str(proj), "--mode", "uvx", "--skip-db", "--json"]
        )
        == 0
    )
    st_out = json.loads(capsys.readouterr().out)
    assert st_out["ok"] is True
    assert st_out["total_mcp_tools"] == 62
    assert (proj / ".agents" / "skills" / "exergy-lab" / "SKILL.md").exists()

    assert cli_main(["skill"]) == 0
    assert "Exergy Lab Agent Skill" in capsys.readouterr().out

    assert cli_main(["mcp-config", "--format", "claude", "--mode", "uvx"]) == 0
    mc_out = json.loads(capsys.readouterr().out)
    assert len(mc_out["mcpServers"]) == 5

    out_file = tmp_path / "mcp.json"
    assert (
        cli_main(
            [
                "mcp-config",
                "--format",
                "vscode",
                "--mode",
                "local",
                "--portable",
                "--write",
                str(out_file),
            ]
        )
        == 0
    )
    written = json.loads(out_file.read_text(encoding="utf-8"))
    assert len(written["servers"]) == 5

    assert cli_main(["demo-prompt"]) == 0
    demo = capsys.readouterr().out
    assert "exergy-ledger" in demo
    assert "evaluate_case" in demo

    # Bare invocation with flags (no subcommand) defaults to setup (enables `uvx exergy-lab`)
    proj2 = tmp_path / "bare-proj"
    proj2.mkdir()
    assert (
        cli_main(["--project", str(proj2), "--mode", "uvx", "--dry-run", "--json"]) == 0
    )
    bare_out = json.loads(capsys.readouterr().out)
    assert bare_out["ok"] is True
    assert bare_out["dry_run"] is True
    assert bare_out["total_mcp_tools"] == 62


def test_cli_doctor_and_download_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    versions = installed_versions()
    assert versions["exergy-lab"] == __version__
    assert set(versions.keys()) == {
        "exergy-lab",
        "quantity-and-quality",
        "exergy-ledger",
        "exergy-imperative",
        "information-physics",
    }

    rc = cli_main(["doctor", "--json"])
    doc_out = json.loads(capsys.readouterr().out)
    assert len(doc_out["packages"]) == 5
    assert doc_out["total_mcp_tools"] == 62
    assert isinstance(rc, int)


def test_cli_setup_prewarms_ledger_before_writing_configs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    from exergy_lab import setup_cli as cli_mod

    events: list[str] = []
    fake_db = tmp_path / "exergy_ledger.sqlite"
    fake_db.write_bytes(b"sqlite")

    def fake_prewarm() -> dict[str, object]:
        events.append("prewarm")
        return {"ok": True, "path": str(fake_db), "bytes": 6}

    orig_setup = cli_mod.setup_agents

    def tracked_setup(**kwargs):
        events.append("setup_agents")
        return orig_setup(**kwargs)

    monkeypatch.setattr(cli_mod, "_prewarm_ledger_db", fake_prewarm)
    monkeypatch.setattr(cli_mod, "setup_agents", tracked_setup)

    proj = tmp_path / "proj"
    proj.mkdir()
    assert cli_main(["setup", "--project", str(proj), "--mode", "uvx", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert events == ["prewarm", "setup_agents"]
    assert out["ledger_db"] == {"ok": True, "path": str(fake_db), "bytes": 6}

    # --skip-db skips prewarm cleanly
    events.clear()
    assert (
        cli_main(
            ["setup", "--project", str(proj), "--mode", "uvx", "--skip-db", "--json"]
        )
        == 0
    )
    out_skip = json.loads(capsys.readouterr().out)
    assert events == ["setup_agents"]
    assert "ledger_db" not in out_skip

    # Offline/error prewarm degrades gracefully without failing setup
    def failing_prewarm() -> dict[str, object]:
        return {"ok": False, "skipped": True, "error": "offline"}

    monkeypatch.setattr(cli_mod, "_prewarm_ledger_db", failing_prewarm)
    assert cli_main(["setup", "--project", str(proj), "--mode", "uvx"]) == 0
    plain = capsys.readouterr().out
    assert "SQLite pre-warm skipped (offline)" in plain


def test_uvx_mode_resolves_absolute_uvx_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from exergy_lab import adapters

    fake_uvx = tmp_path / "opt" / "homebrew" / "bin" / "uvx"
    fake_uvx.parent.mkdir(parents=True)
    fake_uvx.write_text("", encoding="utf-8")
    monkeypatch.setattr(
        adapters, "resolve_uvx_executable", lambda home=None: str(fake_uvx)
    )

    target = tmp_path / "claude_desktop_config.json"
    merge_mcp_config_file(target, config_format="claude", mode="uvx")
    cfg = json.loads(target.read_text(encoding="utf-8"))
    for entry in cfg["mcpServers"].values():
        assert entry["command"] == str(fake_uvx)
        assert entry["args"][:3] == ["--python", UV_PYTHON, "--from"]


def test_codex_toml_merge_is_non_destructive_and_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    import tomllib

    from exergy_lab import adapters

    monkeypatch.setattr(
        adapters, "resolve_uvx_executable", lambda home=None: "/abs/bin/uvx"
    )
    cfg_path = tmp_path / ".codex" / "config.toml"
    cfg_path.parent.mkdir(parents=True)
    cfg_path.write_text(
        'model = "gpt-5"\n\n'
        "# Keep user comments and unrelated MCP servers\n"
        "[mcp_servers.my_other_tool]\n"
        'command = "npx"\n'
        'args = ["-y", "other-mcp"]\n\n'
        '[mcp_servers."exergy-ledger"]\n'
        'command = "old-uvx"\n'
        'args = ["stale"]\n'
        "enabled = false\n"
        '[mcp_servers."exergy-ledger".env]\n'
        'KEEP_ME = "yes"\n',
        encoding="utf-8",
    )

    res = merge_mcp_config_file(cfg_path, config_format="codex", mode="uvx")
    assert res["existed"] is True
    assert res["format"] == "codex"
    assert res["total_servers_in_file"] == 6

    raw = cfg_path.read_text(encoding="utf-8")
    assert "# Keep user comments and unrelated MCP servers" in raw
    parsed = tomllib.loads(raw)
    assert parsed["model"] == "gpt-5"
    assert parsed["mcp_servers"]["my_other_tool"]["command"] == "npx"
    assert "exergy-ledger" in res["conflicts"]
    assert parsed["mcp_servers"]["exergy-ledger"] == {
        "command": "old-uvx",
        "args": ["stale"],
        "enabled": False,
        "env": {"KEEP_ME": "yes"},
    }
    assert set(parsed["mcp_servers"].keys()) == {
        "my_other_tool",
        "quantity-and-quality",
        "exergy-ledger",
        "exergy-imperative",
        "information-physics",
        "exergy-lab-router",
    }

    # Re-running merge is idempotent
    res2 = merge_mcp_config_file(cfg_path, config_format="codex", mode="uvx")
    assert res2["total_servers_in_file"] == 6
    assert res2["servers_written"] == []
    assert cfg_path.read_text(encoding="utf-8") == raw


def test_opencode_and_multi_harness_detection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from exergy_lab import adapters

    monkeypatch.setattr(
        adapters, "resolve_uvx_executable", lambda home=None: "/abs/bin/uvx"
    )
    fake_home = tmp_path / "home"
    (fake_home / ".codex").mkdir(parents=True)
    (fake_home / ".opencode").mkdir(parents=True)
    (fake_home / ".gemini").mkdir(parents=True)
    (fake_home / ".pi").mkdir(parents=True)

    # Seed existing opencode.json to confirm non-destructive merge
    (fake_home / ".opencode" / "opencode.json").write_text(
        json.dumps(
            {
                "theme": "dark",
                "mcp": {"existing": {"type": "local", "command": ["echo"]}},
            }
        ),
        encoding="utf-8",
    )

    res = setup_agents(home=fake_home, mode="uvx")
    clients = {c["client"] for c in res["clients"]}
    assert {"codex", "opencode", "gemini-cli"} <= clients
    assert "pi" in res["detected_other_harnesses"]

    oc = json.loads(
        (fake_home / ".opencode" / "opencode.json").read_text(encoding="utf-8")
    )
    assert oc["theme"] == "dark"
    assert "existing" in oc["mcp"]
    assert oc["mcp"]["exergy-imperative"] == {
        "type": "local",
        "command": [
            "/abs/bin/uvx",
            "--python",
            UV_PYTHON,
            "--from",
            "exergy-imperative==0.12.1",
            "exergy-mcp",
        ],
        "enabled": True,
    }
    gemini = json.loads(
        (fake_home / ".gemini" / "settings.json").read_text(encoding="utf-8")
    )
    assert len(gemini["mcpServers"]) == 5
    assert (fake_home / ".codex" / "skills" / "exergy-lab" / "SKILL.md").exists()


def test_cli_mcp_config_codex_opencode_and_python_m(capsys: pytest.CaptureFixture[str]):
    import subprocess
    import sys

    assert cli_main(["mcp-config", "--format", "opencode", "--mode", "uvx"]) == 0
    oc = json.loads(capsys.readouterr().out)
    assert set(oc.keys()) == {"mcp"}
    assert len(oc["mcp"]) == 5

    assert cli_main(["mcp-config", "--format", "codex", "--mode", "uvx"]) == 0
    import tomllib

    parsed = tomllib.loads(capsys.readouterr().out)
    assert len(parsed["mcp_servers"]) == 5

    proc = subprocess.run(
        [sys.executable, "-m", "exergy_lab", "version", "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(proc.stdout)["exergy_lab"] == __version__
