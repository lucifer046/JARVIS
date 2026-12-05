"""Eval harness (v1.2): record your voice, compare engines, measure this machine.

  uv run python -m eval.run fetch            download the models (~60 MB) into ~/.jarvis/models
  uv run python -m eval.run record           record the utterances in eval/utterances.txt
  uv run python -m eval.run stt              speech-to-text bake-off on your recordings
  uv run python -m eval.run vad | wake | tts | machine   (tts --engine phonon|supertonic; machine: which voice)
  uv run python -m eval.run synth            fake clips from the TTS voice, to test the harness
  uv run python -m eval.run report           write ~/.jarvis/data/eval/report.md

Recordings and results live in ~/.jarvis/data/eval/, never in the project.
"""

import argparse
import json
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import urllib.request
import wave
from pathlib import Path

from jarvis.core import config, paths

from . import engines

UTTERANCES = Path(__file__).with_name("utterances.txt")
RELEASES = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
MODELS = {  # name -> (url, size note). Parakeet (local speech-to-text, 487 MB) was removed in D176
    "silero": (f"{RELEASES}/asr-models/silero_vad.onnx", "0.6 MB"),
    "ten": (f"{RELEASES}/asr-models/ten-vad.onnx", "0.3 MB"),
    "kws": (f"{RELEASES}/kws-models/sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01.tar.bz2", "17 MB"),
    # the daemon's speaker check (v1.17, the user's choice: NeMo TitaNet small)
    "titanet": (f"{RELEASES}/speaker-recongition-models/nemo_en_titanet_small.onnx", "40 MB"),
}


def eval_dir(*parts: str) -> Path:
    """A folder under ~/.jarvis/data/eval (created private if missing)."""
    folder = paths.folder("data") / "eval"
    path = folder.joinpath(*parts)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def model_path(name: str) -> Path:
    """Where a downloaded model lives in ~/.jarvis/models (folder for archives, file for single files)."""
    url = MODELS[name][0]
    file = url.rsplit("/", 1)[1]
    return paths.folder("models") / file.removesuffix(".tar.bz2")


# ---------- utterances, recordings, scoring ----------

def load_utterances() -> list[dict]:
    """Read eval/utterances.txt into dicts: id, category, text, names."""
    items, counters = [], {}
    for line in UTTERANCES.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        category, text, names = (part.strip() for part in (line + "|").split("|")[:3])
        counters[category] = counters.get(category, 0) + 1
        items.append({"id": f"{category}{counters[category]:02d}", "category": category, "text": text,
                      "names": [n.strip() for n in names.split(";") if n.strip()]})
    return items


def recordings(condition: str) -> list[tuple[dict, Path]]:
    """The utterances that have a recording for this condition, with the WAV path of each."""
    folder = eval_dir("recordings", condition)
    return [(u, folder / f"{u['id']}.wav") for u in load_utterances() if (folder / f"{u['id']}.wav").exists()]


NUMBERS = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six",
           "7": "seven", "8": "eight", "9": "nine", "10": "ten", "20": "twenty", "40": "forty",
           "50": "fifty", "70": "seventy", "2026": "twenty twenty six"}
SPELLING = {"summarise": "summarize", "organise": "organize", "ok": "okay", "wi": "wifi"}


def normalise(text: str) -> list[str]:
    """Lowercase words without punctuation, digits spelled out, so "Workspace 5." == "workspace five"."""
    text = text.lower().replace("%", " percent").replace("'", "").replace(".", "").replace("wi-fi", "wifi")
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(NUMBERS.get(w, SPELLING.get(w, w)) for w in text.split()).split()


def word_errors(ref: list[str], hyp: list[str]) -> int:
    """Word-level edit distance between reference and heard words (for the word error rate)."""
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (r != h))
    return row[-1]


