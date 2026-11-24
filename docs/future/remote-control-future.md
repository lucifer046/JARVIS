# remote-control-future.md — Controlling Jarvis from your phone, from anywhere (FUTURE — not scheduled)

> **Update 2026-11-24 (D163):** approved and scheduled as [phone-control.md](../planning/phone-control.md) (v1.28, v1.31, v1.32). This doc stays as the background safety model.

**Status: future work, to be implemented "very later", only after the desktop build is perfect and stable.** Nothing in this doc is built in M0–M8. This file exists so that the architecture is **designed for it now** and adding remote control later needs a new gateway process, not a redesign.

> **Update 2026-11-24 (D160):** the native phone app is now planned in [mobile-app-flutter.md](mobile-app-flutter.md) (Flutter, Tailscale, output to phone or PC, files). It reuses this doc's safety model and the Web UI server; no separate gateway is needed for it.

## 1. What it will be
> **Update 2026-11-15 (D71):** the Web UI ([ui.md §9–§11](../subsystems/ui.md)) is designed phone-ready from the start (QR pairing, per-device tokens, HTTPS, PWA). The "stage 1 PWA" below is therefore the Web UI itself; the separate gateway and relay stay future options for off-network access.

A mobile app (Android/iOS, or a PWA first) that can: push-to-talk or type to Jarvis on your PC from any network; hear Jarvis's reply (TTS streamed to the phone) or read it; see screenshots/status/HUD tiles; receive push notifications (task done, confirmation needed, alerts); approve/deny confirmations; trigger scenes/quick actions; view and cancel background tasks; wake the PC.

## 2. Principles
1. **The desktop daemon is never exposed to the internet.** It stays bound to local Unix sockets/loopback. A separate, optional **`jarvis-remote` gateway** is the only thing that talks to the outside, outbound or over a private network. Off by default.
2. **Same brain, same gate.** A remote request becomes the same typed Action and passes the **same safety gate** — with stricter defaults for the remote origin (§5).
3. **End-to-end encrypted, paired devices only.** No account on someone else's server holding your commands in plaintext.
4. **Remote is just another channel.** Voice, text, UI and remote differ only by `origin`; everything downstream is shared.

## 3. Hooks we put in NOW (cheap, so future remote doesn't force rewrites)
| Hook | Where | Why |
|---|---|---|
| Every turn carries `origin` ∈ {`voice`,`text`,`ui`,`remote:<device-id>`} and `channel` metadata | `ipc/protocol`, runtime, audit log | policy and logging can differ per origin |
| `jarvis.sock` protocol is **versioned, JSON-lines, transport-agnostic**, with request ids and event streams; the UI and `jarvis-ctl` are just clients | `ipc/` (ops.md, ui.md) | a gateway can bridge the same protocol over a network unchanged |
| Safety policy takes `origin` as an input (default table per origin) | `actions/policy` | remote can be stricter without branching code |
| Confirmations are bound to the **channel/device that asked**, redeemable only from an authenticated origin (voice at the PC or the same paired phone) | `actions/confirmations` | prevents cross-channel hijack |
| Audio input is an **abstract stream source** (mic, file, network) feeding the same VAD/STT router | `audio/` | phone voice = another source (Opus decode → PCM) |
| TTS output is an **abstract sink** (speaker, WAV file, network stream) | `tts/` | stream replies to the phone |
| Notifications go through one `notify()` fan-out (desktop, HUD, future push) | services | push later without touching callers |
| Task manager has ids, status, cancel (needed anyway) | services | phone "what's running / cancel" |
| Screenshots/status are produced as files/JSON by the same functions the UI uses | hands/screen, state | phone viewer reuses them |
| All data-dir paths, config and device registry live in the data dir | data-and-persistence.md | paired devices survive reinstall |
| Per-origin rate limits and an "away mode" flag in config | core/config | ready for remote |

