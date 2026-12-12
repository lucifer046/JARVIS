"""The phone listener's files and screen routes (v1.28, D163); added to ipc/phone.py's app by routes(server).

    GET  /files                          the folders a phone may see (phone.file_folders)
    GET  /files/{folder}?path=sub/dir    rows {name, dir, size, modified}
    GET  /files/{folder}/download?path=  the file (resumable: HTTP ranges)
    POST /files/upload                   multipart "file" -> ~/Downloads/From phone/ through the gate
    POST /api/screen_unlock              {nonce, at, signature}: the fingerprint, once per 10 minutes
    GET  /screen                         a JPEG of the focused screen (403 locked, 409 a private window shows)

Browsing and downloading only read. Every path is resolved and must stay inside its chosen folder: no "..",
no absolute path, no symlink pointing out, nothing hidden, never Jarvis's own data folder. An upload is a gate
action (files.receive), so it is audited and can be undone. The screen needs the fingerprint first, the PC shows
that the phone is looking, and a password, bank, payment or sign-in window is never sent.
"""

import asyncio
import secrets
import time
from pathlib import Path
from urllib.parse import unquote

from aiohttp import web

from jarvis.actions import file_edit, files
from jarvis.actions.registry import Action
from jarvis.core import config, log, paths, platform
from jarvis.hands import macos_system, screen, tools
from jarvis.ipc import devices
from jarvis.ipc.web import read_json

logger = log.get("phone")
UPLOAD_MAX = 200 * 1024 * 1024  # 200 MB a file (also the server's request size limit)
LIST_MAX = 500  # rows in one folder listing
VIEW_S = 600  # one fingerprint lets that phone see the screen for 10 minutes
SCREEN_QUESTION = ("screen", "see the screen")  # what the phone signs to unlock the screen (token, words)
DEVICE = web.RequestKey("device", devices.Device)  # the logged-in phone (set by phone.py's guard)


# ---------- the folders and the path check ----------

def folders() -> dict[str, Path]:
    """phone.file_folders names -> existing folders in your home ("Documents" -> ~/Documents)."""
    home = files.home()
    found = {}
    for name in config.get("phone.file_folders"):
        folder = home / str(name)
        if str(name) and "/" not in str(name) and not str(name).startswith(".") and folder.is_dir():
            found[str(name)] = folder
    return found


def resolve(folder: str, relative: str) -> Path:
    """The real path of `relative` inside the chosen folder. PermissionError if it would leave it."""
    top = folders().get(folder)
    if top is None:
        raise PermissionError("that folder isn't shared with the phone")
    relative = str(relative or "").strip()
    # no absolute or ~ path, no "..", nothing hidden (".." starts with a dot too)
    if relative.startswith(("/", "~")) or any(part.startswith(".") for part in Path(relative).parts):
        raise PermissionError("that path isn't allowed")
    real_top = top.resolve()
    target = (top / relative).resolve()  # follows symlinks, so one pointing outside is caught below
    if target != real_top and real_top not in target.parents:
        raise PermissionError("that path leaves the shared folder")
    jarvis_data = paths.home().resolve()
    if target == jarvis_data or jarvis_data in target.parents:
        raise PermissionError("Jarvis's own data is never shared")
    return target


def listing(folder: str, relative: str) -> list[dict]:
    """The visible entries of one folder, folders first, then by name (at most LIST_MAX)."""
    target = resolve(folder, relative)
    if not target.is_dir():
        raise FileNotFoundError("not a folder")
    rows = []
    for entry in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if entry.name.startswith("."):
            continue
        try:
            resolve(folder, str(Path(relative or "") / entry.name))  # a symlink leading out isn't even listed
            info = entry.stat()
        except (OSError, PermissionError):  # a broken symlink, or one that leaves the folder
            continue
        rows.append({"name": entry.name, "dir": entry.is_dir(), "size": info.st_size if entry.is_file() else 0,
                     "modified": round(info.st_mtime)})
        if len(rows) >= LIST_MAX:
            break
    return rows


# ---------- routes ----------

