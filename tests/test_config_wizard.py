import json
import pytest
from echo_mcp import config


def test_load_json_supports_jsonc_preserves_urls_and_rejects_corrupt_json(tmp_path):
    jsonc = tmp_path / "mcp.json"
    jsonc.write_text(
        '{\n  // comment\n  "servers": {"other": {"url": "https://example.com"}},\n}\n',
        encoding="utf-8",
    )
    assert config.load_json(jsonc) == {"servers": {"other": {"url": "https://example.com"}}}

    bad = tmp_path / "broken.json"
    bad.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError):
        config.load_json(bad)


def test_update_mcp_file_vscode_uses_only_servers_and_creates_backup(tmp_path):
    vscode_cfg = tmp_path / "Code" / "User" / "mcp.json"
    vscode_cfg.parent.mkdir(parents=True)
    vscode_cfg.write_text('{"servers": {"existing": {"command": "node"}}}', encoding="utf-8")

    config.update_mcp_file(vscode_cfg, local=True)
    data = json.loads(vscode_cfg.read_text(encoding="utf-8"))

    assert "servers" in data and "EchoMCP" in data["servers"]
    assert "existing" in data["servers"]
    assert "mcpServers" not in data
    assert (tmp_path / "Code" / "User" / "mcp.json.bak").exists()


def test_update_mcp_file_refuses_to_wipe_corrupt_config(tmp_path):
    bad = tmp_path / "mcp_config.json"
    bad.write_text("{corrupt", encoding="utf-8")

    ok = config.update_mcp_file(bad, local=True)
    assert ok is False
    assert bad.read_text(encoding="utf-8") == "{corrupt"


def test_ensure_uvx_does_not_auto_install_without_flag(monkeypatch):
    monkeypatch.setattr(config, "find_uvx", lambda: None)
    called = {"install": False}
    monkeypatch.setattr(config, "install_uv", lambda: called.__setitem__("install", True) or True)

    assert config.ensure_uvx(allow_install=False) is None
    assert called["install"] is False
