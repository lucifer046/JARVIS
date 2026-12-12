<!-- The Install page (/install): the whole install guide, step by step, the macOS beta for testers (v1.45), and running Jarvis from a clone. The words follow README.md: when its setup changes, change this page in the same commit (tests/test_site.py checks the install command). -->
<template>
<!-- ---------- install guide ---------- -->
<section class="block page-top" id="install">
  <p class="eyebrow">Install guide</p>
  <h1>About 30 minutes for everything.</h1>
  <p class="sub">Steps 1 to 4 (about 15 minutes) are enough to talk to Jarvis. Each step ends with a check.</p>

  <div class="panel needs">
    <div class="panel-head"><span>You'll need</span><span class="tag">before you start</span></div>
    <ul class="cols">
      <li>An <a href="https://omarchy.org">Omarchy</a> laptop with a microphone and internet</li>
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
          <li>Choose your community and tick the groups Jarvis may read. Each group starts read only.</li>
        </ol>
        <p class="check"><b>Check</b> say "check my WhatsApp".</p></div>
    </li>
    <li class="step" id="step-7">
      <span class="n">7</span>
      <div><h3>The phone app and Tailscale <em>optional</em></h3>
        <p>The Android app reaches the PC over your home Wi-Fi, or from anywhere through Tailscale (a private network
          between your own devices). It never goes over the open internet. On the same Wi-Fi you need only the app.</p>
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
          <h4>7c · Tailscale on the PC</h4>
          <div class="cmd"><pre><code>sudo pacman -S --needed tailscale            # install it
sudo systemctl enable --now tailscaled       # start it now and at every boot
sudo tailscale up                            # prints a link: open it and sign in
tailscale ip -4                              # your PC's Tailscale address, 100.x.y.z</code></pre><button class="copy" type="button">Copy</button></div>
          <p class="note">Tailscale signs a device out after about 180 days: in the
            <a href="https://login.tailscale.com/admin/machines">admin console</a>, open your PC's menu and choose Disable key expiry.</p>
          <h4>7d · Tailscale on the phone</h4>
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

