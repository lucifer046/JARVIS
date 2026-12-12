"""Build, sign and place Jarvis.app on a Mac (v1.45 part 5, D305; plan docs/planning/platforms/03-macos.md §1.2).

    python setup.py              on a Mac, step 5 runs install(): the app is built when it is missing or its
                                 source changed, else left as it is
    python setup.py --launcher   only this, built again even when nothing changed

What install() does:
1. the certificate "Jarvis Local Signing": made once on this Mac with macOS's own openssl, imported into your login
   keychain (only codesign may use its key) and trusted for code signing (macOS asks for your login password once).
   It never leaves the Mac and is never in the repository; its public half is kept in ~/.jarvis/cache;
2. main.swift compiled with swiftc (Apple's Command Line Tools: `xcode-select --install`);
3. the app put together in a temporary folder (the program, Info.plist, its icon, the project folder it starts, the
   source's hash), signed, checked, then put in place of ~/Applications/Jarvis.app. The icon is icon.png (the arc
   reactor of the phone app and the website, on macOS's 824-in-1024 grid) made into AppIcon.icns with macOS's own
   sips and iconutil.
Signed with the same certificate every time, the app keeps one identity (its bundle id and the certificate), so the
permissions you gave it survive every rebuild. Without the certificate it is signed ad hoc and says so: then macOS
asks for the permissions again after each rebuild.

Standard library only: setup.py (and update.py, part 6) run it before or while the libraries change.
"""

import hashlib
import platform
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent  # macos/launcher: main.swift and Info.plist
APP = Path.home() / "Applications" / "Jarvis.app"  # your own Applications folder: no admin password needed
BUNDLE_ID = "local.jarvis.launcher"
CERT_NAME = "Jarvis Local Signing"
OPENSSL = "/usr/bin/openssl"  # macOS's own (LibreSSL): its .p12 files are ones `security import` reads
# the certificate's settings: a leaf certificate for code signing only, valid ten years
CERT_CONFIG = f"""[req]
distinguished_name = dn
x509_extensions = ext
prompt = no
[dn]
CN = {CERT_NAME}
[ext]
basicConstraints = critical, CA:false
keyUsage = critical, digitalSignature
extendedKeyUsage = critical, codeSigning
"""


def run(args: list[str], timeout: float = 300) -> subprocess.CompletedProcess:
    """Run one program (no shell), its output captured; raises RuntimeError with its own error when it fails."""
    done = subprocess.run([str(a) for a in args], capture_output=True, text=True, timeout=timeout, check=False)
    if done.returncode != 0:
        raise RuntimeError(f"{Path(str(args[0])).name} failed: {(done.stderr or done.stdout).strip()[:300]}")
    return done


# ---------- is it built already? ----------

def source_hash() -> str:
    """The launcher's source (main.swift, Info.plist, icon.png) as one hash: a change means the app is built again."""
    digest = hashlib.sha256()
    for name in ("main.swift", "Info.plist", "icon.png"):
        digest.update((HERE / name).read_bytes())
    return digest.hexdigest()


def up_to_date(root: Path) -> bool:
    """Is the app there, built from this source and starting this project folder?"""
    resources = APP / "Contents" / "Resources"
    try:
        return ((resources / "source-hash").read_text().strip() == source_hash()
                and (resources / "jarvis-root").read_text().strip() == str(root))
    except OSError:
        return False


# ---------- the certificate ----------

def certificate_file() -> Path:
    """The certificate's public half, kept for `security add-trusted-cert` and uninstall (no secret in it)."""
    from jarvis.core import paths  # standard library only

    return paths.folder("cache") / "jarvis-signing.pem"


def has_identity() -> bool:
    """Can codesign sign with the certificate (made, its key in the keychain, trusted for code signing)?"""
    found = subprocess.run(["security", "find-identity", "-v", "-p", "codesigning"], capture_output=True, text=True,
                           timeout=30, check=False)
    return f'"{CERT_NAME}"' in found.stdout


def has_certificate() -> bool:
    """Is the certificate in the keychain already (trusted or not)?"""
    return subprocess.run(["security", "find-certificate", "-c", CERT_NAME], capture_output=True, timeout=30,
                          check=False).returncode == 0


def trust_certificate() -> None:
    """Trust the certificate for code signing in your own settings: macOS asks for your login password here."""
    print("  macOS asks for your login password once, to trust Jarvis's own signing certificate.")
    run(["security", "add-trusted-cert", "-r", "trustRoot", "-p", "codeSign", certificate_file()], timeout=600)


