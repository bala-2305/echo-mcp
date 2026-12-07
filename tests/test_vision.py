from PIL import Image as PILImage


def test_find_text_on_screen_supports_multi_word_phrases(monkeypatch):
    from echo_mcp.tools import vision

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
