"""Speech-to-text check (v1.6): talk to Jarvis's real ears and see what it heard, how, and how fast.

  python usertests/stt.py                      push-to-talk like Jarvis: Enter = start, speak, Enter = stop (q to quit)
  python usertests/stt.py --engine local       same, local engine only (Parakeet on your CPU, no internet)
  python usertests/stt.py --offline            pretend the cloud is down: watch it fall back to local
  python usertests/stt.py --wav clip.wav       one turn from a 16 kHz mono recording instead of the mic
  python usertests/stt.py --continuous         keep transcribing live until Ctrl+C (cloud; add --engine local)

Push-to-talk shows live text while you speak ("…"), then the final line with the engine used, any
name repairs (names come from ~/.jarvis/config/vocab.txt), confidence, mic health and timings.
Writes nothing (only creates vocab.txt with a starter list the first time, if it is missing).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import signal  # noqa: E402

import numpy as np  # noqa: E402

from jarvis.audio.capture import Mic, WavSource  # noqa: E402
from jarvis.core import config  # noqa: E402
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


def main() -> int:
    """Parse options, run the chosen mode, print the report."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--engine", choices=["auto", "cloud", "local"], help="default: stt.engine from your config")
    parser.add_argument("--offline", action="store_true", help="use a wrong cloud key to show the local fallback")
    parser.add_argument("--wav", help="one turn from this recording instead of the mic")
    parser.add_argument("--continuous", action="store_true", help="transcribe live until Ctrl+C")
    args = parser.parse_args()
    if args.offline:
        os.environ["ASSEMBLYAI_API_KEY"] = "offline-test"  # the environment wins over keyring/secrets.env
    report = Report("What Jarvis hears, and how", requires="microphone (or --wav), cloud key or local model")
    asyncio.run(continuous(args, report) if args.continuous else push_to_talk(args, report))
    report.should_see = "your words, names right (add yours to vocab.txt), final text ~0.2 s after release (cloud)"
    report.next_step = "try --offline and --engine local; add your contacts to ~/.jarvis/config/vocab.txt"
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
