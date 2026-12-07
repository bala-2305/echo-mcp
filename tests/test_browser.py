import asyncio
import inspect


def test_browser_open_applies_headless_option(monkeypatch):
    from echo_mcp.tools import browser as browser_mod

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
    monkeypatch.setattr(
        browser_mod,
        "ChromeDriverManager",
        lambda: type("M", (), {"install": lambda self: "chromedriver"})(),
    )

    def fake_chrome(service=None, options=None):
        captured["args"] = options.args
        return FakeDriver()

    monkeypatch.setattr(browser_mod.webdriver, "Chrome", fake_chrome)
    browser_mod._browser = None

    assert browser_mod.browser_open(headless=True) == "Browser opened"
    assert "--headless=new" in captured["args"]
    browser_mod.close_browser()


def test_close_browser_resets_singleton_even_if_quit_raises():
    from echo_mcp.tools import browser as browser_mod

    class DeadDriver:
        def quit(self):
            raise RuntimeError("session gone")

    browser_mod._browser = DeadDriver()
    browser_mod.close_browser()
    assert browser_mod._browser is None


def test_dead_session_recovers_on_next_get_browser(monkeypatch):
    from echo_mcp.tools import browser as browser_mod

    class DeadDriver:
        @property
        def current_url(self):
            raise browser_mod.WebDriverException("chrome died")

        def quit(self):
            raise browser_mod.WebDriverException("already dead")

    class FreshDriver:
        current_url = "https://example.com"

    browser_mod._browser = DeadDriver()
    monkeypatch.setattr(
        browser_mod.webdriver,
        "Chrome",
        lambda service=None, options=None: FreshDriver(),
    )
    monkeypatch.setattr(browser_mod, "Service", lambda path: path)
    monkeypatch.setattr(
        browser_mod,
        "ChromeDriverManager",
        lambda: type("M", (), {"install": lambda self: "chromedriver"})(),
    )

    drv = browser_mod.get_browser()
    assert isinstance(drv, FreshDriver)
    browser_mod._browser = None


def test_dead_chromedriver_connection_error_recovers(monkeypatch):
    from echo_mcp.tools import browser as browser_mod

    class CrashedDriver:
        @property
        def current_url(self):
            raise ConnectionError("chromedriver died")

        def quit(self):
            raise ConnectionError("cannot connect")

    class FreshDriver:
        current_url = "https://example.com"

    browser_mod._browser = CrashedDriver()
    monkeypatch.setattr(
        browser_mod.webdriver,
        "Chrome",
        lambda service=None, options=None: FreshDriver(),
    )
    monkeypatch.setattr(browser_mod, "Service", lambda path: path)
    monkeypatch.setattr(
        browser_mod,
        "ChromeDriverManager",
        lambda: type("M", (), {"install": lambda self: "chromedriver"})(),
    )

    drv = browser_mod.get_browser()
    assert isinstance(drv, FreshDriver)
    browser_mod._browser = None


def test_browser_scroll_rejects_invalid_direction():
    from echo_mcp.tools import browser as browser_mod

    assert browser_mod.browser_scroll(direction="sideways").startswith("Err:")


def test_all_59_tools_registered_via_main():
    import echo_mcp.main  # noqa: F401
    from echo_mcp.server import mcp_server

    tools = (
        asyncio.run(mcp_server.list_tools())
        if inspect.iscoroutinefunction(mcp_server.list_tools)
        else mcp_server.list_tools()
    )
    assert len(tools) == 59
