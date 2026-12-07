"""Safety gating, workspace path scoping, and SSRF validation helpers."""

from __future__ import annotations

import ipaddress
import os
import socket
from pathlib import Path
from urllib.parse import urlparse


def is_unsafe_allowed() -> bool:
    """Return True only when ECHO_MCP_ALLOW_UNSAFE is explicitly enabled."""
    return os.getenv("ECHO_MCP_ALLOW_UNSAFE", "").strip().lower() in {"1", "true", "yes"}


def require_unsafe(tool_name: str) -> str | None:
    """Return a block message if unsafe system tools are disabled, else None."""
    if is_unsafe_allowed():
        return None
    return f"Blocked: set ECHO_MCP_ALLOW_UNSAFE=1 to enable {tool_name}."


def resolve_workspace_path(path: str) -> Path:
    """Resolve a path and enforce ECHO_MCP_WORKSPACE containment if configured."""
    workspace = os.getenv("ECHO_MCP_WORKSPACE", "").strip()
    raw = Path(path).expanduser()
    if workspace:
        ws_root = Path(workspace).expanduser().resolve()
        candidate = (ws_root / raw).resolve() if not raw.is_absolute() else raw.resolve()
        if not candidate.is_relative_to(ws_root):
            raise PermissionError(
                f"Access denied: '{candidate}' is outside ECHO_MCP_WORKSPACE ('{ws_root}')."
            )
        return candidate
    return raw.resolve()


def validate_download_url(url: str) -> None:
    """Validate URL scheme and block private/loopback/link-local SSRF targets unless unsafe mode is enabled."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"Invalid or unsupported URL scheme: '{url}'. Only http/https are allowed.")

    if is_unsafe_allowed():
        return

    try:
        addr_info = socket.getaddrinfo(parsed.hostname, None)
    except socket.gaierror as exc:
        raise ValueError(f"Could not resolve hostname '{parsed.hostname}': {exc}") from exc

    for info in addr_info:
        ip_str = info[4][0].split("%")[0]
        ip = ipaddress.ip_address(ip_str)
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            raise ValueError(
                f"Blocked SSRF target IP '{ip}' for host '{parsed.hostname}'. "
                "Set ECHO_MCP_ALLOW_UNSAFE=1 to allow private/local downloads."
            )
