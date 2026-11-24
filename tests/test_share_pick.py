"""Chrome's in-window share box read by OCR (F97, F100, F161): where its Share button is, which words of it go
in the trace. Pure functions over OCR words: no call page, no screen. Split out of test_share.py (size limit).

    uv run pytest tests/test_share_pick.py
"""


def test_a_missed_box_writes_only_the_boxs_own_words_to_the_trace():
    from jarvis.actions import share_pick
    from jarvis.hands.screen import Word

    words = [Word("Cancel", 90, 300, 400, 50, 20, (3, 1, 1)), Word("Entire", 90, 100, 200, 50, 10, (2, 1, 1)),
             Word("Priya", 90, 10, 10, 40, 10, (1, 1, 1))]  # a name on the call page is never written
    assert share_pick.box_words(words) == " (read: cancel@300,400 entire@100,200)"
    assert share_pick.box_words([]) == " (read: none of the box's words)"


def test_the_box_s_share_button_is_the_one_beside_cancel():
    from jarvis.actions import share_pick
    from jarvis.hands.screen import Word

    words = [Word("Share", 90, 10, 10, 40, 10, (1, 1, 1)), Word("screen", 90, 55, 10, 40, 10, (1, 1, 1)),  # Meet's
             Word("GitHub", 90, 100, 200, 50, 10, (2, 1, 1)), Word("-", 90, 152, 200, 5, 10, (2, 1, 1)),
             Word("Jarvis", 90, 160, 200, 50, 10, (2, 1, 1)),
             Word("Cancel", 90, 300, 400, 50, 20, (3, 1, 1)), Word("Share", 90, 360, 400, 50, 20, (3, 1, 1))]
    assert share_pick.share_point(words) == (385, 410)
    assert share_pick.tab_point(words, "GitHub - Jarvis") is not None
    assert share_pick.tab_point(words, "YouTube - Music") is None


def test_share_beside_cancel_is_found_by_position_when_ocr_puts_them_on_separate_lines():
    """F100 (11-21 16:33:47): tesseract's sparse mode gave each button its own line, so Share was never found."""
    from jarvis.actions import share_pick
    from jarvis.hands.screen import Word

    words = [Word("Share", 90, 10, 10, 40, 10, (1, 1, 1)),  # Meet's "Share screen" at the top: no Cancel beside it
             Word("Cancel", 90, 300, 400, 50, 20, (7, 1, 1)), Word("Share", 90, 370, 402, 50, 18, (8, 1, 1))]
    assert share_pick.share_point(words) == (395, 411)
    far = [Word("Cancel", 90, 0, 400, 50, 20, (7, 1, 1)), Word("Share", 90, 900, 400, 50, 20, (8, 1, 1))]
    assert share_pick.share_point(far) is None
