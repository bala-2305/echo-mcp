"""System health, process, window management, clipboard, network, and power tools."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import webbrowser

import psutil
import pyperclip

from echo_mcp.safety import require_unsafe
from echo_mcp.server import mcp_server

if sys.platform == "win32":
    try:
        import pygetwindow as gw
    except Exception:
        gw = None
else:
    gw = None


def _require_window_manager() -> str | None:
    if gw is None:
        return "Err: Window management is unavailable on this platform."
    return None


@mcp_server.tool()
def set_volume(level: int) -> str:
    """Set master volume 0-100."""
    try:
        level = max(0, min(100, int(level)))
        if sys.platform == "win32":
            try:
                from ctypes import POINTER, cast
                import comtypes
                from comtypes import CLSCTX_ALL
                from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

                comtypes.CoInitialize()
                try:
                    devices = AudioUtilities.GetSpeakers()
                    if hasattr(devices, "EndpointVolume"):
                        volume = devices.EndpointVolume
                    else:
                        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                        volume = cast(interface, POINTER(IAudioEndpointVolume))
                    volume.SetMasterVolumeLevelScalar(level / 100.0, None)
                    return "OK"
                finally:
                    try:
                        comtypes.CoUninitialize()
                    except Exception:
                        pass
            except ImportError:
                pass

        import pyvolume

        pyvolume.custom(percent=level)
        return "OK"
    except ImportError:
        return "Err: pyvolume package is not installed. Please install it using 'pip install pyvolume'"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def get_window_geometry(title: str) -> str:
    """Get {x,y,w,h} of window."""
    if err := _require_window_manager():
        return err
    try:
        wins = gw.getWindowsWithTitle(title)
        if wins:
            w = wins[0]
            return f"{w.left},{w.top},{w.width},{w.height}"
        return "None"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def close_all_windows_by_title(title: str) -> str:
    """Close windows by title."""
    if err := _require_window_manager():
        return err
    try:
        wins = gw.getWindowsWithTitle(title)
        for w in wins:
            w.close()
        return f"Closed {len(wins)}"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def system_power(action: str) -> str:
    """shutdown/reboot/logoff (requires ECHO_MCP_ALLOW_UNSAFE=1)."""
    if err := require_unsafe("system_power"):
        return err
    try:
        cmd_map = {
            "shutdown": ["shutdown", "/s", "/t", "1"],
            "reboot": ["shutdown", "/r", "/t", "1"],
            "logoff": ["shutdown", "/l"],
        }
        if action in cmd_map:
            subprocess.run(cmd_map[action], check=True)
            return "OK"
        return "Invalid action"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def ping(host: str) -> str:
    """Ping host."""
    try:
        count_flag = "-n" if sys.platform == "win32" else "-c"
        res = subprocess.run(
            ["ping", count_flag, "1", host],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return "Up" if res.returncode == 0 else "Down"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def get_process_stats(name: str) -> str:
    """Get CPU/Mem for process name."""
    try:
        target = name.lower()
        for p in psutil.process_iter(["name", "memory_percent"]):
            proc_name = (p.info.get("name") or "").lower()
            if proc_name == target:
                cpu = p.cpu_percent(interval=0.1)
                mem = p.info.get("memory_percent") or 0.0
                return f"CPU:{cpu}% Mem:{mem:.1f}%"
        return "None"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def wait_for_process(name: str, timeout: int = 30) -> str:
    """Wait for process to start."""
    try:
        target = name.lower()
        start = time.time()
        while time.time() - start < timeout:
            if any((p.info.get("name") or "").lower() == target for p in psutil.process_iter(["name"])):
                return "Started"
            time.sleep(1)
        return "Timeout"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def get_active_window_info() -> str:
    """Get title and location of focused window."""
    if err := _require_window_manager():
        return err
    try:
        window = gw.getActiveWindow()
        return f"{window.title} @ {window.topleft}" if window else "None"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def kill_process(process_name: str) -> str:
    """Kill process by name (requires ECHO_MCP_ALLOW_UNSAFE=1)."""
    if err := require_unsafe("kill_process"):
        return err
    try:
        count = 0
        for proc in psutil.process_iter(["name"]):
            if proc.info.get("name") == process_name:
                proc.kill()
                count += 1
        return f"Killed {count}" if count > 0 else "Not found"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def get_system_health() -> str:
    """Get CPU, Mem, Battery %."""
    try:
        cpu = psutil.cpu_percent(interval=0.5)
        mem = psutil.virtual_memory().percent
        battery = psutil.sensors_battery()
        res = f"CPU:{cpu}% Mem:{mem}%"
        if battery:
            res += f" Bat:{battery.percent}% ({'Chg' if battery.power_plugged else 'Dis'})"
        return res
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def launch_application(app_name_or_path: str) -> str:
    """Launch app/path (requires ECHO_MCP_ALLOW_UNSAFE=1)."""
    if err := require_unsafe("launch_application"):
        return err
    try:
        subprocess.Popen([app_name_or_path], shell=False)
        return f"Launched {app_name_or_path}"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def list_all_windows() -> str:
    """List window titles."""
    if err := _require_window_manager():
        return err
    try:
        return "\n".join([w.title for w in gw.getAllWindows() if w.title])
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def focus_window(title: str) -> str:
    """Focus window."""
    if err := _require_window_manager():
        return err
    try:
        wins = gw.getWindowsWithTitle(title)
        if wins:
            wins[0].activate()
            return f"Focused {wins[0].title}"
        return "Not found"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def maximize_window(title: str) -> str:
    """Maximize window."""
    if err := _require_window_manager():
        return err
    try:
        wins = gw.getWindowsWithTitle(title)
        if wins:
            wins[0].maximize()
            return "Maximized"
        return "Not found"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def minimize_window(title: str) -> str:
    """Minimize window."""
    if err := _require_window_manager():
        return err
    try:
        wins = gw.getWindowsWithTitle(title)
        if wins:
            wins[0].minimize()
            return "Minimized"
        return "Not found"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def list_processes() -> str:
    """List PID/Name (limit 100)."""
    try:
        procs = [f"{p.info.get('name')} ({p.info.get('pid')})" for p in psutil.process_iter(["pid", "name"])]
        return "\n".join(procs[:100])
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def get_disk_usage() -> str:
    """Disk stats."""
    try:
        u = psutil.disk_usage("/")
        return f"T:{u.total // 10**9}G U:{u.used // 10**9}G F:{u.free // 10**9}G {u.percent}%"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def wait(seconds: float) -> str:
    """Sleep."""
    try:
        time.sleep(max(0.0, float(seconds)))
        return "Done"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def get_clipboard() -> str:
    """Get clipboard text."""
    try:
        return pyperclip.paste()
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def set_clipboard(text: str) -> str:
    """Set clipboard text."""
    try:
        pyperclip.copy(text)
        return "Copied"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def open_url(url: str) -> str:
    """Open browser."""
    try:
        webbrowser.open(url)
        return "Opened"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def get_environment_variable(name: str) -> str:
    """Get ENV var (requires ECHO_MCP_ALLOW_UNSAFE=1)."""
    if err := require_unsafe("get_environment_variable"):
        return err
    try:
        return f"{name}={os.environ.get(name, 'None')}"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def list_network_interfaces() -> str:
    """List Interface:IP."""
    try:
        res = []
        for intf, snics in psutil.net_if_addrs().items():
            ips = [s.address for s in snics if s.family == socket.AF_INET]
            if ips:
                res.append(f"{intf}: {','.join(ips)}")
        return "\n".join(res)
    except Exception as e:
        return f"Err: {e}"