def make_certificate(trust: bool = True) -> None:
    """Make the certificate and its key, import both into the login keychain, and (trust) trust it for code signing.
    The key exists only inside the keychain afterwards: the temporary files are deleted with their folder."""
    with tempfile.TemporaryDirectory(prefix="jarvis-cert-") as folder:
        work = Path(folder)
        (work / "cert.cnf").write_text(CERT_CONFIG)
        # 1. a key and a self-signed certificate
        run([OPENSSL, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "3650", "-config", work / "cert.cnf",
             "-keyout", work / "key.pem", "-out", work / "cert.pem"])
        # 2. both in one .p12 (a password is required; this one lives only for the import)
        password = secrets.token_hex(16)
        run([OPENSSL, "pkcs12", "-export", "-inkey", work / "key.pem", "-in", work / "cert.pem", "-name", CERT_NAME,
             "-out", work / "identity.p12", "-passout", f"pass:{password}"])
        # 3. into the default (login) keychain; -T: codesign may use the key without asking each time
        run(["security", "import", work / "identity.p12", "-P", password, "-T", "/usr/bin/codesign"])
        certificate_file().parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(work / "cert.pem", certificate_file())
    if trust:  # 4. trusted for code signing
        trust_certificate()


# ---------- building ----------

def compile_program(output: Path) -> None:
    """main.swift -> the app's program, for this Mac's chip and macOS 13 or newer (Swift 5 mode: see main.swift)."""
    arch = "arm64" if platform.machine() == "arm64" else "x86_64"
    run(["swiftc", "-O", "-swift-version", "5", "-target", f"{arch}-apple-macos13.0", HERE / "main.swift",
         "-o", output])


def make_icon(png: Path, icns: Path) -> None:
    """icon.png (1024 px) -> AppIcon.icns: every size macOS asks for, made with sips, joined by iconutil."""
    with tempfile.TemporaryDirectory(prefix="jarvis-icon-") as folder:
        iconset = Path(folder) / "AppIcon.iconset"
        iconset.mkdir()
        for size in (16, 32, 128, 256, 512):
            for scale, suffix in ((1, ""), (2, "@2x")):
                run(["sips", "-z", size * scale, size * scale, png,
                     "--out", iconset / f"icon_{size}x{size}{suffix}.png"])
        run(["iconutil", "-c", "icns", iconset, "-o", icns])


def assemble(app: Path, root: Path) -> None:
    """The app's folders: the program, Info.plist, its icon, the project folder it starts, and the source's hash."""
    (app / "Contents" / "MacOS").mkdir(parents=True)
    (app / "Contents" / "Resources").mkdir()
    compile_program(app / "Contents" / "MacOS" / "Jarvis")
    make_icon(HERE / "icon.png", app / "Contents" / "Resources" / "AppIcon.icns")
    shutil.copyfile(HERE / "Info.plist", app / "Contents" / "Info.plist")
    (app / "Contents" / "Resources" / "jarvis-root").write_text(f"{root}\n")
    (app / "Contents" / "Resources" / "source-hash").write_text(f"{source_hash()}\n")


def sign(app: Path, identity: str) -> None:
    """Sign the app (identity: the certificate's name, or "-" for ad hoc), then check the signature."""
    run(["codesign", "--force", "--sign", identity, "--identifier", BUNDLE_ID, app])
    run(["codesign", "--verify", "--strict", app])


def requirement(app: Path = APP) -> str:
    """The app's designated requirement: what macOS knows it by. The same after a rebuild = the same app to macOS
    (it names the bundle id and the certificate; an ad hoc one names the program's hash, which changes)."""
    done = run(["codesign", "-d", "-r-", app])
    text = done.stdout + done.stderr  # codesign writes it to either, by version
    return next((line.split("=>", 1)[1].strip() for line in text.splitlines() if "designated =>" in line), "")


def install(root: Path, trust: bool = True, force: bool = False) -> str:
    """Build, sign and place ~/Applications/Jarvis.app when it is missing or out of date (force: always).
    Returns what happened, in words. Raises RuntimeError when a step fails, with that step's own error."""
    if platform.system() != "Darwin":
        return "Jarvis.app is for a Mac only."
    if not shutil.which("swiftc"):
        return "Jarvis.app not built: it needs Apple's Command Line Tools (run: xcode-select --install)."
    if not force and up_to_date(root):
        return "Jarvis.app is up to date."
    # 1. the certificate (once; one made but never trusted, say the password was cancelled, is only trusted again)
    if not has_identity():
        try:
            if has_certificate() and certificate_file().exists():
                if trust:
                    trust_certificate()
            else:
                make_certificate(trust)
        except RuntimeError as error:  # the app still works, signed ad hoc (said below)
            print(f"  the signing certificate: {error}")
    identity = CERT_NAME if has_identity() else "-"
    # 2. and 3. built and signed beside the old app, which is replaced only when the new one is whole
    with tempfile.TemporaryDirectory(prefix="jarvis-app-") as folder:
        app = Path(folder) / "Jarvis.app"
        assemble(app, root)
        sign(app, identity)
        if APP.exists():
            shutil.rmtree(APP)  # a running Jarvis app keeps running from its open program until it quits
        APP.parent.mkdir(exist_ok=True)
        shutil.move(str(app), APP)
    if identity == "-":
        return (f"Jarvis.app is in {APP.parent}, signed ad hoc ({CERT_NAME} couldn't be made or trusted): macOS "
                "asks for its permissions again after each rebuild.")
    return f"Jarvis.app is in {APP.parent}, signed with {CERT_NAME}. If it was open, quit it and open it again."
