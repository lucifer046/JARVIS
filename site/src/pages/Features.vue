<!-- The Features page (/features): the nine areas, the safety gate and where your data goes. -->
<template>
<section class="block page-top" id="features">
  <p class="eyebrow">What it does</p>
  <h1>One assistant for your whole desktop.</h1>
  <div class="grid three">
    <article class="panel feat"><span class="n">01</span><h3>Hears you right</h3>
      <p>Two speech engines on every turn. English, Hindi and Hinglish; "no, I said Rekha" fixes a name for good.</p>
      <p class="try">"WhatsApp kholo"</p></article>
    <article class="panel feat"><span class="n">02</span><h3>Runs your desktop</h3>
      <p>Apps, windows, workspaces, media, volume, brightness, Wi-Fi, Bluetooth, power, timers, keys and mouse. On
        Arch Linux (Omarchy, Hyprland), and on a Mac in beta, with its own menu-bar app and the same hover bot.</p>
      <p class="try">"switch to workspace 5 and open Files"</p></article>
    <article class="panel feat"><span class="n">03</span><h3>Uses your real Chrome</h3>
      <p>The right profile every time; searches inside any site and learns its search; acts on any site step by step; quick skills for YouTube, Gmail, Calendar and Meet.</p>
      <p class="try">"search Claude on Twitter"</p></article>
    <article class="panel feat"><span class="n">04</span><h3>Minds WhatsApp</h3>
      <p>Reads the groups of your communities (also the ones you keep archived, which stay archived) and the other groups you choose, tells you what needs you, and writes replies the way you text (learned in every group, never to a message older than two days), keeps a rule for each person (always ask, draft only, or leave out), notes what your groups decide, and sends only after your yes, to one group, several at once, or later at a time you set. You choose how much it takes part in each group: only what is for you, also what is for everyone, or the general chat too, like a friend reading along who laughs at the jokes and cheers good news. It answers a tag itself when it can, asks you only about the most important messages, checks each reply once more before it goes by itself, and tells you why when it stayed out. It can react with an emoji, mute, pin or archive a group, tell you who hasn't answered a poll, and, if you switch it on, read voice notes and pictures. In a call it keeps watching and tells you quietly on screen, then out loud right after. From the phone you can send or skip the replies it has ready and cancel a send you scheduled, with your fingerprint.</p>
      <p class="try">"check my WhatsApp"</p></article>
    <article class="panel feat"><span class="n">05</span><h3>Answers hard questions</h3>
      <p>Claude works them out; the full answer opens in a reader with formulas, code and tables, and you can ask on.</p>
      <p class="try">"explain how a transformer works"</p></article>
    <article class="panel feat"><span class="n">06</span><h3>Looks after your day</h3>
      <p>Calendars per profile, a daily work limit, study sessions and focus time. When you let it, it watches the moment and decides by itself what is worth saying, and learns from how you react.</p>
      <p class="try">"what's next today?"</p></article>
    <article class="panel feat"><span class="n">07</span><h3>Drives coding agents</h3>
      <p>Starts and prompts Claude Code, Codex and Antigravity by voice, and tells you when they finish.</p>
      <p class="try">"is my coding agent done?"</p></article>
    <article class="panel feat"><span class="n">08</span><h3>Goes in your pocket</h3>
      <p>An Android app: talk, type, browse your PC's files, take screenshots, and approve with your fingerprint.</p>
      <p class="try">Hold the talk knob</p></article>
    <article class="panel feat"><span class="n">09</span><h3>Stays safe</h3>
      <p>One safety gate for every change. You choose how careful it is, and you can undo, stop and audit.</p>
      <p class="try">"volume 20" … "undo"</p></article>
  </div>
  <p class="more">Everything, area by area: <RouterLink to="/docs/features">the full feature list</RouterLink>.</p>
</section>

<section class="block" id="safety">
  <p class="eyebrow">The safety gate</p>
  <h2>Every action, from a rule or from any AI, goes through one gate.</h2>
  <p class="sub">It is checked, run, verified and logged in one place. Only you change how careful it is.</p>
  <div class="grid three levels">
    <article class="panel"><div class="panel-head"><span>Ask</span><span class="tag">careful</span></div>
      <p>Every change asks you first, by voice, Super+Y, the web UI or the phone.</p></article>
    <article class="panel lit"><div class="panel-head"><span>Task</span><span class="tag">default</span></div>
      <p>Only risky things ask. Opening apps or changing the volume just happens.</p></article>
    <article class="panel"><div class="panel-head"><span>Free</span><span class="tag">no questions</span></div>
      <p>Risky things are said first and happen after 3 seconds, unless you say stop.</p></article>
  </div>
  <div class="grid two rules">
    <div class="panel"><div class="panel-head"><span>Always asks</span><span class="tag warn">every level</span></div>
      <ul><li>Deleting or moving your files</li><li>Clicks that spend money</li>
        <li>Closing everything while you are in a call</li>
        <li>sudo, system folders and downloads in the terminal</li>
        <li>A spoken yes while music or a video plays: press Super+Y instead</li></ul></div>
    <div class="panel"><div class="panel-head"><span>Never done</span><span class="tag alert">refused</span></div>
      <ul><li>Reading your key files</li><li>Wiping a disk</li><li>Stopping a program by its name</li>
        <li>Buying anything</li></ul></div>
  </div>
  <ul class="facts">
    <li><b>Undo</b> the last 10 changes from the last 5 minutes.</li>
    <li><b>Stop everything</b> with Super+A: speech, Claude, the request and the mic, at once.</li>
    <li><b>Audit log</b> of every action, who asked and why. Typed contents are never logged.</li>
  </ul>
</section>

<section class="block" id="privacy">
  <p class="eyebrow">Your data</p>
  <h2>Everything Jarvis keeps stays in <code>~/.jarvis/</code>.</h2>
  <div class="grid two">
    <div class="panel"><div class="panel-head"><span>Leaves your PC</span><span class="tag warn">only this</span></div>
      <ul><li>Your voice while you talk, to AssemblyAI and Groq</li>
        <li>Requests the instant rules can't handle, to Claude</li>
        <li>A picture of your screen, only when you allow it</li>
        <li>A city's name when you ask for its weather, to Open-Meteo</li>
        <li>Voice notes and pictures of your WhatsApp groups, only if you switch that on (a voice note is played to fetch it, which its sender sees)</li></ul></div>
    <div class="panel"><div class="panel-head"><span>Stays local</span><span class="tag">on your PC</span></div>
      <ul><li>The instant rules, the voice and reading the screen</li>
        <li>Your memories, history, settings and logs</li>
        <li>The safety gate, and the phone's link to your own PC</li></ul></div>
  </div>
</section>
</template>
