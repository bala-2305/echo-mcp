# Echo MCP Full Remediation & Rollout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix all audited runtime, security, packaging, config-wizard, and testing flaws in `echo-mcp` while preserving all 59 MCP tools, then install locally via `pip install -e ".[dev]"`, configure Antigravity, and verify tests, live MCP stdio handshake, and `dist/` build artifacts.

**Architecture:** Split the monolithic 982-line `src/echo_mcp/main.py` into a shared `FastMCP("EchoMCP")` server (`server.py`), a centralized safety policy (`safety.py`), and five focused tool modules (`tools/gui.py`, `tools/vision.py`, `tools/system.py`, `tools/filesystem.py`, `tools/browser.py`) imported by `main.py` and `__main__.py`. Harden `src/echo_mcp/config.py` against JSONC/malformed configs, VS Code key conflicts, and silent remote script execution, and back all fixes with mocked `pytest` unit tests.

**Tech Stack:** Python (`>=3.11`, `.venv` targeting `3.12` if host `3.15` lacks binary wheels), `mcp` (`FastMCP`), `pyautogui`, `pillow`, `pytesseract`, `pygetwindow`, `psutil`, `pyperclip`, `requests`, `selenium`, `webdriver-manager`, `pandas`, `openpyxl`, `pycaw`/`pyvolume` (Windows-conditional), `pytest`, `build`, `twine`.

