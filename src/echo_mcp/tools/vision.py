"""OCR and screen text-search tools."""

from __future__ import annotations

import pytesseract
from PIL import ImageGrab

from echo_mcp.server import mcp_server


@mcp_server.tool()
def get_text_at_coords(x: int, y: int, w: int, h: int) -> str:
    """OCR text in region."""
    try:
        img = ImageGrab.grab(bbox=(x, y, x + w, y + h))
        return pytesseract.image_to_string(img).strip()
    except Exception as e:
        return f"Err: {e}"


@mcp_server.tool()
def find_text_on_screen(text: str) -> str:
    """Find text coords via OCR (supports single words and multi-word phrases)."""
    try:
        query_tokens = [tok.lower() for tok in text.strip().split() if tok]
        if not query_tokens:
            return "Not found"

        img = ImageGrab.grab()
        data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
        words: list[tuple[str, int, int]] = [
            (word.strip().lower(), int(data["left"][i]), int(data["top"][i]))
            for i, word in enumerate(data.get("text", []))
            if word and word.strip()
        ]

        if len(query_tokens) == 1:
            needle = query_tokens[0]
            for word, left, top in words:
                if needle in word:
                    return f"{left},{top}"
            return "Not found"

        span = len(query_tokens)
        for i in range(len(words) - span + 1):
            if all(query_tokens[k] in words[i + k][0] for k in range(span)):
                return f"{words[i][1]},{words[i][2]}"
        return "Not found"
    except Exception as e:
        return f"Err: {e}"
