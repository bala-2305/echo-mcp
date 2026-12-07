"""Interactive and CLI configuration wizard for Echo MCP client apps."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SERVER_NAME = "EchoMCP"
PACKAGE_NAME = "echo-mcp"


def run_command(cmd: list[str]) -> str | None:
    """Run a subprocess command and return stripped stdout, or None on failure."""
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return result.stdout.strip()
    except Exception:
        return None


def install_uv() -> bool:
    """Install uv on Windows when explicitly requested via --install-uv."""
    print("[INFO] Installing uv...")
    try:
        subprocess.run(
            [
                "powershell",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                "irm https://astral.sh/uv/install.ps1 | iex",
            ],
            check=True,
        )
        print("[OK] uv installed")
        return True
    except Exception as e:
        print(f"[ERROR] Failed to install uv: {e}")
        return False


def find_uvx() -> str | None:
    """Locate uvx executable on PATH or standard install locations."""
    which_uvx = shutil.which("uvx")
    if which_uvx:
        return which_uvx

    if sys.platform == "win32":
        output = run_command(["where", "uvx"])
        if output:
            for line in output.splitlines():
                line = line.strip()
                if line.lower().endswith("uvx.exe") and Path(line).exists():
                    return line

    possible_paths = [
        Path.home() / ".local" / "bin" / ("uvx.exe" if sys.platform == "win32" else "uvx"),
        Path.home() / ".cargo" / "bin" / ("uvx.exe" if sys.platform == "win32" else "uvx"),
        Path.home() / "AppData" / "Local" / "Programs" / "uv" / "uvx.exe",
        Path.home() / "AppData" / "Roaming" / "Python" / "Scripts" / "uvx.exe",
    ]
    for path in possible_paths:
        if path.exists():
            return str(path)
    return None


def ensure_uvx(allow_install: bool = False) -> str | None:
    """Return path to uvx if found; only install uv when allow_install=True."""
    uvx = find_uvx()
    if uvx:
        return uvx

    if allow_install:
        print("[INFO] uvx not found in PATH or standard directories.")
        if install_uv():
            uvx = find_uvx()
            if uvx:
                return uvx

    print("[INFO] uvx not found; falling back to current Python interpreter (-m echo_mcp).")
    return None


def get_command_and_args(uvx_path: str | None = None, local: bool = False) -> tuple[str, list[str]]:
    """Return the executable command and arguments to run the echo-mcp server."""
    if not local and uvx_path:
        return uvx_path, [PACKAGE_NAME]
    return sys.executable, ["-m", "echo_mcp"]


def _strip_jsonc(text: str) -> str:
    """Strip // line comments, /* */ block comments, and trailing commas outside JSON strings."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_string = False
    escaped = False

    while i < n:
        ch = text[i]
        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            i += 1
            continue

        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            i += 2
            while i < n and text[i] not in ("\n", "\r"):
                i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2 if i + 1 < n else 1
        else:
            out.append(ch)
            i += 1

    # Remove trailing commas before } or ] outside strings
    no_comments = "".join(out)
    cleaned: list[str] = []
    in_string = False
    escaped = False
    m = len(no_comments)
    j = 0
    while j < m:
        ch = no_comments[j]
        if in_string:
            cleaned.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            j += 1
            continue

        if ch == '"':
            in_string = True
            cleaned.append(ch)
            j += 1
        elif ch == ",":
            k = j + 1
            while k < m and no_comments[k].isspace():
                k += 1
            if k < m and no_comments[k] in ("}", "]"):
                j += 1
                continue
            cleaned.append(ch)
            j += 1
        else:
            cleaned.append(ch)
            j += 1

    return "".join(cleaned)


