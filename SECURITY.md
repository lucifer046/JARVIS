# Security policy

## Supported versions

Only the newest release gets security fixes. Jarvis checks GitHub for a new version every 6 hours and asks before
installing it, so staying current takes one "yes".

| Version | Supported |
|---|---|
| 0.1.29 (latest) | yes |
| older | no |

## Reporting a vulnerability

Please report security problems **privately**: on GitHub, open the repository's **Security** tab and choose
**Report a vulnerability**. Don't open a public issue. Include what you found, how to reproduce it, and what an
attacker could do with it. You will get an answer as soon as possible.

## How Jarvis protects you

- **One safety gate.** Every action that changes the computer is checked, confirmed when risky, verified and written
  to an audit log. Deleting system files, killing processes and `sudo` are never done.
- **Your data stays local.** Settings, history, memories and keys live in `~/.jarvis/` with private permissions.
  API keys go in the system keyring or a `0600` file and are never logged.
- **Local web UI only.** The web UI listens on `localhost` with a login token and a strict Content Security Policy.
- **Phone access is off by default.** When on, it listens only on your Wi-Fi and Tailscale addresses, needs a paired
  phone, and risky requests need the owner's fingerprint.
- **Browser control is opt-in per Chrome profile** and changes only tabs Jarvis opened. Passwords, card numbers and
  one-time codes are never typed.
