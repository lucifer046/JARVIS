<!-- The Install page (/install): the whole install guide for Arch Linux (Omarchy, Hyprland), step by step, the macOS beta guide (v1.45), and running Jarvis from a clone. The words follow README.md: when its setup changes, change this page in the same commit (tests/test_site.py checks the install command). -->
<template>
<!-- ---------- install guide ---------- -->
<section class="block page-top" id="install">
  <p class="eyebrow">Install guide</p>
  <h1>About 30 minutes for everything.</h1>
  <p class="sub">Steps 1 to 4 (about 15 minutes) are enough to talk to Jarvis. Each step ends with a check.</p>
  <!-- the two systems Jarvis runs on: Arch first (the steps right below), the Mac beta further down -->
  <div class="grid two platforms">
    <a class="panel platform" href="#step-1"><span class="tag">supported</span><h3>Arch Linux</h3>
      <p>Omarchy with Hyprland. The steps right below.</p></a>
    <a class="panel platform" href="#macos"><span class="tag warn">beta</span><h3>macOS</h3>
      <p>macOS 13 or newer, with its own menu-bar app. <span class="link">The Mac steps</span></p></a>
  </div>

  <div class="panel needs">
    <div class="panel-head"><span>You'll need</span><span class="tag">before you start</span></div>
    <ul class="cols">
      <li>An <a href="https://omarchy.org">Omarchy</a> (Arch Linux, Hyprland) laptop with a microphone and internet; on a Mac, <a href="#macos">the Mac steps</a></li>
      <li>A Claude account on a paid plan (Pro or Max)</li>
      <li>Free accounts at AssemblyAI and Groq</li>
      <li>Google Chrome, for steps 5 and 6</li>
      <li>An Android phone, for step 7</li>
    </ul>
  </div>

  <ol class="steps">
    <li class="step" id="step-1">
      <span class="n">1</span>
      <div><h3>Claude Code, the brain</h3>
        <p>Jarvis has no AI account of its own: it runs Claude Code (<code>claude -p</code>) signed in with your Claude account.</p>
        <div class="cmd"><pre><code>curl -fsSL https://claude.ai/install.sh | bash   # or: npm install -g @anthropic-ai/claude-code