def score(item: dict, text: str) -> dict:
    """Compare what an engine heard with what was said: exact match, word errors, names heard right."""
    ref, hyp = normalise(item["text"]), normalise(text)
    joined = " " + " ".join(hyp) + " "
    names_ok = [" " + " ".join(normalise(n)) + " " in joined for n in item["names"]]
    return {"exact": ref == hyp, "errors": word_errors(ref, hyp), "words": len(ref),
            "names": len(names_ok), "names_ok": sum(names_ok)}


def table(rows: list[list], head: list[str]) -> str:
    """A markdown table from rows and a header."""
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def save(kind: str, data: dict, summary: str) -> None:
    """Save full results as JSON and a markdown summary under ~/.jarvis/data/eval/results, and print the summary."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    folder = eval_dir("results")
    paths.write_text_atomic(folder / f"{kind}-{stamp}.json", json.dumps(data, indent=1))
    paths.write_text_atomic(folder / f"{kind}-{stamp}.md", summary)
    print(summary + f"\n\nsaved: {folder}/{kind}-{stamp}.json")


# ---------- commands ----------

def cmd_fetch(args) -> None:
    """Download the speech models that are missing (the voice and memory models through their own code)."""
    for name, (url, size) in MODELS.items():
        target = model_path(name)
        if target.exists():
            print(f"[have] {name:<9} {target}")
            continue
        print(f"[get ] {name:<9} {size} from {url}")
        download = paths.folder("cache") / url.rsplit("/", 1)[1]
        urllib.request.urlretrieve(url, download)
        if download.name.endswith(".tar.bz2"):
            with tarfile.open(download) as archive:
                archive.extractall(paths.folder("models"), filter="data")
            download.unlink()
        else:
            shutil.move(download, target)
    # the voice model: only this computer's (D237: Supertonic ~383 MB or Phonon ~66 MB, whichever setup.py
    # installed), through the same code the daemon uses (pinned revisions)
    from jarvis.tts import engine

    name = engine.current()
    if name is None:
        print("[skip] voice     no voice library is installed (python setup.py installs one)")
    else:
        print(f"[have] {name:<9} {engine.module(name).ensure_model(lambda text: print(f'[get ] {text}'))}")
    # the memory model (v1.24, D66): 23 MB, pinned; memory works without it (a simpler fallback) until it is here
    from jarvis.core import embed

    print(f"[have] memory model {embed.ensure_model(lambda text: print(f'[get ] {text}'))}")


def cmd_record(args) -> None:
    """Record each utterance: Enter starts, Enter stops; r redoes the last one, q quits."""
    folder = eval_dir("recordings", args.condition)
    todo = [u for u in load_utterances() if args.redo or not (folder / f"{u['id']}.wav").exists()]
    if args.only:
        todo = [u for u in todo if u["id"] in args.only.split(",")]
    print(f"{len(todo)} to record into {folder}  (condition: {args.condition})")
    print("Enter = start, Enter = stop, r + Enter = redo the last one, q + Enter = quit\n")
    i = 0
    while i < len(todo):
        item = todo[i]
        answer = input(f"[{i + 1}/{len(todo)}] {item['id']}: say  »{item['text']}«  (Enter to start) ")
        if answer.strip() == "q":
            break
        if answer.strip() == "r" and i:
            i -= 1
            continue
        file = folder / f"{item['id']}.wav"
        recorder = subprocess.Popen(["pw-record", "--rate", "16000", "--channels", "1", "--format", "s16",
                                     str(file)], stderr=subprocess.DEVNULL)
        input("   recording… Enter to stop ")
        recorder.send_signal(signal.SIGINT)
        recorder.wait(5)
        file.chmod(0o600)
        i += 1
    print(f"\nrecorded: {len(recordings(args.condition))} of {len(load_utterances())}")


def cmd_stt(args) -> None:
    """Speech-to-text bake-off: every engine on every recording, scored the same way."""
    # 1. the clips to test (noise clips have nothing to transcribe)
    clips = [(u, p) for u, p in recordings(args.condition) if u["category"] != "noise"]
    if args.limit:
        clips = clips[: args.limit]
    if not clips:
        sys.exit("no recordings yet: run `record` first")
    # 2. the engines: cloud without and with keyterms (all names in the list)
    keyterms = sorted({n for u in load_utterances() for n in u["names"]})
    runners, notes = {}, []
    key = config.secret("ASSEMBLYAI_API_KEY")
    if key and "aai" in args.engines:
        runners["assemblyai"] = lambda p: engines.assemblyai(p, key, [], args.aai_model)
        runners["assemblyai+keyterms"] = lambda p: engines.assemblyai(p, key, keyterms, args.aai_model)
    elif "aai" in args.engines:
        notes.append("AssemblyAI skipped: no ASSEMBLYAI_API_KEY (keyring or ~/.jarvis/config/secrets.env)")
    # 3. every clip through every engine, each result scored the same way
    rows = []
    for item, path in clips:
        for name, run in runners.items():
            try:
                out = run(path)
            except Exception as error:  # one failed clip must not stop the whole bake-off
                out = {"text": "", "final_ms": None, "error": str(error)}
            rows.append({"id": item["id"], "category": item["category"], "engine": name, "ref": item["text"],
                         **out, **score(item, out["text"])})
            print(f"{item['id']:<10} {name:<22} {out.get('final_ms')!s:>7} ms  {out['text']!r}")
    # 4. full rows as JSON (for later analysis) + a summary table
    save("stt", {"condition": args.condition, "keyterms": keyterms, "notes": notes, "rows": rows},
         stt_summary(rows, notes, args.condition))


def stt_summary(rows: list[dict], notes: list[str], condition: str) -> str:
    """One summary row per engine. Failed clips (network, refused session) are counted, not scored."""
    out = []
    for engine in dict.fromkeys(r["engine"] for r in rows):
        failed = sum(1 for r in rows if r["engine"] == engine and r.get("error"))
        mine = [r for r in rows if r["engine"] == engine and not r.get("error")]  # failed clips aren't scored
        if not mine:
            out.append([engine, 0, failed, "-", "-", "-", "-", "-"])
            continue
        times = sorted(r["final_ms"] for r in mine if r["final_ms"] is not None)
        words, names = sum(r["words"] for r in mine), sum(r["names"] for r in mine)
        out.append([engine, len(mine), failed,
                    f"{100 * sum(r['exact'] for r in mine) / len(mine):.0f}%",
                    f"{100 * sum(r['errors'] for r in mine) / max(words, 1):.1f}%",
                    f"{100 * sum(r['names_ok'] for r in mine) / max(names, 1):.0f}%",
                    times[len(times) // 2] if times else "-",
                    times[int(len(times) * 0.9)] if times else "-"])
    head = ["engine", "clips scored", "failed", "exact", "WER", "names right", "final ms p50", "p90"]
    return f"## STT bake-off ({condition})\n\n" + table(out, head) + "\n\n" + "\n".join(f"- {n}" for n in notes)


def cmd_vad(args) -> None:
    """Voice-activity bake-off: Silero vs TEN on the same recordings."""
    clips = recordings(args.condition)
    rows = []
    for kind in ("silero", "ten"):
        results = [(u, engines.vad(p, kind, model_path(kind))) for u, p in clips]
        quiet = [r for u, r in results if u["category"] == "noise" and "silent" in u["text"]]
        spoken = [r for u, r in results if u["category"] != "noise"]
        rows.append([kind, len(results),
                     f"{sum(r['speech_s'] > 0 for r in spoken)}/{len(spoken)}",
                     f"{sum(r['speech_s'] for r in quiet):.2f}",
                     f"{sum(r['ms_per_audio_s'] for _, r in results) / max(len(results), 1):.2f}"])
    head = ["VAD", "clips", "speech found in spoken clips", "false speech s (silent clips)", "ms per audio s"]
    save("vad", {"rows": rows}, "## VAD bake-off\n\n" + table(rows, head))


def cmd_wake(args) -> None:
    """Wake-word test: should fire on lines that say Jarvis, and never on the rest."""
    spotter = engines.WakeWord(model_path("kws"), args.phrases.split(","), args.threshold, paths.folder("cache"))
    rows = []
    for item, path in recordings(args.condition):
        hits = spotter(path)
        should = "jarvis" in item["text"].lower()  # any line that really says Jarvis should wake it
        rows.append({"id": item["id"], "should": should, "hits": hits, "seconds": engines.read_wav(path).size / 16000})
    positives = [r for r in rows if r["should"]]
    negatives = [r for r in rows if not r["should"]]
    false_hits = sum(bool(r["hits"]) for r in negatives)
    hours = sum(r["seconds"] for r in negatives) / 3600
    summary = table([[args.phrases, args.threshold, f"{sum(bool(r['hits']) for r in positives)}/{len(positives)}",
                      f"{false_hits}/{len(negatives)}", f"{false_hits / max(hours, 1e-9):.0f}"]],
                    ["phrases", "threshold", "wake clips caught", "false accepts", "false accepts per hour"])
    summary += f"\n\nfalse accepts: {[r['id'] for r in negatives if r['hits']]}"
    save("wake", {"rows": rows}, "## Wake word (sherpa-onnx keyword spotter)\n\n" + summary)


def cmd_tts(args) -> None:
    """Time Jarvis's voice (this computer's, or --engine) on this CPU for short and long sentences."""
    from jarvis.tts import engine

    name = args.engine or engine.current()
    if name is None:
        raise SystemExit("no voice library is installed: run python setup.py")
    sentences = ["Done.", "Opening Chrome on workspace two.",
                 "You have three unread emails, the latest one is from Rekha about the project deadline."]
    result = engines.voice_timing(name, sentences, args.voice, [2, 4, 8] if name == "supertonic" else [8])
    rows = [[r["steps"], r["text"][:40], r["synth_ms"], r["audio_s"], r["rtf"]] for r in result["rows"]]
    summary = (f"## TTS: {name} on CPU (voice {result['voice']})\n\nmodel load {result['load_ms']} ms, "
               f"peak RAM {result['peak_rss_mb']} MB\n\n"
               + table(rows, ["steps", "sentence", "synth ms (= first audio)", "audio s", "RTF"]))
    save("tts", result, summary)


def cmd_synth(args) -> None:
    """Make fake recordings with the TTS voice (condition 'synthetic'), to check the harness end to end."""
    import numpy as np

    from jarvis.tts import engine

    if engine.current() is None:
        raise SystemExit("no voice library is installed: run python setup.py")
    tts = engine.module(engine.current()).Voice(args.voice)  # Jarvis's own voice (Supertonic or Phonon, D237)
    rate = tts.rate
    folder = eval_dir("recordings", "synthetic")
    items = [u for u in load_utterances() if u["category"] != "noise"][: args.count]
    for item in items:
        audio = tts._render(item["text"])
        audio = np.interp(np.arange(0, len(audio), rate / 16000), np.arange(len(audio)), audio)  # -> 16 kHz
        audio = np.concatenate([np.zeros(4000), audio, np.zeros(4000)])  # 0.25 s silence each side
        with wave.open(str(folder / f"{item['id']}.wav"), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(16000)
            f.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
    print(f"{len(items)} synthetic clips in {folder}")


def _run(argv: list[str]) -> str:
    """Run a command and return its output ('' if the tool is missing or too slow)."""
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=120, check=False).stdout.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""


def _vram_used() -> int:
    """VRAM in use on the NVIDIA GPU in MB (-1 if nvidia-smi is not available)."""
    out = _run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"])
    return int(out.split()[0]) if out else -1


def cmd_machine(args) -> None:
    """Measure this machine: CPU, RAM, GPU, Quickshell memory, and optionally a local model's VRAM."""
    meminfo = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
    cpu = next(line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
               if line.startswith("model name"))
    shells = []
    for pid in _run(["pgrep", "-x", "quickshell"]).split() + _run(["pgrep", "-x", "qs"]).split():
        rollup = Path(f"/proc/{pid}/smaps_rollup").read_text()
        pss = int(re.search(r"^Pss:\s+(\d+)", rollup, re.M).group(1)) // 1024
        shells.append(f"pid {pid}: {pss} MB PSS ({_run(['ps', '-o', 'args=', '-p', pid])[:60]})")
    data = {
        "cpu": cpu, "cores": len(re.findall(r"^processor", Path("/proc/cpuinfo").read_text(), re.M)),
        "ram_total_gb": round(int(meminfo["MemTotal"].split()[0]) / 1048576, 1),
        "ram_available_gb": round(int(meminfo["MemAvailable"].split()[0]) / 1048576, 1),
        "gpu": _run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"]),
        "vram_used_mb": _vram_used(), "quickshell": shells,
        "claude_cli": _run(["claude", "--version"]), "disk_free_gb": shutil.disk_usage(paths.home()).free // 2**30,
    }
    from jarvis.tts import engine  # D237: which voice model setup.py would pick here, and why

    data["voice_check"] = "{} ({})".format(*engine.pick(engine.machine()))
    data["voice_engine"] = f"{engine.current()} in use (setting voice.engine = {engine.saved()})"
    if args.with_model:  # loads the local model once to see how much VRAM it really takes (D68)
        before = _vram_used()
        start = time.perf_counter()
        _run(["lms", "load", args.with_model, "--yes"])
        data["model"] = {"name": args.with_model, "load_s": round(time.perf_counter() - start, 1),
                         "vram_mb": _vram_used() - before}
        _run(["lms", "unload", "--all"])
    lines = [f"- **{k}**: {v}" for k, v in data.items()]
    save("machine", data, "## Machine\n\n" + "\n".join(lines))


