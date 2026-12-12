<!-- The Use page (/use): the first five minutes, and starting, stopping, updating and uninstalling. -->
<template>
<section class="block page-top" id="use">
  <p class="eyebrow">Everyday use</p>
  <h1>Your first five minutes.</h1>
  <ol class="grid five first">
    <li class="panel"><span class="n">1</span><h3>Talk</h3><p>Super+Z, "what's my battery?", Super+Z. On a Mac: Cmd+Option+Z.</p></li>
    <li class="panel"><span class="n">2</span><h3>Do something</h3><p>"open Files", then "close it". Jarvis remembers what "it" was.</p></li>
    <li class="panel"><span class="n">3</span><h3>Ask something hard</h3><p>"explain how a transformer works, step by step".</p></li>
    <li class="panel"><span class="n">4</span><h3>Take it back</h3><p>"volume 20", then "undo".</p></li>
    <li class="panel"><span class="n">5</span><h3>Look around</h3><p>Super+Shift+J or "open the control panel" opens the web UI; the bar icon opens the quick panel (on a Mac, the Jarvis icon in the menu bar).</p></li>
  </ol>

  <div class="grid two">
    <div class="panel">
      <div class="panel-head"><span>Start, stop, check</span><span class="tag">systemd</span></div>
      <p>Jarvis starts by itself when you log in and restarts itself if it ever freezes.</p>
      <table>
        <tr><th>turn off / on</th><td><code>systemctl --user stop jarvis</code> · <code>start jarvis</code></td></tr>
        <tr><th>restart</th><td><code>systemctl --user restart jarvis</code></td></tr>
        <tr><th>is it running</th><td><code>systemctl --user status jarvis</code></td></tr>
        <tr><th>not at login</th><td><code>systemctl --user disable --now jarvis</code></td></tr>
        <tr><th>the log</th><td><code>~/.jarvis/logs/jarvis.log</code></td></tr>
        <tr><th>check everything</th><td><code>jarvis doctor</code></td></tr>
      </table>
      <p class="small">On a Mac (beta) the Jarvis app runs it: Quit, Restart and Start at login are in its menu-bar
        menu; open it again from Applications. <code>jarvis doctor</code> also shows its permissions.</p>
    </div>
    <div class="panel">
      <div class="panel-head"><span>Update and uninstall</span><span class="tag">releases</span></div>
      <p>Jarvis checks GitHub's releases every 6 hours and tells you when one is ready. Press Check for updates in the
        web UI or the bar panel, or:</p>
      <div class="cmd"><pre><code>jarvis update              # install, restart
jarvis update --check      # is there one?
jarvis update --rollback   # go back</code></pre><button class="copy" type="button">Copy</button></div>
      <p>The uninstall runs only in your own terminal, asks you to type <code>uninstall jarvis</code>, and keeps your
        data in <code>~/.jarvis</code> (on a Mac it also removes the Jarvis app):</p>
      <div class="cmd"><pre><code>jarvis uninstall --dry-run   # what it would do
jarvis uninstall</code></pre><button class="copy" type="button">Copy</button></div>
    </div>
  </div>
</section>
</template>
