# Echo MCP Server

[![PyPI Version](https://img.shields.io/pypi/v/echo-mcp?style=flat-square&logo=pypi&logoColor=white&label=PyPI)](https://pypi.org/project/echo-mcp/)
[![Python Version](https://img.shields.io/pypi/pyversions/echo-mcp?style=flat-square&logo=python&logoColor=white)](https://pypi.org/project/echo-mcp/)
[![License](https://img.shields.io/pypi/l/echo-mcp?style=flat-square&label=License)](https://pypi.org/project/echo-mcp/)
[![PyPI Downloads](https://static.pepy.tech/personalized-badge/echo-mcp?period=total&units=ABBREVIATION&left_color=BLACK&right_color=GREEN&left_text=downloads)](https://pepy.tech/projects/echo-mcp)
[![GitHub](https://img.shields.io/badge/GitHub-repo-blue?style=flat-square&logo=github)](https://github.com/bala-2305/echo-mcp)
[![MCP](https://img.shields.io/badge/MCP-compatible-brightgreen?style=flat-square)](https://modelcontextprotocol.io)

A Model Context Protocol (MCP) server that provides autonomous GUI automation, browser control, OCR, and system tools to LLM clients.

## Features

- **AI Computer Control (`computer`)**: Unified Anthropic/OpenAI Operator loop with cursor crosshair overlays, high-DPI coordinate scaling, and Unicode clipboard typing (preserving prior clipboard contents).
- **Computer Vision & OCR**: Extract text from screen regions and locate single or multi-word text on screen.
- **Mouse & Keyboard Control**: Clicks, drags, scrolling, typing, and hotkeys.
- **Window & System Management**: Focus, minimize, maximize, query open windows, inspect processes, adjust volume, and check system health.
- **Browser Automation**: Selenium-driven Chrome automation with headless support, automatic dead-session recovery, and structured scraping.
- **File System**: Read/write files, list/create directories, and validated HTTP/HTTPS file downloads.

## Setup Instructions

### 1. Environment Requirements
- Python 3.11 or higher (3.12+ recommended)
- Windows (required for Win32 DPI, desktop switching, and window/volume tools)

### 2. Installation

From PyPI:
```powershell
pip install echo-mcp
```

From a local source checkout (editable + dev tools):
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

### 3. Configure Your IDE / Client
Run the setup wizard to configure supported apps (Antigravity, Claude Desktop, Cursor, Windsurf, VS Code). Using `python -m echo_mcp.config` works even if Python's `Scripts` directory is not on `PATH` (if it is on `PATH`, `echo-mcp-setup` works as well):
```powershell
python -m echo_mcp.config
```

Useful flags:
```powershell
# Configure Antigravity using the current local Python environment (-m echo_mcp)
python -m echo_mcp.config --local --apps Antigravity

# Configure all supported apps non-interactively
python -m echo_mcp.config --all
```

Existing config files are backed up to `<config>.bak` before updating, and JSONC comments/trailing commas are parsed safely without data loss. Restart your app/IDE after configuration for the tools to take effect.

## Safety Controls

- `ECHO_MCP_ALLOW_UNSAFE=1`: Opt-in flag required for `system_power`, `kill_process`, `delete_file`, `launch_application`, `get_environment_variable`, and private/local IP downloads. Disabled by default.
- `ECHO_MCP_WORKSPACE=C:\path\to\dir`: Optional directory confinement for filesystem and download/scrape output paths.

## Available Tools (59)

- **Operator & Vision**: `computer`, `take_screenshot`, `get_screen_size`, `get_text_at_coords`, `find_text_on_screen`, `click_element`
- **Mouse & Keyboard**: `mouse_click`, `mouse_double_click`, `move_mouse`, `mouse_drag`, `mouse_scroll`, `get_mouse_position`, `type_text`, `press_key`, `hotkey`
- **Window & Process Management**: `list_all_windows`, `focus_window`, `maximize_window`, `minimize_window`, `get_window_geometry`, `close_all_windows_by_title`, `get_active_window_info`, `list_processes`, `kill_process`, `get_process_stats`, `wait_for_process`
- **System Utilities**: `system_power`, `set_volume`, `get_system_health`, `get_disk_usage`, `ping`, `list_network_interfaces`, `launch_application`, `get_environment_variable`, `get_clipboard`, `set_clipboard`, `open_url`, `wait`
- **File System**: `list_directory`, `read_file_content`, `write_to_file`, `delete_file`, `create_directory`, `download_file`
- **Browser Automation**: `browser_open`, `browser_close`, `browser_navigate`, `browser_get_url`, `browser_get_title`, `browser_get_page_source`, `browser_find_element`, `browser_click`, `browser_fill_form`, `browser_extract_text`, `browser_screenshot`, `browser_scroll`, `browser_execute_script`, `browser_wait_for_element`, `web_scrape_to_file`

## Running Tests

```powershell
pytest -v
```

## Security Warning
**Giving an LLM control over your mouse and keyboard is powerful.** Only run this server with trusted prompts, keep `ECHO_MCP_ALLOW_UNSAFE` unset unless needed, and never leave GUI automation unattended.