def cmd_report(args) -> None:
    """Join the latest summary of each kind into ~/.jarvis/data/eval/report.md."""
    folder = eval_dir("results")
    parts = ["# Jarvis eval report", f"Generated {time.strftime('%Y-%m-%d %H:%M')}. Latest result of each kind."]
    for kind in ("machine", "stt", "vad", "wake", "tts"):
        found = sorted(folder.glob(f"{kind}-*.md"))
        parts.append(found[-1].read_text() if found else f"## {kind}\n\nnot run yet")
    report = eval_dir() / "report.md"
    paths.write_text_atomic(report, "\n\n".join(parts) + "\n")
    print(report)


def main() -> None:
    """Parse the command line and run the matching cmd_* function."""
    parser = argparse.ArgumentParser(prog="eval", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("fetch")
    p = sub.add_parser("record")
    p.add_argument("--only", help="comma-separated ids")
    p.add_argument("--redo", action="store_true", help="record again even if a file exists")
    p = sub.add_parser("stt")
    p.add_argument("--engines", default="aai")
    p.add_argument("--aai-model", default="universal-streaming-english")
    p.add_argument("--limit", type=int, help="only the first N clips (quick check)")
    sub.add_parser("vad")
    p = sub.add_parser("wake")
    p.add_argument("--phrases", default="jarvis,hey jarvis")
    p.add_argument("--threshold", type=float, default=0.25)
    p = sub.add_parser("tts")
    p.add_argument("--voice", default="M1")
    p.add_argument("--engine", choices=["supertonic", "phonon"], help="default: the one this computer uses")
    p = sub.add_parser("synth")
    p.add_argument("--voice", default="M1")
    p.add_argument("--count", type=int, default=40)
    p = sub.add_parser("machine")
    p.add_argument("--with-model", help="LM Studio model to load once, e.g. google/gemma-4-e4b")
    sub.add_parser("report")
    for child in sub.choices.values():
        child.add_argument("--condition", default="quiet", help="quiet | music | noise (recording folder)")
    args = parser.parse_args()
    paths.ensure()
    globals()[f"cmd_{args.command}"](args)


if __name__ == "__main__":
    main()
