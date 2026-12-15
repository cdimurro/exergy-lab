"""Tests for strict doctor with local JSON-RPC processes and pinned SQLite checks."""

from __future__ import annotations

import hashlib
import sqlite3
import sys
import textwrap
from contextlib import closing

import pytest

from exergy_lab import PYTHON_LAYERS, _ledger_asset, doctor
from exergy_lab.cli import main

FAKE_SERVER = """
    import json, sys, time

    test, name, version, count = sys.argv[1:]
    for line in sys.stdin:
        request = json.loads(line)
        method = request["method"]
        if test == "stall":
            time.sleep(30)
        if test == "startup_failure":
            sys.exit(7)
        if "id" not in request:
            continue
        if method == "initialize":
            body = {"serverInfo": {"name": name, "version": version},
                    "protocolVersion": "2024-11-05", "capabilities": {"tools": {}}}
            if test == "wrong_version":
                body["serverInfo"]["version"] = "1.0.0"
        elif method == "ping":
            body = {}
        elif method == "tools/list":
            body = {"tools": [{"name": str(i), "inputSchema": {}} for i in range(int(count))]}
        response = {"jsonrpc": "2.0", "id": request["id"], "result": body}
        if test == "malformed":
            response["id"] = "wrong ID"
        print(json.dumps(response), flush=True)
    if test == "shutdown_failure":
        sys.exit(9)
"""


@pytest.mark.parametrize(
    ("case", "count", "error"),
    [
        ("ok", "10", None),
        ("ok", "9", "Expected 10 unique tools"),
        ("stall", "10", "timed out"),
        ("malformed", "10", "Unexpected JSON-RPC response ID"),
        ("wrong_version", "10", "Unexpected MCP serverInfo.version"),
        ("startup_failure", "10", "Command closed stdout"),
        ("shutdown_failure", "10", "exit: 9"),
    ],
)
def test_doctor_uses_real_protocol_child(tmp_path, monkeypatch, case, count, error):
    script = tmp_path / "fake_mcp.py"
    script.write_text(textwrap.dedent(FAKE_SERVER))
    layer = PYTHON_LAYERS[-1]
    monkeypatch.setattr(doctor, "runtime_version", lambda *args: layer.version)
    report = doctor._protocol_probe(
        layer,
        [sys.executable, str(script), case, layer.server_name, layer.version, count],
        "local",
        1 if case == "stall" else 5,
        None,
    )
    assert report["ok"] == (error is None)
    if error:
        assert error in report["error"]
    else:
        assert report["protocol_version"] == "2024-11-05"
        assert report["observed_tools"] == 10


def test_runtime_version_mismatch_is_not_hidden_by_protocol(tmp_path, monkeypatch):
    layer = PYTHON_LAYERS[-1]
    monkeypatch.setattr(doctor, "runtime_version", lambda *args: "0.2.1")
    report = doctor._protocol_probe(
        layer, [str(tmp_path / "missing")], "local", 3, None
    )
    assert report["ok"] is False
    assert "Expected information-physics==0.2.3rc2; got 0.2.1" in report["error"]


def test_sqlite_checksum_verification_and_missing_state(tmp_path, monkeypatch):
    db = tmp_path / "ledger.sqlite"
    missing = _ledger_asset.verify_ledger(db, strict=True)
    assert missing["missing"] and not db.exists()
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("CREATE TABLE records (record_id TEXT)")
        conn.execute("INSERT INTO records VALUES ('record-1')")
        conn.commit()
    original = db.read_bytes()
    monkeypatch.setattr(_ledger_asset, "LEDGER_BYTES", len(original))
    monkeypatch.setattr(_ledger_asset, "LEDGER_RECORDS", 1)
    monkeypatch.setattr(
        _ledger_asset, "LEDGER_SHA256", hashlib.sha256(original).hexdigest()
    )
    assert _ledger_asset.verify_ledger(db, strict=True)["verified"] is True
    db.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
    invalid = _ledger_asset.verify_ledger(db, strict=True)
    assert invalid["verified"] is False
    assert "SHA-256 disagrees" in invalid["error"]


def test_strict_doctor_reports_corrupt_official_cache(tmp_path, monkeypatch, capsys):
    import json

    from exergy_ledger.db_cache import cached_db_path

    monkeypatch.setenv("EXERGY_LEDGER_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("EXERGY_LEDGER_AUTO_DOWNLOAD", "0")
    monkeypatch.delenv("EXERGY_LEDGER_DB", raising=False)
    db = cached_db_path("v0.4.3")
    db.parent.mkdir()
    content = b"corrupt official cache"
    db.write_bytes(content)
    monkeypatch.setattr(
        doctor,
        "resolve_server_commands",
        lambda mode: {
            layer.mcp_server_key: ("launcher", []) for layer in PYTHON_LAYERS
        },
    )
    monkeypatch.setattr(doctor, "_protocol_probe", lambda *args: {"ok": True})
    assert main(["doctor", "--strict", "--mode", "local", "--json"]) == 1
    out = capsys.readouterr()
    report = json.loads(out.out)
    assert not out.err
    assert report["status"] == "broken"
    assert report["ok"] is report["ready"] is report["ledger_db"]["verified"] is False
    assert "SHA-256 mismatch" in report["ledger_db"]["error"]
    assert "download-db --force" in report["ledger_db"]["error"]
    assert db.read_bytes() == content


@pytest.mark.parametrize(
    ("ledger", "probe_ok", "status", "exit_code"),
    [
        (
            {"verified": True, "available": True, "records": 1, "path": "db"},
            True,
            "ready",
            0,
        ),
        (
            {
                "verified": False,
                "available": False,
                "missing": True,
                "error": "missing",
            },
            True,
            "degraded",
            2,
        ),
        (
            {"verified": False, "available": False, "error": "corrupt"},
            True,
            "broken",
            1,
        ),
        (
            {"verified": True, "available": True, "records": 1, "path": "db"},
            False,
            "broken",
            1,
        ),
    ],
)
def test_strict_status_and_exit_codes(
    monkeypatch, capsys, ledger, probe_ok, status, exit_code
):
    import json

    monkeypatch.setattr(doctor, "locate_ledger", lambda: None)
    monkeypatch.setattr(doctor, "verify_ledger", lambda *args, **kwargs: ledger)
    monkeypatch.setattr(
        doctor,
        "resolve_server_commands",
        lambda mode: {
            layer.mcp_server_key: ("launcher", []) for layer in PYTHON_LAYERS
        },
    )
    monkeypatch.setattr(doctor, "_protocol_probe", lambda *args: {"ok": probe_ok})
    assert main(["doctor", "--strict", "--mode", "uvx", "--json"]) == exit_code
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == status
    assert payload["ready"] == (status == "ready")