**Spec:** [2026-12-07-echo-mcp-fixes-design.md](file:///D:/Github%20Projects/echo-mcp/docs/superpowers/specs/2026-12-07-echo-mcp-fixes-design.md)

## Global Constraints

- Target package version is `0.2.0` (`pyproject.toml` and `echo_mcp.__version__`).
- `pyproject.toml` sets `requires-python = ">=3.11"`, replaces `mcp[cli]` with `mcp`, removes unused `uv` and `beautifulsoup4`, marks `pycaw`, `pyvolume`, and `pygetwindow` with `; sys_platform == "win32"`, and adds `[project.optional-dependencies] dev = ["pytest>=8.0", "build>=1.0", "twine>=5.0"]`.
- All 59 `@mcp_server.tool()` names, parameter names, and backward-compatible return contracts must remain intact; FastMCP server name is `"EchoMCP"`.
- Nothing in the server execution path may print non-JSON-RPC text to `stdout`.
- `ECHO_MCP_ALLOW_UNSAFE` defaults to disabled (`"0"` / unset); `ECHO_MCP_WORKSPACE` is optional (unrestricted when unset, enforced when set).
- `computer()` scales `[x, y]` from the last `capture_screen()` downscale ratio back to native pixels; standalone GUI/OCR tools (`mouse_click`, `mouse_double_click`, `move_mouse`, `mouse_drag`, `get_text_at_coords`) remain in native display pixels.
- Local rollout stops at `pip install -e ".[dev]"`, Antigravity configuration (`~/.gemini/config/mcp_config.json`), `pytest`, live stdio smoke test, `python -m build`, and `twine check dist/*`; PyPI `twine upload` commands are provided for manual execution.

## Review Focus

- **Non-Windows import safety:** Importing `echo_mcp.main` or `echo_mcp.tools.system` when `sys.platform != "win32"` (no `ctypes.windll`, `comtypes`, or `pycaw`) must succeed without `AttributeError` or `ImportError`.
- **JSONC & malformed IDE configs:** Running `echo-mcp-setup` against a config file containing `//` comments, trailing commas, or corrupt JSON must parse JSONC cleanly or abort updating that file without wiping existing `mcpServers`/`servers`.
- **Workspace traversal & SSRF in file/download tools:** Relative paths like `../secret.txt` outside `ECHO_MCP_WORKSPACE`, non-HTTP URLs (`file://`), private/loopback IPs (`127.0.0.1`, `169.254.169.254`), and HTTP error statuses (404/500) must return `"Err: ..."` / `"Blocked: ..."` without writing to disk.
- **Externally closed or crashed Selenium session:** Calling `browser_*` tools after Chrome dies or after `close_browser()` raises must reset `_browser = None` and recover on the next call instead of remaining permanently wedged.
- **High-DPI downscaled `computer()` clicks & clipboard restoration:** Calling `computer(action="left_click", coordinate=[960, 540])` after capturing a 3840x2160 screen resized to `max_width=1920` must click `(1920, 1080)`, and `safe_type_text()` must restore prior clipboard content even if pasting raises.

---

### Task 1: Package Layout, Cleanup, and `pyproject.toml`

**Files:**
- Create: `src/echo_mcp/__init__.py`
- Create: `src/echo_mcp/__main__.py`
- Create: `src/echo_mcp/server.py`
- Create: `src/echo_mcp/tools/__init__.py`
- Modify: `pyproject.toml:1-47`
- Delete: `config.py`, `claude_desktop_config.json`, `test_config.json`
- Test: `tests/test_entrypoint.py`

**Interfaces:**
- Produces:
  - `echo_mcp.__version__: str` (`"0.2.0"`)
  - `echo_mcp.server.mcp_server: fastmcp.FastMCP` (`FastMCP("EchoMCP")`)
  - `echo_mcp.__main__` invoking `echo_mcp.main.main()`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_entrypoint.py
import importlib
import tomllib
from pathlib import Path


def test_package_version_and_server_name():
    import echo_mcp
    from echo_mcp.server import mcp_server

    assert echo_mcp.__version__ == "0.2.0"
    assert mcp_server.name == "EchoMCP"


def test_pyproject_metadata_and_cleanup():
    root = Path(__file__).resolve().parents[1]
    assert not (root / "config.py").exists()
    assert not (root / "claude_desktop_config.json").exists()
    assert not (root / "test_config.json").exists()

    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    deps = data["project"]["dependencies"]
    assert data["project"]["version"] == "0.2.0"
    assert "mcp" in deps
    assert "mcp[cli]" not in deps
    assert "uv" not in deps
    assert "beautifulsoup4" not in deps
    assert "Operating System :: OS Independent" not in data["project"]["classifiers"]
    assert "pytest" in " ".join(data["project"]["optional-dependencies"]["dev"])


def test_main_module_imports_cleanly():
    mod = importlib.import_module("echo_mcp.__main__")
    assert hasattr(mod, "main")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_entrypoint.py -v`
Expected: FAIL (`ModuleNotFoundError` / `AssertionError` for missing files and old `pyproject.toml`).

- [ ] **Step 3: Create package scaffold, clean up root files, and update `pyproject.toml`**

- Create `src/echo_mcp/__init__.py` exporting `__version__ = "0.2.0"`.
- Create `src/echo_mcp/server.py` instantiating `mcp_server = fastmcp.FastMCP("EchoMCP")`.
- Create `src/echo_mcp/__main__.py` importing `main` from `echo_mcp.main` and guarding `if __name__ == "__main__": main()`.
- Create empty `src/echo_mcp/tools/__init__.py`.
- Update `pyproject.toml`: version `"0.2.0"`, replace `"Operating System :: OS Independent"` with `"Operating System :: Microsoft :: Windows"`, change `"mcp[cli]"` to `"mcp"`, remove `"uv"` and `"beautifulsoup4"`, add `; sys_platform == "win32"` to `"pygetwindow"`, `"pycaw"`, and `"pyvolume"`, and add `[project.optional-dependencies] dev = ["pytest>=8.0", "build>=1.0", "twine>=5.0"]`.
- Delete `config.py`, `claude_desktop_config.json`, and `test_config.json` from the repository root.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_entrypoint.py -v`
Expected: PASS (3 tests passed) once `echo_mcp.main` is runnable, or verify `test_package_version_and_server_name` and `test_pyproject_metadata_and_cleanup` pass immediately and `test_main_module_imports_cleanly` passes after Task 7.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml src/echo_mcp/__init__.py src/echo_mcp/__main__.py src/echo_mcp/server.py src/echo_mcp/tools/__init__.py tests/test_entrypoint.py
git rm config.py claude_desktop_config.json test_config.json
git commit -m "chore: fix package layout, clean dependencies, and remove leftover root files"
```

---

### Task 2: Safety Policy & Workspace / SSRF Guards

**Files:**
- Create: `src/echo_mcp/safety.py`
- Test: `tests/test_safety.py`

**Interfaces:**
- Produces:
  - `is_unsafe_allowed() -> bool`
  - `require_unsafe(tool_name: str) -> str | None`
  - `resolve_workspace_path(path: str) -> Path`
  - `validate_download_url(url: str) -> None`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_safety.py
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

    # Public hostname resolves without raising when mocked to a public IP
    monkeypatch.setattr(
        "echo_mcp.safety.socket.getaddrinfo",
        lambda host, port, *a, **kw: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )
    safety.validate_download_url("https://example.com/file.txt")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_safety.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'echo_mcp.safety'`).

- [ ] **Step 3: Implement `src/echo_mcp/safety.py`**

