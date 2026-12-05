"""Voice-out check (v1.5): hear Jarvis speak through its real speech path, and see how fast it is.

  python usertests/tts.py                                  speak a test reply clause by clause, with timings
  python usertests/tts.py --text "Opening Chrome" --voice F2 --speed 1.1 --steps 4
  python usertests/tts.py --stop-after 800                 stop a long reply after 800 ms: how fast is silence?
  python usertests/tts.py --all-voices                     hear all 10 voices (F1-F5, M1-M5) to pick yours
  python usertests/tts.py --earcons                        hear the 5 short sounds (done, fail, question, listen, stop)
  python usertests/tts.py --save hello.wav                 also keep the audio
  python usertests/tts.py --engine phonon                  the other voice model (needs its library: D237)

Uses the same code the daemon uses (jarvis/tts, jarvis/audio). Defaults come from your config.
The voice is this computer's (D237): Supertonic 3 on a strong CPU (D227), Phonon 31M on a weak one; python setup.py
picks it. --steps is Supertonic's quality (2 fast, 4 balanced, 8 best); Phonon has none.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402
import time  # noqa: E402
import wave  # noqa: E402

import numpy as np  # noqa: E402

from jarvis.audio.output import EARCONS, Speaker  # noqa: E402
from jarvis.core import config  # noqa: E402
from jarvis.tts import engine  # noqa: E402
from jarvis.tts.streamer import Speech, clauses  # noqa: E402
from usertests.harness import Report  # noqa: E402

LONG = ("Opening Chrome on workspace two, then I will read your latest email from Rekha, "
        "and after that I will remind you about the project deadline on Friday morning.")


async def check(args) -> Report:
    """Load the voice, then run whichever test was asked for, measuring each step."""
    chosen = args.engine or engine.current()
    report = Report("Speak through Jarvis's real voice path", requires=f"{chosen or 'a'} voice model, speakers")
    if chosen is None or not engine.installed(chosen):
        report.fail(f"voice unavailable: the {chosen or 'voice'} library is not installed "
                    f"(python setup.py --voice {chosen or 'auto'})")
        return report
    voice_file = engine.module(chosen)  # tts/supertonic.py or tts/phonon.py
    name = args.voice or str(config.get("voice.name"))
    speed = args.speed or float(config.get("voice.speed"))
    steps = args.steps or int(config.get("voice.steps"))

    # 1. load the model and render the fixed phrases (the daemon does both at start-up)
    with report.timer("load voice model (+ warm-up)"):
        voice = voice_file.Voice(name, steps, speed)
    with report.timer(f"pre-render {len(voice_file.FIXED_PHRASES)} fixed phrases"):
        voice.prewarm()
    speaker = Speaker(voice.rate)  # the voice's own rate, like the daemon (D237)
    speaker.start()
    speech = Speech(voice, speaker)
    report.details.append(f"{chosen} voice {name}, steps {steps}, speed {speed}, device latency "
                          f"{speaker.stream.latency * 1000:.0f} ms")
    try:
        if args.earcons:
            for sound in EARCONS:
                report.details.append(f"earcon: {sound}")
                await speech.earcon(sound)
                await asyncio.sleep(0.3)
        elif args.all_voices:
            for each in engine.VOICES:
                voice.configure(name=each)
                start = time.perf_counter()
                await speech.say(f"Hi, I am voice {each[0]} {each[1]}.",
                                 lambda c, i, s=start, e=each: report.timings.__setitem__(
                                     f"{e}: first audio", round((time.perf_counter() - s) * 1000, 1)))
        else:
            # 2. a real reply, clause by clause: when does each clause start playing?
            text = LONG if args.stop_after else args.text
            report.details.append(f"clauses: {clauses(text)}")
            start = time.perf_counter()

            def on_clause(clause: str, index: int) -> None:
                """Record when each clause starts playing."""
                report.timings[f"clause {index + 1} starts playing"] = round((time.perf_counter() - start) * 1000, 1)

            task = asyncio.create_task(speech.say(text, on_clause))
            if args.stop_after:  # 3. interrupt test: how long from "stop" to real silence?
                await asyncio.sleep(args.stop_after / 1000)
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                await asyncio.sleep(0.1)
                report.timings["stop -> silence"] = round(speaker.silent_after_stop_ms or -1, 1)
            else:
                await task
                report.timings["whole reply finished"] = round((time.perf_counter() - start) * 1000, 1)
            # 4. a cached phrase: should be instant
            cached = time.perf_counter()
            samples = voice.synth("Done.")
            report.timings["cached phrase 'Done.' ready"] = round((time.perf_counter() - cached) * 1000, 3)
            await speech.say("Done.")
            if args.save:
                audio = np.concatenate([voice.synth(c) for c in clauses(text)] + [samples])
                with wave.open(args.save, "wb") as f:
                    f.setnchannels(1)
                    f.setsampwidth(2)
                    f.setframerate(voice.rate)
                    f.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
                report.details.append(f"saved: {args.save}")
    finally:
        speech.close()
        speaker.close()
    report.should_see = "you HEAR it; clause 1 in ~0.3 s; no gaps between clauses; stop -> silence < 200 ms"
    report.next_step = "pick a voice with --all-voices, then: python run.py ctl set voice.name F2"
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--text", default="Hello, I am Jarvis. Opening Chrome on workspace two, and then reading "
                                          "your latest email.")
    parser.add_argument("--voice", choices=engine.VOICES, help="default: voice.name from your config")
    parser.add_argument("--engine", choices=engine.ENGINES, help="default: the one this computer uses (D237)")
    parser.add_argument("--speed", type=float)
    parser.add_argument("--steps", type=int, help="voice quality: 2 fast, 4 balanced, 8 best (default: yours)")
    parser.add_argument("--stop-after", type=int, metavar="MS", help="start a long reply and stop it after MS")
    parser.add_argument("--all-voices", action="store_true")
    parser.add_argument("--earcons", action="store_true")
    parser.add_argument("--save", help="write the audio to this WAV file")
    result = asyncio.run(check(parser.parse_args()))
    result.print()
    sys.exit(1 if result.result == "FAIL" else 0)
