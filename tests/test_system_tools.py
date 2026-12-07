import builtins
import importlib
import socket
import sys
from types import SimpleNamespace


def test_get_process_stats_handles_none_names_and_nonzero_cpu(monkeypatch):
    from echo_mcp.tools import system

    class FakeProc:
        def __init__(self, name, mem):
            self.info = {"name": name, "memory_percent": mem}

        def cpu_percent(self, interval=None):
            assert interval is not None
            return 12.5

    monkeypatch.setattr(
        system.psutil,
        "process_iter",
        lambda attrs=None: [FakeProc(None, 0.1), FakeProc("Code.exe", 4.2)],
    )
    out = system.get_process_stats("code.exe")
    assert out == "CPU:12.5% Mem:4.2%"


def test_unsafe_system_tools_blocked_by_default(monkeypatch):
    from echo_mcp.tools import system

    monkeypatch.delenv("ECHO_MCP_ALLOW_UNSAFE", raising=False)
    assert system.system_power("shutdown").startswith("Blocked:")
    assert system.kill_process("notepad.exe").startswith("Blocked:")
    assert system.launch_application("calc.exe").startswith("Blocked:")
    assert system.get_environment_variable("SECRET_KEY").startswith("Blocked:")


def test_ping_uses_platform_count_flag(monkeypatch):
    from echo_mcp.tools import system

    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(system.subprocess, "run", fake_run)
    monkeypatch.setattr(system.sys, "platform", "linux")
    assert system.ping("example.com") == "Up"
    assert seen["cmd"][:3] == ["ping", "-c", "1"]


def test_list_network_interfaces_uses_af_inet(monkeypatch):
    from echo_mcp.tools import system

    monkeypatch.setattr(
        system.psutil,
        "net_if_addrs",
        lambda: {"eth0": [SimpleNamespace(family=socket.AF_INET, address="192.168.1.10")]},
    )
    assert "eth0: 192.168.1.10" in system.list_network_interfaces()


def test_set_volume_reports_accurate_package_name_when_missing(monkeypatch):
    from echo_mcp.tools import system

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name in {"pyvolume", "pycaw", "pycaw.pycaw", "comtypes"}:
            raise ImportError(f"No module named '{name}'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    out = system.set_volume(50)
    assert "pyvolume" in out
    assert "volume-control" not in out


def test_system_module_imports_cleanly_on_non_windows(monkeypatch):
    from echo_mcp.tools import system

    monkeypatch.setattr(sys, "platform", "linux")
    reloaded = importlib.reload(system)
    assert reloaded.gw is None or hasattr(reloaded, "set_volume")
    monkeypatch.undo()
    importlib.reload(system)
