<!-- The home page (/): what Jarvis is, the demo, the main features, how a turn works, and how to start. -->
<script setup>
import { release } from "../release.js";
import HeroDeck from "../components/HeroDeck.vue";
import DemoPlayer from "../components/DemoPlayer.vue";
import TechText from "../components/TechText.vue";
</script>

<template>
<!-- ---------- hero ---------- -->
<section class="hero" id="top">
  <div class="hero-text">
    <p class="eyebrow"><span>Voice assistant for Arch Linux ·</span> <span>Omarchy · Hyprland · macOS (beta)</span></p>
    <!-- the wordmark (D286): its letters outline under the mouse and jump when clicked; the h1 stays real text -->
    <TechText class="wordmark" text="JARVIS" />
    <h1>Talk to your Linux PC or Mac.<br><span>It hears you, does the job, and answers out loud.</span></h1>
    <p class="lead">Press <kbd>Super</kbd>+<kbd>Z</kbd> (on a Mac <kbd>Cmd</kbd>+<kbd>Option</kbd>+<kbd>Z</kbd>) and speak. Jarvis runs your apps, your browser and your
      phone, answers in about 0.6 s, and asks you before anything risky.</p>
    <div class="cmd hero-cmd">
      <pre><code>curl -fsSL https://<wbr>raw.githubusercontent.com/<wbr>lucifer046/<wbr>JARVIS/<wbr>main/<wbr>install.sh | bash</code></pre>
      <button class="copy" type="button">Copy</button>
    </div>
    <div class="actions">
      <RouterLink class="btn solid" to="/install">Get started</RouterLink>
      <RouterLink class="btn" to="/#demo">Watch the demo</RouterLink>
      <RouterLink class="btn" to="/download">Download</RouterLink>
    </div>
    <p class="fine">Free and open source · MIT or GPL-3.0 · <span>{{ release.long || 'latest release' }}</span></p>
  </div>

  <HeroDeck />
</section>

<!-- ---------- the keys ---------- -->
<section class="keys" aria-label="Keyboard shortcuts">
  <div><span class="combo"><kbd>Super</kbd>+<kbd>Z</kbd></span><span class="what">talk, press again to send</span></div>
  <div><span class="combo"><kbd>Super</kbd>+<kbd>A</kbd></span><span class="what">stop everything</span></div>
  <div><span class="combo"><kbd>Super</kbd>+<kbd>Y</kbd></span><span class="what">yes to Jarvis's question</span></div>
  <div><span class="combo"><kbd>Super</kbd>+<kbd>Shift</kbd>+<kbd>J</kbd></span><span class="what">open the web UI</span></div>
  <div><span class="combo"><kbd>Super</kbd>+<kbd>Shift</kbd>+<kbd>R</kbd></span><span class="what">open the answer reader</span></div>
</section>

<!-- ---------- where it runs: Arch fully, the Mac in beta (the Install page has both guides) ---------- -->
<section class="block" id="platforms">
  <p class="eyebrow">Where it runs</p>
  <h2>Your Arch laptop, or your Mac.</h2>
  <div class="grid two">
    <article class="panel"><div class="panel-head"><span>Arch Linux</span><span class="tag">supported</span></div>
      <p>Omarchy with Hyprland: the talk keys, the bar icon and its quick panel, the hover bot, workspaces, and
        Jarvis starting at every login. One command installs it.</p>
      <RouterLink class="link" to="/install#step-1">The Arch steps</RouterLink></article>
    <article class="panel"><div class="panel-head"><span>macOS</span><span class="tag warn">beta</span></div>
      <p>macOS 13 or newer: its own menu-bar app, the same hover bot, voice and web UI, Cmd+Option+Z to talk. The
        same one command installs it with Homebrew; updates come by themselves.</p>
      <RouterLink class="link" to="/install#macos">The Mac steps</RouterLink></article>
  </div>
</section>

<!-- ---------- the demo videos ---------- -->
<!-- the three recordings and how they play: components/DemoPlayer.vue (D282) -->
<section class="block" id="demo">
  <p class="eyebrow">See it work</p>
  <h2>The real app, in Jarvis's own voice.</h2>
  <DemoPlayer />
</section>

