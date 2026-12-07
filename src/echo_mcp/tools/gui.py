"""GUI automation, screen capture, DPI awareness, and operator control tools."""

from __future__ import annotations

import base64
import ctypes
import io
import sys
import time
from typing import Any, Literal

import pyautogui
import pyperclip
from PIL import Image as PILImage
from PIL import ImageDraw, ImageGrab

from echo_mcp.server import MCPImage, mcp_server

KEY_NAME_MAP = {
    "return": "enter",
    "enter": "enter",
    "escape": "esc",
    "esc": "esc",
    "backspace": "backspace",
    "bs": "backspace",
    "delete": "delete",
    "del": "delete",
    "tab": "tab",
    "space": "space",
    "spacebar": "space",
    "up": "up",
    "down": "down",
    "left": "left",
    "right": "right",
    "page_up": "pageup",
    "pageup": "pageup",
    "page_down": "pagedown",
    "pagedown": "pagedown",
    "home": "home",
    "end": "end",
    "ctrl": "ctrl",
    "control": "ctrl",
    "alt": "alt",
    "shift": "shift",
    "win": "win",
    "super": "win",
    "cmd": "win",
    "command": "win",
}

_last_scale: tuple[float, float] = (1.0, 1.0)


def init_dpi_awareness() -> None:
    """Initialize Windows DPI awareness so pixel coordinates match physical display."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


init_dpi_awareness()
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.05


def _get_user32():
    if sys.platform != "win32":
        return None
    return ctypes.windll.user32


def normalize_key_name(k: str) -> str:
    """Normalize common key aliases to PyAutoGUI key names."""
    cleaned = k.strip().lower()
    return KEY_NAME_MAP.get(cleaned, cleaned)


def ensure_interactive_desktop() -> None:
    """Ensure the current thread is attached to the active input desktop on Windows."""
    if sys.platform != "win32":
        return
    user32 = _get_user32()
    if user32 is None:
        return
    hdesk = None
    try:
        hdesk = user32.OpenInputDesktop(0, False, 0x01FF)
        if hdesk:
            user32.SetThreadDesktop(hdesk)
    except Exception:
        pass
    finally:
        if hdesk:
            try:
                user32.CloseDesktop(hdesk)
            except Exception:
                pass


def clamp_screen_coordinates(x: int, y: int) -> tuple[int, int]:
    """Clamp coordinates to display resolution to avoid out-of-bounds errors."""
    screen_w, screen_h = pyautogui.size()
    return max(0, min(int(x), screen_w - 1)), max(0, min(int(y), screen_h - 1))


def _scale_computer_coords(coordinate: list[int]) -> tuple[int, int]:
    """Scale coordinates from the last captured screenshot space back to native pixels."""
    sx, sy = _last_scale
    raw_x = round(coordinate[0] * sx)
    raw_y = round(coordinate[1] * sy)
    return clamp_screen_coordinates(raw_x, raw_y)


def draw_cursor_on_image(img: PILImage.Image, x: int, y: int) -> PILImage.Image:
    """Draw a visible pointer crosshair at (x, y) for multimodal cursor perception."""
    draw = ImageDraw.Draw(img)
    r = 12
    draw.ellipse((x - r - 2, y - r - 2, x + r + 2, y + r + 2), outline="black", width=3)
    draw.ellipse((x - r, y - r, x + r, y + r), outline="red", width=2)
    draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill="red", outline="white", width=1)
    draw.line((x - r - 6, y, x - r + 2, y), fill="red", width=2)
    draw.line((x + r - 2, y, x + r + 6, y), fill="red", width=2)
    draw.line((x, y - r - 6, x, y - r + 2), fill="red", width=2)
    draw.line((x, y + r - 2, x, y + r + 6), fill="red", width=2)
    return img


def _grab_and_encode(
    include_cursor: bool = True,
    max_width: int = 1920,
    quality: int = 80,
    image_format: str = "JPEG",
) -> bytes:
    """Capture screenshot, apply cursor overlay, resize if needed, and encode bytes."""
    global _last_scale
    ensure_interactive_desktop()
    screenshot = ImageGrab.grab()
    orig_w, orig_h = screenshot.width, screenshot.height

    if include_cursor:
        try:
            pos = pyautogui.position()
            screenshot = draw_cursor_on_image(screenshot, pos.x, pos.y)
        except Exception:
            pass

    if max_width and orig_w > max_width:
        ratio = max_width / float(orig_w)
        new_height = max(1, int(float(orig_h) * ratio))
        screenshot = screenshot.resize((max_width, new_height), PILImage.Resampling.LANCZOS)
        _last_scale = (orig_w / float(max_width), orig_h / float(new_height))
    else:
        _last_scale = (1.0, 1.0)

    buf = io.BytesIO()
    if image_format.upper() == "PNG":
        screenshot.save(buf, format="PNG")
    else:
        screenshot.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def capture_screen(include_cursor: bool = True, max_width: int = 1920, quality: int = 80) -> MCPImage:
    """Capture screen, optionally overlay cursor, optimize resolution, and return MCP Image."""
    raw = _grab_and_encode(
        include_cursor=include_cursor,
        max_width=max_width,
        quality=quality,
        image_format="JPEG",
    )
    return MCPImage(data=raw, format="jpeg")


def safe_type_text(text: str) -> None:
    """Type Unicode text via clipboard paste while preserving prior clipboard text."""
    previous_clipboard: str | None = None
    try:
        try:
            previous_clipboard = pyperclip.paste()
        except Exception:
            previous_clipboard = None

        pyperclip.copy(text)
        time.sleep(0.05)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.05)
    except Exception:
        pyautogui.typewrite(text, interval=0.01)
    finally:
        if previous_clipboard is not None:
            try:
                pyperclip.copy(previous_clipboard)
            except Exception:
                pass


@mcp_server.tool()
def get_screen_size() -> str:
    """Get resolution."""
    try:
        return "x".join(map(str, pyautogui.size()))
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def mouse_click(x: int, y: int, button: str = "left") -> str:
    """Click (x,y)."""
    try:
        pyautogui.click(x, y, button=button)
        return f"Clicked {button} ({x},{y})"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def click_element(image_path: str, confidence: float = 0.8, retries: int = 3, delay: float = 1.0) -> str:
    """Click image template on screen."""
    not_found_exc = getattr(pyautogui, "ImageNotFoundException", Exception)
    try:
        for _ in range(retries):
            try:
                loc = pyautogui.locateCenterOnScreen(image_path, confidence=confidence)
            except not_found_exc:
                loc = None
            if loc:
                pyautogui.click(loc)
                return f"OK: {loc}"
            time.sleep(delay)
        return "Not found"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def type_text(text: str, interval: float = 0.1) -> str:
    """Type text."""
    try:
        safe_type_text(text)
        return "Typed"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def take_screenshot(
    include_cursor: bool = True,
    max_width: int = 1920,
    quality: int = 80,
    return_base64: bool = False,
) -> Any:
    """Capture screen and return as an image directly to the model's vision pipeline."""
    try:
        if return_base64:
            raw = _grab_and_encode(
                include_cursor=include_cursor,
                max_width=max_width,
                quality=quality,
                image_format="PNG",
            )
            return f"data:image/png;base64,{base64.b64encode(raw).decode()}"
        return capture_screen(include_cursor=include_cursor, max_width=max_width, quality=quality)
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def computer(
    action: Literal[
        "screenshot",
        "mouse_move",
        "left_click",
        "right_click",
        "middle_click",
        "double_click",
        "triple_click",
        "left_click_drag",
        "mouse_down",
        "mouse_up",
        "type",
        "key",
        "hotkey",
        "scroll",
        "cursor_position",
    ],
    coordinate: list[int] | None = None,
    text: str | None = None,
    key: str | None = None,
    keys: list[str] | None = None,
    button: Literal["left", "right", "middle"] = "left",
    amount: int | None = None,
    return_screenshot: bool = True,
) -> Any:
    """Unified computer control tool for autonomous agents (Anthropic/OpenAI Operator standard)."""
    try:
        ensure_interactive_desktop()
        result_msg = ""

        if action == "screenshot":
            return capture_screen(include_cursor=True)

        if action == "mouse_move":
            if not coordinate or len(coordinate) < 2:
                return "Err: coordinate [x, y] is required for mouse_move."
            x, y = _scale_computer_coords(coordinate)
            pyautogui.moveTo(x, y, duration=0.15)
            result_msg = f"Moved mouse to ({x}, {y})"

        elif action in ("left_click", "right_click", "middle_click"):
            btn = action.split("_")[0]
            if coordinate and len(coordinate) >= 2:
                x, y = _scale_computer_coords(coordinate)
                pyautogui.click(x, y, button=btn)
                result_msg = f"Clicked {btn} at ({x}, {y})"
            else:
                pyautogui.click(button=btn)
                pos = pyautogui.position()
                result_msg = f"Clicked {btn} at current position ({pos.x}, {pos.y})"

        elif action == "double_click":
            if coordinate and len(coordinate) >= 2:
                x, y = _scale_computer_coords(coordinate)
                pyautogui.doubleClick(x, y)
                result_msg = f"Double-clicked at ({x}, {y})"
            else:
                pyautogui.doubleClick()
                pos = pyautogui.position()
                result_msg = f"Double-clicked at current position ({pos.x}, {pos.y})"

        elif action == "triple_click":
            if coordinate and len(coordinate) >= 2:
                x, y = _scale_computer_coords(coordinate)
                pyautogui.tripleClick(x, y)
                result_msg = f"Triple-clicked at ({x}, {y})"
            else:
                pyautogui.tripleClick()
                pos = pyautogui.position()
                result_msg = f"Triple-clicked at current position ({pos.x}, {pos.y})"

        elif action == "left_click_drag":
            if not coordinate or len(coordinate) < 2:
                return "Err: coordinate [x, y] is required for left_click_drag."
            x, y = _scale_computer_coords(coordinate)
            pyautogui.dragTo(x, y, duration=0.3, button="left")
            result_msg = f"Dragged mouse to ({x}, {y})"

        elif action == "mouse_down":
            btn = button if button in ("left", "right", "middle") else "left"
            if coordinate and len(coordinate) >= 2:
                x, y = _scale_computer_coords(coordinate)
                pyautogui.moveTo(x, y, duration=0.1)
            pyautogui.mouseDown(button=btn)
            result_msg = f"Mouse button down: {btn}"

        elif action == "mouse_up":
            btn = button if button in ("left", "right", "middle") else "left"
            if coordinate and len(coordinate) >= 2:
                x, y = _scale_computer_coords(coordinate)
                pyautogui.moveTo(x, y, duration=0.1)
            pyautogui.mouseUp(button=btn)
            result_msg = f"Mouse button up: {btn}"

        elif action == "type":
            if text is None:
                return "Err: 'text' parameter is required for action='type'."
            safe_type_text(text)
            result_msg = f"Typed text ({len(text)} chars)"

        elif action == "key":
            target_key = key or text
            if not target_key:
                return "Err: 'key' or 'text' parameter is required for action='key'."
            norm_key = normalize_key_name(target_key)
            pyautogui.press(norm_key)
            result_msg = f"Pressed key: {norm_key}"

        elif action == "hotkey":
            combo_keys = keys
            if not combo_keys and text:
                combo_keys = [k.strip() for k in text.replace("+", " ").split()]
            if not combo_keys:
                return "Err: 'keys' or 'text' parameter is required for action='hotkey'."
            norm_keys = [normalize_key_name(k) for k in combo_keys]
            pyautogui.hotkey(*norm_keys)
            result_msg = f"Pressed hotkey: {'+'.join(norm_keys)}"

        elif action == "scroll":
            clicks = amount if amount is not None else -3
            if coordinate and len(coordinate) >= 2:
                x, y = _scale_computer_coords(coordinate)
                pyautogui.moveTo(x, y, duration=0.1)
            pyautogui.scroll(clicks * 100)
            result_msg = f"Scrolled {clicks} clicks"

        elif action == "cursor_position":
            pos = pyautogui.position()
            return f"Cursor position: [{pos.x}, {pos.y}]"

        else:
            return f"Err: Unknown action '{action}'"

        if return_screenshot:
            time.sleep(0.15)
            post_img = capture_screen(include_cursor=True)
            return [result_msg, post_img]

        return result_msg
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def move_mouse(x: int, y: int, duration: float = 0.5) -> str:
    """Move mouse."""
    try:
        pyautogui.moveTo(x, y, duration=duration)
        return f"Moved ({x},{y})"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def mouse_drag(x: int, y: int, duration: float = 0.5) -> str:
    """Drag mouse."""
    try:
        pyautogui.dragTo(x, y, duration=duration)
        return f"Dragged ({x},{y})"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def mouse_scroll(clicks: int) -> str:
    """Scroll wheel."""
    try:
        pyautogui.scroll(clicks)
        return f"Scrolled {clicks}"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def press_key(key: str) -> str:
    """Press key."""
    try:
        pyautogui.press(normalize_key_name(key))
        return f"Pressed {key}"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def hotkey(keys: list[str]) -> str:
    """Hotkey combo."""
    try:
        norm = [normalize_key_name(k) for k in keys]
        pyautogui.hotkey(*norm)
        return f"Pressed {'+'.join(keys)}"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def mouse_double_click(x: int, y: int) -> str:
    """Double click."""
    try:
        pyautogui.doubleClick(x, y)
        return f"Double click ({x},{y})"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def get_mouse_position() -> str:
    """Get (x,y)."""
    try:
        return str(pyautogui.position())
    except Exception as e:
        return f"Err: {e}"
