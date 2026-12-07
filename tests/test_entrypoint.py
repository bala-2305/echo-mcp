import importlib
import tomllib
from pathlib import Path


def test_package_version_and_server_name():
    import echo_mcp
    from echo_mcp.server import mcp_server

    assert echo_mcp.__version__ == "0.2.1"
    assert mcp_server.name == "EchoMCP"


def test_pyproject_metadata_and_cleanup():
    root = Path(__file__).resolve().parents[1]
    assert not (root / "config.py").exists()
    assert not (root / "claude_desktop_config.json").exists()
    assert not (root / "test_config.json").exists()

    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    deps = data["project"]["dependencies"]
    assert data["project"]["version"] == "0.2.1"
    assert any(d == "mcp" or d.startswith("mcp>") for d in deps)
    assert "mcp[cli]" not in deps
    assert "uv" not in deps
    assert "beautifulsoup4" not in deps
    assert "Operating System :: OS Independent" not in data["project"]["classifiers"]
    assert "pytest" in " ".join(data["project"]["optional-dependencies"]["dev"])


def test_main_module_imports_cleanly():
    mod = importlib.import_module("echo_mcp.__main__")
    assert hasattr(mod, "main")