<!-- ---------- features (six of the nine; features.html has them all) ---------- -->
<section class="block" id="features">
  <p class="eyebrow">What it does</p>
  <h2>One assistant for your whole desktop.</h2>
  <div class="grid three">
    <article class="panel feat"><span class="n">01</span><h3>Runs your desktop</h3>
      <p>Apps, windows, workspaces, media, volume, Wi-Fi, Bluetooth, timers, keys and mouse.</p>
      <p class="try">"switch to workspace 5 and open Files"</p></article>
    <article class="panel feat"><span class="n">02</span><h3>Uses your real Chrome</h3>
      <p>The right profile every time; searches inside any site, step by step on any page.</p>
      <p class="try">"open github.com in work profile"</p></article>
    <article class="panel feat"><span class="n">03</span><h3>Answers hard questions</h3>
      <p>Claude works them out; long answers open in a reader with formulas, code and tables.</p>
      <p class="try">"explain how a transformer works"</p></article>
    <article class="panel feat"><span class="n">04</span><h3>Minds WhatsApp</h3>
      <p>Reads the groups you choose, in several communities or on their own, tells you what needs you, and writes replies the way you text, sent only after your yes, to one group, several at once, or later at a time you set. It can react with an emoji, mute, pin or archive a group, tell you who hasn't answered a poll, and, if you switch it on, read voice notes and pictures. From the phone you can send or skip the replies it has ready and cancel a send you scheduled, with your fingerprint.</p>
      <p class="try">"check my WhatsApp"</p></article>
    <article class="panel feat"><span class="n">05</span><h3>Drives coding agents</h3>
      <p>Starts Claude Code, Codex and Antigravity by voice, and tells you when they finish.</p>
      <p class="try">"is my coding agent done?"</p></article>
    <article class="panel feat"><span class="n">06</span><h3>Goes in your pocket</h3>
      <p>Talk, type, browse your PC's files and approve with your fingerprint.</p>
      <p class="try">Hold the talk knob</p></article>
  </div>
  <div class="actions"><RouterLink class="btn" to="/features">All features</RouterLink></div>
</section>

<!-- ---------- one turn ---------- -->
<section class="block" id="how">
  <p class="eyebrow">How one turn works</p>
  <h2>From your words to a done job in four steps.</h2>
  <ol class="flow">
    <li><span class="n">01</span><h3>Hear</h3><p>Two speech engines hear every turn; the better one wins. English, Hindi and Hinglish.</p></li>
    <li><span class="n">02</span><h3>Decide</h3><p>Known commands run instantly, with no AI. Anything else goes to Claude.</p></li>
    <li><span class="n">03</span><h3>Act</h3><p>One safety gate checks, runs, verifies and logs every change.</p></li>
    <li><span class="n">04</span><h3>Speak</h3><p>A voice on your own CPU answers, starting in about 0.6 s.</p></li>
  </ol>
</section>

<!-- ---------- numbers ---------- -->
<section class="block stats" aria-label="Jarvis in numbers">
  <div><b>0.6 s</b><span>to the first spoken word</span></div>
  <div><b>2</b><span>speech engines on every turn</span></div>
  <div><b>10</b><span>last changes you can undo</span></div>
  <div><b>1</b><span>safety gate for every action</span></div>
</section>

<!-- ---------- safety: the gate as a small control panel. Left the promise, right the three levels (the default,
     Task, lit) and the three ways back: undo, stop, the log. Words from the Features page. ---------- -->
<section class="block gate" id="safety">
  <div class="gate-text">
    <p class="eyebrow">The safety gate</p>
    <h2>Nothing risky happens without you.</h2>
    <p class="sub">Every change, from an instant rule or from any AI, passes one gate: checked, run, verified and
      logged. You choose how careful it is.</p>
    <div class="actions"><RouterLink class="btn" to="/features#safety">How the gate works</RouterLink></div>
  </div>
  <div class="gate-panel">
    <ol class="gate-levels" aria-label="The three safety levels">
      <li><b>Ask</b><span>every change asks first</span></li>
      <li class="on"><b>Task</b><span>only risky things ask</span><em>default</em></li>
      <li><b>Free</b><span>risky things wait 3 s</span></li>
    </ol>
    <div class="gate-cards">
      <article class="panel"><div class="panel-head"><span>Undo</span><span class="tag">10 changes</span></div>
        <p>Take back any of the last ten changes from the last five minutes.</p></article>
      <article class="panel"><div class="panel-head"><span>Stop</span><span class="tag">Super+A</span></div>
        <p>Speech, Claude, the request and the mic stop at once.</p></article>
      <article class="panel"><div class="panel-head"><span>Audit</span><span class="tag">every action</span></div>
        <p>Who asked, what ran and why, in one log. Typed contents never.</p></article>
    </div>
  </div>
</section>

<!-- ---------- get started ---------- -->
<section class="block" id="start">
  <p class="eyebrow">Get started</p>
  <h2>Talking to your PC in about 15 minutes.</h2>
  <ol class="grid three quick">
    <li class="panel"><span class="n">01</span><h3>Sign in to Claude Code</h3>
      <p>Jarvis thinks with your own Claude account (Pro or Max).</p></li>
    <li class="panel"><span class="n">02</span><h3>Run one command</h3>
      <div class="cmd"><pre><code>curl -fsSL https://<wbr>raw.githubusercontent.com/<wbr>lucifer046/<wbr>JARVIS/<wbr>main/<wbr>install.sh | bash</code></pre><button class="copy" type="button">Copy</button></div></li>
    <li class="panel"><span class="n">03</span><h3>Answer the wizard</h3>
      <p>Paste two free speech keys, test the mic, then press Super+Z.</p></li>
  </ol>
  <p class="sub">On a Mac (beta): install <a href="https://brew.sh">Homebrew</a> first; the same command then sets
    up Jarvis and its menu-bar app, and Super is Cmd+Option there. <RouterLink to="/install#macos">The Mac steps</RouterLink>.</p>
  <div class="actions"><RouterLink class="btn solid" to="/install">The install guide</RouterLink>
    <RouterLink class="btn" to="/download">Downloads</RouterLink></div>
</section>
</template>
