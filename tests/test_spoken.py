"""How text is said (jarvis/tts/spoken.py, F282): code, tags, symbols, maths, links and file names in the words a person
would use. Pure text in, text out: no voice model."""

import numpy as np
import pytest

from jarvis.tts.spoken import spoken


@pytest.mark.parametrize(("written", "said"), [
    # tags (the owner, 12-02: "script tag", never "less than script greater than")
    ("Put it in the <script> section.", "Put it in the script section."),
    ("Use <script setup> here", "Use script setup tag here"),
    ("It ends with </script>.", "It ends with closing script tag."),
    ("for example a <template>, a <script> and a <style> block.",
     "for example a template tag, a script tag and a style block."),
    ('Add <div class="box" hidden> there', "Add div tag there"),
    ("a <br/> and <my-card>", "a br tag and my card tag"),
    ("A List<String> is typed", "A List of String is typed"),
    # code
    ("the catch() method", "the catch method"),
    ("created() runs first", "created function runs first"),
    ("the advantage(s) of it", "the advantages of it"),
    ("console.log prints it", "console dot log prints it"),
    ("localStorage and session_id", "local Storage and session id"),
    ("resolve(\"Matched\") runs", "resolve with Matched runs"),
    ("Use `v-model` here", "Use v-model here"),
    # comparisons and operators
    ("a === b, not a == b", "a triple equals b, not a double equals b"),
    ("x >= 5 and y <= 3", "x greater than or equal to 5 and y less than or equal to 3"),
    ("if a < b or c > d", "if a less than b or c greater than d"),
    ("a !== b", "a not triple equals b"),
    ("x => x + 1", "x arrow x plus 1"),
    ("a && b || c", "a and b or c"),
    ("x = 5", "x equals 5"),
    # languages and files
    ("C++ and C# and Node.js", "C plus plus and C sharp and Node J S"),
    ("open main.py", "open main dot P Y"),
    ("a .vue file", "a dot vue file"),
    ("see ~/.jarvis/logs/jarvis.log now", "see jarvis dot log now"),
    # maths
    ("E[f(X)] ≥ f(E[X])", "E of f of X greater than or equal to f of E of X"),
    ("x^2 + y²", "x squared plus y squared"),
    (r"$\frac{a}{b}$ and \sqrt{x}", "a over b and square root of x"),
    ("2 × 3 ≈ 6", "2 times 3 approximately 6"),
    # links, money, short forms
    ("see https://www.example.com/a/b?c=1.", "see example dot com."),
    ("mail me at asha@example.com", "mail me at asha at example dot com"),
    ("it costs ₹500 or $5", "it costs 500 rupees or 5 dollars"),
    ("e.g. this, i.e. that vs. those", "for example this, that is that versus those"),
    ("is/are and audio/video", "is or are and audio or video"),
    ("about ~5 minutes, 20% more, #3", "about 5 minutes, 20 percent more, number 3"),
    # found in Jarvis's own past replies
    ("in Documents/Jarvis now", "in Jarvis in Documents now"),
    ("The trace is in logs/share-trace.json.", "The trace is in share-trace dot jason."),
    ("saved Documents/a_b/delta.pdf.", "saved delta dot P D F."),
    ("Study / Revision is open, 6 / 2 is 3", "Study, Revision is open, 6 divided by 2 is 3"),
    ('df["total"] = df["a"] + df["b"]', "df total equals df a plus df b"),
    ("df.sort_values('x', ascending=False)", "df dot sort values with x, ascending equals False"),
    # markdown left over
    ("**Bold** and *soft* and `code`", "Bold and soft and code"),
    ("## Heading", "Heading"),
])
def test_text_is_said_the_way_a_person_would(written, said):
    assert spoken(written) == said


@pytest.mark.parametrize("plain", [
    "Done.", "Yes, sir. It's 3.5 hours, until then.", "I can't do that yet.", "Opening Chrome.",
    "It's 24/7, at 9 a.m.",
    "Sorry, I didn't catch that.", "JavaScript, YouTube and WhatsApp are open.", "Well (as you know), it's fine.",
    "Pass Summary: Matched", "thik hai, WhatsApp khol diya", "Version 1.38 is out on 12/02.",
])
def test_ordinary_words_are_said_as_they_are(plain):
    assert spoken(plain) == plain


def test_the_voice_says_the_spoken_form_and_the_screen_keeps_the_written_one(monkeypatch):
    """Voice.synth is the one place every word passes; captions are made before it, so they keep "<script>"."""
    from jarvis.tts import supertonic

    heard = []

    class FakeTTS:
        model = FakeModel()

        def synthesize(self, text, **_):
            """Note what the model is given."""
            heard.append(text)
            return np.full(4410, 0.5, np.float32), None

    voice = supertonic.Voice.__new__(supertonic.Voice)
    voice.tts, voice.speed, voice.name, voice.rate, voice.memory = FakeTTS(), 1.0, "M1", 44100, {}
    voice.style, voice.steps = None, 8
    voice.synth("Use the <script> tag.")
    assert heard == ["Use the script tag."]
    assert voice.synth("```").size > 0 and len(heard) == 1  # nothing to say: a short silence, not a made-up sound


