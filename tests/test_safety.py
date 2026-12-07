from pathlib import Path
import pytest
from echo_mcp import safety


def test_unsafe_gating_default_disabled_and_opt_in(monkeypatch):
    monkeypatch.delenv("ECHO_MCP_ALLOW_UNSAFE", raising=False)
    assert safety.is_unsafe_allowed() is False
    msg = safety.require_unsafe("system_power")
    assert msg is not None and "ECHO_MCP_ALLOW_UNSAFE=1" in msg

    monkeypatch.setenv("ECHO_MCP_ALLOW_UNSAFE", "1")
    assert safety.is_unsafe_allowed() is True
    assert safety.require_unsafe("system_power") is None


def test_workspace_path_blocks_traversal(tmp_path, monkeypatch):
    ws = tmp_path / "workspace"
    ws.mkdir()
    monkeypatch.setenv("ECHO_MCP_WORKSPACE", str(ws))

    inside = safety.resolve_workspace_path(str(ws / "notes.txt"))
    assert inside == (ws / "notes.txt").resolve()

    rel_inside = safety.resolve_workspace_path("sub/file.txt")
    assert rel_inside == (ws / "sub" / "file.txt").resolve()

    with pytest.raises(PermissionError):
        safety.resolve_workspace_path(str(ws / ".." / "outside.txt"))


def test_validate_download_url_blocks_schemes_and_private_ips(monkeypatch):
    monkeypatch.delenv("ECHO_MCP_ALLOW_UNSAFE", raising=False)

    with pytest.raises(ValueError):
        safety.validate_download_url("file:///C:/Windows/win.ini")

    with pytest.raises(ValueError):
        safety.validate_download_url("http://127.0.0.1:8080/secret")

    with pytest.raises(ValueError):
        safety.validate_download_url("http://169.254.169.254/latest/meta-data/")

    monkeypatch.setattr(
        "echo_mcp.safety.socket.getaddrinfo",
        lambda host, port, *a, **kw: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )
    safety.validate_download_url("https://example.com/file.txt")