def routes(server) -> list:
    """The routes, bound to the PhoneServer (its gate, its Bus, its viewing list)."""

    async def all_folders(request: web.Request) -> web.Response:
        """GET /files: the shared folder names."""
        return web.json_response({"ok": True, "result": {"folders": sorted(folders())}})

    async def browse(request: web.Request) -> web.Response:
        """GET /files/{folder}?path=: one folder's entries."""
        try:
            rows = await asyncio.get_running_loop().run_in_executor(
                None, listing, request.match_info["folder"], request.query.get("path", ""))
        except PermissionError as error:
            return web.json_response({"ok": False, "error": str(error)}, status=403)
        except (FileNotFoundError, NotADirectoryError) as error:
            return web.json_response({"ok": False, "error": str(error)}, status=404)
        return web.json_response({"ok": True, "result": rows})

    async def download(request: web.Request) -> web.StreamResponse:
        """GET /files/{folder}/download?path=: the file itself (aiohttp handles Range, so a download resumes)."""
        try:
            target = resolve(request.match_info["folder"], request.query.get("path", ""))
        except PermissionError as error:
            return web.json_response({"ok": False, "error": str(error)}, status=403)
        if not target.is_file():
            return web.json_response({"ok": False, "error": "no such file"}, status=404)
        return web.FileResponse(target, headers={"Content-Disposition": "attachment"})

    async def upload(request: web.Request) -> web.Response:
        """POST /files/upload (multipart, field "file"): kept in the cache, then files.receive through the gate."""
        reader = await request.multipart()
        part = await reader.next()
        if part is None or part.name != "file":
            return web.json_response({"ok": False, "error": "send the file in a field called 'file'"}, status=400)
        temp = file_edit.uploads_dir() / secrets.token_hex(8)
        size = 0
        with open(temp, "wb") as out:
            while chunk := await part.read_chunk(1 << 16):
                size += len(chunk)
                if size > UPLOAD_MAX:
                    out.close()
                    temp.unlink(missing_ok=True)
                    return web.json_response({"ok": False, "error": "that file is over 200 MB"}, status=413)
                out.write(chunk)
        temp.chmod(0o600)
        origin = f"remote:{request[DEVICE].id}"
        name = unquote(part.filename or "")  # multipart may percent-encode it; files.receive keeps only the last part
        outcome = await server.conv.act(Action("files.receive", {"temp": str(temp), "name": name}, origin))
        if outcome.status in ("denied", "failed"):
            temp.unlink(missing_ok=True)  # refused: nothing is kept (an "asked" one waits for your yes)
        return web.json_response({"ok": outcome.status == "done", "result": outcome.message})

    async def unlock(request: web.Request) -> web.Response:
        """POST /api/screen_unlock: the phone signed "see the screen" with the fingerprint -> 10 minutes."""
        body, device = await read_json(request), request[DEVICE]
        if not devices.verify_approval(device, *SCREEN_QUESTION, str(body.get("nonce", "")), body.get("at"),
                                       str(body.get("signature", ""))):
            return web.json_response({"ok": False, "error": "the fingerprint is needed to see the screen"},
                                     status=403)
        server.viewing[device.id] = time.monotonic() + VIEW_S
        server.viewing.pop(f"{device.id}:shown", None)  # the next picture tells the PC again
        return web.json_response({"ok": True, "result": {"seconds": VIEW_S}})

    async def picture(request: web.Request) -> web.Response:
        """GET /screen: one JPEG (the app asks every ~2 s while its Screen page is open, and stops by itself)."""
        device = request[DEVICE]
        if server.viewing.get(device.id, 0) < time.monotonic():
            return web.json_response({"ok": False, "error": "unlock the screen with your fingerprint"}, status=403)
        width = min(max(int(request.query.get("width", 1080) or 1080), 320), 2160)
        try:
            image, private = await asyncio.get_running_loop().run_in_executor(None, screen.phone_picture, width)
        except (tools.Unavailable, RuntimeError) as error:
            return web.json_response({"ok": False, "error": f"the screen is unavailable: {error}"}, status=503)
        if private:
            return web.json_response({"ok": False, "error": f"a private window is showing: {private}"}, status=409)
        if f"{device.id}:shown" not in server.viewing:  # once per unlock: the PC shows that the phone looks
            server.viewing[f"{device.id}:shown"] = 1.0
            server.bus.publish("phone_viewing", device_id=device.id, name=device.name)
            await asyncio.get_running_loop().run_in_executor(None, _tell_pc)
        return web.Response(body=image, content_type="image/jpeg")

    return [web.get("/files", all_folders), web.post("/files/upload", upload),
            web.get("/files/{folder}/download", download), web.get("/files/{folder}", browse),
            web.post("/api/screen_unlock", unlock), web.get("/screen", picture)]


def _tell_pc() -> None:
    """A desktop notification: your phone is looking at the screen (missing notify-send: the event is enough)."""
    try:
        if platform.system() == "macos":  # D305: shown by the Jarvis app
            macos_system.notify("Jarvis", "Your phone is viewing the screen")
            return
        tools.change(["notify-send", "Jarvis", "Your phone is viewing the screen"])
    except (tools.Unavailable, RuntimeError) as error:
        logger.info("viewing notice not shown: %s", error)
