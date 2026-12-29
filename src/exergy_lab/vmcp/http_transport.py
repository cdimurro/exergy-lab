"""Zero-dependency stdlib Streamable HTTP MCP transport for Exergy Lab vMCP."""

from __future__ import annotations

import hmac
import json
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from ..release import __version__

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
_MAX_BODY_BYTES = 4 * 1024 * 1024
_READ_TIMEOUT_SECONDS = 15.0


def _is_loopback_origin(origin: str) -> bool:
    from urllib.parse import urlparse

    parsed = urlparse(origin)
    return (
        parsed.scheme in {"http", "https"}
        and (parsed.hostname or "").lower() in _LOOPBACK_HOSTS
    )


def create_vmcp_http_server(
    vmcp_server: Any,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    auth_token: str | None = None,
    allowed_origins: tuple[str, ...] = (),
) -> ThreadingHTTPServer:
    """Create a ThreadingHTTPServer exposing ``POST /mcp`` and ``GET /health``."""
    is_loopback = host in _LOOPBACK_HOSTS
    if not is_loopback and not auth_token:
        raise ValueError(
            f"Refusing to bind vMCP HTTP server to non-loopback host {host!r} without auth_token."
        )

    allowed_origin_set = frozenset(o.rstrip("/") for o in allowed_origins if o.strip())

    class _VmcpHttpHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = _READ_TIMEOUT_SECONDS

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Keep stdout/stderr clean unless errors occur.
            return

        def _cors_origin(self) -> str | None:
            origin = (self.headers.get("Origin") or "").strip().rstrip("/")
            if not origin:
                return None
            if origin in allowed_origin_set:
                return origin
            return None

        def _valid_host_and_origin(self) -> bool:
            if is_loopback:
                host_hdr = (self.headers.get("Host") or "").strip().lower()
                bare_host = (
                    host_hdr.rsplit(":", 1)[0]
                    if not host_hdr.startswith("[")
                    else host_hdr.split("]", 1)[0] + "]"
                )
                if host_hdr and bare_host not in {
                    "127.0.0.1",
                    "localhost",
                    "[::1]",
                    "::1",
                }:
                    return False
                origin = (self.headers.get("Origin") or "").strip()
                if (
                    origin
                    and origin.rstrip("/") not in allowed_origin_set
                    and not _is_loopback_origin(origin)
                ):
                    return False
            else:
                origin = (self.headers.get("Origin") or "").strip()
                if origin and origin.rstrip("/") not in allowed_origin_set:
                    return False
            return True

        def _send_cors_headers(self) -> None:
            cors_origin = self._cors_origin()
            if cors_origin:
                self.send_header("Access-Control-Allow-Origin", cors_origin)
                self.send_header("Vary", "Origin")
                self.send_header(
                    "Access-Control-Allow-Headers",
                    "Content-Type, Authorization, Mcp-Session-Id",
                )
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

        def _send_json(self, status: int, payload: Any) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self) -> bool:
            if not auth_token:
                return True
            hdr = self.headers.get("Authorization", "")
            if not hdr.startswith("Bearer "):
                return False
            return hmac.compare_digest(hdr[7:].strip(), auth_token)

        def do_OPTIONS(self) -> None:  # noqa: N802
            if not self._valid_host_and_origin():
                self.send_response(HTTPStatus.FORBIDDEN)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(HTTPStatus.NO_CONTENT)
            self._send_cors_headers()
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            if not self._valid_host_and_origin():
                self._send_json(
                    HTTPStatus.FORBIDDEN,
                    {"ok": False, "error": "Forbidden Host or Origin"},
                )
                return
            if self.path.split("?", 1)[0] == "/health":
                budget = vmcp_server.context_budget()
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "service": f"Exergy Lab vMCP ({vmcp_server.profile.name})",
                        "version": __version__,
                        "transport": "streamable-http",
                        "profile": vmcp_server.profile.name,
                        "tool_count": budget["tool_count"],
                        "estimated_tokens": budget["estimated_tokens"],
                    },
                )
                return
            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"ok": False, "error": "Use POST /mcp or GET /health"},
            )

        def do_POST(self) -> None:  # noqa: N802
            if not self._valid_host_and_origin():
                self._send_json(
                    HTTPStatus.FORBIDDEN,
                    {"ok": False, "error": "Forbidden Host or Origin"},
                )
                return
            if self.path.split("?", 1)[0] != "/mcp":
                self._send_json(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "error": "Unknown path; use POST /mcp"},
                )
                return
            if not self._authorized():
                self._send_json(
                    HTTPStatus.UNAUTHORIZED,
                    {"ok": False, "error": "Invalid or missing Bearer token"},
                )
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            if length <= 0 or length > _MAX_BODY_BYTES:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "Invalid Content-Length"},
                )
                return
            raw = self.rfile.read(length)
            try:
                msg = json.loads(raw.decode("utf-8"))
            except Exception as exc:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32700, "message": f"Parse error: {exc}"},
                    },
                )
                return
            if isinstance(msg, list):
                replies = [
                    r
                    for m in msg
                    if isinstance(m, dict)
                    and (r := vmcp_server.handle_message(m)) is not None
                ]
                self._send_json(HTTPStatus.OK, replies)
                return
            if not isinstance(msg, dict):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32600, "message": "Invalid Request"},
                    },
                )
                return
            response = vmcp_server.handle_message(msg)
            if response is None:
                self.send_response(HTTPStatus.ACCEPTED)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._send_json(HTTPStatus.OK, response)

    return ThreadingHTTPServer((host, port), _VmcpHttpHandler)


def serve_vmcp_http(
    vmcp_server: Any,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    auth_token: str | None = None,
    allowed_origins: tuple[str, ...] = (),
) -> int:
    """Run the Streamable HTTP vMCP server until interrupted."""
    if host not in _LOOPBACK_HOSTS and not auth_token:
        raise ValueError(
            f"Refusing to bind vMCP HTTP server to non-loopback host {host!r} without --auth-token."
        )
    httpd = create_vmcp_http_server(
        vmcp_server,
        host=host,
        port=port,
        auth_token=auth_token,
        allowed_origins=allowed_origins,
    )
    actual_port = httpd.server_address[1]
    print(
        f"Exergy Lab vMCP ({vmcp_server.profile.name}) Streamable HTTP listening on "
        f"http://{host}:{actual_port}/mcp (health: /health)",
        file=sys.stderr,
    )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        if hasattr(vmcp_server, "close"):
            vmcp_server.close()
    return 0
