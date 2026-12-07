"""Selenium browser automation and scraping tools."""

from __future__ import annotations

import base64
import os

import pandas as pd
from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

from echo_mcp.safety import resolve_workspace_path
from echo_mcp.server import mcp_server

BY_MAP = {
    "css": By.CSS_SELECTOR,
    "xpath": By.XPATH,
    "id": By.ID,
    "class": By.CLASS_NAME,
    "name": By.NAME,
}

_browser = None
_browser_headless: bool = False


def _resolve_by(by: str):
    return BY_MAP.get(by, By.CSS_SELECTOR)


def close_browser() -> None:
    """Close browser instance and always reset singleton state."""
    global _browser, _browser_headless
    if _browser is not None:
        try:
            _browser.quit()
        except Exception:
            pass
        finally:
            _browser = None
            _browser_headless = False


def get_browser(headless: bool = False):
    """Get or create a live Selenium Chrome instance, recovering from dead sessions."""
    global _browser, _browser_headless
    if _browser is not None:
        try:
            _ = _browser.current_url
            return _browser
        except WebDriverException:
            close_browser()

    options = webdriver.ChromeOptions()
    if headless:
        options.add_argument("--headless=new")
    service = Service(ChromeDriverManager().install())
    _browser = webdriver.Chrome(service=service, options=options)
    _browser_headless = headless
    return _browser


@mcp_server.tool()
def browser_open(headless: bool = False) -> str:
    """Open Chrome browser."""
    try:
        if _browser is not None and _browser_headless != headless:
            close_browser()
        get_browser(headless=headless)
        return "Browser opened"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def browser_navigate(url: str) -> str:
    """Navigate to URL."""
    try:
        browser = get_browser()
        browser.get(url)
        return f"Navigated to {url}"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def browser_find_element(selector: str, by: str = "css") -> str:
    """Find element by selector (css|xpath|id|class|name)."""
    try:
        browser = get_browser()
        element = browser.find_element(_resolve_by(by), selector)
        return f"Found: {element.tag_name} - {element.text[:50] if element.text else 'no text'}"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def browser_click(selector: str, by: str = "css") -> str:
    """Click element."""
    try:
        browser = get_browser()
        element = browser.find_element(_resolve_by(by), selector)
        element.click()
        return "Clicked"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def browser_fill_form(selector: str, text: str, by: str = "css", clear: bool = True) -> str:
    """Fill form field with text."""
    try:
        browser = get_browser()
        element = browser.find_element(_resolve_by(by), selector)
        if clear:
            element.clear()
        element.send_keys(text)
        return "Filled"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def browser_extract_text(selector: str, by: str = "css") -> str:
    """Extract text from element."""
    try:
        browser = get_browser()
        element = browser.find_element(_resolve_by(by), selector)
        return element.text
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def browser_screenshot() -> str:
    """Capture page screenshot -> base64 PNG."""
    try:
        browser = get_browser()
        screenshot = browser.get_screenshot_as_png()
        return f"data:image/png;base64,{base64.b64encode(screenshot).decode()}"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def browser_get_page_source() -> str:
    """Get HTML source of page."""
    try:
        browser = get_browser()
        return browser.page_source
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def browser_execute_script(script: str) -> str:
    """Execute JavaScript on page."""
    try:
        browser = get_browser()
        result = browser.execute_script(script)
        return str(result)
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def browser_wait_for_element(selector: str, by: str = "css", timeout: int = 10) -> str:
    """Wait for element to appear (up to timeout seconds)."""
    try:
        browser = get_browser()
        WebDriverWait(browser, timeout).until(
            EC.presence_of_element_located((_resolve_by(by), selector))
        )
        return "Element found"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def browser_get_title() -> str:
    """Get page title."""
    try:
        browser = get_browser()
        return browser.title
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def browser_get_url() -> str:
    """Get current URL."""
    try:
        browser = get_browser()
        return browser.current_url
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def browser_close() -> str:
    """Close browser."""
    try:
        close_browser()
        return "Browser closed"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def browser_scroll(direction: str = "down", amount: int = 3) -> str:
    """Scroll page (up/down)."""
    try:
        dir_norm = direction.strip().lower()
        if dir_norm not in {"up", "down"}:
            return "Err: direction must be 'up' or 'down'"
        browser = get_browser()
        delta = amount * 100 if dir_norm == "down" else -amount * 100
        browser.execute_script(f"window.scrollBy(0, {delta});")
        return f"Scrolled {dir_norm}"
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def web_scrape_to_file(url: str, selector: str, output_path: str, by: str = "css") -> str:
    """Scrape elements by selector and save to file (.xlsx, .csv, .json, .txt)."""
    try:
        dest = resolve_workspace_path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        browser = get_browser()
        browser.get(url)
        loc_by = _resolve_by(by)

        try:
            WebDriverWait(browser, 10).until(
                EC.presence_of_element_located((loc_by, selector))
            )
        except TimeoutException:
            pass

        elements = browser.find_elements(loc_by, selector)
        if not elements:
            return "No elements found matching the selector."

        data = []
        for el in elements:
            text = el.text.strip()
            if text:
                data.append({"text": text, "tag": el.tag_name})

        if not data:
            return "Elements found, but no text extracted."

        df = pd.DataFrame(data)
        ext = os.path.splitext(str(dest))[1].lower()
        if ext == ".xlsx":
            df.to_excel(dest, index=False)
        elif ext == ".csv":
            df.to_csv(dest, index=False)
        elif ext == ".json":
            df.to_json(dest, orient="records", indent=4)
        else:
            with open(dest, "w", encoding="utf-8") as f:
                for item in data:
                    f.write(item["text"] + "\n")

        return f"Saved {len(data)} items to {dest}"
    except Exception as e:
        return f"Err: {e}"
