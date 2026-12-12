"""Phones paired with Jarvis (v1.28, D163): pairing codes, device tokens, fingerprint approvals, the certificate.

    code = devices.start_pairing()                         # shown in the QR on the PC (2 minutes, one use)
    paired = devices.finish_pairing(code, "Pixel", "Pixel 8")   # the phone sends the code; gets token + key
    devices.confirm(paired["device_id"])                   # you checked the 6-digit number on both screens
    device = devices.authenticate(token)                   # every phone request: a Device, or None

Each phone gets two secrets when it pairs:
  - a device token: its login. The PC keeps only its SHA-256, so a copied devices.json can't log in.
  - an approval key: the phone stores it in the Android Keystore behind the fingerprint and signs each
    "yes" to a risky question with it (HMAC-SHA256). The PC keeps the same key to check that signature, so
    the PC itself can tell the owner's finger was used; a copied token alone can never say yes.
Everything lives in ~/.jarvis/data/devices.json (0600). Only the standard library is used (no crypto package).
The phone listener's TLS certificate is self-signed, made once with `openssl`; the phone pins its SHA-256
fingerprint from the pairing QR, so no certificate authority is involved.
Also here: this PC's addresses, the QR drawing, the firewall check (F146), the Tailscale check (F149), and
DeviceCommands, the PC-only commands for the Devices page and `python run.py phone …`.
"""

import contextlib
import hashlib
import hmac
import ipaddress
import json
import secrets
import socket
import ssl
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from jarvis.core import config, log, paths, platform
from jarvis.hands import tools

logger = log.get("phone")
CODE_TTL_S = 120  # a pairing code works for 2 minutes, once
APPROVAL_TTL_S = 120  # a signed yes is accepted for 2 minutes after the phone made it
SEEN_SAVE_S = 60  # last_seen is written to disk at most once a minute per device (not on every request)

# Called with the device id when a device is revoked: the phone server closes its live connection at once.
REVOKED: list[Callable[[str], None]] = []
# In memory only: the current pairing code, and the approval nonces already used per device (replay guard).
_STATE: dict = {"code": "", "until": 0.0, "nonces": {}, "fingerprint": {}}


@dataclass
class Device:
    """One paired phone. `key` is the approval key (hex); the token itself is never stored."""
    id: str
    name: str
    model: str
    token_hash: str
    key: str
    paired: float
    confirmed: bool = False
    revoked: bool = False
    last_seen: float = 0.0


# ---------- the file ----------

def devices_file() -> Path:
    """~/.jarvis/data/devices.json (mode 600)."""
    return paths.folder("data") / "devices.json"


def _load() -> dict[str, Device]:
    """Every paired device by id ({} when nothing was ever paired)."""
    file = devices_file()
    if not file.exists():
        return {}
    rows = json.loads(file.read_text(encoding="utf-8"))
    # D192: a field that is gone (clipboard_sync, D180) is skipped, so a phone paired before still loads
    known = {f.name for f in fields(Device)}
    return {row["id"]: Device(**{k: v for k, v in row.items() if k in known}) for row in rows}


def _save(devices: dict[str, Device]) -> None:
    """Write the device list atomically, readable only by you."""
    paths.write_text_atomic(devices_file(), json.dumps([asdict(d) for d in devices.values()], indent=1))


def _hash(token: str) -> str:
    """The stored form of a device token."""
    return hashlib.sha256(token.encode()).hexdigest()


# ---------- the certificate ----------

def certificate() -> tuple[Path, Path, str]:
    """(certificate, key, SHA-256 fingerprint "AB:CD:…") of the phone listener; made once with openssl."""
    cert, key = paths.folder("config") / "phone-cert.pem", paths.folder("config") / "phone-key.pem"
    if not (cert.exists() and key.exists()):
        # an EC P-256 key: small and fast on phones; 10 years, because the phone pins this exact certificate
        tools.change(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                      "-nodes", "-days", "3650", "-subj", "/CN=jarvis-phone", "-keyout", str(key), "-out", str(cert)],
                     timeout=30)
        key.chmod(0o600)
        logger.info("phone certificate made")
    cached = _STATE["fingerprint"].get(str(cert))
    if cached and cached[0] == cert.stat().st_mtime:
        return cert, key, cached[1]
    # the fingerprint is the SHA-256 of the certificate's DER bytes, the same number the phone computes
    der = ssl.PEM_cert_to_DER_cert(cert.read_text(encoding="ascii"))
    digest = hashlib.sha256(der).hexdigest().upper()
    fingerprint = ":".join(digest[i:i + 2] for i in range(0, len(digest), 2))
    _STATE["fingerprint"][str(cert)] = (cert.stat().st_mtime, fingerprint)
    return cert, key, fingerprint