Implement:
- `is_unsafe_allowed() -> bool`: checks `os.getenv("ECHO_MCP_ALLOW_UNSAFE", "").strip().lower() in {"1", "true", "yes"}`.
- `require_unsafe(tool_name: str) -> str | None`: returns `None` if `is_unsafe_allowed()`, else `f"Blocked: set ECHO_MCP_ALLOW_UNSAFE=1 to enable {tool_name}."`.
- `resolve_workspace_path(path: str) -> Path`: resolves `Path(path).expanduser().resolve()`; if `ECHO_MCP_WORKSPACE` is set, resolves the workspace root (`ws_root`) and checks `resolved.is_relative_to(ws_root)`, raising `PermissionError` if outside. (Note: when `path` is relative and `ECHO_MCP_WORKSPACE` is set, resolve relative to `ws_root` first before checking `is_relative_to`.)
- `validate_download_url(url: str) -> None`: parses via `urllib.parse.urlparse`; requires `scheme in {"http", "https"}` and non-empty `hostname`; if `not is_unsafe_allowed()`, resolves host IPs via `socket.getaddrinfo(hostname, None)` and rejects any IP where `ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_safety.py -v`
Expected: PASS (3 tests passed).

- [ ] **Step 5: Commit**

```bash
git add src/echo_mcp/safety.py tests/test_safety.py
git commit -m "feat: add safety gating, workspace boundary, and SSRF URL checks"
```

---

### Task 3: GUI, DPI, Handle Hygiene, Clipboard & Coordinate Scaling

**Files:**
- Create: `src/echo_mcp/tools/gui.py`
- Test: `tests/test_gui_scaling.py`

**Interfaces:**
- Consumes: `echo_mcp.server.mcp_server`
- Produces:
  - Helpers: `init_dpi_awareness() -> None`, `ensure_interactive_desktop() -> None`, `capture_screen(include_cursor: bool = True, max_width: int = 1920, quality: int = 80) -> MCPImage`, `safe_type_text(text: str) -> None`
  - Tools registered on `mcp_server`: `computer`, `take_screenshot`, `get_screen_size`, `mouse_click`, `mouse_double_click`, `move_mouse`, `mouse_drag`, `mouse_scroll`, `get_mouse_position`, `type_text`, `press_key`, `hotkey`, `click_element`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_gui_scaling.py
from types import SimpleNamespace
from PIL import Image as PILImage
from echo_mcp.tools import gui


def test_capture_screen_scales_computer_coordinates_on_4k(monkeypatch):
    fake_img = PILImage.new("RGB", (3840, 2160), color="white")
    monkeypatch.setattr(gui, "ensure_interactive_desktop", lambda: None)
    monkeypatch.setattr(gui.ImageGrab, "grab", lambda *a, **kw: fake_img.copy())
    monkeypatch.setattr(gui.pyautogui, "position", lambda: SimpleNamespace(x=100, y=100))
    monkeypatch.setattr(gui.pyautogui, "size", lambda: (3840, 2160))

    clicks = []
    monkeypatch.setattr(gui.pyautogui, "click", lambda x=None, y=None, button="left": clicks.append((x, y, button)))
    monkeypatch.setattr(gui.time, "sleep", lambda _: None)

    gui.capture_screen(include_cursor=False, max_width=1920, quality=80)
    res = gui.computer(action="left_click", coordinate=[960, 540], return_screenshot=False)

    assert clicks == [(1920, 1080, "left")]
    assert "1920, 1080" in res


def test_standalone_mouse_click_remains_native_and_handles_errors(monkeypatch):
    clicks = []
    monkeypatch.setattr(gui.pyautogui, "click", lambda x, y, button="left": clicks.append((x, y, button)))
    assert "Clicked" in gui.mouse_click(500, 300)
    assert clicks == [(500, 300, "left")]

    def fail(*a, **kw):
        raise RuntimeError("failsafe triggered")

    monkeypatch.setattr(gui.pyautogui, "click", fail)
    assert gui.mouse_click(0, 0).startswith("Err:")


def test_safe_type_text_restores_clipboard_even_on_error(monkeypatch):
    clipboard = {"val": "original"}
    monkeypatch.setattr(gui.pyperclip, "paste", lambda: clipboard["val"])
    monkeypatch.setattr(gui.pyperclip, "copy", lambda v: clipboard.__setitem__("val", v))
    monkeypatch.setattr(gui.time, "sleep", lambda _: None)

    def boom(*a):
        raise RuntimeError("hotkey failed")

    monkeypatch.setattr(gui.pyautogui, "hotkey", boom)
    monkeypatch.setattr(gui.pyautogui, "typewrite", lambda *a, **kw: None)

    gui.safe_type_text("hello")
    assert clipboard["val"] == "original"


