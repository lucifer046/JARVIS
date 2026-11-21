"""Speech-to-text check (v1.6): talk to Jarvis's real ears and see what it heard, how, and how fast.

  python usertests/stt.py                      push-to-talk like Jarvis: Enter = start, speak, Enter = stop (q to quit)
  python usertests/stt.py --engine local       same, local engine only (Parakeet on your CPU, no internet)
  python usertests/stt.py --offline            pretend the cloud is down: watch it fall back to local
  python usertests/stt.py --wav clip.wav       one turn from a 16 kHz mono recording instead of the mic
  python usertests/stt.py --continuous         keep transcribing live until Ctrl+C (cloud; add --engine local)
  python usertests/stt.py --record             record the test phrases (English + Hinglish) once, in your voice
  python usertests/stt.py --phrases [FOLDER]   run every recorded phrase through both ears (AssemblyAI + Groq
                                               Whisper, D132) and count empty and wrong results for each

Two ears (D132): every turn also goes to Groq Whisper; the line "ears:" shows what AssemblyAI alone heard, what
Groq heard (and its language), and why the referee chose. --record writes WAV + text files to
~/.jarvis/data/phrases/ (your own voice, kept only on this PC; delete the folder any time).

Push-to-talk shows live text while you speak ("…"), then the final line with the engine used, any
name repairs (names come from ~/.jarvis/config/vocab.txt), confidence, mic health and timings.
Writes nothing except with --record (only creates vocab.txt with a starter list the first time, if it is missing).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import signal  # noqa: E402
import wave  # noqa: E402

import numpy as np  # noqa: E402

from jarvis.audio.capture import Mic, WavSource  # noqa: E402
from jarvis.brain.fastpath import hinglish  # noqa: E402
from jarvis.core import config, paths  # noqa: E402
from jarvis.stt import repair  # noqa: E402
from jarvis.stt.cloud import CloudSession  # noqa: E402
from jarvis.stt.listen import Heard, Listener  # noqa: E402
from jarvis.stt.local import Parakeet  # noqa: E402
from usertests.harness import Report  # noqa: E402


def show_partial(text: str) -> None:
    """Rewrite the current terminal line with the live (still changing) text."""
    width = shutil.get_terminal_size().columns - 4
    sys.stdout.write("\r\033[K… " + text[-width:])
    sys.stdout.flush()


def show_heard(heard: Heard, report: Report, turn: int) -> None:
    """Print one finished turn and add it to the report."""
    sys.stdout.write("\r\033[K")
    print(f"✔ {heard.text or '(nothing heard)'}")
    details = [f"engine {heard.engine or '-'}", f"confidence {heard.confidence}", f"{heard.audio_s} s audio",
               f"mic {heard.mic.get('verdict')} (peak {heard.mic.get('peak_db')} dB)"]
    if heard.repaired:
        details.append(f"repaired {heard.repaired} (heard {heard.raw!r})")
    if heard.unsure:
        details.append("UNSURE: Jarvis would ask 'Did you say …?'")
    if heard.note:
        details.append(heard.note)
    print("   " + " · ".join(details))
    if heard.referee:
        second = heard.second or {}
        print(f"   ears: AssemblyAI {heard.cloud or heard.raw!r} · Groq {second.get('text', '-')!r} "
              f"({second.get('language') or '-'}, {second.get('ms')} ms) · referee: {heard.referee}")
    print("   timings ms: " + ", ".join(f"{k} {v}" for k, v in heard.timings.items() if v is not None) + "\n")
    report.details.append(f"turn {turn}: {heard.text!r} via {heard.engine or 'nothing'} {heard.repaired or ''}")
    for name, value in heard.timings.items():
        if value is not None:
            report.timings[f"turn {turn}: {name}"] = value


async def push_to_talk(args, report: Report) -> None:
    """Turns exactly like the daemon does them; Enter plays the role of the talk key."""
    source = (lambda: WavSource(args.wav)) if args.wav else Mic
    listener = Listener(on_partial=show_partial, source_factory=source, engine=args.engine)
    loop = asyncio.get_running_loop()
    print(f"engine: {args.engine or config.get('stt.engine')} · {len(repair.keyterms())} names from "
          f"{repair.vocab_file()}\n")
    turn = 0
    while True:
        if args.wav:
            print(f"Playing {args.wav} in as if you were speaking…")
        else:
            answer = await loop.run_in_executor(None, input, "Press Enter, then speak (q + Enter to quit) ")
            if answer.strip().lower() == "q":
                return
        try:
            await listener.start()
        except RuntimeError as error:
            report.fail(str(error))
            return
        if args.wav:
            while not listener.source.finished:
                await asyncio.sleep(0.05)
        else:
            print("Listening… press Enter when you're done.")
            await loop.run_in_executor(None, input, "")  # the second Enter = releasing the talk key
        turn += 1
        show_heard(await listener.stop(), report, turn)
        if args.wav:
            return


async def continuous(args, report: Report) -> None:
    """Keep transcribing until Ctrl+C. Cloud: one long session. Local: re-read the last 8 s twice a second."""
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    loop.add_signal_handler(signal.SIGINT, stop.set)
    mic = Mic()
    if args.engine == "local":
        parakeet, audio = Parakeet(), bytearray()
        print("Loading the local model (~2 s)…")
        await loop.run_in_executor(None, parakeet.load)
        mic.start(audio.extend)
        print("Speak — Ctrl+C to stop.\n")
        while not stop.is_set():
            await asyncio.sleep(0.5)
            recent = bytes(audio[-16000 * 2 * 8:])
            if np.abs(np.frombuffer(recent, np.int16)).max(initial=0) > 1500:  # only while someone is talking
                show_partial(await loop.run_in_executor(None, parakeet.decode, recent))
    else:
        key = config.secret("ASSEMBLYAI_API_KEY")
        if not key:
            report.fail("no ASSEMBLYAI_API_KEY (use --engine local)")
            return
        session = CloudSession(key, repair.keyterms(), on_partial=show_partial,
                               on_final=lambda text: print(f"\r\033[K✔ {text}"))
        await session.open()
        report.timings["connect to AssemblyAI"] = session.connect_ms
        mic.start(session.feed)
        print("Connected. Speak — Ctrl+C to stop.\n")
        await stop.wait()
        mic.stop()
        await session.finish()
        if session.closing:
            await session.closing
    mic.stop()
    report.details.append("continuous mode ended")


# ---------- the phrase set (D132 measurement) ----------

PHRASES = [  # English and Hinglish commands the owner really uses (from turns.jsonl), short ones first
    "skip", "next", "yes", "close the chat", "open whatsapp", "volume up", "switch to workspace five",
    "close whatsapp and then switch to workspace one", "check my whatsapp", "reply to them saying I will be late",
    "what's playing", "set a timer for ten minutes", "take a screenshot", "pause the music",
    "WhatsApp kholo", "Chrome band karo", "awaaz badhao", "awaaz kam karo", "gaana band karo",
    "workspace teen pe jao", "workspace 5 pe jao aur wahan WhatsApp open karo", "YouTube pe gaana chalao",
    "mera WhatsApp check karo", "kya chal raha hai",
]


def phrase_folder(given: str | None) -> Path:
    """Where recorded phrases live: the given folder, else ~/.jarvis/data/phrases/."""
    return Path(given).expanduser() if given else paths.folder("data") / "phrases"


async def record(args, report: Report) -> None:
    """Record each test phrase from the mic: Enter = start, Enter = stop. Saves NN.wav + NN.txt (what was meant)."""
    folder = phrase_folder(args.phrases)
    folder.mkdir(parents=True, exist_ok=True)
    loop = asyncio.get_running_loop()
    print(f"Recording {len(PHRASES)} phrases into {folder}. Say each one the way you talk to Jarvis.\n")
    for number, phrase in enumerate(PHRASES, 1):
        question = f"{number:02d}. \"{phrase}\"  Enter = start (s = skip, q = quit) "
        answer = (await loop.run_in_executor(None, input, question)).strip().lower()
        if answer == "q":
            break
        if answer == "s":
            continue
        audio = bytearray()
        mic = Mic()
        await loop.run_in_executor(None, mic.start, audio.extend, loop)
        await loop.run_in_executor(None, input, "   speaking… Enter when done ")
        await asyncio.sleep(0.3)  # the same tail Jarvis keeps after the key comes up
        await loop.run_in_executor(None, mic.stop)
        with wave.open(str(folder / f"{number:02d}.wav"), "wb") as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(16000)
            file.writeframes(bytes(audio))
        (folder / f"{number:02d}.txt").write_text(phrase + "\n", encoding="utf-8")
        report.details.append(f"recorded {number:02d}: {phrase} ({len(audio) / 32000:.1f} s)")


_NUMBER_WORDS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten".split())}


def same_words(text: str) -> list[str]:
    """Words for comparing a transcript with what was meant: Roman letters, loose Hinglish spelling, digits."""
    roman = hinglish.romanise(text).lower()
    return [_NUMBER_WORDS.get(w, hinglish._loose(w)) for w in re.findall(r"[\w']+", roman)]


async def phrases(args, report: Report) -> None:
    """Every recorded phrase through the real listener (both ears), at real-time speed; then the counts."""
    folder = phrase_folder(args.phrases)
    clips = sorted(folder.glob("*.wav"))
    if not clips:
        report.fail(f"no recordings in {folder} (run --record first)")
        return
    rows, current = [], {}

    def source() -> WavSource:
        """The clip being tested, plus the 0.3 s tail the real mic keeps after the key comes up."""
        wav = WavSource(current["clip"])
        wav.data += bytes(int(32000 * float(config.get("stt.tail_s"))))
        return wav

    listener = Listener(source_factory=source, engine=args.engine)  # one listener: the session is reused
    for clip in clips:
        meant = (clip.with_suffix(".txt").read_text(encoding="utf-8").strip()
                 if clip.with_suffix(".txt").exists() else "")
        current["clip"] = clip
        await listener.start()
        while not listener.source.finished:
            await asyncio.sleep(0.05)
        heard = await listener.stop()
        cloud = heard.cloud if heard.referee else (heard.raw if heard.engine == "cloud" else "")
        rows.append((meant, cloud, heard.text, heard.timings.get("final_after_release")))
        mark = "✔" if same_words(heard.text) == same_words(meant) else "✘"
        print(f"{mark} {clip.name}: meant {meant!r}\n   AssemblyAI {cloud!r} · chosen {heard.text!r} via "
              f"{heard.engine or '-'} ({heard.referee or '-'}) · {heard.timings.get('final_after_release')} ms")
    await asyncio.sleep(3)  # let the last fast-path measurement finish before the session closes
    await listener.cancel()
    for label, index in (("AssemblyAI alone", 1), ("two ears + referee", 2)):
        empty = sum(not row[index].strip() for row in rows)
        wrong = sum(bool(row[index].strip()) and same_words(row[index]) != same_words(row[0]) for row in rows)
        report.details.append(f"{label}: {empty} empty, {wrong} wrong, {len(rows) - empty - wrong} right "
                              f"of {len(rows)}")
    waits = sorted(row[3] for row in rows if row[3] is not None)
    if waits:
        report.timings["median text after release"] = waits[len(waits) // 2]
        report.timings["slowest text after release"] = waits[-1]


def main() -> int:
    """Parse options, run the chosen mode, print the report."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--engine", choices=["auto", "cloud", "local"], help="default: stt.engine from your config")
    parser.add_argument("--offline", action="store_true", help="use a wrong cloud key to show the local fallback")
    parser.add_argument("--wav", help="one turn from this recording instead of the mic")
    parser.add_argument("--continuous", action="store_true", help="transcribe live until Ctrl+C")
    parser.add_argument("--record", action="store_true", help="record the test phrases (writes ~/.jarvis/data/phrases)")
    parser.add_argument("--phrases", nargs="?", const="", default=None, metavar="FOLDER",
                        help="run the recorded phrases through both ears (default folder: ~/.jarvis/data/phrases)")
    args = parser.parse_args()
    if args.offline:
        os.environ["ASSEMBLYAI_API_KEY"] = "offline-test"  # the environment wins over keyring/secrets.env
    report = Report("What Jarvis hears, and how", requires="microphone (or --wav), cloud key or local model")
    if args.record:
        mode = record
    elif args.phrases is not None:
        mode = phrases
    else:
        mode = continuous if args.continuous else push_to_talk
    asyncio.run(mode(args, report))
    report.should_see = "your words, names right (add yours to vocab.txt), final text ~0.2 s after release (cloud)"
    report.next_step = "try --offline and --engine local; add your contacts to ~/.jarvis/config/vocab.txt"
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
