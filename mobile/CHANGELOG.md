# Phone app changelog

What changed in the Android app in each release (D296). The app shows this file: the notes of the version you have
in Settings › App › Updates › Changelog, and the notes of a newer release on the update card before you install it.
Changes to Jarvis on the PC are in the main [CHANGELOG.md](../CHANGELOG.md).

How to write it: one `## [version] - date` per release, then `### Added`, `### Changed` or `### Fixed`, then one
`- ` line per change in plain words (a line may go on, indented by two spaces; `**bold**` works). New changes go
under `## [Unreleased]`, which becomes the release's version when it is published. The app never shows Unreleased.

## [Unreleased]

## [0.1.50] - 2026-12-21

### Changed
- **WhatsApp opens in one tap**: tapping WhatsApp in Settings, or its card on the PC tab, opens the whole WhatsApp
  page straight away, at Waiting, with Groups, Rules and Sent one tap away at the top. Before, it first showed four
  more buttons. The row also says how many replies are waiting.

## [0.1.49] - 2026-12-21

### Changed
- **WhatsApp is easier to get around**: the page has four sections, Waiting, Groups, Rules and Sent, switched at the
  top, so you see one short section at a time instead of one long page. The PC tab and Settings have a button for
  each section, so each one is a single tap away.
- **How much Jarvis takes part** in each group you let it reply in: Quiet (only what is for you), Normal (also what
  is for the whole group, thanks and greetings) or Active (general chat too), under the group in Groups. Changing it
  asks for your fingerprint.
- **Update** checks first that the new version is signed with the same key as your app. When it isn't, the card says
  so and what to do (uninstall once, install the new version, pair again), instead of Android's "the package
  conflicts with an existing package".

## [0.1.47] - 2026-12-21

### Added
- **WhatsApp page:** the replies Jarvis has ready (who asked, the reply, *Send* and *Skip*) and the sends you scheduled
  (*Cancel*), with your groups, limits and rules below them. Open it from the PC tab, or from Settings › WhatsApp, which
  is now a link to it. Send, Skip and Cancel ask for your fingerprint; if the list changed meanwhile (you answered by
  voice), nothing is sent and the app says so.
- **Read voice notes and pictures in WhatsApp:** Settings › WhatsApp has a new switch under the limits. Off, nothing
  leaves your computer and a voice note is only named. On, voice notes go to Groq to be written out, and pictures and
  small PDFs go to Claude to be described, only from groups Jarvis already reads. A voice note is played for a moment to
  get it, so its sender sees it marked played. It asks for your fingerprint.

### Changed
- **Settings › Day › Speaking up:** the list of things Jarvis may bring up is gone. Jarvis now decides by itself what
  is worth saying. You choose which brain decides (Sonnet or Haiku), write what matters to you in your own words, and
  choose what it may read (the start of new messages, errors in your terminal or editor). The study push setting is
  gone too: your study goal is still there.
- **Groups under their community in WhatsApp:** Settings › WhatsApp now shows each community's groups under its
  own heading, and groups that are in no community under "Other groups". You choose the communities and groups on the
  PC.
- **A rule for each person in WhatsApp:** Settings › WhatsApp now lists each person with what Jarvis does with their
  messages (always ask me, draft but never send, or leave out of summaries). Add a name, change a rule or remove
  one; each change asks for your fingerprint. It replaces the old "always ask about these people" list.

## [0.1.45] - 2026-12-13

### Changed
- **The app names your computer:** paired with a Mac, it says "Mac" everywhere it said "PC" (Your Mac, Send to
  Mac, Forget this Mac …); with Arch Linux it still says "PC".
- **Tailscale is optional:** pairing says that on the same Wi-Fi nothing more is needed; Tailscale only adds using
  the app on mobile data.

## [0.1.44] - 2026-12-10

### Added
- **A changelog in the app:** the update card has a Changelog button that shows what is new before you install, and
  Settings › App › Updates › Changelog shows what changed in the version you have and the ones before it.

## [0.1.43] - 2026-12-09

### Changed
- No changes to the phone app; it is rebuilt with the same version as Jarvis on the PC.

## [0.1.42] - 2026-12-08

### Added
- **The app updates itself:** a new release shows on Home and in Settings › App › Updates. Update downloads it,
  checks it and opens Android's installer (Android asks first); your pairing and settings stay. From GitHub is the
  fallback.
- **Rename the assistant** from the phone (You › Profile & look); the app shows the new name everywhere.

### Changed
- **Settings regrouped:** You, Talking, Your day, Connected, Safety and App, in the same look. Gender is a dropdown.
- **The dark look is grey-black,** not bluish; each character keeps its own accent colour.
- The calendars can be set from Settings › Your day.

## [0.1.29] - 2026-12-06

### Added
- **The first public release of the app:** talk or type to Jarvis, browse and send files, get screenshots of the PC,
  and approve risky actions with your fingerprint.