## 4. Reference architecture (later)
```
 Phone app ──(E2E-encrypted)── [ private network OR relay ] ──► jarvis-remote (gateway, separate process, outbound only)
                                                                       │ same JSON-lines protocol
                                                                       ▼
                                                      jarvis.sock (local only) ─► daemon (unchanged)
```
**Transport options** (found in 2026 projects; vendor/community claims, not verified by me — evaluate when the time comes):
1. **Private network (recommended first)**: Tailscale/WireGuard — devices join a private mesh, connections go peer-to-peer where possible, relay fallback stays end-to-end encrypted; the gateway authenticates the caller by network identity; no ports opened. Sources: [Tailscale notes](https://notes.nicolasdeville.com/apps/tailscale/), [Paseo connectivity docs](https://paseo.sh/docs/connectivity.md).
2. **E2E relay**: phone and PC both connect outbound to a relay that only forwards ciphertext; pairing by one-time QR; X25519 key exchange + ChaCha20-Poly1305 appears in several projects ([Airloom](https://github.com/BobStrogg/Airloom), [Codex Remote](https://github.com/RealDyllon/codex-remote), [AgentsRoom sync](https://agentsroom.dev/docs/mobile-desktop-sync)). The relay still sees metadata (who's online, when). Self-host it if used.
3. Pairing with a short authentication string compared on both screens (e.g. ECDH + 6-digit code) is another pattern ([Loopsy](https://cdn.jsdelivr.net/npm/loopsy@1.0.53/README.md)).
**App options** (decide later): stage 1 **PWA** served by the gateway over the private network (fastest, no store, no native code); stage 2 native (Flutter/Kotlin/Swift) for background push, mic reliability, widgets.

## 5. Security model for the remote origin (defaults, all configurable)
- Device pairing: one-time QR/code **shown only on the PC while you're present**; per-device keypair stored in the data dir; revoke any device from the UI/CLI; list devices with last-seen.
- Level cap: remote origin **cannot use `free`**; default `ask` for side effects; floor actions (send/publish, system, secrets, money, wipe, power) require **PC-side or biometric-on-phone confirmation**; configurable allowlist of remotely-permitted actions (read-only status, scenes, media, timers, notifications by default).
- Sensitive operations off remotely by default: shell commands, file deletes, screen share, camera, anything touching secrets.
- Rate limits, replay protection (nonces/timestamps), audit log with `origin`, and an **away-mode kill switch** (voice "disable remote" or a key on the PC; also remotely "lock Jarvis").
- Gateway has no logic: it authenticates, decrypts, forwards to `jarvis.sock`, streams events back. A compromised gateway can't bypass the gate because the gate lives in the daemon.
- Honest limit: a phone that's stolen and unlocked, or prompt injection through remote text, are residual risks; the confirmation floor is the mitigation.

## 6. PC availability
Wake-on-LAN or "keep awake while away" setting; behaviour when the PC is asleep/offline (queue vs fail clearly); battery policy when away; gateway as a systemd user unit that reconnects with backoff.

## 7. Latency expectation (theoretical, not measured)
Adds network RTT both ways (typically 30–200 ms over a good path) plus audio upload/Opus encode; push-to-talk from the phone ≈ desktop PTT + ~0.2–0.5 s; reply audio streamed clause-by-clause as on desktop.

## 8. When we start it (entry criteria)
Desktop build stable (M0–M8 acceptance met), usertests green, share/browser benchmarks at target, persistence/export proven. Then: M-R1 gateway + PWA over private network (status, text, approvals); M-R2 phone voice in/out; M-R3 native app + push; M-R4 hardening review.

### 8b. Interim phone link (approved 2026-11-12, D67 — M6, not part of remote control)
Two small pieces give phone awareness without a gateway: **KDE Connect** (phone notifications on the PC, shared clipboard, find my phone, phone as media remote; local network only) and **one-way push** for "task done / confirmation waiting" via ntfy (self-hostable) or a Telegram bot. Push carries a title only, never message text, page content or file names, and it cannot send commands back — approving anything from the phone still waits for the real gateway and its security model (§5). Both go through the single `notify()` fan-out from §3.

---

## 9. Comparison — remote-access options and why others fail (research added 2026-11-12)
Tags: **[web]** vendor/community project docs (their own security claims, not audited) · **[judgment]** mine. Status stays **future**.

### 9.1 Why design it now
The expensive mistake is a daemon that listens on the network. Retrofitting auth, origin-aware policy and transport-agnostic protocols later means rewriting the core. Hence the cheap hooks in §3.

### 9.2 Options compared
| Option | How it works | Pros | Cons / risk | Verdict |
|---|---|---|---|---|
| **Port-forward / expose the daemon** | open a port on your router | simple | exposes a desktop-control API to the internet | **never** |
| **Tailscale / WireGuard mesh** | devices join a private network; peer-to-peer where possible, E2E-encrypted relay fallback; identity-based access **[web]** | no open ports; strong crypto; NAT traversal | depends on a coordination service (Tailscale) or self-hosting (Headscale) [judgment]; phone must run the client | **recommended first** |
| **E2E-encrypted relay** (Airloom, Codex Remote, AgentsRoom style) | phone and PC connect outbound to a relay that forwards ciphertext; one-time QR pairing; X25519 + ChaCha20-Poly1305 reported **[web]** | works behind any NAT; no VPN app | relay sees metadata (who's online); new code to trust; security claims unaudited **[web]** | second option, self-host the relay |
| **Daemon outbound-only to a relay, localhost-bound** (Paseo style) | daemon never listens; phone meets it via relay **[web]** | small attack surface | relay dependency | pattern we copy for the gateway |
| **Short-code pairing with visual check** (ECDH + 6-digit SAS) **[web]** | user compares code on both screens | good MITM defence | UX step | combine with QR pairing |
| **Cloud tunnels (ngrok/Cloudflare-style)** | public URL → your PC | easy | public endpoint, third-party sees traffic unless E2E on top | not recommended [judgment] |
| **Remote desktop (VNC/RDP/AnyDesk)** | stream the screen | full control | not "assistant" control; heavy; exposes everything | different product |

### 9.3 Why existing remote-agent tools fail you
They are built for *coding agents* (terminal/chat), not for a desktop assistant with uinput, screen share and browser access; their trust model is "the phone is you". Jarvis adds per-origin policy, floor confirmations on the PC, device revocation, and an away-mode kill switch — remote can't turn the gate off.

### 9.4 Sources
[Airloom](https://github.com/BobStrogg/Airloom) · [Codex Remote](https://github.com/RealDyllon/codex-remote) · [AgentsRoom mobile sync](https://agentsroom.dev/docs/mobile-desktop-sync) · [Paseo security](https://paseo.sh/docs/security) · [Paseo connectivity](https://paseo.sh/docs/connectivity.md) · [Loopsy](https://cdn.jsdelivr.net/npm/loopsy@1.0.53/README.md) · [Tailscale notes](https://notes.nicolasdeville.com/apps/tailscale/)