def test_click_element_retries_on_image_not_found(monkeypatch):
    calls = {"n": 0}

    def locate(*a, **kw):
        calls["n"] += 1
        if calls["n"] < 2:
            raise gui.pyautogui.ImageNotFoundException()
        return (100, 200)

    monkeypatch.setattr(gui.pyautogui, "locateCenterOnScreen", locate)
    monkeypatch.setattr(gui.pyautogui, "click", lambda loc: None)
    monkeypatch.setattr(gui.time, "sleep", lambda _: None)

    out = gui.click_element("btn.png", retries=3, delay=0)
    assert out.startswith("OK:")
    assert calls["n"] == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_gui_scaling.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'echo_mcp.tools.gui'`).

- [ ] **Step 3: Implement `src/echo_mcp/tools/gui.py`**

Implement:
- Guarded `init_dpi_awareness()` (only calls `ctypes.windll` when `sys.platform == "win32"`).
- `ensure_interactive_desktop()`: guarded by `sys.platform == "win32"`; opens desktop handle, calls `SetThreadDesktop(hdesk)`, and **always** calls `user32.CloseDesktop(hdesk)` in a `finally` block.
- Module-level `_last_scale: tuple[float, float] = (1.0, 1.0)`. In `capture_screen(include_cursor=True, max_width=1920, quality=80)`, if `max_width and screenshot.width > max_width`, compute `new_height`, update `_last_scale = (orig_w / max_width, orig_h / new_height)`, and resize; otherwise reset `_last_scale = (1.0, 1.0)`.
- `scale_coordinates(x: int, y: int) -> tuple[int, int]` using `_last_scale` + `clamp_screen_coordinates` for `computer()` actions (`mouse_move`, `left_click`, `right_click`, `middle_click`, `double_click`, `triple_click`, `left_click_drag`, `mouse_down`, `mouse_up`, `scroll`).
- `take_screenshot(include_cursor=True, max_width=1920, quality=80, return_base64=False)` reusing a shared `_grab_and_encode(...)` helper so `return_base64=True` also honors `max_width` and `quality`.
- `safe_type_text(text)` capturing `prev = pyperclip.paste()`, pasting via `ctrl+v`, falling back to `pyautogui.typewrite`, and restoring `pyperclip.copy(prev)` in `finally`.
- `type_text(text, interval=0.1)` using `safe_type_text(text)` inside `try/except`.
- `click_element()` catching `pyautogui.ImageNotFoundException` inside the retry loop and continuing to retry, returning `"Not found"` after exhausting retries.
- Wrap all remaining standalone tools (`get_screen_size`, `mouse_click`, `move_mouse`, `mouse_drag`, `mouse_scroll`, `press_key`, `hotkey`, `mouse_double_click`, `get_mouse_position`) in `try/except` returning `f"Err: {e}"`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_gui_scaling.py -v`
Expected: PASS (4 tests passed).

- [ ] **Step 5: Commit**

```bash
git add src/echo_mcp/tools/gui.py tests/test_gui_scaling.py
git commit -m "fix(gui): fix 4K coordinate scaling, desktop handle leak, clipboard restore, and error handling"
```

---

### Task 4: Vision / OCR Tools

**Files:**
- Create: `src/echo_mcp/tools/vision.py`
- Test: `tests/test_vision.py`

**Interfaces:**
- Consumes: `echo_mcp.server.mcp_server`
- Produces:
  - Tools registered on `mcp_server`: `get_text_at_coords(x: int, y: int, w: int, h: int) -> str`, `find_text_on_screen(text: str) -> str`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_vision.py
from PIL import Image as PILImage
from echo_mcp.tools import vision


