"""Local Virtual MCP (vMCP) server with JTBD profiles, virtual tools, and router gateway."""

from __future__ import annotations

from .profiles import (
    VMCP_PROFILES,
    VirtualToolSpec,
    VmcpProfile,
    compact_tool_schema,
    get_vmcp_profile,
    list_vmcp_profiles,
    load_vmcp_manifest,
)
from .server import VmcpServer, create_vmcp_server, serve_vmcp_stdio

__all__ = [
    "VMCP_PROFILES",
    "VmcpProfile",
    "VirtualToolSpec",
    "VmcpServer",
    "compact_tool_schema",
    "create_vmcp_server",
    "get_vmcp_profile",
    "list_vmcp_profiles",
    "load_vmcp_manifest",
    "serve_vmcp_stdio",
]