claude                                           # your browser opens: sign in and allow access, then type /exit</code></pre><button class="copy" type="button">Copy</button></div>
        <p class="check"><b>Check</b> <code>claude -p "say hello"</code> prints an answer.</p></div>
    </li>
    <li class="step" id="step-2">
      <span class="n">2</span>
      <div><h3>The AssemblyAI and Groq keys</h3>
        <p>Jarvis hears every request with two speech engines at once: AssemblyAI (live, very good with names) and Groq
          Whisper (Hindi and Hinglish). Both have free tiers.</p>
        <ol class="sub-list">
          <li><b>AssemblyAI:</b> sign up at <a href="https://www.assemblyai.com/dashboard">assemblyai.com</a>. Your API key is on the dashboard's first page: copy it.</li>
          <li><b>Groq:</b> sign up at <a href="https://console.groq.com/keys">console.groq.com</a>, open API Keys, click Create API Key, give it any name and copy it (Groq shows it only once).</li>
          <li>Keep both at hand: the wizard in step 4 asks for them.</li>
        </ol>
        <p class="note">Change them later in the web UI → You → API keys. Keys are kept in your keyring, or in
          <code>~/.jarvis/config/secrets.env</code> readable by you only, and never written to a log.</p></div>
    </li>
    <li class="step" id="step-3">
      <span class="n">3</span>
      <div><h3>Install Jarvis</h3>
        <p>One command in a terminal:</p>
        <div class="cmd"><pre><code>curl -fsSL https://<wbr>raw.githubusercontent.com/<wbr>lucifer046/<wbr>JARVIS/<wbr>main/<wbr>install.sh | bash</code></pre><button class="copy" type="button">Copy</button></div>
        <p>It installs the missing system packages (asking for your password once), lets Jarvis use the keyboard and
          mouse, puts Jarvis in <code>~/.local/share/jarvis</code> with its voice model and web UI, adds the shortcuts,
          the bar icon, "Jarvis" in the app launcher and a <code>jarvis</code> command, and makes Jarvis start at every
          login. Then it starts the wizard. It is safe to run again: it only does what is missing.</p>
        <p class="check"><b>Check</b> <code>jarvis doctor</code> shows every check with a tick, or what to do about it.</p></div>
    </li>
    <li class="step" id="step-4">
      <span class="n">4</span>
      <div><h3>The first-run wizard</h3>
        <p>It starts by itself after the install (any time later: <code>jarvis first-run</code>) and asks only what Jarvis can't work without:</p>
        <ol class="sub-list">
          <li><b>Claude:</b> only if it isn't installed or signed in yet.</li>
          <li><b>Keys:</b> paste the AssemblyAI key, then the Groq key.</li>
          <li><b>Microphone:</b> press Enter, say a sentence, and see what was heard.</li>
          <li><b>Your name:</b> only if your computer account has none.</li>
        </ol>
        <p class="note"><code>jarvis first-run --full</code> also asks about the names Jarvis must hear right, the voice
          and its speed, and the safety level.</p>
        <p class="check"><b>Check</b> press Super+Z, say "what's my battery?", press Super+Z again. Jarvis answers out loud.</p></div>
    </li>
    <li class="step" id="step-5">
      <span class="n">5</span>
      <div><h3>The browser <em>recommended</em></h3>
        <p>Jarvis works in your own Google Chrome, with your logins, through the Open Browser Use extension. It acts
          only in the Chrome profiles where you add it, and only in tabs it opened itself (unless you ask it to close a
          whole profile).</p>
        <ol class="sub-list">
          <li>Open the Browser setup checklist: the web UI (Super+Shift+J → Browser → Setup), or the bar panel (click the Jarvis icon → Browser).</li>
          <li>Go down the list; each step lights up when it is done: Chrome installed (<code>yay -S google-chrome</code>),
            browser control linked, Open Browser Use added in each profile Jarvis may use, and the default profile picked.</li>
        </ol>
        <p class="check"><b>Check</b> say "list my browser profiles", then "open example.com".</p></div>
    </li>
    <li class="step" id="step-6">
      <span class="n">6</span>
      <div><h3>WhatsApp <em>optional</em></h3>
        <p>The WhatsApp assistant reads the groups of one community you choose, tells you what needs you, and sends
          replies only after your yes. It runs in WhatsApp Web inside Chrome, so it needs step 5. Open the web UI →
          WhatsApp → Setup; it lights up each step:</p>
        <ol class="sub-list">
          <li>Pick the Chrome profile WhatsApp will live in.</li>
          <li>Sign in to WhatsApp Web: on your phone open WhatsApp → Settings → Linked devices → Link a device, and scan the QR code.</li>
          <li>Let Chrome talk to Jarvis: click Allow (once).</li>
          <li>Load the extension: open extensions, turn on Developer mode, and drag the <code>jarvis-whatsapp</code> folder onto the page.</li>
          <li>Reload the WhatsApp tab. The checklist shows connected within a few seconds.</li>
          <li>Choose your community and tick the groups Jarvis may read. Each group starts read only; Jarvis asks once whether to reply there by itself.</li>
        </ol>
        <p class="check"><b>Check</b> say "check my WhatsApp".</p></div>
    </li>
    <li class="step" id="step-7">
      <span class="n">7</span>
      <div><h3>The phone app and Tailscale <em>optional</em></h3>
        <p>The Android app reaches the PC over your home Wi-Fi, or from anywhere through Tailscale (a private network
          between your own devices). It never goes over the open internet. On the same Wi-Fi you need only the app:
          Tailscale is optional, on Arch and on a Mac.</p>
        <div class="grid two tight">
          <div class="mini"><h4>7a · Install the app</h4>
            <p>On the phone, download the APK and open it. Android asks to allow installs from your browser once.</p>
            <a class="btn solid" href="https://github.com/lucifer046/JARVIS/releases/latest/download/jarvis-android-arm64.apk">Download the APK</a></div>
          <div class="mini"><h4>7b · Turn on phone access and pair</h4>
            <p>Web UI → Phone → Phone access: On, then Pair a phone. Scan the QR code in the app (valid 2 minutes) and
              press "Same number, let it in" when both screens show the same 6 digits.</p>
            <div class="cmd"><pre><code>jarvis phone on
