"""Local Virtual MCP (vMCP) server with JTBD profiles, virtual tools, and router gateway."""

from __future__ import annotations

from .audit import VmcpAuditLogger
from .http_transport import create_vmcp_http_server, serve_vmcp_http
from .preflight import preflight_validate_arguments
from .profiles import (
    VMCP_PROFILES,
    VirtualToolSpec,
    VmcpProfile,
    compact_tool_schema,
    compose_vmcp_profiles,
    get_vmcp_profile,
    list_vmcp_profiles,
    load_vmcp_manifest,
)
from .server import VmcpServer, create_vmcp_server, serve_vmcp_stdio

__all__ = [
    "VMCP_PROFILES",
    "VmcpAuditLogger",
    "VmcpProfile",
    "VirtualToolSpec",
    "VmcpServer",
    "compact_tool_schema",
    "compose_vmcp_profiles",
    "create_vmcp_http_server",
    "create_vmcp_server",
    "get_vmcp_profile",
    "list_vmcp_profiles",
    "load_vmcp_manifest",
    "preflight_validate_arguments",
    "serve_vmcp_http",
    "serve_vmcp_stdio",
]
