"""Phone access check (v1.28, D163): a fake phone talks to the RUNNING Jarvis over its real phone listener.

  python usertests/phone.py --pair      pair this fake phone (shows the 6 digits; confirm them on the PC)
  python usertests/phone.py             hello, a text turn, a voice turn, its reply audio, files, with timings
  python usertests/phone.py --wav x.wav use your own 16 kHz mono WAV for the voice turn (default: 1 s of silence)
  python usertests/phone.py --risky     also ask for a harmless risky action and approve it with the "fingerprint"
  python usertests/phone.py --screen    also unlock the screen with the "fingerprint" and take one picture
  python usertests/phone.py --status --inbox --clipboard
                                        the rest of v1.32 (D179): the status card's numbers, the inbox under
                                        the bell, and "Get PC clipboard" asking first (answered no: nothing is sent)
  python usertests/phone.py --revoke    remove this fake phone again (and check it is shut out)

Needs: Jarvis running with phone access on (python run.py phone on). Everything goes over HTTPS with the
certificate pinned by its fingerprint from the pairing QR, exactly like the app. The fake phone's token and
approval key are kept in ~/.jarvis/cache/usertest-phone.json (0600) between runs. Changes nothing on the machine
unless asked: --risky's action is files.trash of a file that does not exist (it stops at "I didn't find").
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402
import hmac  # noqa: E402
import json  # noqa: E402
import secrets  # noqa: E402
import time  # noqa: E402
import wave  # noqa: E402

import aiohttp  # noqa: E402

from jarvis.core import paths  # noqa: E402
from jarvis.ipc import devices  # noqa: E402
from jarvis.ipc import socket as ipc  # noqa: E402
from usertests.harness import Report  # noqa: E402


def saved_file() -> Path:
    """Where the fake phone's pairing is kept between runs (read when used: nothing runs at import)."""
    return paths.folder("cache") / "usertest-phone.json"


# ---------- helpers ----------

def saved() -> dict:
    """The fake phone's pairing (addresses, port, fingerprint, token, approval key), or {}."""
    return json.loads(saved_file().read_text()) if saved_file().exists() else {}


def sign(key: str, token: str, question: str, nonce: str, at: int) -> str:
    """What the app's Keystore does after the fingerprint: HMAC-SHA256 over the approval message."""
    return hmac.new(bytes.fromhex(key), devices.approval_message(token, question, nonce, at), "sha256").hexdigest()


def pin(fingerprint: str) -> aiohttp.Fingerprint:
    """Accept only the certificate whose SHA-256 is the one in the QR (no certificate authority)."""
    return aiohttp.Fingerprint(bytes.fromhex(fingerprint.replace(":", "")))


async def reach(phone: dict) -> str:
    """The first address that answers (Tailscale first, then the LAN, like the app), as a base URL."""
    for ip in (phone.get("ts"), phone.get("lan")):
        if not ip:
            continue
        base = f"https://{ip}:{phone['port']}"
        try:
            async with aiohttp.ClientSession() as session, session.get(
                    f"{base}/api/hello", ssl=pin(phone["fp"]), timeout=aiohttp.ClientTimeout(total=1.5)):
                return base
        except (aiohttp.ClientError, TimeoutError):
            continue
    raise ConnectionError("no address answered: is phone access on? (python run.py phone on)")


def voice_pcm(wav: str) -> bytes:
    """16 kHz mono 16-bit PCM: the WAV's frames, or 1 s of silence."""
    if not wav:
        return bytes(32000)
    with wave.open(wav, "rb") as file:
        if file.getframerate() != 16000 or file.getnchannels() != 1 or file.getsampwidth() != 2:
            raise ValueError("the WAV must be 16 kHz, mono, 16-bit")
        return file.readframes(file.getnframes())


# ---------- the checks ----------

async def pair(report: Report) -> None:
    """Ask the PC for a pairing code, pair over the network, wait for you to confirm on the PC."""
    started = ipc.request("phone_pair")
    if not started["enabled"]:
        raise ConnectionError("phone access is off: python run.py phone on")
    phone = json.loads(started["payload"])
    base = await reach(phone)
    async with aiohttp.ClientSession() as session:
        with report.timer("pair (code -> token)"):
            async with session.post(f"{base}/api/pair", ssl=pin(phone["fp"]),
                                    json={"code": phone["code"], "name": "Usertest phone", "model": "fake"}) as r:
                got = (await r.json())["result"]
        print(f"The PC should show: Usertest phone, check number {got['check']}. Confirm it there (2 minutes).")
        headers = {"Authorization": f"Bearer {got['token']}"}
        for _ in range(240):
            async with session.get(f"{base}/api/hello", ssl=pin(phone["fp"]), headers=headers) as r:
                if r.status == 200:
                    break
            await asyncio.sleep(0.5)
        else:
            raise TimeoutError("not confirmed on the PC in time")
    paths.write_text_atomic(saved_file(), json.dumps({**phone, "token": got["token"], "key": got["approval_key"],
                                               "id": got["device_id"]}))
    report.details.append(f"paired as {got['device_id']}, check number {got['check']}")