jarvis phone pair</code></pre><button class="copy" type="button">Copy</button></div></div>
        </div>
        <details class="more-steps" id="step-7e">
          <summary>7c to 7e · Use the phone away from home (Tailscale, firewall)</summary>
          <h4>7c · Tailscale on the PC (optional)</h4>
          <p>On a Mac: Tailscale from the Mac App Store, signed in; Jarvis finds it by itself. On Arch:</p>
          <div class="cmd"><pre><code>sudo pacman -S --needed tailscale            # install it
sudo systemctl enable --now tailscaled       # start it now and at every boot
sudo tailscale up                            # prints a link: open it and sign in
tailscale ip -4                              # your PC's Tailscale address, 100.x.y.z</code></pre><button class="copy" type="button">Copy</button></div>
          <p class="note">Tailscale signs a device out after about 180 days: in the
            <a href="https://login.tailscale.com/admin/machines">admin console</a>, open your PC's menu and choose Disable key expiry.</p>
          <h4>7d · Tailscale on the phone (optional)</h4>
          <p>Install Tailscale from the Play Store, sign in with the same account as the PC, and turn on Always-on VPN
            (Android Settings → Network &amp; internet → VPN → Tailscale). Open the app once on the same Wi-Fi as the PC
            and it learns the PC's Tailscale address by itself.</p>
          <h4>7e · If a firewall blocks the phone</h4>
          <p>With <code>ufw</code>, the web UI's Phone page shows the two commands for your network. They look like this:</p>
          <div class="cmd"><pre><code>sudo ufw allow from 192.168.1.0/24 to any port 8766 proto tcp     # the home Wi-Fi
sudo ufw allow in on tailscale0 to any port 8766 proto tcp        # Tailscale</code></pre><button class="copy" type="button">Copy</button></div>
        </details>
        <p class="check"><b>Check</b> the phone is listed under Paired phones with a lit light, and the app shows Jarvis's state.</p></div>
    </li>
  </ol>
</section>

