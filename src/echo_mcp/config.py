import json
import os
import subprocess
import sys
import shutil
from pathlib import Path

SERVER_NAME = "EchoMCP"
PACKAGE_NAME = "echo-mcp"


def run_command(cmd):
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=True
        )
        return result.stdout.strip()
    except Exception:
        return None


def install_uv():
    print("[INFO] Installing uv...")

    try:
        subprocess.run(
            [
                "powershell",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                "irm https://astral.sh/uv/install.ps1 | iex"
            ],
            check=True
        )

        print("[OK] uv installed")
        return True

    except Exception as e:
        print(f"[ERROR] Failed to install uv: {e}")
        return False


def find_uvx():
    # 1. Check current system PATH first
    which_uvx = shutil.which("uvx")
    if which_uvx:
        return which_uvx

    output = run_command(["where", "uvx"])
    if output:
        for line in output.splitlines():
            line = line.strip()
            if line.lower().endswith("uvx.exe") and Path(line).exists():
                return line

    # 2. Check standard Windows install locations
    possible_paths = [
        Path.home() / ".local" / "bin" / "uvx.exe",
        Path.home() / ".cargo" / "bin" / "uvx.exe",
        Path.home() / "AppData" / "Local" / "Programs" / "uv" / "uvx.exe",
        Path.home() / "AppData" / "Roaming" / "Python" / "Scripts" / "uvx.exe",
    ]

    for path in possible_paths:
        if path.exists():
            return str(path)

    return None


def ensure_uvx():
    uvx = find_uvx()
    if uvx:
        return uvx

    print("[INFO] uvx.exe not found in PATH or standard directories.")
    if install_uv():
        uvx = find_uvx()
        if uvx:
            return uvx

    print("[WARN] uvx could not be located. Falling back to current Python executable.")
    return None


def get_command_and_args(uvx_path=None):
    """Return the executable command and arguments to run the echo-mcp server."""
    if uvx_path:
        return uvx_path, [PACKAGE_NAME]

    # Fallback to current Python interpreter
    return sys.executable, ["-m", "echo_mcp.main"]


def load_json(path):
    path = Path(path)
    if not path.exists():
        return {}

    try:
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            return {}
        data = json.loads(content)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def update_mcp_file(path, uvx_path=None):
    path = Path(path)
    config = load_json(path)

    cmd, args = get_command_and_args(uvx_path)
    server_entry = {
        "command": cmd,
        "args": args,
    }

    # Detect if the target file is for VS Code or a generic mcp.json
    is_vscode_or_mcp = (
        "mcp.json" in path.name.lower()
        or "code" in str(path).lower()
        or "servers" in config
    )

    # VS Code native mcp.json uses the "servers" root key
    if is_vscode_or_mcp:
        if not isinstance(config.get("servers"), dict):
            config["servers"] = {}
        config["servers"][SERVER_NAME] = server_entry

    # Claude Desktop, Cursor, Windsurf, Cline, and Roo Code use "mcpServers"
    if not isinstance(config.get("mcpServers"), dict):
        config["mcpServers"] = {}
    config["mcpServers"][SERVER_NAME] = server_entry

    save_json(path, config)
    print(f"[UPDATED] {path}")


def get_app_configs():
    """Return a dict of supported apps and their config file paths."""
    appdata = Path(os.getenv("APPDATA", ""))
    home = Path.home()

    configs = {
        "Claude Desktop": (
            appdata / "Claude" / "claude_desktop_config.json"
        ),
        "Cursor": (
            home / ".cursor" / "mcp.json"
        ),
        "Windsurf": (
            home / ".codeium" / "windsurf" / "mcp_config.json"
        ),
        "VS Code (Global)": (
            appdata / "Code" / "User" / "mcp.json"
        ),
        "Antigravity": (
            home / ".gemini" / "config" / "mcp_config.json"
        ),
    }

    # Optional extension-specific configs if directories exist
    cline_dir = appdata / "Code" / "User" / "globalStorage" / "saoudrizwan.claude-dev" / "settings"
    roo_dir = appdata / "Code" / "User" / "globalStorage" / "roovetgit.roo-cline" / "settings"

    if cline_dir.exists():
        configs["VS Code (Cline)"] = cline_dir / "cline_mcp_settings.json"
    if roo_dir.exists():
        configs["VS Code (Roo Code)"] = roo_dir / "cline_mcp_settings.json"

    return configs


def prompt_app_selection(apps):
    """Show a menu and return the list of selected app names."""
    app_names = list(apps.keys())

    # Support non-interactive execution
    if "--all" in sys.argv or "-a" in sys.argv:
        return app_names

    print("\nSelect which app(s) to configure:\n")

    for i, name in enumerate(app_names, 1):
        print(f"  {i}. {name}")

    print(f"  {len(app_names) + 1}. All")
    print()

    while True:
        choice = input("Enter your choice (comma-separated for multiple, e.g. 1,3): ").strip()

        if not choice:
            continue

        parts = [p.strip() for p in choice.split(",")]
        selected = []

        try:
            for part in parts:
                num = int(part)

                if num == len(app_names) + 1:
                    return app_names

                if 1 <= num <= len(app_names):
                    name = app_names[num - 1]

                    if name not in selected:
                        selected.append(name)
                else:
                    print(f"[ERROR] Invalid option: {num}")
                    selected = []
                    break
        except ValueError:
            print("[ERROR] Please enter numbers only.")
            continue

        if selected:
            return selected


def main():
    print("=" * 60)
    print("  Echo MCP Installer")
    print("=" * 60)

    uvx_path = ensure_uvx()
    cmd, args = get_command_and_args(uvx_path)

    print(f"\n[OK] Server runner: {cmd}")

    apps = get_app_configs()
    selected = prompt_app_selection(apps)

    print()

    updated = []

    for name in selected:
        path = apps[name]
        update_mcp_file(path, uvx_path)
        updated.append((name, path))

    print("\n" + "=" * 60)
    print("  [SUCCESS] Installation completed")
    print("=" * 60)

    print("\nUpdated:")

    for name, path in updated:
        print(f"  • {name}: {path}")

    print("\nAdded MCP Server:")
    print(json.dumps({
        "command": cmd,
        "args": args
    }, indent=2))

    restart_names = ", ".join(name for name, _ in updated)
    print(f"\nRestart {restart_names} to apply changes.")


if __name__ == "__main__":
    main()