<!-- ---------- macOS beta: testers only (v1.45; the README's "macOS beta" part, keep the two in step) ---------- -->
<section class="block" id="macos">
  <p class="eyebrow">macOS · beta</p>
  <h2>For testers only. Not tested on a real Mac yet.</h2>
  <p class="caution"><b>Beta</b> Jarvis on macOS is being built now and is under testing: so far it was checked only on
    a fake Mac in the automated tests and on GitHub's Mac. Jarvis can now run on a Mac through its own menu-bar app,
    but nobody has started it there yet, so failures are expected. Test on a Mac you don't mind testing on: first
    the 20-minute check below, which puts back everything it changes, then running Jarvis itself.</p>
  <div class="panel needs">
    <div class="panel-head"><span>What is tested now</span><span class="tag warn">testing only</span></div>
    <ul class="cols">
      <li>The Mac's folders, tools and Keychain</li>
      <li>Windows: focus, move, maximize, minimise</li>
      <li>Typing in any language, the pointer</li>
      <li>Pictures of the screen</li>
      <li>Volume, music players, brightness</li>
      <li>Wi-Fi, Bluetooth, the lock, battery and memory</li>
      <li>Opening and quitting apps, Jarvis's window in Chrome</li>
      <li>A screenshot of an area you drag</li>
    </ul>
  </div>
  <p class="sub">You'll need a Mac with macOS 13 or newer and <a href="https://brew.sh">Homebrew</a>. About 20 minutes, all in Terminal.</p>
  <ol class="steps">
    <li class="step"><span class="n">1</span>
      <div><h3>The tools</h3>
        <div class="cmd"><pre><code>brew install uv git blueutil switchaudio-osx</code></pre><button class="copy" type="button">Copy</button></div></div>
    </li>
    <li class="step"><span class="n">2</span>
      <div><h3>The test code, from its own branch</h3>
        <div class="cmd"><pre><code>git clone https://<wbr>github.com/<wbr>lucifer046/<wbr>JARVIS.git jarvis-test && cd jarvis-test && uv sync</code></pre><button class="copy" type="button">Copy</button></div>
        <p class="note">The branch is never the release: installs of Jarvis on Linux don't get it.</p></div>
    </li>
    <li class="step"><span class="n">3</span>
      <div><h3>The read-only report</h3>
        <div class="cmd"><pre><code>uv run python usertests/macos.py --report</code></pre><button class="copy" type="button">Copy</button></div>
        <p>It changes nothing on the Mac; the first run installs the libraries.</p></div>
    </li>
    <li class="step"><span class="n">4</span>
      <div><h3>Two permissions for Terminal</h3>
        <p>System Settings → Privacy &amp; Security → <b>Accessibility</b> and <b>Screen Recording</b>: switch Terminal on.
          Quit Terminal, open it again, <code>cd jarvis-test</code> and run the report again.</p></div>
    </li>
    <li class="step"><span class="n">5</span>
      <div><h3>The live steps</h3>
        <div class="cmd"><pre><code>uv run python usertests/macos.py --live</code></pre><button class="copy" type="button">Copy</button></div>
        <p>Each says what it will do and asks first, checks itself, asks what you saw, and puts everything back.
          Wi-Fi off, Bluetooth off and the screen lock ask twice; skip any you don't want. When macOS asks whether
          Terminal may control Calculator or TextEdit, allow it. Type <code>q</code> to stop.</p></div>
    </li>
    <li class="step"><span class="n">6</span>
      <div><h3>Send back the report</h3>
        <p>Open a <a href="https://github.com/lucifer046/JARVIS/issues">GitHub issue</a> titled "macOS test" with
          <code>macos-report.txt</code> (in <code>jarvis-test</code>). It holds the macOS version, the chip and each
          check's result, never a name, window title, network or picture: read it first. Then clean up with
          <code>cd .. &amp;&amp; rm -rf jarvis-test</code>.</p>
        <p class="check"><b>Check</b> the lines say PASS, or SKIP for a permission you didn't give. A FAIL is a real finding.</p></div>
    </li>
  </ol>
</section>

<section class="block" id="macos-run">
  <p class="eyebrow">macOS · beta</p>
  <h2>Then run Jarvis itself.</h2>
  <p class="sub">A real install: Jarvis keeps its data in <code>~/.jarvis</code> until you remove it. You'll also need
    Google Chrome, a microphone (headphones are best), Claude Code signed in, and the two free hearing keys
    (<a href="#step-2">step 2 above</a>). About 30 minutes, plus downloads.</p>
  <ol class="steps">
    <li class="step"><span class="n">1</span>
      <div><h3>The tools</h3>
        <div class="cmd"><pre><code>xcode-select --install</code></pre><button class="copy" type="button">Copy</button></div>
        <div class="cmd"><pre><code>brew install uv git node tesseract blueutil switchaudio-osx</code></pre><button class="copy" type="button">Copy</button></div>
        <p>The first is Apple's Command Line Tools: they build the Jarvis app.</p></div>
    </li>
    <li class="step"><span class="n">2</span>
      <div><h3>Claude Code, signed in</h3>
        <div class="cmd"><pre><code>curl -fsSL https://<wbr>claude.ai/<wbr>install.sh | bash</code></pre><button class="copy" type="button">Copy</button></div>
        <p>Then run <code>claude</code> and sign in. <code>claude -p "say hello"</code> should answer.</p></div>
    </li>
    <li class="step"><span class="n">3</span>
      <div><h3>Set up, with the Jarvis app</h3>
        <p>New, not yet tried on a real Mac: one command does this step, the next, and the tools above (it needs
          Homebrew and Claude Code first):</p>
        <div class="cmd"><pre><code>curl -fsSL https://<wbr>raw.githubusercontent.com/<wbr>lucifer046/<wbr>JARVIS/<wbr>main/<wbr>install.sh | bash</code></pre><button class="copy" type="button">Copy</button></div>
        <p>Or by hand:</p>
        <div class="cmd"><pre><code>cd jarvis-test && git pull && uv run python setup.py</code></pre><button class="copy" type="button">Copy</button></div>
        <p>In the folder of the check above (not done yet: clone it first, as there). macOS asks for your login password once, to trust Jarvis's own signing
          certificate, and may ask whether codesign may use its key: click <b>Always Allow</b>.</p></div>
    </li>
    <li class="step"><span class="n">4</span>
      <div><h3>Your keys, then open Jarvis</h3>
        <div class="cmd"><pre><code>uv run python run.py first-run</code></pre><button class="copy" type="button">Copy</button></div>
        <p>Keep the safety level at <b>ask</b>. Its last step opens Jarvis: a round icon in the menu bar, and its
          character at the bottom right (click it to talk, drag it anywhere).</p></div>
    </li>
    <li class="step"><span class="n">5</span>
      <div><h3>Two permissions for Jarvis</h3>
        <p>The first run opens <b>Accessibility</b> and <b>Screen Recording</b> in System Settings in turn: switch Jarvis
          on in each (add it with <b>+</b> if it isn't listed); it restarts Jarvis for you. <code>jarvis doctor</code>
          shows both later.</p></div>
    </li>
    <li class="step"><span class="n">6</span>
      <div><h3>Try it, then report</h3>
        <p>Menu → Open the web UI → Chat: "what time is it", "open calculator", "volume 30". Talk with
          <b>Cmd+Option+Z</b>, again to send. Send <code>macos-report.txt</code> from
          <code>uv run python usertests/macos.py --report</code> with what worked, in a
          <a href="https://github.com/lucifer046/JARVIS/issues">GitHub issue</a> titled "macOS test".</p>
        <p class="check"><b>Check</b> the menu says "Jarvis: idle", and a typed question gets a spoken answer.</p>
        <p>Slow speech with pauses: turn off Low Power Mode. "Open Browser Use isn't installed there":
          <code>uv run python run.py doctor</code> names the Chrome profiles that have it.</p></div>
    </li>
  </ol>
</section>

<!-- ---------- developers ---------- -->
<section class="block" id="dev">
  <p class="eyebrow">For developers</p>
  <h2>Run it from a clone.</h2>
  <p class="sub">Python 3.13 or 3.14 on Linux; <code>uv</code> is used when installed.</p>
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
