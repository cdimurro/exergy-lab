"""An earlier release's recorded launcher is ours to upgrade; a foreign one is not."""

from __future__ import annotations

import json

import pytest

from exergy_lab import adapters, build_mcp_config
from exergy_lab._config_edit import _JsonDocument, is_cache_path


@pytest.fixture
def durable_uvx(tmp_path, monkeypatch):
    path = tmp_path / "stable bin" / "uvx"
    path.parent.mkdir()
    path.touch()
    monkeypatch.setattr(adapters, "resolve_uvx_executable", lambda home=None: str(path))
    return path


PREVIOUS_RELEASE = [
    {
        "command": "uvx",
        "args": ["--from", "quantity-and-quality==0.14.1", "quantity-quality-mcp"],
    },
    {
        "command": "C:/Users/x/uv/cache/archive-v0/abc/Scripts/uvx.exe",
        "args": [
            "--python",
            "3.11",
            "--from",
            "quantity-and-quality==0.14.1",
            "quantity-quality-mcp",
        ],
    },
    {
        "command": "C:/Users/x/uv/cache/archive-v0/abc/Scripts/quantity-quality-mcp.exe",
        "args": ["--stale"],
    },
]


@pytest.mark.parametrize("entry", PREVIOUS_RELEASE)
def test_previous_release_launcher_is_upgraded(tmp_path, durable_uvx, entry):
    target = tmp_path / "mcp.json"
    target.write_text(
        json.dumps({"mcpServers": {"quantity-and-quality": entry}}), encoding="utf-8"
    )
    report = adapters.merge_mcp_config_file(target, config_format="claude", mode="uvx")
    updated = _JsonDocument(target.read_text(encoding="utf-8"), jsonc=False).root.value[
        "mcpServers"
    ]["quantity-and-quality"]
    assert updated["command"] == str(durable_uvx)
    assert (
        updated["args"]
        == build_mcp_config(client="raw")["quantity-and-quality"]["args"]
    )
    assert "quantity-and-quality" in report["servers_written"]
    assert "quantity-and-quality" not in report["conflicts"]


@pytest.mark.parametrize(
    "entry",
    [
        {
            "command": "uvx",
            "args": ["--from", "some-other-package==1.0", "quantity-quality-mcp"],
        },
        {
            "command": "uvx",
            "args": [
                "--from",
                "quantity-and-quality==0.14.1",
                "quantity-quality-mcp",
                "--with",
                "coolprop",
            ],
        },
        {"command": "/opt/tools/quantity-quality-mcp", "args": ["--port", "1"]},
    ],
)
def test_foreign_launcher_is_reported_not_rewritten(tmp_path, durable_uvx, entry):
    target = tmp_path / "mcp.json"
    target.write_text(
        json.dumps({"mcpServers": {"quantity-and-quality": entry}}), encoding="utf-8"
    )
    report = adapters.merge_mcp_config_file(target, config_format="claude", mode="uvx")
    unchanged = _JsonDocument(
        target.read_text(encoding="utf-8"), jsonc=False
    ).root.value["mcpServers"]["quantity-and-quality"]
    assert unchanged == entry
    assert report["conflicts"]["quantity-and-quality"]


def test_cache_buckets_are_detected():
    assert is_cache_path("C:/Users/x/AppData/Local/uv/cache/archive-v0/abc/bin")
    assert is_cache_path("/Users/x/.cache/uv/environments-v2/hash")
    assert is_cache_path("/Users/x/Library/Caches/uv/builds-v0.1/x")
    assert not is_cache_path("C:/Users/x/.local/bin/uvx")
    assert not is_cache_path("/usr/local/bin/quantity-quality-mcp")
