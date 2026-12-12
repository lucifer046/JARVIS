<!-- The Download page (/download): everything to download, from the latest release (release.js). -->
<script setup>
import { release } from "../release.js";
</script>

<template>
<section class="block page-top" id="download">
  <p class="eyebrow">Download</p>
  <h1>Everything in one place.</h1>
  <p class="sub">All from the <a href="https://github.com/lucifer046/JARVIS/releases/latest">latest release</a> on
    GitHub: <span>{{ release.long || 'the newest published version' }}</span>.</p>
  <!-- the three cards share their rows (css: subgrid): the text, the action and the footer line up across them -->
  <div class="grid three">
    <article class="panel dl">
      <div class="panel-head"><span>Install on Arch or a Mac</span><span class="tag">recommended</span></div>
      <p>One command does everything: packages, the code, the voice model, shortcuts and a <code>jarvis</code> command.
        Arch Linux (Omarchy, Hyprland), or macOS 13+ in beta (with Homebrew).</p>
      <div class="dl-body">
        <div class="cmd"><pre><code>curl -fsSL https://<wbr>raw.githubusercontent.com/<wbr>lucifer046/<wbr>JARVIS/<wbr>main/<wbr>install.sh | bash</code></pre><button class="copy" type="button">Copy</button></div>
      </div>
      <div class="dl-foot"><RouterLink class="link" to="/install">Read the install guide first</RouterLink></div>
    </article>
    <article class="panel dl">
      <div class="panel-head"><span>Android app</span><span class="tag">{{ release.apkSize || 'about 39 MB' }}</span></div>
      <p>Talk, type, browse your PC's files and approve risky actions with your fingerprint. It updates itself.</p>
      <div class="dl-body">
        <ul class="specs">
          <li><span>Android</span>11 or newer</li>
          <li><span>Phone</span>64-bit (arm64)</li>
          <li><span>Unlock</span>a fingerprint set up</li>
        </ul>
        <a class="btn solid wide" href="https://github.com/lucifer046/JARVIS/releases/latest/download/jarvis-android-arm64.apk">Download the APK</a>
      </div>
      <div class="dl-foot"><a class="link" href="https://github.com/lucifer046/JARVIS/releases/latest/download/jarvis-android-arm64.apk.sha256">SHA-256 checksum</a></div>
    </article>
    <article class="panel dl">
      <div class="panel-head"><span>Source code</span><span class="tag">{{ release.tag || 'latest' }}</span></div>
      <p>The whole project as an archive, or clone it with git to run from source.</p>
      <div class="dl-body">
        <div class="pair">
          <a class="btn solid" :href="release.zip">.zip</a>
          <a class="btn" :href="release.tar">.tar.gz</a>
        </div>
        <div class="cmd"><pre><code>git clone https://github.com/<wbr>lucifer046/<wbr>JARVIS.git</code></pre><button class="copy" type="button">Copy</button></div>
      </div>
      <div class="dl-foot"><a class="link" href="https://github.com/lucifer046/JARVIS">Browse the code on GitHub</a></div>
    </article>
  </div>
  <!-- the last two are full-width strips: the words on the left, the command or the buttons on the right -->
  <div class="grid one">
    <article class="panel dl side">
      <div class="panel-head"><span>Container image</span><span class="tag">for testing</span></div>
      <p>Jarvis in a clean Arch Linux, to run the tests or try the commands without touching your system. A container
        has no microphone or desktop, so it isn't a working assistant.</p>
      <div class="side-act">
        <div class="cmd"><pre><code># jarvis doctor
podman run --rm ghcr.io/<wbr>lucifer046/<wbr>jarvis
# the automated tests
podman run --rm ghcr.io/<wbr>lucifer046/<wbr>jarvis uv run pytest -q</code></pre><button class="copy" type="button">Copy</button></div>
      </div>
    </article>
    <article class="panel dl side">
      <div class="panel-head"><span>Every release</span><span class="tag">changelog</span></div>
      <p>Older versions, release notes and what changed in each.</p>
      <div class="side-act pair">
        <a class="btn" href="https://github.com/lucifer046/JARVIS/releases">All releases</a>
        <RouterLink class="btn" to="/docs/changelog">Changelog</RouterLink>
      </div>
    </article>
  </div>
</section>
</template>