def test_find_text_on_screen_supports_multi_word_phrases(monkeypatch):
    monkeypatch.setattr(vision.ImageGrab, "grab", lambda *a, **kw: PILImage.new("RGB", (200, 200)))
    monkeypatch.setattr(
        vision.pytesseract,
        "image_to_data",
        lambda img, output_type=None: {
            "text": ["", "Save", "Changes", "Cancel"],
            "left": [0, 120, 165, 250],
            "top": [0, 45, 45, 45],
        },
    )

    assert vision.find_text_on_screen("Save Changes") == "120,45"
    assert vision.find_text_on_screen("cancel") == "250,45"
    assert vision.find_text_on_screen("Missing Button") == "Not found"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_vision.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'echo_mcp.tools.vision'`).

- [ ] **Step 3: Implement `src/echo_mcp/tools/vision.py`**

Implement `get_text_at_coords` and `find_text_on_screen`:
- In `find_text_on_screen(text: str)`, split `text.strip().lower().split()` into query tokens. Filter `(word, left, top)` tuples from `pytesseract.image_to_data` ignoring empty/whitespace words. If `len(tokens) == 1`, check substring match; if multi-word, check contiguous sliding window match (`tokens[k] in words[i + k].lower()`) and return `f"{left},{top}"` of the first token in the phrase.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_vision.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/echo_mcp/tools/vision.py tests/test_vision.py
git commit -m "fix(vision): support multi-word phrase matching in find_text_on_screen"
```

---

### Task 5: System, Window, Process & Volume Tools

**Files:**
- Create: `src/echo_mcp/tools/system.py`
- Test: `tests/test_system_tools.py`

**Interfaces:**
- Consumes: `echo_mcp.server.mcp_server`, `echo_mcp.safety.require_unsafe`
- Produces:
  - Tools registered on `mcp_server`: `set_volume`, `get_window_geometry`, `close_all_windows_by_title`, `system_power`, `ping`, `get_process_stats`, `wait_for_process`, `get_active_window_info`, `kill_process`, `get_system_health`, `launch_application`, `list_all_windows`, `focus_window`, `maximize_window`, `minimize_window`, `list_processes`, `get_disk_usage`, `wait`, `get_clipboard`, `set_clipboard`, `open_url`, `get_environment_variable`, `list_network_interfaces`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_system_tools.py
import socket
from types import SimpleNamespace
from echo_mcp.tools import system


def test_get_process_stats_handles_none_names_and_nonzero_cpu(monkeypatch):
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
    monkeypatch.delenv("ECHO_MCP_ALLOW_UNSAFE", raising=False)
    assert system.system_power("shutdown").startswith("Blocked:")
    assert system.kill_process("notepad.exe").startswith("Blocked:")
    assert system.launch_application("calc.exe").startswith("Blocked:")
    assert system.get_environment_variable("SECRET_KEY").startswith("Blocked:")


def test_ping_uses_platform_count_flag(monkeypatch):
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(system.subprocess, "run", fake_run)
    monkeypatch.setattr(system.sys, "platform", "linux")
    assert system.ping("example.com") == "Up"
    assert seen["cmd"][:3] == ["ping", "-c", "1"]


def test_list_network_interfaces_uses_af_inet(monkeypatch):
    monkeypatch.setattr(
        system.psutil,
        "net_if_addrs",
        lambda: {"eth0": [SimpleNamespace(family=socket.AF_INET, address="192.168.1.10")]},
    )
    assert "eth0: 192.168.1.10" in system.list_network_interfaces()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_system_tools.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'echo_mcp.tools.system'`).

- [ ] **Step 3: Implement `src/echo_mcp/tools/system.py`**

Implement:
- Guard `pygetwindow` import (`try: import pygetwindow as gw except Exception: gw = None`) and Windows-only `pycaw`/`comtypes` usage inside `set_volume()` when `sys.platform == "win32"`, so importing `system.py` never crashes on non-Windows.
- In `set_volume(level)`: clamp `0..100`, try `pyvolume.custom(percent=level)` and fallback/accurate error message `'Err: pyvolume package is not installed. Please install it using "pip install pyvolume"'` (or `pycaw` endpoint volume on Windows if `pyvolume` is unavailable).
- Gate `system_power`, `kill_process`, `launch_application`, and `get_environment_variable` via `if err := require_unsafe("..."): return err`. In `system_power`, use `subprocess.run(["shutdown", ...], check=True)` instead of `os.system`.
- In `get_process_stats` and `wait_for_process`, safely check `(p.info.get("name") or "").lower() == name.lower()`, and call `p.cpu_percent(interval=0.1)` on match.
- In `ping(host)`, use `"-n"` when `sys.platform == "win32"` else `"-c"`, with `timeout=10`.
- In `list_network_interfaces()`, filter `s.family == socket.AF_INET`.
- Wrap `list_all_windows`, `list_processes`, `get_disk_usage`, `wait`, `open_url`, `list_network_interfaces` in `try/except`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_system_tools.py -v`
Expected: PASS (4 tests passed).

- [ ] **Step 5: Commit**

```bash
git add src/echo_mcp/tools/system.py tests/test_system_tools.py
git commit -m "fix(system): guard non-Windows imports, fix process stats, add safety gates and error handling"
```

