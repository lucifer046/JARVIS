/* What the website is made of, as plain data (D284, D288): every page's address, title and description, and every
   document the docs reader shows. Read by the app (router.js, docs.js) and by the build (prerender.js), which
   writes each page as its own HTML file with these words in its <head>, for search engines, AI crawlers and link
   previews. No imports, so the build can read it without the app. */

export const SITE_URL = "https://lucifer046.github.io/JARVIS/";  // where GitHub Pages publishes the site
export const DEFAULT_TITLE = "Jarvis: talk to your Linux PC";

// address -> { title for the tab and search results, the description under it }
export const PAGES = {
  "/": { title: DEFAULT_TITLE,
    about: "Jarvis is a free, open-source voice assistant for Linux (Omarchy, Arch Linux, Hyprland). Press Super+Z and speak: it runs your apps, Chrome and your phone, answers out loud in 0.6 s, and asks before anything risky." },
  "/features": { title: "Features",
    about: "What Jarvis does: your desktop, your Chrome, WhatsApp, hard questions, your day, coding agents and the phone, all behind one safety gate." },
  "/install": { title: "Install guide",
    about: "Install Jarvis on Omarchy: Claude Code, two speech keys, one command and a short wizard, then the browser, WhatsApp and the phone app." },
  "/download": { title: "Download",
    about: "Download Jarvis: the one-command install, the Android app, the source code, a container image for testing and every release." },
  "/use": { title: "Everyday use",
    about: "Your first five minutes with Jarvis, and how to start, stop, update and uninstall it." },
  "/help": { title: "Help",
    about: "When something in Jarvis doesn't work: the common problems and their fixes." },
  "/docs": { title: "Docs",
    about: "Jarvis's documents: the README, the user manual, the feature list, the changelog and how to contribute." },
};

// slug -> the file in the repository, its title, the group it is listed under, and a line about it.
// /docs/<slug> shows one (tests/test_site.py checks every /docs/<name> link names one, and that each file exists).
export const DOCS = {
  "readme": { file: "README.md", title: "README and setup guide", group: "Start here",
    about: "What Jarvis is, the full setup guide, starting, updating and uninstalling, and troubleshooting." },
  "user-manual": { file: "docs/USER-MANUAL.md", title: "User manual", group: "Start here",
    about: "How to use every part of Jarvis, with what to say and where to click." },
  "features": { file: "docs/FEATURES.md", title: "Features", group: "Start here",
    about: "Everything Jarvis can do, area by area, with a sentence to try for each." },
  "changelog": { file: "CHANGELOG.md", title: "Changelog", group: "For developers",
    about: "What changed in each Jarvis release, newest first." },
  "agents": { file: "AGENTS.md", title: "Rules for the code", group: "For developers",
    about: "How code in Jarvis is written, tested and documented." },
  "contributing": { file: "CONTRIBUTING.md", title: "Contributing", group: "Community",
    about: "How to report a bug, suggest an idea or send a change to Jarvis." },
  "code-of-conduct": { file: "CODE_OF_CONDUCT.md", title: "Code of conduct", group: "Community",
    about: "How everyone who takes part in Jarvis treats each other." },
  "security": { file: "SECURITY.md", title: "Security", group: "Community",
    about: "How Jarvis protects you, which versions get fixes, and how to report a problem privately." },
  "license-mit": { file: "LICENSE-MIT", title: "MIT License", group: "Licenses",
    about: "Jarvis is dual licensed: the MIT License." },
  "license-gpl": { file: "LICENSE-GPL-3.0", title: "GNU GPL v3.0", group: "Licenses",
    about: "Jarvis is dual licensed: the GNU General Public License v3.0." },
};
