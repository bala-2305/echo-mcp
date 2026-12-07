"""Filesystem and safe file download tools."""

from __future__ import annotations

import os

import requests

from echo_mcp.safety import require_unsafe, resolve_workspace_path, validate_download_url
from echo_mcp.server import mcp_server


@mcp_server.tool()
def list_directory(path: str = ".") -> str:
    """List dir."""
    try:
        target = resolve_workspace_path(path)
        return "\n".join(os.listdir(target))
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def read_file_content(path: str) -> str:
    """Read file."""
    try:
        target = resolve_workspace_path(path)
        with open(target, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def write_to_file(path: str, content: str) -> str:
    """Write file."""
    try:
        target = resolve_workspace_path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            f.write(content)
        return "Saved"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def delete_file(path: str) -> str:
    """Delete file (requires ECHO_MCP_ALLOW_UNSAFE=1)."""
    if err := require_unsafe("delete_file"):
        return err
    try:
        target = resolve_workspace_path(path)
        os.remove(target)
        return "Deleted"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def create_directory(path: str) -> str:
    """Mkdir -p."""
    try:
        target = resolve_workspace_path(path)
        os.makedirs(target, exist_ok=True)
        return "Created"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def download_file(url: str, path: str) -> str:
    """Download HTTP/HTTPS URL to path with SSRF and HTTP status validation."""
    try:
        validate_download_url(url)
        dest = resolve_workspace_path(path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with requests.get(url, stream=True, timeout=30) as r:
            r.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in r.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
        return "OK"
    except Exception as e:
        return f"Err: {e}"