---

### Task 6: Filesystem & Safe Download Tools

**Files:**
- Create: `src/echo_mcp/tools/filesystem.py`
- Test: `tests/test_filesystem.py`

**Interfaces:**
- Consumes: `echo_mcp.server.mcp_server`, `echo_mcp.safety.{require_unsafe, resolve_workspace_path, validate_download_url}`
- Produces:
  - Tools registered on `mcp_server`: `list_directory`, `read_file_content`, `write_to_file`, `delete_file`, `create_directory`, `download_file`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_filesystem.py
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
    monkeypatch.setattr("echo_mcp.safety.socket.getaddrinfo", lambda *a, **kw: [(2, 1, 6, "", ("93.184.216.34", 0))])

    class FakeResp:
        status_code = 404
        def raise_for_status(self):
            raise RuntimeError("404 Not Found")
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    monkeypatch.setattr(filesystem.requests, "get", lambda url, stream=True, timeout=30: FakeResp())
    res = filesystem.download_file("https://example.com/missing.bin", str(out))
    assert res.startswith("Err:")
    assert not out.exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_filesystem.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'echo_mcp.tools.filesystem'`).

- [ ] **Step 3: Implement `src/echo_mcp/tools/filesystem.py`**

Implement all 6 tools:
- Route every path through `resolve_workspace_path(path)`.
- Gate `delete_file` with `require_unsafe("delete_file")`.
- In `download_file(url, path)`: call `validate_download_url(url)`, resolve `dest = resolve_workspace_path(path)`, call `with requests.get(url, stream=True, timeout=30) as r: r.raise_for_status() ...` writing only after status succeeds.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_filesystem.py -v`
Expected: PASS (2 tests passed).

- [ ] **Step 5: Commit**

```bash
git add src/echo_mcp/tools/filesystem.py tests/test_filesystem.py
git commit -m "fix(filesystem): enforce workspace paths, unsafe gating, and HTTP validation in download_file"
```

---

### Task 7: Browser Automation Tools & `main.py` Wiring

**Files:**
- Create: `src/echo_mcp/tools/browser.py`
- Modify: `src/echo_mcp/main.py:1-982`
- Test: `tests/test_browser.py`

**Interfaces:**
- Consumes: `echo_mcp.server.mcp_server`, `echo_mcp.safety.resolve_workspace_path`
- Produces:
  - `get_browser(headless: bool = False)` and `close_browser() -> None`
  - Tools registered on `mcp_server`: `browser_open`, `browser_navigate`, `browser_find_element`, `browser_click`, `browser_fill_form`, `browser_extract_text`, `browser_screenshot`, `browser_get_page_source`, `browser_execute_script`, `browser_wait_for_element`, `browser_get_title`, `browser_get_url`, `browser_close`, `browser_scroll`, `web_scrape_to_file`
  - `echo_mcp.main.main() -> None`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_browser.py
from echo_mcp.tools import browser as browser_mod


def test_browser_open_applies_headless_option(monkeypatch):
    captured = {}

    class FakeOptions:
        def __init__(self):
            self.args = []
        def add_argument(self, arg):
            self.args.append(arg)

    class FakeDriver:
        current_url = "about:blank"
        def quit(self):
            pass

    monkeypatch.setattr(browser_mod.webdriver, "ChromeOptions", FakeOptions)
    monkeypatch.setattr(browser_mod, "Service", lambda path: path)
    monkeypatch.setattr(browser_mod, "ChromeDriverManager", lambda: type("M", (), {"install": lambda self: "chromedriver"})())

    def fake_chrome(service=None, options=None):
        captured["args"] = options.args
        return FakeDriver()

    monkeypatch.setattr(browser_mod.webdriver, "Chrome", fake_chrome)
    browser_mod._browser = None

    assert browser_mod.browser_open(headless=True) == "Browser opened"
    assert "--headless=new" in captured["args"]
    browser_mod.close_browser()


def test_close_browser_resets_singleton_even_if_quit_raises():
    class DeadDriver:
        def quit(self):
            raise RuntimeError("session gone")

    browser_mod._browser = DeadDriver()
    browser_mod.close_browser()
    assert browser_mod._browser is None


