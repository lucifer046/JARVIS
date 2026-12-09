"""The website's demo videos (D282, D283): film them again from the real app, with made-up data only.

  python usertests/site_videos.py all        voices, the three videos, encoding (about 14 minutes)
  python usertests/site_videos.py voices     the dialogue in Jarvis's voice (M1) and the speaker's (M5)
  python usertests/site_videos.py desktop    film the desktop demo (needs voices)
  python usertests/site_videos.py phone      build the phone app's demo copy, film it (needs voices)
  python usertests/site_videos.py bot        film the hover bot (over a frame of the desktop demo, if filmed)
  python usertests/site_videos.py encode     the filmed videos -> <work>/out (AV1, H.264, posters)
  --install    after encoding, copy the files into site/public/video/ (then look: python usertests/site.py --open)
  --work DIR   working files (default ~/.jarvis/cache/site-videos: masters, the phone build, browser profiles)
  --name NAME  the person's name in the greetings, the phone and the terminal (default: the name in your Jarvis
               settings, read when the voices are made; it is never written into the repository)

Nothing appears on your screen and your Jarvis is not touched: everything is filmed on a hidden sandbox desktop (a
nested Hyprland on a scratch workspace, a private D-Bus session, a made-up home), the deck and the character get made-up
data (only the name is yours, D289), and OpenCode does its task with a free built-in model and no account. The
update and the shutdown in the desktop demo are Jarvis's screens only. It changes nothing on the machine except the
work folder (and, for `phone`, Flutter's Linux target is turned on: see usertests/videos/phone_build.py). Change the
story in usertests/videos/.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402

from jarvis.core import config, paths  # noqa: E402
from usertests.videos import desk, encode, phone_build, scenes, voices  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SITE_VIDEO = ROOT / "site" / "public" / "video"
# scene -> (the website's file name, width, the poster's moment in seconds)
FILES = {
    "desktop": ("jarvis-demo", 1920, 9.0),
    "phone": ("jarvis-phone", 1920, 2.0),
    "bot": ("jarvis-hover-bot", 1280, 3.0),
}


def unavailable(step: str) -> list[str]:
    """What `step` needs and this machine lacks (empty = ready)."""
    gone = desk.missing() if step in ("desktop", "phone", "bot") else []
    if step == "desktop":
        gone += [] if scenes.browser() else ["chromium or google-chrome"]
        gone += [] if shutil.which("opencode") else ["opencode"]
        gone += [] if shutil.which("nautilus") and shutil.which("foot") else ["nautilus and foot"]
    return gone


def icon(work: Path) -> None:
    """The reactor (site/img/favicon.svg) as a PNG for the sandbox stage."""
    target = work / "icon.png"
    if not target.exists():
        subprocess.run(
            [
                scenes.browser() or "chromium",
                "--headless=new",
                "--disable-gpu",
                "--window-size=512,512",
                "--default-background-color=00000000",
                f"--screenshot={target}",
                (ROOT / "site" / "img" / "favicon.svg").as_uri(),
            ],
            capture_output=True,
            timeout=60,
            check=False,
        )


def main() -> int:
    """Parse the options, run the steps in order, say where the results are."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["all", "voices", "desktop", "phone", "bot", "encode"])
    parser.add_argument("--install", action="store_true", help="copy the encoded files into site/public/video/")
    parser.add_argument("--work", type=Path, help="the working folder (default ~/.jarvis/cache/site-videos)")
    parser.add_argument("--name", help="the person's name (default: the name in your Jarvis settings)")
    args = parser.parse_args()
    # 1. folders, taken before the deck's sandbox changes JARVIS_HOME for this process
    work = (args.work or paths.home() / "cache" / "site-videos").resolve()
    work.mkdir(parents=True, exist_ok=True)
    models = paths.folder("models")
    name = (args.name or config.user_name()).strip() or "Rekha"
    steps = ["voices", "desktop", "phone", "bot", "encode"] if args.step == "all" else [args.step]

    # 2. each step, stopping at the first that can't run here
    for step in steps:
        gone = unavailable(step)
        if gone:
            print(f"{step}: unavailable, missing {', '.join(gone)}")
            return 1
        print(f"--- {step}")
        if step == "voices":
            lines = voices.render(work, models, name)
            print(f"  name: {lines.pop('_name')}")
            for key, line in lines.items():
                print(f"  {key:8} {line['dur']:5.2f} s  {line['text']}")
            continue
        if step == "encode":
            for scene, (name, width, poster) in FILES.items():
                if (work / scene / "take.json").exists():
                    for file in encode.encode(work / scene, name, width, poster, work / "out"):
                        print(f"  {file.name:26} {file.stat().st_size / 1e6:5.2f} MB")
            continue
        if not (work / "audio" / "lines.json").exists():
            print(f"{step}: run `voices` first")
            return 1
        icon(work)
        info = voices.load(work)
        if "_name" not in info:  # voices made before the name was kept with them
            print(f"{step}: run `voices` again first")
            return 1
        if step == "desktop":
            asyncio.run(scenes.desktop(work, info))
        elif step == "phone":
            asyncio.run(scenes.phone(work, info, phone_build.build(work)))
        else:
            asyncio.run(scenes.bot(work, info))
        print(f"  filmed: {work / step / 'master.mkv'}")

    # 3. into the website, when asked
    if args.install:
        for file in sorted((work / "out").glob("*")):
            shutil.copy(file, SITE_VIDEO / file.name)
            print(f"  installed {SITE_VIDEO / file.name}")
    print(f"Working files: {work}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
