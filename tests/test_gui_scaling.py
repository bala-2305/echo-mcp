from types import SimpleNamespace
from PIL import Image as PILImage


def test_capture_screen_scales_computer_coordinates_on_4k(monkeypatch):
    from echo_mcp.tools import gui

    fake_img = PILImage.new("RGB", (3840, 2160), color="white")
    monkeypatch.setattr(gui, "ensure_interactive_desktop", lambda: None)
    monkeypatch.setattr(gui.ImageGrab, "grab", lambda *a, **kw: fake_img.copy())
    monkeypatch.setattr(gui.pyautogui, "position", lambda: SimpleNamespace(x=100, y=100))
    monkeypatch.setattr(gui.pyautogui, "size", lambda: (3840, 2160))

    clicks = []
    monkeypatch.setattr(
        gui.pyautogui,
        "click",
        lambda x=None, y=None, button="left": clicks.append((x, y, button)),
    )
    monkeypatch.setattr(gui.time, "sleep", lambda _: None)

    gui.capture_screen(include_cursor=False, max_width=1920, quality=80)
    res = gui.computer(action="left_click", coordinate=[960, 540], return_screenshot=False)

    assert clicks == [(1920, 1080, "left")]
    assert "1920, 1080" in res


def test_standalone_mouse_click_remains_native_and_handles_errors(monkeypatch):
    from echo_mcp.tools import gui

    clicks = []
    monkeypatch.setattr(
        gui.pyautogui,
        "click",
        lambda x, y, button="left": clicks.append((x, y, button)),
    )
    assert "Clicked" in gui.mouse_click(500, 300)
    assert clicks == [(500, 300, "left")]

    def fail(*a, **kw):
        raise RuntimeError("failsafe triggered")

    monkeypatch.setattr(gui.pyautogui, "click", fail)
    assert gui.mouse_click(0, 0).startswith("Err:")


def test_safe_type_text_restores_clipboard_even_on_error(monkeypatch):
    from echo_mcp.tools import gui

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
    from echo_mcp.tools import gui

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


def test_ensure_interactive_desktop_closes_handle(monkeypatch):
    from echo_mcp.tools import gui

    closed = []

    class FakeUser32:
        def OpenInputDesktop(self, flags, inherit, access):
            return 42

        def SetThreadDesktop(self, hdesk):
            return 1

        def CloseDesktop(self, hdesk):
            closed.append(hdesk)
            return 1

    monkeypatch.setattr(gui.sys, "platform", "win32")
    monkeypatch.setattr(gui, "_get_user32", lambda: FakeUser32())
    gui.ensure_interactive_desktop()
    assert closed == [42]