def test_dead_session_recovers_on_next_get_browser(monkeypatch):
    class DeadDriver:
        @property
        def current_url(self):
            raise browser_mod.WebDriverException("chrome died")
        def quit(self):
            raise browser_mod.WebDriverException("already dead")

    class FreshDriver:
        current_url = "https://example.com"

    browser_mod._browser = DeadDriver()
    monkeypatch.setattr(browser_mod.webdriver, "Chrome", lambda service=None, options=None: FreshDriver())
    monkeypatch.setattr(browser_mod, "Service", lambda path: path)
    monkeypatch.setattr(browser_mod, "ChromeDriverManager", lambda: type("M", (), {"install": lambda self: "chromedriver"})())

    drv = browser_mod.get_browser()
    assert isinstance(drv, FreshDriver)
    browser_mod._browser = None


def test_browser_scroll_rejects_invalid_direction():
    assert browser_mod.browser_scroll(direction="sideways").startswith("Err:")


def test_all_59_tools_registered_via_main():
    import echo_mcp.main  # noqa: F401
    from echo_mcp.server import mcp_server

    tools = mcp_server._tool_manager.list_tools()
    assert len(tools) == 59
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_browser.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'echo_mcp.tools.browser'`).

- [ ] **Step 3: Implement `src/echo_mcp/tools/browser.py` and rewrite `src/echo_mcp/main.py`**

- In `src/echo_mcp/tools/browser.py`:
  - Define single `BY_MAP = {"css": By.CSS_SELECTOR, "xpath": By.XPATH, "id": By.ID, "class": By.CLASS_NAME, "name": By.NAME}` and `_resolve_by(by: str)`.
  - `get_browser(headless: bool = False)`: if `_browser is not None`, verify liveness (`_ = _browser.current_url`); on `WebDriverException`, call `close_browser()`. If `_browser is None`, construct `webdriver.ChromeOptions()`, add `--headless=new` if `headless`, create driver.
  - `close_browser()`: wrap `_browser.quit()` in `try...except Exception: pass` + `finally: _browser = None`.
  - `browser_open(headless: bool = False)`: if `_browser is not None`, close existing session if headless mode changed or return `"Browser opened"`; call `get_browser(headless=headless)`.
  - `browser_scroll(direction: str = "down", amount: int = 3)`: validate `direction.lower() in {"up", "down"}` else return `"Err: direction must be 'up' or 'down'"`.
  - `web_scrape_to_file`: resolve `output_path` via `resolve_workspace_path`, catch `TimeoutException` specifically instead of bare `except:`.
- Rewrite `src/echo_mcp/main.py` to import `mcp_server` from `echo_mcp.server`, import `gui`, `vision`, `system`, `filesystem`, `browser` from `echo_mcp.tools`, and run `mcp_server.run()` in `main()`.

- [ ] **Step 4: Run all tool & entrypoint tests to verify they pass**

Run: `pytest tests/test_entrypoint.py tests/test_browser.py -v`
Expected: PASS (all 8 tests passed, including `len(tools) == 59`).

- [ ] **Step 5: Commit**

```bash
git add src/echo_mcp/tools/browser.py src/echo_mcp/main.py tests/test_browser.py
git commit -m "fix(browser): fix headless mode, dead-session recovery, and modularize main.py"
```

---

### Task 8: Safe IDE Config Wizard (`src/echo_mcp/config.py`) & Docs

**Files:**
- Modify: `src/echo_mcp/config.py:1-281`
- Modify: `README.md:1-78`
- Modify: `SECURITY.md:1-21`
- Test: `tests/test_config_wizard.py`

**Interfaces:**
- Produces:
  - `load_json(path: Path) -> dict` (JSONC-tolerant; raises `ValueError` on corrupt JSON rather than returning `{}`)
  - `update_mcp_file(path: Path, uvx_path: str | None = None, local: bool = False) -> None`
  - `main(argv: list[str] | None = None) -> None` supporting `--all`, `--local`, `--install-uv`, `--apps`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_config_wizard.py
import json
import pytest
from echo_mcp import config


def test_load_json_supports_jsonc_and_rejects_corrupt_json(tmp_path):
    jsonc = tmp_path / "mcp.json"
    jsonc.write_text('{\n  // comment\n  "servers": {"other": {}},\n}\n', encoding="utf-8")
    assert config.load_json(jsonc) == {"servers": {"other": {}}}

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


def test_ensure_uvx_does_not_auto_install_without_flag(monkeypatch):
    monkeypatch.setattr(config, "find_uvx", lambda: None)
    called = {"install": False}
    monkeypatch.setattr(config, "install_uv", lambda: called.__setitem__("install", True) or True)

    assert config.ensure_uvx(allow_install=False) is None
    assert called["install"] is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_config_wizard.py -v`