async def run(report: Report, args) -> None:
    """Hello, a text turn, a voice turn with its reply audio, files; then --risky / --screen."""
    phone = saved()
    if not phone:
        raise ConnectionError("not paired yet: python usertests/phone.py --pair")
    base, ssl = await reach(phone), pin(phone["fp"])
    headers = {"Authorization": f"Bearer {phone['token']}"}
    async with aiohttp.ClientSession(headers=headers) as session:
        # 1. hello
        with report.timer("hello"):
            async with session.get(f"{base}/api/hello", ssl=ssl) as r:
                hello = (await r.json())["result"]
        report.details.append(f"via {base}; LAN {hello['lan']}, Tailscale {hello['tailscale']}, "
                              f"{len(hello['quick_buttons'])} quick buttons")
        async with session.ws_connect(f"{base}/ws", ssl=ssl) as ws:
            await ws.receive_json()  # the snapshot
            await ws.send_json({"type": "say_on", "where": "phone"})
            # 2. a text turn: time to the first caption of the reply
            start = time.perf_counter()
            async with session.post(f"{base}/api/ask", ssl=ssl, json={"text": "what time is it"}):
                pass
            caption = await until(ws, lambda m: m.get("event") == "caption", 30)
            report.timings["text -> first reply words"] = round((time.perf_counter() - start) * 1000, 1)
            report.details.append(f"text reply: {caption.get('text', '(none)') if caption else '(none in 30 s)'}")
            # let that reply finish, then drop its last audio frames, so they aren't timed as the voice turn's
            await until(ws, lambda m: m.get("event") == "turn_done", 30)
            await drain(ws, 1.5)
            # 3. a voice turn: audio frames up, then the time to the first reply audio frame down
            pcm = voice_pcm(args.wav)
            await ws.send_json({"type": "audio_start", "rate": 16000})
            for at in range(0, len(pcm), 1600):  # 50 ms frames, like the app
                await ws.send_bytes(b"M" + pcm[at:at + 1600])
            await ws.send_json({"type": "audio_end"})
            start = time.perf_counter()
            audio, first = 0, None
            end = time.monotonic() + 20
            while time.monotonic() < end:
                try:
                    message = await asyncio.wait_for(ws.receive(), end - time.monotonic())
                except TimeoutError:
                    break
                if message.type == aiohttp.WSMsgType.BINARY and message.data.startswith(b"A"):
                    first = first or round((time.perf_counter() - start) * 1000, 1)
                    audio += len(message.data) - 1
                elif message.type == aiohttp.WSMsgType.TEXT and json.loads(message.data).get("event") == "turn_done":
                    break
            report.timings["voice end -> first reply audio"] = first or -1
            report.details.append(f"reply audio on the phone: {audio} bytes ({audio / 48000:.1f} s at 24 kHz)")
            if not audio:
                report.fail("no reply audio reached the phone (is Jarvis's voice on?)")
        # 4. files: the shared folders and the first few names in Documents
        async with session.get(f"{base}/files", ssl=ssl) as r:
            shared = (await r.json())["result"]["folders"]
        report.details.append(f"shared folders: {', '.join(shared)}")
        if shared:
            async with session.get(f"{base}/files/{shared[0]}", ssl=ssl) as r:
                rows = (await r.json())["result"]
            report.details.append(f"{shared[0]}: {len(rows)} entries")
        if args.risky:
            await risky(report, session, base, ssl, phone)
        if args.screen:
            await screen(report, session, base, ssl, phone)
        if args.status or args.inbox or args.clipboard:
            await part2(report, session, base, ssl, phone, args)


async def drain(ws, seconds: float) -> None:
    """Read and drop whatever arrives for `seconds` (leftover reply audio)."""
    end = time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0:
        try:
            await asyncio.wait_for(ws.receive(), left)
        except TimeoutError:
            return


