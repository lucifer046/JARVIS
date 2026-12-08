<!-- The Docs page (/docs): every document, each opening in the reader (/docs/<name>, Doc.vue). -->
<template>
<!-- ---------- the documents (each opens in the reader, /docs/<name>, read from the repository's main branch) ---------- -->
<section class="block page-top" id="docs">
  <p class="eyebrow">Docs</p>
  <h1>Everything about Jarvis, in one place.</h1>
  <p class="sub">The project's own documents, read live from GitHub and shown here.</p>
  <h4 class="doc-group">Start here</h4>
  <div class="grid three">
    <RouterLink class="panel doc-card" to="/docs/readme"><div class="panel-head"><span>README</span><span class="tag">setup</span></div>
      <p>What Jarvis is, the setup guide, updating and troubleshooting.</p></RouterLink>
    <RouterLink class="panel doc-card" to="/docs/user-manual"><div class="panel-head"><span>User manual</span><span class="tag">every feature</span></div>
      <p>How to use each part, with what to say and where to click.</p></RouterLink>
    <RouterLink class="panel doc-card" to="/docs/features"><div class="panel-head"><span>Features</span><span class="tag">list</span></div>
      <p>Everything Jarvis can do, area by area, with a line to try.</p></RouterLink>
  </div>
  <h4 class="doc-group">For developers</h4>
  <div class="grid two">
    <RouterLink class="panel doc-card" to="/docs/changelog"><div class="panel-head"><span>Changelog</span><span class="tag">releases</span></div>
      <p>What changed in each version, newest first.</p></RouterLink>
    <RouterLink class="panel doc-card" to="/docs/agents"><div class="panel-head"><span>Rules for the code</span><span class="tag">AGENTS.md</span></div>
      <p>How code in Jarvis is written, tested and logged.</p></RouterLink>
  </div>
  <h4 class="doc-group">Community</h4>
  <div class="grid three">
    <RouterLink class="panel doc-card" to="/docs/contributing"><div class="panel-head"><span>Contributing</span><span class="tag">help out</span></div>
      <p>How to report a bug, suggest an idea or send a change.</p></RouterLink>
    <RouterLink class="panel doc-card" to="/docs/code-of-conduct"><div class="panel-head"><span>Code of conduct</span><span class="tag">people</span></div>
      <p>How everyone who takes part treats each other.</p></RouterLink>
    <RouterLink class="panel doc-card" to="/docs/security"><div class="panel-head"><span>Security</span><span class="tag">report</span></div>
      <p>Which versions get fixes, and how to report a problem privately.</p></RouterLink>
  </div>
  <p class="more">Licenses: <RouterLink to="/docs/license-mit">MIT</RouterLink> or <RouterLink to="/docs/license-gpl">GNU GPL v3.0</RouterLink>, whichever you choose.</p>
</section>
</template>
