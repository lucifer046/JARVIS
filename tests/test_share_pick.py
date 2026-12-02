"""Chrome's in-window share box read by OCR (F97, F100, F161): where its Share button is, which words of it go
in the trace. Pure functions over OCR words: no call page, no screen. Split out of test_share.py (size limit).

    uv run pytest tests/test_share_pick.py
"""

import pytest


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


# ---------- Chrome's filled buttons (F277), on a real picture of them ----------

def button_row(light: bool = False):
    """The bottom row of Chrome's real box (a test page's, 2.25 pixels a point): "Choose a different screen", Cancel,
    Share. light: the same row in a light theme. The words are what OCR reads of it: never the two buttons."""
    import gzip
    from pathlib import Path

    import numpy as np

    from jarvis.hands.screen import Word

    data = gzip.decompress((Path(__file__).parent / "share_box" / "buttons.pgm.gz").read_bytes())
    _magic, size, _maxval, pixels = data.split(b"\n", 3)
    width, height = map(int, size.split())
    grey = np.frombuffer(pixels, np.uint8, width * height).reshape(height, width)
    words = [Word("(Choose", 62, 11, 26, 64, 36, (1, 1, 1)), Word("different", 89, 95, 39, 56, 12, (1, 1, 1)),
             Word("screen)", 61, 157, 26, 61, 36, (1, 1, 1)), Word("et", 10, 362, 25, 20, 20, (2, 1, 1))]
    return (255 - grey if light else grey), words


@pytest.mark.parametrize("light", [False, True])
def test_chromes_filled_buttons_are_read_one_by_one(monkeypatch, light):
    """F277: in every logged entire-screen share OCR read neither Cancel nor Share, two filled, rounded buttons, so
    the screen agent had to look (10-15 s). Each is now given to OCR alone, as dark text on white, in a dark or a
    light theme. OCR itself is faked (tests run no programs): it answers where the dark pixels are."""
    import numpy as np

    from jarvis.actions import share_pick

    pages = []

    def read_line(page):
        """Stand-in for tesseract: the first button is Cancel, the second Share, boxed by the picture's dark part."""
        pages.append(page)
        rows, columns = np.where(page < 128)
        box = [columns.min(), rows.min(), np.ptp(columns) + 1, np.ptp(rows) + 1]
        return ("left\ttop\twidth\theight\tconf\ttext\tblock_num\tpar_num\tline_num\n"
                + "\t".join(map(str, [*box, 90, ("Cancel", "Share")[len(pages) - 1], 1, 1, 1])) + "\n")
    monkeypatch.setattr(share_pick, "_read_line", read_line)
    grey, words = button_row(light)
    assert share_pick.share_point(words) is None  # what OCR alone reads
    found = share_pick.button_words(grey, words, 0, 0, 2.25)
    assert [w.text for w in found] == ["Cancel", "Share"]
    assert all(page[0].min() == 255 and (page > 200).mean() > 0.7 for page in pages)  # mostly white, no button edge
    x, y = share_pick.share_point(found)
    assert 447 < x < 525 and 27 < y < 62  # inside the Share button, in points


def test_no_button_is_looked_for_without_chromes_own_row():
    """Nothing is guessed: without "Choose a different screen" in the window there is no row to look at."""
    from jarvis.actions import share_pick

    grey, words = button_row()
    assert share_pick.button_words(grey, words[:1], 0, 0, 2.25) == []


def test_the_box_is_answered_by_its_filled_share_button(monkeypatch):
    """answer_box: when the words alone don't show Share, the buttons are read and Share is pressed."""
    from types import SimpleNamespace

    from jarvis.actions import share_pick
    from jarvis.hands.screen import Word

    clicked = []
    monkeypatch.setattr(share_pick.hyprland, "active", lambda: SimpleNamespace(app="google-chrome"))
    monkeypatch.setattr(share_pick.screen, "read_window", lambda: ([], "Meet"))
    monkeypatch.setattr(share_pick, "read_buttons", lambda words: [Word("Cancel", 90, 300, 400, 50, 20, (1, 1, 1)),
                                                                  Word("Share", 90, 360, 400, 50, 20, (2, 1, 1))])
    monkeypatch.setattr(share_pick.keymouse, "click", lambda button, x, y: clicked.append((x, y)))
    assert share_pick.answer_box(share_pick.Target("screen")) == "Chrome's box: pressed Share"
    assert clicked == [(385, 410)]