def tls_context() -> ssl.SSLContext:
    """The server side TLS settings for the phone listener (TLS 1.2 or newer, our certificate)."""
    cert, key, _ = certificate()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    return context


# ---------- pairing ----------

def start_pairing() -> str:
    """A new one-time pairing code (replaces any earlier one); valid CODE_TTL_S."""
    _STATE["code"], _STATE["until"] = secrets.token_urlsafe(6), time.time() + CODE_TTL_S
    return _STATE["code"]


def check_number(code: str, device_id: str) -> str:
    """The 6 digits both screens show, so you can see the right phone paired (the phone computes the same)."""
    digest = hmac.new(code.encode(), device_id.encode(), "sha256").hexdigest()
    return f"{int(digest[:8], 16) % 10**6:06d}"


def finish_pairing(code: str, name: str, model: str) -> dict:
    """The phone sent the QR's code: save a new, not yet confirmed device and hand it its two secrets.

    Returns {"device_id", "token", "approval_key", "check"}. Raises PermissionError for a wrong, used or
    expired code. The code is used up by the first try, right or wrong, so it can't be guessed at.
    """
    expected, until = _STATE["code"], _STATE["until"]
    _STATE["code"] = ""  # one use: gone whatever happens next
    if not expected or time.time() > until or not hmac.compare_digest(str(code), expected):
        raise PermissionError("that pairing code is wrong or has expired; pair again on the PC")
    token, key = secrets.token_urlsafe(32), secrets.token_hex(32)
    device = Device(id=secrets.token_hex(4), name=str(name)[:60] or "Phone", model=str(model)[:60],
                    token_hash=_hash(token), key=key, paired=time.time())
    devices = _load()
    devices[device.id] = device
    _save(devices)
    logger.info("phone %s (%s) paired, waiting for your confirmation", device.id, device.model)
    return {"device_id": device.id, "token": token, "approval_key": key, "check": check_number(expected, device.id)}


def confirm(device_id: str) -> None:
    """You checked the number: the device may now log in."""
    devices = _load()
    if device_id not in devices or devices[device_id].revoked:
        raise KeyError(f"no paired phone {device_id!r}")
    devices[device_id].confirmed = True
    _save(devices)
    logger.info("phone %s confirmed", device_id)


def get(device_id: str) -> Device | None:
    """One paired device by id (None when there is none)."""
    return _load().get(device_id)


def revoke(device_id: str) -> bool:
    """Shut a device out for good (its live connection is closed at once). False if it wasn't there."""
    devices = _load()
    if device_id not in devices or devices[device_id].revoked:
        return False
    devices[device_id].revoked = True
    _save(devices)
    logger.info("phone %s revoked", device_id)
    for hook in REVOKED:
        hook(device_id)
    return True


def revoke_all() -> int:
    """"Forget my phone": every device revoked. Returns how many were still allowed in."""
    return sum(revoke(device_id) for device_id in list(_load()))


def listing() -> list[dict]:
    """The devices for a UI: never the token hash or the approval key."""
    return [{k: v for k, v in asdict(d).items() if k not in ("token_hash", "key")} for d in _load().values()
            if not d.revoked]


def authenticate(token: str) -> Device | None:
    """The device this token belongs to, if it is confirmed and not revoked; None otherwise."""
    wanted = _hash(str(token))
    devices = _load()
    for device in devices.values():
        # compare every row the same way (constant time), then decide
        if hmac.compare_digest(device.token_hash, wanted) and device.confirmed and not device.revoked:
            if time.time() - device.last_seen > SEEN_SAVE_S:
                device.last_seen = time.time()
                _save(devices)
            return device
    return None


# ---------- fingerprint approvals ----------

def approval_message(question_token: str, question: str, nonce: str, at: int) -> bytes:
    """What the phone signs for one yes: the question's token, a hash of its words, a nonce and the time."""
    return f"{question_token}\n{hashlib.sha256(question.encode()).hexdigest()}\n{nonce}\n{at}".encode()