async def until(ws, wanted, seconds: float) -> dict | None:
    """The first JSON event `wanted(event)` accepts within `seconds`, or None."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            message = await asyncio.wait_for(ws.receive(), end - time.monotonic())
        except TimeoutError:
            return None
        if message.type == aiohttp.WSMsgType.TEXT and wanted(event := json.loads(message.data)):
            return event
    return None


async def risky(report: Report, session, base: str, ssl, phone: dict) -> None:
    """A risky action from the phone asks; an unsigned yes is refused; a signed one runs (harmlessly)."""
    async with session.post(f"{base}/api/do", ssl=ssl, json={
            "kind": "files.trash", "args": {"name": "jarvis usertest file that does not exist"}}) as r:
        asked = (await r.json())["result"]
    if asked.get("status") != "asked":
        report.fail(f"a risky phone action did not ask: {asked}")
        return
    async with session.post(f"{base}/api/answer", ssl=ssl, json={"token": asked["token"], "yes": True}) as r:
        unsigned = (await r.json())["result"]
    at, nonce = int(time.time()), secrets.token_hex(8)
    with report.timer("signed yes -> result"):
        async with session.post(f"{base}/api/answer", ssl=ssl, json={
                "token": asked["token"], "yes": True, "nonce": nonce, "at": at,
                "signature": sign(phone["key"], asked["token"], asked["message"], nonce, at)}) as r:
            signed = (await r.json())["result"]
    report.details.append(f"unsigned yes: {unsigned['messages']}; signed yes: {signed['messages']}")
    if unsigned["signed"] or not signed["signed"]:
        report.fail("the fingerprint rule did not hold")


async def screen(report: Report, session, base: str, ssl, phone: dict) -> None:
    """Unlock the screen with a signed "see the screen", then take one picture."""
    at, nonce = int(time.time()), secrets.token_hex(8)
    async with session.post(f"{base}/api/screen_unlock", ssl=ssl, json={
            "nonce": nonce, "at": at, "signature": sign(phone["key"], "screen", "see the screen", nonce, at)}):
        pass
    with report.timer("screenshot"):
        async with session.get(f"{base}/screen", ssl=ssl, params={"width": "720"}) as r:
            body = await r.read()
    report.details.append(f"screen: HTTP {r.status}, {len(body)} bytes")


async def part2(report: Report, session, base: str, ssl, phone: dict, args) -> None:
    """The rest of v1.32 (D179): pc_status, the inbox, and the clipboard's question (answered no)."""
    async def post(command: str, body: dict) -> dict:
        """One phone command; its result (a failure is reported)."""
        async with session.post(f"{base}/api/{command}", ssl=ssl, json=body) as r:
            answer = await r.json()
        if not answer.get("ok"):
            report.fail(f"{command}: {answer.get('error')}")
        return answer.get("result")

    if args.status:
        with report.timer("pc_status"):
            status = await post("pc_status", {})
        report.details.append(f"status card: {status}")
    if args.inbox:
        items = await post("inbox", {"after": 0}) or []
        report.details.append(f"inbox: {len(items)} items; newest: {items[-1]['title'] if items else '(none)'}")
    if args.clipboard:
        asked = await post("do", {"kind": "clipboard.to_phone", "args": {"device": phone["id"]}}) or {}
        if asked.get("status") != "asked":
            report.fail(f"the PC's clipboard was not asked for first: {asked}")
            return
        await post("answer", {"token": asked["token"], "yes": False})  # no: nothing leaves the PC
        report.details.append(f"clipboard: asked first ({asked['message']}); answered no")


async def revoke(report: Report) -> None:
    """Remove the fake phone at the PC, then check its token is refused."""
    phone = saved()
    if not phone:
        raise ConnectionError("no usertest phone is paired")
    report.details.append(str(ipc.request("device_revoke", {"id": phone["id"]})))
    base = await reach(phone)
    async with aiohttp.ClientSession() as session, session.get(
            f"{base}/api/hello", ssl=pin(phone["fp"]), headers={"Authorization": f"Bearer {phone['token']}"}) as r:
        if r.status != 401:
            report.fail(f"a removed phone still got HTTP {r.status}")
    saved_file().unlink()


def main() -> int:
    """Parse the options, run the checks, print the report."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pair", action="store_true", help="pair this fake phone first")
    parser.add_argument("--wav", default="", help="a 16 kHz mono WAV for the voice turn")
    parser.add_argument("--risky", action="store_true", help="approve a harmless risky action with a signature")
    parser.add_argument("--screen", action="store_true", help="unlock the screen and take one picture")
    parser.add_argument("--revoke", action="store_true", help="remove this fake phone again")
    parser.add_argument("--status", action="store_true", help="the status card's numbers (pc_status)")
    parser.add_argument("--inbox", action="store_true", help="the inbox under the bell")
    parser.add_argument("--clipboard", action="store_true", help="Get PC clipboard asks first (answered no)")
    args = parser.parse_args()
    report = Report("A fake phone over the real phone listener (TLS pinned)", requires="Jarvis running, phone on")
    report.should_see = "PASS, the reply words and audio bytes, and timings for each step"
    report.next_step = "Install the app (v1.31) and run the same checks on the real phone"
    try:
        if args.revoke:
            asyncio.run(revoke(report))
        else:
            if args.pair:
                asyncio.run(pair(report))
            asyncio.run(run(report, args))
    except (ConnectionError, RuntimeError, TimeoutError, ValueError, aiohttp.ClientError) as error:
        report.fail(str(error))
    report.print()
    return 0 if report.result == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
