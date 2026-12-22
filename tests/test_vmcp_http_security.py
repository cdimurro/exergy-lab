"""Security regression tests for vMCP HTTP transport."""

from __future__ import annotations

import threading
import urllib.error
import urllib.request

import pytest

from exergy_lab.vmcp.http_transport import create_vmcp_http_server, serve_vmcp_http
from exergy_lab.vmcp.profiles import get_vmcp_profile
from exergy_lab.vmcp.server import VmcpServer


def _make_server():
    return VmcpServer(get_vmcp_profile("router"))


def test_refuses_non_loopback_without_auth_token():
    vmcp = _make_server()
    with pytest.raises(ValueError, match="without auth_token"):
        create_vmcp_http_server(vmcp, host="0.0.0.0", port=0, auth_token=None)
    with pytest.raises(ValueError, match="without --auth-token"):
        serve_vmcp_http(vmcp, host="0.0.0.0", port=0, auth_token=None)


def test_blocks_cross_origin_and_omits_wildcard_cors():
    vmcp = _make_server()
    httpd = create_vmcp_http_server(
        vmcp, host="127.0.0.1", port=0, auth_token="secret-tok"
    )
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/health")
        with urllib.request.urlopen(req, timeout=5) as resp:
            assert resp.status == 200
            assert resp.headers.get("Access-Control-Allow-Origin") is None
            assert resp.headers.get("X-Content-Type-Options") == "nosniff"

        bad_origin = urllib.request.Request(
            f"http://127.0.0.1:{port}/health",
            headers={"Origin": "https://evil.example"},
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(bad_origin, timeout=5)
        assert exc.value.code == 403

        bad_host = urllib.request.Request(
            f"http://127.0.0.1:{port}/health",
            headers={"Host": "evil.example"},
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(bad_host, timeout=5)
        assert exc.value.code == 403
    finally:
        httpd.shutdown()
        httpd.server_close()