Expected: FAIL (`TypeError` / `AssertionError` against current `config.py`).

- [ ] **Step 3: Implement `src/echo_mcp/config.py`, `SECURITY.md`, and `README.md`**

- In `src/echo_mcp/config.py`:
  - Add `argparse` CLI flags: `--all`/`-a`, `--local` (uses `sys.executable`, `["-m", "echo_mcp"]`), `--install-uv`, `--apps` (comma-separated app names).
  - `ensure_uvx(allow_install: bool = False)` only calls `install_uv()` when `allow_install=True`.
  - `load_json(path)`: returns `{}` only if missing or whitespace-empty; strips `//` line comments, `/* ... */` block comments, and trailing commas before `json.loads()`, raising `ValueError` on invalid JSON so `update_mcp_file()` prints an error and leaves the original file untouched.
  - `update_mcp_file()` copies existing file to `<path>.bak` before writing; writes `"servers"` **only** for VS Code `mcp.json` (`"mcp.json" in path.name.lower() and "code" in str(path).lower()` or `"servers" in existing and "mcpServers" not in existing`), and `"mcpServers"` for Antigravity, Cursor, Windsurf, Claude Desktop, Cline, and Roo Code.
  - Guard `APPDATA` in `get_app_configs()`: omit Windows-only `APPDATA` paths when `os.getenv("APPDATA")` is empty.
- Update `SECURITY.md` with `0.2.x` supported table, `ECHO_MCP_ALLOW_UNSAFE` / `ECHO_MCP_WORKSPACE` safety guidance, and contact info (`hmahibala@gmail.com` matching `pyproject.toml`).
- Update `README.md` documenting local dev install (`pip install -e .`), `echo-mcp-setup --local --apps Antigravity`, safety env vars, and `>=3.11` Python requirement alignment.

- [ ] **Step 4: Run full test suite**

Run: `pytest -v`
Expected: PASS (all tests across `tests/` green).

- [ ] **Step 5: Commit**

```bash
git add src/echo_mcp/config.py README.md SECURITY.md tests/test_config_wizard.py
git commit -m "fix(config): add JSONC-safe backups, fix VS Code schema, disable silent uv install, update docs"
```

---

### Task 9: Three-Phase Rollout (Local `pip install`, Configure Antigravity, Verify & Build `dist/`)

**Files:**
- Modify (local runtime only, untracked/external): `.venv/`, `~/.gemini/config/mcp_config.json`, `dist/`

- [ ] **Step 1: Phase 1 — Create `.venv` and run `pip install -e ".[dev]"`**

Check if Python 3.12 is available via `py -3.12` or install `uv` / Python 3.12 if `python` (3.15.2) fails to install binary wheels (`opencv-python`, `pandas`, `pycaw`), create `.venv`, and run:
```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```
Verify: `.\.venv\Scripts\python.exe -c "import echo_mcp; print(echo_mcp.__version__)"` prints `0.2.0`.

- [ ] **Step 2: Phase 2 — Configure Antigravity**

Run:
```powershell
.\.venv\Scripts\echo-mcp-setup.exe --local --apps Antigravity
```
Verify:
- `~/.gemini/config/mcp_config.json.bak` exists (if `mcp_config.json` existed prior).
- `~/.gemini/config/mcp_config.json` contains `"EchoMCP"` under `"mcpServers"` pointing to `D:\Github Projects\echo-mcp\.venv\Scripts\python.exe` with `["-m", "echo_mcp"]`.

- [ ] **Step 3: Phase 3 — Run full test suite & live MCP stdio smoke test**

Run:
```powershell
.\.venv\Scripts\pytest.exe -v
```
And run a Python stdio smoke test spawning `.\.venv\Scripts\python.exe -m echo_mcp` and sending MCP `initialize` + `notifications/initialized` + `tools/list`, asserting valid JSON-RPC responses with 59 tools and zero non-JSON lines on stdout.

- [ ] **Step 4: Phase 3 — Build and check `dist/` artifacts locally**

Run:
```powershell
.\.venv\Scripts\python.exe -m build
.\.venv\Scripts\twine.exe check dist/*
```
Expected: `dist/echo_mcp-0.2.0-py3-none-any.whl` and `dist/echo_mcp-0.2.0.tar.gz` pass `twine check` (`PASSED`).

- [ ] **Step 5: Handoff PyPI release commands**

Present the manual release commands (`twine upload dist/*`, followed by `pip install --upgrade echo-mcp` and Antigravity restart) for the user to run when ready to publish `0.2.0` to PyPI.
