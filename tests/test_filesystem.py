from echo_mcp.tools import filesystem


def test_delete_file_is_gated_and_respects_workspace(tmp_path, monkeypatch):
    f = tmp_path / "a.txt"
    f.write_text("hi", encoding="utf-8")

    monkeypatch.delenv("ECHO_MCP_ALLOW_UNSAFE", raising=False)
    assert filesystem.delete_file(str(f)).startswith("Blocked:")
    assert f.exists()

    monkeypatch.setenv("ECHO_MCP_ALLOW_UNSAFE", "1")
    monkeypatch.setenv("ECHO_MCP_WORKSPACE", str(tmp_path))
    assert filesystem.delete_file(str(f)) == "Deleted"
    assert not f.exists()


def test_download_file_rejects_http_error_without_writing_file(tmp_path, monkeypatch):
    out = tmp_path / "out.bin"
    monkeypatch.setenv("ECHO_MCP_WORKSPACE", str(tmp_path))
    monkeypatch.setattr(
        "echo_mcp.safety.socket.getaddrinfo",
        lambda *a, **kw: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )

    class FakeResp:
        status_code = 404

        def raise_for_status(self):
            raise RuntimeError("404 Not Found")

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(filesystem.requests, "get", lambda *a, **kw: FakeResp())
    res = filesystem.download_file("https://example.com/missing.bin", str(out))
    assert res.startswith("Err:")
    assert not out.exists()


def test_download_file_blocks_redirect_ssrf(tmp_path, monkeypatch):
    out = tmp_path / "ssrf.bin"
    monkeypatch.setenv("ECHO_MCP_WORKSPACE", str(tmp_path))
    monkeypatch.delenv("ECHO_MCP_ALLOW_UNSAFE", raising=False)
    monkeypatch.setattr(
        "echo_mcp.safety.socket.getaddrinfo",
        lambda host, port, *a, **kw: [(2, 1, 6, "", ("93.184.216.34" if host == "example.com" else "127.0.0.1", 0))],
    )

    seen_urls = []

    class RedirectResp:
        status_code = 302
        is_redirect = True
        headers = {"Location": "http://127.0.0.1:8080/secret"}

        def raise_for_status(self):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_get(url, stream=True, timeout=30, allow_redirects=True):
        seen_urls.append((url, allow_redirects))
        return RedirectResp()

    monkeypatch.setattr(filesystem.requests, "get", fake_get)
    res = filesystem.download_file("https://example.com/redir", str(out))
    assert res.startswith("Err:")
    assert not out.exists()
    assert seen_urls == [("https://example.com/redir", False)]


def test_filesystem_tools_block_workspace_escape(tmp_path, monkeypatch):
    ws = tmp_path / "ws"
    ws.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("top-secret", encoding="utf-8")
    monkeypatch.setenv("ECHO_MCP_WORKSPACE", str(ws))

    assert filesystem.read_file_content(str(outside)).startswith("Err:")
    assert filesystem.write_to_file(str(outside), "x").startswith("Err:")
    assert filesystem.list_directory(str(tmp_path)).startswith("Err:")