def verify_approval(device: Device, question_token: str, question: str, nonce: str, at: int, signature: str,
                    now: float | None = None) -> bool:
    """True only for a fresh signature made with this device's approval key over exactly this question.

    Refused: a wrong key or question, a time more than APPROVAL_TTL_S away, or a nonce this device used before.
    """
    now = time.time() if now is None else now
    try:
        at = int(at)
    except (TypeError, ValueError):
        return False
    if abs(now - at) > APPROVAL_TTL_S or not nonce:
        return False
    seen = _STATE["nonces"].setdefault(device.id, {})
    for old, when in list(seen.items()):  # forget nonces older than any signature we could still accept
        if now - when > 2 * APPROVAL_TTL_S:
            del seen[old]
    if nonce in seen:
        return False
    expected = hmac.new(bytes.fromhex(device.key), approval_message(question_token, question, nonce, at),
                        "sha256").hexdigest()
    if not hmac.compare_digest(expected, str(signature)):
        return False
    seen[nonce] = now  # only a good signature uses up its nonce
    return True


# ---------- addresses and the QR ----------

# F429 (12-12): the Mac app keeps its command inside the app, not on the PATH (the App Store and the standalone app)
MAC_TAILSCALE = "/Applications/Tailscale.app/Contents/MacOS/Tailscale"


def tailscale_command() -> str:
    """The `tailscale` command: from the PATH, else on a Mac the one inside Tailscale.app. Tailscale is optional
    (only for the phone away from home), so a missing one is fine: tools.read then says it isn't installed."""
    if tools.have("tailscale") or platform.system() != "macos" or not Path(MAC_TAILSCALE).exists():
        return "tailscale"
    return MAC_TAILSCALE


def addresses() -> dict[str, str | None]:
    """This PC's Tailscale and LAN IPv4 addresses (None when there is none). Blocking: a program runs."""
    found: dict[str, str | None] = {"tailscale": None, "lan": None}
    with contextlib.suppress(tools.Unavailable, RuntimeError, IndexError):
        found["tailscale"] = tools.read([tailscale_command(), "ip", "-4"], timeout=3).splitlines()[0].strip() or None
    with contextlib.suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.0.2.1", 9))  # a documentation address: "connecting" UDP sends nothing, it only routes
        lan = probe.getsockname()[0]
        if not lan.startswith("127.") and lan != found["tailscale"]:
            found["lan"] = lan
    return found


def qr_rows(text: str) -> list[str]:
    """The QR code for `text` as rows of "1" (dark) and "0" (light), made by qrencode (the text goes on stdin,
    so the pairing code never shows in the process list). Without qrencode: tools.Unavailable naming the command
    that installs it (F428: the Phone page only said "qrencode isn't installed")."""
    try:
        drawing = tools.read(["qrencode", "-t", "ASCII", "-m", "0", "-o", "-"], stdin=text)
    except tools.Unavailable as error:
        raise tools.Unavailable(f"qrencode isn't installed: {platform.install_hint('qrencode').split('  ')[0]}") \
            from error
    # qrencode's ASCII drawing uses two characters per module: "##" dark, "  " light
    rows = ["".join("1" if row[i] == "#" else "0" for i in range(0, len(row), 2)) for row in drawing.splitlines()]
    # tools.read strips the output, which can drop light modules at the end of the last row: a QR code is square
    # and its first row ends in a finder square (dark), so every row is padded back to the first one's width
    return [row.ljust(len(rows[0]), "0") for row in rows] if rows else []

# ---------- the firewall (F146) ----------

UFW = Path("/etc/ufw")  # ufw's own files; user.rules and ufw.conf are readable without root
UFW_DEFAULTS = Path("/etc/default/ufw")


def lan_network(lan: str) -> str:
    """The LAN address's network ("192.168.1.0/24"), from `ip -j -4 addr`; a /24 guess if that fails."""
    prefix = 24
    with contextlib.suppress(tools.Unavailable, RuntimeError, ValueError, KeyError, TypeError):
        for link in json.loads(tools.read(["ip", "-j", "-4", "addr"], timeout=3)):
            for info in link["addr_info"]:
                if info["local"] == lan:
                    prefix = int(info["prefixlen"])
    return str(ipaddress.ip_network(f"{lan}/{prefix}", strict=False))


