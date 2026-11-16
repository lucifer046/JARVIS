"""Hands-free check (v1.16): your sound devices, the wake word on test voices, and a live listen.

  python usertests/handsfree.py                 your devices: output kind, mic, whether echo cancelling is needed
  python usertests/handsfree.py --clips         wake word + VAD on 100 clips in Jarvis's 10 voices (no mic)
  python usertests/handsfree.py --live 30       listen to YOUR mic for 30 s: prints speech and wake words
  python usertests/handsfree.py --echo-test     load echo cancelling for 3 s on your current devices, then undo
  python usertests/handsfree.py --voice         v1.17: is your voice enrolled, and is anything playing now (D63)?
                                                (to enrol / see your scores: python run.py enrol [--test])

Everything except --echo-test changes nothing: the mic is only read, locally (nothing is sent or saved).
--echo-test switches your default sink and source to the echo canceller for 3 s and puts them back.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402
import random  # noqa: E402
import time  # noqa: E402

import numpy as np  # noqa: E402

from usertests.harness import Report  # noqa: E402

WAKE = ["Jarvis, what time is it?", "Hey Jarvis, open Chrome.", "Jarvis.", "Jarvis, turn the volume down."]
OTHER = ["I was talking about the weather today.", "The service is good.", "Travis went to the harvest festival.",
         "I am nervous about the jar on the shelf.", "Let's go to Paris this weekend.",
         "Could you pass the jars, please?"]


def show_devices(report: Report) -> None:
    """Default output and mic, and what hands-free would do with them."""
    from jarvis.audio import devices

    sink, source = devices.defaults()
    kind = devices.output_kind(sink)
    report.details += [f"output {sink} -> {kind}", f"mic    {source}"]
    if devices.is_bluetooth(source):
        report.details.append("hands-free would REFUSE: the mic is a Bluetooth headset's (choose the laptop mic)")
    else:
        report.details.append("hands-free would " + ("turn on echo cancelling (speakers)" if kind == "speakers"
                                                     else "need no echo cancelling (headphones)"))


def clips(report: Report) -> None:
    """The v1.16 measurement: 40 wake + 60 look-alike clips, fed back to back like a live mic."""
    from jarvis.audio.handsfree import Ears
    from jarvis.tts.supertonic import Voice

    voice, items = Voice("M1", 4, 1.0), []
    for name in [f"{g}{n}" for g in "MF" for n in range(1, 6)]:
        voice.configure(name=name)
        for text in WAKE + OTHER:
            audio = voice.synth(text)
            samples = np.interp(np.linspace(0, len(audio) - 1, int(len(audio) * 16000 / 44100)),
                                np.arange(len(audio)), audio)  # 44.1 kHz -> 16 kHz
            items.append((name, text, samples.astype(np.float32)))
    random.seed(1)
    random.shuffle(items)
    with report.timer("load ears"):
        ears = Ears()
    caught, false, missed, cost = 0, 0, [], []
    for name, text, samples in items:
        clip = np.concatenate([np.zeros(8000, np.float32), samples, np.zeros(8000, np.float32)])
        pcm = (np.clip(clip, -1, 1) * 32767).astype(np.int16).tobytes()
        heard = []
        for i in range(0, len(pcm), 1600):  # 50 ms of 16-bit samples
            start = time.perf_counter()
            heard += ears.feed(pcm[i:i + 1600])[1]
            cost.append(time.perf_counter() - start)
        woke = any(h in ("jarvis", "hey_jarvis") for h in heard)
        if text in WAKE:
            caught += woke
            if not woke:
                missed.append(name)
        else:
            false += woke
    report.details += [f"wake caught {caught}/40, false wakes {false}/60", f"missed voices: {sorted(set(missed))}"]
    report.timings["ears per 50 ms chunk"] = round(float(np.mean(cost)) * 1000, 2)
    if caught < 36 or false:
        report.fail("the wake word is less reliable than measured in v1.16 (38/40, 0 false)")


async def live(report: Report, seconds: float) -> None:
    """Read the real mic and print speech starts and wake words (nothing leaves the PC)."""
    from jarvis.audio import devices
    from jarvis.audio.capture import Mic
    from jarvis.audio.handsfree import Ears

    if devices.is_bluetooth(devices.defaults()[1]):
        report.result, report.reason = "SKIP", "your mic is a Bluetooth headset's; choose the laptop mic"
        return
    ears = await asyncio.get_running_loop().run_in_executor(None, Ears)
    began, was, wakes = time.monotonic(), False, 0

    def chunk(pcm: bytes) -> None:
        """Print what the ears notice."""
        nonlocal was, wakes
        speaking, heard = ears.feed(pcm)
        stamp = f"{time.monotonic() - began:5.1f}s"
        if speaking and not was:
            print(f"{stamp} speech")
        for phrase in heard:
            wakes += phrase in ("jarvis", "hey_jarvis")
            print(f"{stamp} HEARD {phrase}")
        was = speaking

    mic = Mic()
    print(f"Listening for {seconds:.0f} s: say 'Jarvis' / 'Hey Jarvis' a few times, and talk normally too.")
    await asyncio.get_running_loop().run_in_executor(None, mic.start, chunk, asyncio.get_running_loop())
    await asyncio.sleep(seconds)
    mic.stop()
    report.details.append(f"wake words heard: {wakes} (compare with how many times you said it)")


def voice_and_media(report: Report) -> None:
    """v1.17 state: the voiceprint and its bands, and whether another app is playing sound right now."""
    import json

    from jarvis.audio import devices, voiceprint
    from jarvis.core import config

    if voiceprint.enrolled():
        saved = json.loads(voiceprint.owner_file().read_text())
        report.details.append(f"voice enrolled: {saved['recordings']} recordings, {saved['seconds']} s; "
                              f"your recordings vs the average: {saved['self_scores']}")
    else:
        report.details.append("voice NOT enrolled: any voice can give hands-free commands (python run.py enrol)")
    report.details.append(f"bands: you >= {config.get('handsfree.voice_accept')}, "
                          f"someone else <= {config.get('handsfree.voice_reject')}")
    playing = devices.media_playing()
    report.details.append("another app is playing sound: a spoken 'yes' to a risky question needs Super+Y"
                          if playing else "nothing else is playing: a spoken 'yes' works")


def echo_test(report: Report) -> None:
    """Load the echo canceller on today's devices for 3 s, check it, put everything back."""
    from jarvis.audio import devices

    before = devices.defaults()
    echo = devices.EchoCancel()
    try:
        echo.start()
        during = devices.defaults()
        report.details.append(f"during: {during[0]} / {during[1]}")
        time.sleep(3)
    finally:
        echo.stop()
    after = devices.defaults()
    report.details.append(f"after:  {after[0]} / {after[1]}")
    if during != (devices.ECHO_SINK, devices.ECHO_SOURCE):
        report.fail("the echo canceller didn't become the default")
    if after != before:
        report.fail(f"your devices weren't put back exactly (before {before})")


def main() -> int:
    """Parse options and run the chosen check."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clips", action="store_true", help="wake word on 100 test-voice clips")
    parser.add_argument("--live", type=float, metavar="SECONDS", help="listen to your mic")
    parser.add_argument("--echo-test", action="store_true", help="echo cancelling on for 3 s, then undone")
    parser.add_argument("--voice", action="store_true", help="voiceprint and 'is media playing' (v1.17)")
    args = parser.parse_args()
    report = Report("Hands-free: devices, wake word, echo cancelling (v1.16)",
                    requires="the speech models (python setup.py); --live: a mic; --echo-test: PipeWire")
    from jarvis.core import paths

    paths.ensure()
    if args.clips:
        clips(report)
    elif args.live:
        asyncio.run(live(report, args.live))
    elif args.echo_test:
        echo_test(report)
    elif args.voice:
        voice_and_media(report)
    else:
        show_devices(report)
    report.should_see = "--clips: about 38/40 caught and 0 false wakes; --live: HEARD jarvis each time you say it"
    report.next_step = "start Jarvis, say 'hands free', then 'Jarvis, what time is it?'"
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