def load_json(path: str | Path) -> dict:
    """Load JSON or JSONC config file. Raises ValueError on corrupt/non-object JSON."""
    path = Path(path)
    if not path.exists():
        return {}

    content = path.read_text(encoding="utf-8").strip()
    if not content:
        return {}

    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        try:
            data = json.loads(_strip_jsonc(content))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON/JSONC in {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError(f"Expected top-level JSON object in {path}")
    return data


def save_json(path: str | Path, data: dict) -> None:
    """Write JSON config atomically after creating parent directories."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def update_mcp_file(path: str | Path, uvx_path: str | None = None, local: bool = False) -> bool:
    """Safely update an MCP client configuration file, backing up existing files first."""
    path = Path(path)
    try:
        config = load_json(path)
    except ValueError as exc:
        print(f"[SKIPPED] {exc} (existing file left untouched)")
        return False

    if path.exists() and path.stat().st_size > 0:
        backup_path = path.with_name(path.name + ".bak")
        shutil.copy2(path, backup_path)

    cmd, args = get_command_and_args(uvx_path, local=local)
    server_entry = {"command": cmd, "args": args}

    is_vscode_native = (
        ("mcp.json" in path.name.lower() and "code" in str(path).lower())
        or ("servers" in config and "mcpServers" not in config)
    )

    if is_vscode_native:
        if not isinstance(config.get("servers"), dict):
            config["servers"] = {}
        config["servers"][SERVER_NAME] = server_entry
    else:
        if not isinstance(config.get("mcpServers"), dict):
            config["mcpServers"] = {}
        config["mcpServers"][SERVER_NAME] = server_entry

    save_json(path, config)
    print(f"[UPDATED] {path}")
    return True


def get_app_configs() -> dict[str, Path]:
    """Return supported apps and their config file paths for the current OS."""
    appdata_env = os.getenv("APPDATA", "").strip()
    home = Path.home()

    configs: dict[str, Path] = {
        "Cursor": home / ".cursor" / "mcp.json",
        "Windsurf": home / ".codeium" / "windsurf" / "mcp_config.json",
        "Antigravity": home / ".gemini" / "config" / "mcp_config.json",
    }

    if appdata_env:
        appdata = Path(appdata_env)
        configs = {
            "Claude Desktop": appdata / "Claude" / "claude_desktop_config.json",
            "Cursor": configs["Cursor"],
            "Windsurf": configs["Windsurf"],
            "VS Code (Global)": appdata / "Code" / "User" / "mcp.json",
            "Antigravity": configs["Antigravity"],
        }

        cline_dir = appdata / "Code" / "User" / "globalStorage" / "saoudrizwan.claude-dev" / "settings"
        roo_dir = appdata / "Code" / "User" / "globalStorage" / "roovetgit.roo-cline" / "settings"
        if cline_dir.exists():
            configs["VS Code (Cline)"] = cline_dir / "cline_mcp_settings.json"
        if roo_dir.exists():
            configs["VS Code (Roo Code)"] = roo_dir / "cline_mcp_settings.json"
    elif sys.platform == "darwin":
        configs["Claude Desktop"] = home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
        configs["VS Code (Global)"] = home / "Library" / "Application Support" / "Code" / "User" / "mcp.json"

    return configs


def prompt_app_selection(apps: dict[str, Path], select_all: bool = False, requested_apps: str | None = None) -> list[str]:
    """Select target apps via CLI flags or an interactive menu."""
    app_names = list(apps.keys())

    if requested_apps:
        wanted = [item.strip().lower() for item in requested_apps.split(",") if item.strip()]
        selected = [name for name in app_names if name.lower() in wanted]
        if not selected:
            raise ValueError(f"No matching apps found for '{requested_apps}'. Available: {', '.join(app_names)}")
        return selected

    if select_all:
        return app_names

    print("\nSelect which app(s) to configure:\n")
    for i, name in enumerate(app_names, 1):
        print(f"  {i}. {name}")
    print(f"  {len(app_names) + 1}. All\n")

    while True:
        choice = input("Enter your choice (comma-separated for multiple, e.g. 1,3): ").strip()
        if not choice:
            continue

        parts = [p.strip() for p in choice.split(",")]
        selected: list[str] = []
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


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Configure MCP clients for Echo MCP.")
    parser.add_argument("-a", "--all", action="store_true", help="Configure all detected clients without prompting.")
    parser.add_argument("--local", action="store_true", help="Use current Python interpreter (-m echo_mcp) instead of uvx.")
    parser.add_argument("--install-uv", action="store_true", help="Install uv if uvx is not found on PATH.")
    parser.add_argument("--apps", type=str, default=None, help="Comma-separated list of app names to configure (e.g. Antigravity,Cursor).")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args_ns = parse_args(argv)
    print("=" * 60)
    print("  Echo MCP Installer")
    print("=" * 60)

    uvx_path = None if args_ns.local else ensure_uvx(allow_install=args_ns.install_uv)
    cmd, cmd_args = get_command_and_args(uvx_path, local=args_ns.local)
    print(f"\n[OK] Server runner: {cmd}")

    apps = get_app_configs()
    selected = prompt_app_selection(apps, select_all=args_ns.all, requested_apps=args_ns.apps)
    print()

    updated: list[tuple[str, Path]] = []
    for name in selected:
        path = apps[name]
        if update_mcp_file(path, uvx_path=uvx_path, local=args_ns.local):
            updated.append((name, path))

    print("\n" + "=" * 60)
    print("  [SUCCESS] Configuration completed")
    print("=" * 60)

    if updated:
        print("\nUpdated:")
        for name, path in updated:
            print(f"  - {name}: {path}")
        print("\nAdded MCP Server:")
        print(json.dumps({"command": cmd, "args": cmd_args}, indent=2))
        restart_names = ", ".join(name for name, _ in updated)
        print(f"\nRestart {restart_names} to apply changes.")
    else:
        print("\nNo config files were updated.")


if __name__ == "__main__":
    main()