def firewall_note(lan: str | None, port: int) -> str:
    """Why phones may not get through ufw (F146), with the two commands that let them in; "" when ufw is off,
    lets everything in, or already has a rule for the port. Read only: changing the firewall is the owner's job."""
    try:
        enabled = "ENABLED=yes" in (UFW / "ufw.conf").read_text()
        rules = (UFW / "user.rules").read_text() if enabled else ""
        policy = UFW_DEFAULTS.read_text() if UFW_DEFAULTS.exists() else ""
    except OSError:  # no ufw, or its files can't be read: nothing to say
        return ""
    if not enabled or 'DEFAULT_INPUT_POLICY="ACCEPT"' in policy:
        return ""
    for line in rules.splitlines():  # an allow rule for the port (or for every port) lets phones in
        if line.startswith("-A ufw-user-input") and "-j ACCEPT" in line and (
                f"--dport {port} " in f"{line} " or "--dport" not in line):
            return ""
    source = lan_network(lan) if lan else "192.168.0.0/16"
    return (f"The firewall (ufw) blocks port {port}, so phones can't connect. Let them in (your password is "
            f"asked): sudo ufw allow from {source} to any port {port} proto tcp && "
            f"sudo ufw allow in on tailscale0 to any port {port} proto tcp")


# ---------- Tailscale: phones away from the home Wi-Fi (F149) ----------

PHONE_SYSTEMS = ("android", "ios")  # the OS names `tailscale status --json` gives phones (lower-cased)


def tailscale_note(tailscale_ip: str | None) -> str:
    """Why a phone connects on the home Wi-Fi but not on mobile data or another Wi-Fi (F149): "" when a phone
    is on this PC's Tailscale. The 100.x address answers only devices signed in to the same Tailscale account.
    Blocking: a program runs. Without Tailscale on this PC it says nothing (the Devices page shows that)."""
    if not tailscale_ip:
        return ""
    try:
        status = json.loads(tools.read([tailscale_command(), "status", "--json"], timeout=3))
    except (tools.Unavailable, RuntimeError, ValueError):  # no tailscale program, a timeout, or odd output
        return ""
    peers = (status.get("Peer") or {}).values()
    if any(str(peer.get("OS", "")).lower() in PHONE_SYSTEMS for peer in peers):
        return ""
    return ("No phone is on this PC's Tailscale, so phones connect only on the home Wi-Fi. For mobile data and "
            "other Wi-Fi: install Tailscale on the phone, sign in with the same account as this PC, and keep it on.")


# ---------- commands for the PC (the Devices page, `python run.py phone …`) ----------

def pc_only(origin: str) -> None:
    """Pairing and device management happen at the PC: a phone may never pair, confirm or revoke."""
    if origin.startswith("remote:"):
        raise PermissionError("only the PC can manage paired phones")


class DeviceCommands:
    """Mixed into ipc/commands.py's Commands (like WhatsAppCommands). PHONE["server"] is set by main.py."""

    PHONE: dict = {"server": None}

    async def cmd_phone_pair(self, args: dict, origin: str) -> dict:
        """start pairing a phone: the QR's text and drawing (2 minutes, one use); PC only"""
        pc_only(origin)
        _, _, fingerprint = certificate()
        found = addresses()
        payload = json.dumps({"v": 1, "lan": found["lan"], "ts": found["tailscale"],
                              "port": int(config.get("phone.port")), "fp": fingerprint, "code": start_pairing()},
                             separators=(",", ":"))
        return {"payload": payload, "qr": qr_rows(payload), "expires_in": CODE_TTL_S,
                "enabled": bool(config.get("phone.enabled"))}

    async def cmd_devices(self, args: dict, origin: str) -> dict:
        """the paired phones (connected or not), phone access on/off and the addresses phones reach; PC only"""
        pc_only(origin)
        server = self.PHONE["server"]
        live = server.connected() if server else set()
        found, port = addresses(), int(config.get("phone.port"))
        return {"enabled": bool(config.get("phone.enabled")), "addresses": found, "port": port,
                "firewall": firewall_note(found["lan"], port),
                "tailscale": tailscale_note(found["tailscale"]),
                "devices": [row | {"connected": row["id"] in live} for row in listing()]}

    async def cmd_device_confirm(self, args: dict, origin: str) -> str:
        """id=… you saw the same 6 digits on the phone: let it in; PC only"""
        pc_only(origin)
        confirm(str(args.get("id", "")))
        return "confirmed"

    async def cmd_device_revoke(self, args: dict, origin: str) -> str:
        """id=… shut one paired phone out now; PC only"""
        pc_only(origin)
        return "revoked" if revoke(str(args.get("id", ""))) else "not paired"

    async def cmd_phone_access(self, args: dict, origin: str) -> str:
        """on=true|false phone access as a whole (the listener starts or stops); PC only"""
        pc_only(origin)
        on = args.get("on") in (True, "true", "on", 1)
        server = self.PHONE["server"]
        if server is None:  # no daemon listener (a test, or it failed to start): the setting alone
            config.set_value("phone.enabled", on)
            return "on" if on else "off"
        return await server.switch(on)