def test_the_marks_taken_out_of_a_brains_words_leave_code_alone():
    """"C#" was read as "C": every # and * was dropped before the voice saw the text."""
    from jarvis.services.brain_turn import NOT_SPOKEN

    assert NOT_SPOKEN.sub("", "**C#** and `a * b`\n## Next") == "C# and a * b\nNext"


def test_decorative_letters_are_said_as_plain_ones():
    """F322 (12-04 19:29): WhatsApp names in maths or small-capital letters made Supertonic refuse the whole welcome
    line (and Phonon babble); they become plain letters. Hindi and accents are never touched."""
    said = spoken("1 from 𝑷𝒖𝒃𝒍𝒊𝒄 𝑻𝒆𝒂𝒎 • 𝟐𝟎𝟐𝟔, 1 from ɴᴏʀᴛʜᴡɪɴᴅ ʜᴏᴜꜱᴇ")
    assert said == "1 from Public Team • 2026, 1 from northwind house"
    assert spoken("Ｈｅｌｌｏ") == "Hello"
    assert spoken("ठीक है, café naïve.") == "ठीक है, café naïve."


class FakeModel:
    """Supertonic's model as _render uses it: only the text check (F322), which knows no Chinese."""

    class text_processor:  # noqa: N801 (named like Supertonic's attribute)
        @staticmethod
        def validate_text(text):
            """(ok, unsupported letters): CJK letters are unsupported."""
            bad = [ch for ch in text if "\u4e00" <= ch <= "\u9fff"]
            return not bad, bad


def test_letters_the_voice_cannot_say_are_left_out_not_the_whole_clause():
    """F322: one unsupported letter made Supertonic refuse the clause; now only that letter is dropped."""
    from jarvis.tts import supertonic

    heard = []

    class FakeTTS:
        model = FakeModel()

        def synthesize(self, text, **_):
            """Note what the model is given."""
            heard.append(text)
            return np.full(4410, 0.5, np.float32), None

    voice = supertonic.Voice.__new__(supertonic.Voice)
    voice.tts, voice.speed, voice.name, voice.rate, voice.memory = FakeTTS(), 1.0, "M1", 44100, {}
    voice.style, voice.steps = None, 8
    voice._render("A message from 你好 friend.")
    assert heard == ["A message from  friend."]


@pytest.mark.parametrize("text, said", [
    # F353 (12-07 22:01): the summary after a call said its times as odd sounds; the voice can't read "22:00"
    ("While you were in the call on Meet, 21:47 to 22:00.",
     "While you were in the call on Meet, nine forty-seven PM to ten PM."),
    ("Focus until 16:45.", "Focus until four forty-five PM."), ("from 22:01", "from ten oh one PM"),
    ("at 9:00 PM tomorrow", "at nine PM tomorrow"), ("at 7:30 am", "at seven thirty AM"),
    ("00:30", "twelve thirty AM"), ("12:15", "twelve fifteen PM"),
])
def test_clock_times_are_said_as_people_say_them(text, said):
    assert spoken(text) == said


@pytest.mark.parametrize("text", ["the video is at 00:12:34", "a ratio of 3:2", "version 1.10:30", "25:61"])
def test_things_that_only_look_like_times_are_left_alone(text):
    assert spoken(text) == text


def test_code_written_before_any_mark_goes_to_the_reader():
    """F464 (12-17 15:52): "tell me the code" -> "The code is on screen." and a ```python block with no FULL_MARK:
    nothing was shown and the reader stayed shut. The reply is split at its first code fence too; a mark that comes
    after the code is taken out of what is shown."""
    from jarvis.brain import orchestrator
    from jarvis.services.brain_turn import FullAnswer

    split = FullAnswer()
    reply = ["The code is on screen. It reads the left child.\n\n``", "`python\nleft = tree.children_left[0]\n",
             "```\n", orchestrator.FULL_MARK, "\nMore detail."]
    spoken = "".join(piece for chunk in reply for piece in split.feed(chunk)) + split.end()
    assert spoken.strip() == "The code is on screen. It reads the left child."
    assert split.full.startswith("```python\nleft = tree.children_left[0]") and orchestrator.FULL_MARK not in split.full
    split = FullAnswer()  # the mark first: as before, the code stays in the shown part with the rest
    spoken = "".join(split.feed(f"Short.\n{orchestrator.FULL_MARK}\n```py\nx\n```")) + split.end()
    assert spoken == "Short.\n" and split.full == "\n```py\nx\n```"
    split = FullAnswer()  # no code and no mark: all of it is spoken
    assert "".join(split.feed("Just words, no code.")) + split.end() == "Just words, no code." and not split.full
