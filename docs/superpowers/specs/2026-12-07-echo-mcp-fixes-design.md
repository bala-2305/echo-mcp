# Echo MCP Full Audit Remediation & Setup Design

**Date:** 2026-12-07
**Target Package:** `echo-mcp` (current `0.1.8`, target `0.2.0`)
**Approach:** Approach A — Full Cleanup + Modular Refactor + Safe Defaults

---

## 1. Intent & Why

The repository audit uncovered critical runtime bugs (coordinate mismatch on >1080p screens, broken `browser_open(headless=True)`, Win32 desktop handle leaks, wedged Selenium singleton on close failure, uncaught exceptions in 17 tools), unrestricted host-level security exposure, broken packaging (`python -m echo_mcp` missing `__init__.py`/`__main__.py`, duplicate `config.py`, bloated/Windows-broken dependencies), personal config files committed to git, and zero tests.

This design resolves every audited flaw cleanly while preserving backward compatibility for all 59 MCP tools, then establishes a reproducible 3-step rollout:
1. Local/PyPI installation (`pip install`)
2. IDE configuration (`echo-mcp-setup`)
3. Verification, smoke testing, and PyPI release ("further process")

---

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
- Fix all runtime, Win32, OCR, Selenium, and error-handling bugs in `echo_mcp`.
- Modularize the 982-line `src/echo_mcp/main.py` into single-responsibility modules with zero duplicated helpers or dead imports.
- Add opt-in safety gates (`ECHO_MCP_ALLOW_UNSAFE`, `ECHO_MCP_WORKSPACE`) and SSRF/timeout protections without breaking legitimate automation.
- Fix package layout (`__init__.py`, `__main__.py`), deduplicate `config.py`, remove committed personal/scratch files, and make IDE config updates safe against JSONC/malformed JSON.
- Add an automated `pytest` unit test suite covering every bug fix, safety gate, and config writer behavior.
- Provide an executable workflow for installing (`pip install -e .` locally and PyPI publish for `pip install echo-mcp`), configuring detected IDEs (Antigravity, Cursor, VS Code), and verifying the live MCP server.

### Non-Goals
- Removing existing tool names or consolidating the 59-tool surface (deferred so existing prompts/clients continue working).
- Rewriting Selenium automation to Playwright.
- Converting every synchronous blocking Win32/GUI call to full `async` coroutines (bounded timeouts and safe error handling are in scope; full async rewrite is not).

### Anti-Goals
- Do not silently wipe or corrupt existing user IDE config files on parse errors.
- Do not allow `pip install echo-mcp` from PyPI (`0.1.8`) to mask unverified local fixes—local verification must install from the local source (`pip install -e .`) before any PyPI release.
- Do not drop Windows-only support or fail import on non-Windows hosts where `pycaw`/`comtypes` are absent.

---

## 3. Constraints

- **Host environment observed:** Windows, system `python` is `3.15.2` (with only `pip 26.2.2` and `pillow 13.0.0` installed; `uv`/`uvx` and `pytest` are not currently installed).
- **Target Python version:** `pyproject.toml` specifies `requires-python = ">=3.11"` and `.python-version` / `README.md` target `3.12`. Because binary wheels (`opencv-python`, `pandas`, `pycaw`) may not exist for `3.15`, local installation should prefer a Python `3.12` (or `3.13`) virtual environment via `uv` or `py` if `3.15` wheel resolution fails.
- **Detected IDEs on host:** Antigravity (`~/.gemini/config`), Cursor (`~/.cursor`), and VS Code (`%APPDATA%/Code/User`).
- **FastMCP stdio constraint:** Nothing in the MCP server path may write non-JSON-RPC text to `stdout` during `mcp_server.run()`.

---

## 4. Approaches Considered

1. **Approach A — Full Cleanup + Modular Refactor + Safe Defaults (Selected):** Modularizes `main.py`, fixes all bugs/packaging/config issues, adds opt-in security gates, and ships a `pytest` suite. Chosen for maintainability, testability, and safe defaults while keeping all 59 tool signatures intact.
2. **Approach B — Minimal In-Place Patch:** Keeps the 982-line monolith and unrestricted tools, fixing only immediate crashes. Rejected because it leaves duplicated code, tight coupling, and unsafe defaults unaddressed.
3. **Approach C — Hardened Slim Server:** Drops redundant mouse/keyboard tools and permanently removes destructive OS/file tools. Rejected because it breaks existing tool compatibility.

---

## 5. Architecture & Module Design