<!-- ---------- macOS beta (v1.45; the user manual's "On a Mac (beta)" part, keep the two in step) ---------- -->
<section class="block" id="macos">
  <p class="eyebrow">macOS · beta</p>
  <h2>Jarvis on a Mac.</h2>
  <p class="caution"><b>Beta</b> Jarvis runs on a Mac through its own menu-bar app, with the same hover bot, voice
    and web UI as on Linux. It is newer there than on Arch: some things may still be rough. Updates come by
    themselves, like on Linux; please <a href="https://github.com/lucifer046/JARVIS/issues">report</a> anything
    that goes wrong.</p>
  <div class="panel needs">
    <div class="panel-head"><span>You'll need</span><span class="tag">before you start</span></div>
    <ul class="cols">
      <li>A Mac with macOS 13 or newer (Apple silicon or Intel), a microphone and internet</li>
      <li><a href="https://brew.sh">Homebrew</a> (step 1)</li>
      <li>A Claude account on a paid plan (Pro or Max)</li>
      <li>Free accounts at AssemblyAI and Groq (<a href="#step-2">step 2 above</a>)</li>
      <li>Google Chrome, for the browser and WhatsApp</li>
      <li>An Android phone, for the phone app</li>
    </ul>
  </div>
  <ol class="steps">
    <li class="step" id="macos-1"><span class="n">1</span>
      <div><h3>Homebrew</h3>
        <p>Already have it? Skip this. Otherwise, in Terminal (it asks for your password and installs Apple's Command
          Line Tools too):</p>
        <div class="cmd"><pre><code>/bin/bash -c "$(curl -fsSL https://<wbr>raw.githubusercontent.com/<wbr>Homebrew/<wbr>install/<wbr>HEAD/<wbr>install.sh)"</code></pre><button class="copy" type="button">Copy</button></div>
        <p class="check"><b>Check</b> <code>brew --version</code> prints a version.</p></div>
    </li>
    <li class="step" id="macos-2"><span class="n">2</span>
      <div><h3>The AssemblyAI and Groq keys</h3>
        <p>The same two free keys as on Linux: <a href="#step-2">step 2 above</a>. Keep them at hand for the wizard.</p></div>
    </li>
    <li class="step" id="macos-run"><span class="n">3</span>
      <div><h3>Install Jarvis</h3>
        <p>The same one command as on Linux:</p>
        <div class="cmd"><pre><code>curl -fsSL https://<wbr>raw.githubusercontent.com/<wbr>lucifer046/<wbr>JARVIS/<wbr>main/<wbr>install.sh | bash</code></pre><button class="copy" type="button">Copy</button></div>
        <p>It installs every tool Jarvis uses with Homebrew, and Claude Code when it is missing, puts Jarvis in
          <code>~/.local/share/jarvis</code> with its voice and web UI, builds the <b>Jarvis app</b> in
          <code>~/Applications</code>, adds a <code>jarvis</code> command, and starts the wizard. macOS asks for your
          login password once (to trust Jarvis's own signing certificate) and may ask whether codesign may use its key:
          click <b>Always Allow</b>. If Apple's Command Line Tools are missing, their installer opens: run the command
          again when it finishes. Safe to run again: it only does what is missing.</p>
        <p class="note">To type <code>jarvis</code> anywhere, add <code>~/.local/bin</code> to your PATH, as the
          installer shows: <code>echo 'export PATH="$HOME/.local/bin:$PATH"' &gt;&gt; ~/.zshrc</code>, then open a
          new Terminal.</p></div>
    </li>
    <li class="step" id="macos-4"><span class="n">4</span>
      <div><h3>The first-run wizard and two permissions</h3>
        <p>It asks for the Claude sign-in (only if needed), your two keys and a microphone test, then opens Jarvis.
          Any time later: <code>jarvis first-run</code>. It also opens <b>Accessibility</b> and <b>Screen
          Recording</b> in System Settings in turn: switch <b>Jarvis</b> on in each (add it with <b>+</b> if it isn't
          listed); it restarts Jarvis for you. The microphone is asked the first time you talk.</p>
        <p class="check"><b>Check</b> <code>jarvis doctor</code> shows both permissions with a tick.</p></div>
    </li>
    <li class="step" id="macos-5"><span class="n">5</span>
      <div><h3>Talk to it</h3>
        <p>Jarvis is a round icon in the menu bar, and its character floats at the bottom right: click it to talk,
          drag it anywhere. Or press <b>Cmd+Option+Z</b>, speak, and press it again (on a Mac, Super in Jarvis's
          shortcuts is Cmd+Option). It starts at every login; untick "Start at login" in its menu to stop that.</p>
        <p class="check"><b>Check</b> the menu says "Jarvis: idle", and "what time is it" gets a spoken answer.</p></div>
    </li>
    <li class="step" id="macos-6"><span class="n">6</span>
      <div><h3>The browser, WhatsApp and the phone</h3>
        <p>The same as on Linux: <a href="#step-5">steps 5 to 7 above</a>. Install Chrome from
          <a href="https://www.google.com/chrome/">google.com/chrome</a>. On the same Wi-Fi the phone needs only the
          app; Tailscale (from the Mac App Store) is optional, for using it away from home. When you ask Jarvis to
          start or type into Claude Code, macOS asks once whether Jarvis may control Terminal: allow it.</p>
        <p>Slow speech with pauses: turn off Low Power Mode. Anything else: <RouterLink to="/help">Help</RouterLink>.</p></div>
    </li>
  </ol>
</section>

<!-- ---------- developers ---------- -->
<section class="block" id="dev">
  <p class="eyebrow">For developers</p>
  <h2>Run it from a clone.</h2>
  <p class="sub">Python 3.13 or 3.14 on Arch Linux or macOS; <code>uv</code> is used when installed.</p>
  <div class="grid one">
    <div class="cmd"><pre><code>git clone https://github.com/lucifer046/JARVIS.git && cd JARVIS
python setup.py             # .venv, libraries, models, web UI
python setup.py --desktop   # shortcuts, bar panel, app launcher
python run.py               # start Jarvis
python run.py doctor        # check the machine</code></pre><button class="copy" type="button">Copy</button></div>
    <div class="cmd"><pre><code>uv run pytest                       # automated tests
uv run ruff check .                 # lint
python usertests/&lt;name&gt;.py --help   # run-by-hand checks
python run.py ctl watch             # every event, live
python privacy_check.py --all       # nothing personal in the project</code></pre><button class="copy" type="button">Copy</button></div>
  </div>
  <p class="more">The rules for changing the code are in <RouterLink to="/docs/agents">AGENTS.md</RouterLink>;
    how to help in <RouterLink to="/docs/contributing">Contributing</RouterLink>.</p>
</section>
</template>
