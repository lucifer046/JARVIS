<!-- The Help page (/help): the common problems and their fixes. -->
<template>
<section class="block page-top" id="help">
  <p class="eyebrow">Troubleshooting</p>
  <h1>When something doesn't work.</h1>
  <div class="panel">
    <table class="trouble">
      <tr><th>Jarvis doesn't answer</th><td><code>jarvis doctor</code>; then <code>systemctl --user status jarvis</code> and the log in <code>~/.jarvis/logs/jarvis.log</code>.</td></tr>
      <tr><th>"I can't answer that right now"</th><td>Claude is signed out or at its usage limit: run <code>claude</code> and sign in. Instant commands keep working.</td></tr>
      <tr><th>It heard nothing</th><td>Check the two keys (You → API keys) and the microphone: <code>jarvis first-run</code> repeats the mic test.</td></tr>
      <tr><th>A key shows "not working"</th><td>Its service refused it. Make a new key on that service's site, paste it in You → API keys and press Test.</td></tr>
      <tr><th>"I can't control Chrome"</th><td>Browser → Setup: add Open Browser Use to that profile.</td></tr>
      <tr><th>"Chrome's link to Open Browser Use…"</th><td>Run <code>python setup.py</code> in the Jarvis folder; an open Chrome connects in a moment.</td></tr>
      <tr><th>A WhatsApp reply isn't what you meant</th><td>Say what's wrong before the yes: <i>"no, don't send this"</i>, <i>"make it shorter"</i>, <i>"just reframe what I said"</i>. What Jarvis reads out is exactly what it sends.</td></tr>
      <tr><th>WhatsApp isn't connected</th><td>WhatsApp → Setup: reload the WhatsApp tab; check the extension is on in <code>chrome://extensions</code>.</td></tr>
      <tr><th>WhatsApp groups "can't be found", or a check reads only a few messages, while WhatsApp is on another workspace</th><td>Hyprland stops drawing a window you can't see. Keep the WhatsApp window drawn: add <code>o.window("^chrome-web\\.whatsapp\\.com.*", { render_unfocused = true })</code> to <code>~/.config/hypr/hyprland.lua</code>.</td></tr>
      <tr><th>"WhatsApp can't reach Jarvis: its link with Chrome isn't set up"</th><td>Settings → WhatsApp → Setup: <b>Let Chrome talk to Jarvis</b> (or <code>python setup.py --whatsapp</code>), then reload the WhatsApp tab.</td></tr>
      <tr><th>Clicks fail: "I can't use /dev/uinput (no permission)"</th><td>The message says what to do: log out and back in once after a fresh install, or run <code>install.sh</code> again.</td></tr>
      <tr><th>WhatsApp says it "couldn't find" a part of the page (a reaction, a poll, the members, a chat's menu, a voice note)</th><td>WhatsApp changed its page, or that part has not been checked on your version yet. Nothing was changed and the rest keeps working. <code>python usertests/whatsapp.py --test-probe</code> shows which parts the page has.</td></tr>
      <tr><th>The phone can't pair</th><td>Phone access must be on; scan within 2 minutes; check the firewall (<RouterLink to="/install#step-7e">step 7e</RouterLink>). "qrencode isn't installed": <code>sudo pacman -S qrencode</code>, on a Mac <code>brew install qrencode</code>.</td></tr>
      <tr><th>Mac: Jarvis can't type, click or see windows</th><td>System Settings → Privacy &amp; Security → Accessibility and Screen Recording: switch Jarvis on, then quit and reopen it. <code>jarvis doctor</code> shows both.</td></tr>
      <tr><th>Mac: no Jarvis icon in the menu bar</th><td>It can hide beside the notch: open the Jarvis app again from Applications and its menu opens at the pointer.</td></tr>
      <tr><th>Mac: slow speech with pauses</th><td>Turn off Low Power Mode (System Settings → Battery), or set the voice to Fast in Settings.</td></tr>
      <tr><th>Mac: Jarvis can't start or type into Claude Code</th><td>Allow Jarvis to control Terminal when macOS asks (System Settings → Privacy &amp; Security → Automation).</td></tr>
      <tr><th>The phone's Update says "signed with a new key"</th><td>That release was signed with another key, so Android won't install it over the app: uninstall Jarvis on the phone once, install the new version and pair it again.</td></tr>
      <tr><th>The phone works only at home</th><td>Normal without Tailscale, which is optional. For mobile data: Tailscale on both, same account, both on: <code>tailscale status</code> lists the phone.</td></tr>
      <tr><th>The clock is hours off after Windows (dual boot)</th><td>Windows keeps the hardware clock in local time: set it to keep UTC, as the <RouterLink to="/docs/user-manual#18-troubleshooting">user manual</RouterLink> shows.</td></tr>
    </table>
  </div>
  <p class="more">More in the <RouterLink to="/docs/user-manual#18-troubleshooting">user manual</RouterLink>,
    or <a href="https://github.com/lucifer046/JARVIS/issues/new/choose">report a bug</a>.</p>
</section>
</template>