### Package Layout
```text
src/echo_mcp/
├── __init__.py          # Package marker, __version__ = "0.2.0"
├── __main__.py          # Allows `python -m echo_mcp` -> main()
├── server.py            # Shared FastMCP("EchoMCP") instance
├── safety.py            # Safety policy (ECHO_MCP_ALLOW_UNSAFE, ECHO_MCP_WORKSPACE, URL/path guards)
├── main.py              # Imports tool modules to register tools; defines main() -> mcp_server.run()
├── config.py            # Single source of truth for IDE setup CLI (`echo-mcp-setup`)
└── tools/
    ├── __init__.py
    ├── gui.py           # DPI awareness, desktop handle cleanup, screen capture + scale tracking, computer & mouse/kbd tools
    ├── vision.py        # OCR (`get_text_at_coords`, `find_text_on_screen` with phrase matching)
    ├── system.py        # Windows/process/health/volume/ping/network/clipboard/env/wait tools
    ├── filesystem.py    # Directory/file tools + safe `download_file`
    └── browser.py       # Selenium lifecycle, dead-session recovery, shared BY_MAP, scraping
tests/
├── conftest.py
├── test_gui_scaling.py
├── test_safety.py
├── test_browser.py
├── test_system_tools.py
├── test_config_wizard.py
└── test_entrypoint.py
```

### Key Behavioral Fixes (Decisions Locked Here)

1. **Coordinate Scaling on High-DPI / >1920px Displays (`tools/gui.py` — Author Call):**
   - `capture_screen()` records the last scale ratio `(orig_w / resized_w, orig_h / resized_h)` in module state whenever `screenshot.width > max_width` (defaults to `(1.0, 1.0)` when unscaled or before first capture).
   - `computer()` multiplies incoming `[x, y]` coordinates by `(scale_x, scale_y)` before clamping with `clamp_screen_coordinates()` and passing to `pyautogui`.
   - Standalone coordinate tools (`mouse_click`, `mouse_double_click`, `move_mouse`, `mouse_drag`, `get_text_at_coords`) remain in **native display pixels** so they stay consistent with `get_screen_size()`, `get_window_geometry()`, and `find_text_on_screen()`.
   - `take_screenshot(return_base64=True)` honors `max_width` and `quality` consistently with `capture_screen()`.

2. **Desktop Handle & Clipboard Hygiene (`tools/gui.py`):**
   - `ensure_interactive_desktop()` becomes a context/helper or explicitly calls `user32.CloseDesktop(hdesk)` in a `finally` block after `SetThreadDesktop(hdesk)` (or closes the previous handle safely).
   - `safe_type_text(text)` saves existing clipboard text (`pyperclip.paste()`), copies `text`, pastes with `ctrl+v`, and restores the previous clipboard string in a `finally` block (ignoring restore errors if clipboard held non-text data).

3. **Uniform Error Handling (`tools/gui.py`, `tools/system.py`, `tools/vision.py`):**
   - All 59 tools catch exceptions cleanly and return `"Err: <message>"` strings instead of crashing FastMCP on `FailSafeException` or `OSError`.
   - `click_element()` explicitly handles `pyautogui.ImageNotFoundException` inside the retry loop so retries actually run.
   - `type_text()` delegates to `safe_type_text()` (or uses `pyautogui.write` fallback cleanly) so Unicode works consistently.

4. **Selenium Lifecycle & Duplication (`tools/browser.py`):**
   - `get_browser(headless: bool = False)` tracks `_browser` and `_browser_headless`. If `browser_open(headless=True)` is called when `_browser` is `None`, it passes `--headless=new` in `ChromeOptions`. If `_browser` is already open with a different mode, `browser_open` either returns a clear status or restarts cleanly if requested.
   - `close_browser()` wraps `_browser.quit()` in `try...finally` so `_browser = None` always executes.
   - A helper `_get_live_browser()` checks session liveness (e.g., accessing `browser.current_url` / catching `WebDriverException` / `InvalidSessionIdException`) and resets `_browser = None` automatically if Chrome was closed externally.
   - Single shared `BY_MAP` constant and `_find_element(selector, by)` helper across all browser tools.
   - `browser_scroll()` validates `direction.lower() in ("up", "down")` and returns an error string for invalid values.
   - `web_scrape_to_file()` replaces bare `except: pass` with `except TimeoutException: pass` (logging/continuing cleanly only on timeout).

5. **System & Volume Fixes (`tools/system.py`):**
   - Guard Windows-only imports (`ctypes.windll`, `comtypes`, `pycaw`) behind `sys.platform == "win32"` checks or lazy imports so importing `echo_mcp` never crashes on Linux/macOS.
   - `set_volume(level)`: use `pycaw` cleanly on Windows or `pyvolume` with accurate error message (`'pip install pyvolume'`, not `'volume-control'`).
   - `get_process_stats(name)` and `wait_for_process(name)`: guard `(p.info.get("name") or "").lower()` against `None` process names; call `p.cpu_percent(interval=0.1)` on the matched process for a real CPU reading instead of `0.0%`.
   - `ping(host)`: use `"-n"` on Windows and `"-c"` on POSIX.
   - `list_network_interfaces()`: use `socket.AF_INET` instead of magic number `2`.

6. **Safety Gates & File/Network Guards (`safety.py`, `tools/filesystem.py`, `tools/system.py`):**
   - **Destructive / privileged tools** (`system_power`, `kill_process`, `delete_file`, `launch_application`, `get_environment_variable`): gated by `ECHO_MCP_ALLOW_UNSAFE=1` (default disabled/`"0"`). When disabled, they return a clear actionable message: `"Blocked: set ECHO_MCP_ALLOW_UNSAFE=1 to enable <tool_name>."`
   - **Workspace scoping**: optional `ECHO_MCP_WORKSPACE` env var. When set, file tools (`list_directory`, `read_file_content`, `write_to_file`, `delete_file`, `create_directory`, `download_file`, `web_scrape_to_file`) reject resolved paths outside `ECHO_MCP_WORKSPACE`.
   - **`download_file(url, path)`**: enforces `http://`/`https://` scheme, rejects loopback/link-local/private IPs (`ipaddress` check on resolved host) unless `ECHO_MCP_ALLOW_UNSAFE=1`, sets `timeout=30`, and calls `r.raise_for_status()` before writing.

7. **Installer & IDE Config Wizard (`src/echo_mcp/config.py`):**
   - Delete duplicate root `config.py`.
   - **No silent remote script execution (Author Call):** `ensure_uvx()` no longer auto-runs `irm https://astral.sh/uv/install.ps1 | iex` by default; when `uvx` is absent, it falls back cleanly to `sys.executable -m echo_mcp`, and only runs the `uv` installer if `--install-uv` is explicitly passed.
   - `load_json(path)`: distinguish "file does not exist / empty" (returns `{}`) from invalid JSON (strips `//` / `/* */` JSONC comments & trailing commas if present, or raises/aborts updating that file with a clear warning instead of silently wiping existing configs). Create a `.bak` backup before modifying an existing config file.
   - `update_mcp_file(path, ...)`: write `"servers"` **only** for VS Code's `mcp.json`, and `"mcpServers"` for Claude Desktop, Cursor, Windsurf, Antigravity, Cline, and Roo Code (do not write both keys into VS Code `mcp.json`).
   - Support `--local` (forces `sys.executable -m echo_mcp`, ideal for local `.venv` installs) and `--apps` (e.g., `--apps Antigravity`).
   - Fix `APPDATA` handling on non-Windows so Claude Desktop/VS Code paths are skipped or resolved properly instead of creating relative `./Claude/...` directories.

8. **Packaging, Docs & Repo Cleanup:**
   - Delete `config.py` (root duplicate), `claude_desktop_config.json` (contains personal paths/UUIDs), and `test_config.json` (`my_uvx` artifact).
   - Update `pyproject.toml`:
     - Bump version to `0.2.0`.
     - Replace `"Operating System :: OS Independent"` with Windows classifier (or keep cross-platform core with `sys_platform == "win32"` markers on `pycaw`, `pyvolume`, `pygetwindow`). Use platform markers on Windows-only packages so installs succeed everywhere.
     - Remove unused `uv` and `beautifulsoup4` runtime dependencies; replace `mcp[cli]` with `mcp`; add `[project.optional-dependencies] dev = ["pytest>=8.0", "build>=1.0", "twine>=5.0"]`.
     - Align `requires-python = ">=3.11"` with `README.md` and `.python-version`.
   - Update `SECURITY.md` with accurate `0.2.x` support table and vulnerability reporting guidance.
   - Update `README.md` with `ECHO_MCP_ALLOW_UNSAFE`, `ECHO_MCP_WORKSPACE`, local dev install, and IDE setup instructions.

---

## 6. Three-Phase Rollout Flow (Confirmed Scope)

1. **Phase 1 (`pip install` — Local Editable Install):**
   - Set up a `.venv` (Python 3.12 via `py`/`uv` if needed, or verify compatible Python wheels) and run `pip install -e ".[dev]"` so the fixed local package (`echo-mcp`, `echo-mcp-setup`, `python -m echo_mcp`) is installed and testable.
2. **Phase 2 (`Configure the IDE` — Antigravity Only):**
   - Run `echo-mcp-setup --local --apps Antigravity` (backing up `~/.gemini/config/mcp_config.json` first) so Antigravity launches the fixed local `.venv` via `python -m echo_mcp` without touching Cursor or VS Code.
3. **Phase 3 (`Further process` — Verify, Build Locally, & PyPI Handoff):**
   - Run `pytest` to verify all unit tests pass.
   - Run a live MCP stdio protocol smoke test (`initialize` + `tools/list`) confirming all 59 tools register cleanly with zero stdout pollution.
   - Build and validate release artifacts locally (`python -m build` and `twine check dist/*`).
   - Provide the exact `twine upload dist/*` and post-release `pip install echo-mcp` / IDE restart instructions for you to execute when ready to publish `0.2.0`.

---

## 7. Left to the Builder

- Exact helper function names internal to each `tools/*.py` module as long as all 59 `@mcp_server.tool()` names, parameter signatures, and return types remain backward compatible.
- Exact `pytest` fixture structure and mock implementations in `tests/`.
