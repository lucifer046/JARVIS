/* Jarvis website script (D281). Small jobs, each optional: the page reads fine with JavaScript off.
     1. The same proportions on a big screen: zoom the page past 1440 px wide (--z, like the web UI's deck, D257).
     2. Copy buttons: copy the command in their box, with the web UI's "done" burst.
     3. The latest release: fill in its version, the APK's size and the source archive links from GitHub's API
        (the links fall back to the main branch, and the APK link always works without this).
     4. The core and the example turn: made-up requests and replies, the core listening, thinking and speaking as
        in the web UI (Core.vue); its crosshair follows the mouse, and a click pings and plays the next one.
     5. The top bar: light the link of the section on screen; the menu on narrow screens.
     6. A link to a folded part (step 7e) unfolds it.
     7. The deck's motion (ui/web/src/motion.js, Panel.vue): panels rise in with their titles decrypting, brackets
        and edge lights on hover, buttons squash when pressed.
     8. The demo videos: the chosen one plays, muted, while it is on screen; tabs, Play / Pause and Sound on.
   Under "reduce motion" nothing moves: the example stays on its first turn and every part is simply there. */

const REPO = "lucifer046/JARVIS";
const REDUCE = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const DESIGN_WIDTH = 1440;  // the widest the page is laid out for; wider screens zoom it
const GLYPHS = "ABCDEFGHJKLMNPRSTUVXYZ0123456789/<>_";

const wait = (ms) => new Promise((done) => setTimeout(done, ms));

// ---------- 1. the same proportions on a big screen ----------
function fitZoom() {
  // 1 up to 1440 px (the layout reflows below that); above it, the page grows with the screen, at most twice
  const set = () => {
    const z = Math.min(Math.max(window.innerWidth / DESIGN_WIDTH, 1), 2);
    document.documentElement.style.setProperty("--z", z.toFixed(4));
  };
  set();
  window.addEventListener("resize", set);
}

// ---------- 2. copy buttons ----------
function setupCopy() {
  for (const button of document.querySelectorAll(".copy")) {
    button.addEventListener("click", async () => {
      const code = button.parentElement.querySelector("code");
      try {
        await navigator.clipboard.writeText(code.textContent);  // textContent leaves out the <wbr> break points
        button.textContent = "Copied";
        burst(button);
      } catch {
        // no clipboard (an old browser or a plain http page): select the text so Ctrl+C works
        window.getSelection().selectAllChildren(code);
        button.textContent = "Press Ctrl+C";
      }
      button.classList.add("done");
      setTimeout(() => { button.textContent = "Copy"; button.classList.remove("done"); }, 1600);
    });
  }
}

/** A ring and ten sparks flying out of an element: motion.js burst(), the deck's "done" moment. */
function burst(el) {
  if (REDUCE) return;
  const box = el.getBoundingClientRect();
  const x = box.left + box.width / 2, y = box.top + box.height / 2;
  const spawn = (cls) => {
    const dot = document.createElement("span");
    dot.className = cls;
    Object.assign(dot.style, { left: `${x}px`, top: `${y}px` });
    document.documentElement.append(dot);  // outside the zoomed <body>, so it sits where the button is on screen
    return dot;
  };
  const ease = "cubic-bezier(.2,.8,.2,1)";
  const ring = spawn("fx-burst");
  ring.animate([{ transform: "scale(0.2)", opacity: 1 }, { transform: "scale(4.2)", opacity: 0 }], { duration: 620, easing: ease })
    .onfinish = () => ring.remove();
  for (let i = 0; i < 10; i++) {
    const spark = spawn("fx-spark");
    const angle = (i / 10) * Math.PI * 2 + Math.random() * 0.4, dist = 26 + Math.random() * 26;
    spark.animate([{ transform: "translate(0,0) scale(1)", opacity: 1 },
                   { transform: `translate(${Math.cos(angle) * dist}px,${Math.sin(angle) * dist}px) scale(0)`, opacity: 0 }],
                  { duration: 560 + Math.random() * 200, easing: ease }).onfinish = () => spark.remove();
  }
}

// ---------- 3. the latest release ----------
async function fillRelease() {
  // GitHub allows 60 unsigned API calls an hour per visitor: plenty for one page load
  let release;
  try {
    const answer = await fetch(`https://api.github.com/repos/${REPO}/releases/latest`);
    if (!answer.ok) return;
    release = await answer.json();
  } catch {
    return;  // offline or blocked: the page keeps its fallback words and links
  }
  const tag = release.tag_name;  // e.g. v0.1.42
  for (const el of document.querySelectorAll("[data-version]")) el.textContent = tag;
  for (const el of document.querySelectorAll("[data-version-long]")) el.textContent = `version ${tag.replace(/^v/, "")}`;
  // the source of exactly this release, not whatever is on main today
  for (const a of document.querySelectorAll("[data-zip]")) a.href = `https://github.com/${REPO}/archive/refs/tags/${tag}.zip`;
  for (const a of document.querySelectorAll("[data-tar]")) a.href = `https://github.com/${REPO}/archive/refs/tags/${tag}.tar.gz`;
  const apk = (release.assets || []).find((asset) => asset.name.endsWith(".apk"));
  if (apk) {
    for (const el of document.querySelectorAll("[data-apk-size]")) el.textContent = `${Math.round(apk.size / 1048576)} MB`;
  }
}

// ---------- 4. the core and the example turn ----------
// Made-up requests in the words people really use (README's "first five minutes" and FEATURES' "Try" column).
const TURNS = [
  ["what's my battery?", "84 percent, about five hours left."],
  ["open Files and switch to workspace 3", "Done. Files is open on workspace 3."],
  ["volume 20", "Volume 20."],
  ["undo", "Volume back to 45."],
  ["what's next today?", "Design Team review at 4, in your Work profile. I'll remind you 10 minutes before."],
  ["check my WhatsApp", "Two messages need you in Tech Wing: Rahul asked about Friday's slides."],
  ["awaaz badhao", "Volume 60."],
];

let skipRest = null;  // a click on the core ends the pause between turns early

/** Type `text` into `el` one letter at a time, with a blinking cursor while it types; `each` runs per letter. */
async function type(el, text, speed, each = () => {}) {
  el.classList.add("typing");
  el.textContent = "";
  for (const letter of text) {
    el.textContent += letter;
    each();
    await wait(speed);
  }
  el.classList.remove("typing");
}

async function playTurns() {
  const said = document.querySelector("[data-said]");
  const reply = document.querySelector("[data-reply]");
  const state = document.querySelector("[data-state]");
  const core = document.querySelector(".core");
  if (!said || !core || REDUCE) return;  // reduce motion: the first turn, already in the HTML, stays
  const show = (word, cls) => {
    state.textContent = word;
    core.classList.remove("listening", "thinking", "speaking");
    if (cls) core.classList.add(cls);
  };
  await wait(1200);  // let the rings power on first
  // 1. listen while "you" speak, 2. think (the blocks spin, the scanner sweeps), 3. speak the reply with the disc
  //    swelling like a voice, 4. rest, then the next one
  for (let i = 1; ; i = (i + 1) % TURNS.length) {
    await Promise.race([wait(3400), new Promise((done) => { skipRest = done; })]);
    const [request, answer] = TURNS[i];
    reply.textContent = "";
    show("LISTENING", "listening");
    await type(said, request, 55);
    show("THINKING", "thinking");
    await wait(1100);
    show("SPEAKING", "speaking");
    await type(reply, answer, 28, () => core.style.setProperty("--sw", (1 + Math.random() * 0.08).toFixed(3)));
    core.style.setProperty("--sw", "1");
    show("READY", "");
  }
}

/** The core's hover (a crosshair, a diamond and the part under the mouse) and its click (a ping, the next turn). */
function setupCore() {
  const core = document.querySelector(".core");
  if (!core) return;
  const parts = core.dataset.parts.split(",");
  const [h, v] = core.querySelectorAll(".cross i");
  const reticle = core.querySelector(".reticle"), readout = core.querySelector(".readout");
  core.addEventListener("mousemove", (e) => {
    // where the mouse is, as a share of the core's box (the same in any zoom)
    const box = core.getBoundingClientRect();
    const x = (e.clientX - box.left) / box.width, y = (e.clientY - box.top) / box.height;
    const dx = x * 2 - 1, dy = 1 - y * 2, r = Math.hypot(dx, dy);
    if (r > 1) { core.classList.remove("hov"); return; }
    core.classList.add("hov");
    const left = `${x * 100}%`, top = `${y * 100}%`;
    h.style.top = top; v.style.left = left;
    Object.assign(reticle.style, { left, top });
    Object.assign(readout.style, { left, top });
    // the middle is the first part; the ring is the others, one slice each, clockwise from the top
    const ring = parts.slice(1), angle = (Math.atan2(dx, dy) * 180 / Math.PI + 360) % 360;
    const part = r < 0.42 ? parts[0] : ring[Math.floor(angle / (360 / ring.length)) % ring.length];
    readout.textContent = `${part}  READY`;
  });
  core.addEventListener("mouseleave", () => core.classList.remove("hov"));
  core.addEventListener("click", () => {
    if (!REDUCE) {
      core.insertAdjacentHTML("beforeend", '<svg class="ping" viewBox="0 0 400 400" aria-hidden="true">'
        + '<circle cx="200" cy="200" r="82"/><circle cx="200" cy="200" r="82" class="late"/></svg>');
      const ping = core.lastElementChild;
      setTimeout(() => ping.remove(), 1400);
    }
    skipRest?.();
  });
}

// ---------- 5. the top bar ----------
function lightNav() {
  const links = new Map([...document.querySelectorAll('.nav a[href^="#"]')].map((a) => [a.getAttribute("href").slice(1), a]));
  const light = (id) => {
    for (const a of links.values()) a.classList.remove("here");
    links.get(id)?.classList.add("here");
  };
  const seen = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (entry.isIntersecting) light(entry.target.id);
    }
  }, { rootMargin: "-45% 0px -50% 0px" });  // a section counts as "on screen" when it crosses the middle
  for (const id of links.keys()) {
    const section = document.getElementById(id);
    if (section) seen.observe(section);
  }
  // the footer (Docs) is too short to ever reach the middle: light it once the page is scrolled to the end
  window.addEventListener("scroll", () => {
    if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4) light("docs");
  }, { passive: true });

  // the menu on narrow screens: open and close it; picking a section closes it
  const bar = document.querySelector(".bar"), menu = document.querySelector(".menu");
  const open = (yes) => { bar.classList.toggle("open", yes); menu.setAttribute("aria-expanded", String(yes)); };
  menu?.addEventListener("click", () => open(!bar.classList.contains("open")));
  for (const a of document.querySelectorAll(".nav a")) a.addEventListener("click", () => open(false));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") open(false); });
}

// ---------- 6. folded parts ----------
/** Unfold a <details> when the address points at it, so "step 7e" opens the step instead of a closed box. */
function openFolded() {
  const unfold = () => {
    const target = location.hash && document.getElementById(location.hash.slice(1));
    if (target instanceof HTMLDetailsElement) target.open = true;
  };
  window.addEventListener("hashchange", unfold);
  unfold();
}

// ---------- 7. the deck's motion ----------
/** Decode a title into place, terminal style: what isn't there yet is random glyphs (motion.js scramble). */
function scramble(el, ms = 700) {
  const text = el.dataset.text ?? (el.dataset.text = el.textContent);
  const start = performance.now();
  const step = (now) => {
    const p = Math.min(1, (now - start) / ms), n = Math.floor(Math.min(1, p * 1.7) * text.length);
    el.textContent = p >= 1 ? text
      : text.slice(0, n) + [...text.slice(n)].map((c) => (c === " " ? " " : GLYPHS[(Math.random() * GLYPHS.length) | 0])).join("");
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
  setTimeout(() => { el.textContent = text; }, ms + 150);  // a hidden tab never sticks on glyphs
}

function deckMotion() {
  const cards = document.querySelectorAll(".panel, .mini");
  // 1. brackets on every card, and a new pair of edge lights on each hover (Panel.vue)
  for (const card of cards) {
    card.insertAdjacentHTML("beforeend", '<i class="bk tl"></i><i class="bk tr"></i><i class="bk bl"></i><i class="bk br"></i>');
    if (REDUCE) continue;
    card.addEventListener("mouseenter", () => {
      card.querySelectorAll(":scope > .trace").forEach((t) => t.remove());
      card.insertAdjacentHTML("beforeend", '<i class="trace top"></i><i class="trace bottom"></i>');
    });
  }
  // 2. a pressed button squashes and springs back (motion.js squash)
  document.addEventListener("pointerdown", (e) => {
    const button = e.target.closest?.(".btn, .copy");
    if (button && !REDUCE) {
      button.animate([{ transform: "scale(1)" }, { transform: "scale(0.92)", offset: 0.15 }, { transform: "scale(1.04)", offset: 0.5 },
                      { transform: "scale(0.99)", offset: 0.75 }, { transform: "scale(1)" }], { duration: 600 });
    }
  });
  // 3. parts below the first screen rise into place the first time they are scrolled to, a little one after
  //    another, while their panel titles decrypt. Parts already on screen stay as they are, so nothing blinks.
  if (REDUCE || !("IntersectionObserver" in window)) return;
  const parts = [...document.querySelectorAll(".block .eyebrow, .block > h2, .block > .sub, .panel, .mini, .flow li, .step, .facts li")];
  let queue = 0;
  const seen = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      const el = entry.target;
      seen.unobserve(el);
      setTimeout(() => {
        el.classList.add("rise");
        el.classList.remove("pre");
        const title = el.querySelector(":scope > .panel-head > span:first-child");
        if (title) scramble(title);
      }, 70 * queue++);
      setTimeout(() => queue--, 70);
    }
  }, { rootMargin: "0px 0px -6% 0px" });
  const fold = window.innerHeight;
  for (const el of parts) {
    if (el.getBoundingClientRect().top < fold) continue;
    el.classList.add("pre");
    seen.observe(el);
  }
  // after the rise, drop the transition so a hover's own transitions are not slowed by it
  // (transform is the longer of the two, so it ends last)
  document.addEventListener("transitionend", (e) => {
    if (e.propertyName === "transform") e.target.classList?.remove("rise");
  });
}

// ---------- 8. the demo videos ----------
/** Two videos behind two tabs. Only the chosen one loads and plays, and only while it is on screen: muted, because
 *  a browser autoplays nothing with sound. Sound on unmutes (a click is the visitor's permission). A pause by the
 *  visitor stays until they press Play; under "reduce motion" nothing starts by itself. */
function setupDemo() {
  const demo = document.querySelector(".demo");
  if (!demo) return;
  const videos = [...demo.querySelectorAll("video")];
  const tabs = [...demo.querySelectorAll("[data-demo]")];
  const play = demo.querySelector("[data-play]"), sound = demo.querySelector("[data-sound]");
  const progress = demo.querySelector("[data-progress]");
  let current = videos[0], onScreen = false, paused = REDUCE;
  // our own bar replaces the browser's controls (kept in the HTML for a page without JavaScript)
  for (const video of videos) video.controls = false;
  demo.classList.add("ready");

  const update = () => {
    for (const video of videos) if (video !== current) video.pause();
    if (onScreen && !paused) {
      current.preload = "auto";
      current.play().catch(() => { paused = true; label(); });  // refused (no autoplay at all): wait for Play
    } else {
      current.pause();
    }
    label();
  };
  const label = () => {
    play.textContent = paused ? "Play" : "Pause";
    play.setAttribute("aria-label", paused ? "Play the video" : "Pause the video");
  };

  // 1. the tabs: show the chosen video from its start
  for (const tab of tabs) {
    tab.addEventListener("click", () => {
      for (const other of tabs) other.setAttribute("aria-selected", String(other === tab));
      current = videos.find((video) => video.dataset.video === tab.dataset.demo) || videos[0];
      for (const video of videos) video.hidden = video !== current;
      current.currentTime = 0;
      progress.style.width = "0";
      update();
    });
  }
  // 2. a file that can't be decoded here (a hardware decoder that refuses it) -> the next file of the same video,
  //    from the same moment. The browser only tries the next <source> when a file fails to load, not mid-play.
  for (const video of videos) {
    video.addEventListener("error", () => {
      const files = [...video.querySelectorAll("source")].map((source) => source.src);
      const next = files[files.indexOf(video.currentSrc) + 1];
      if (!next) return;
      const at = video.currentTime;
      video.src = next;
      video.addEventListener("loadedmetadata", () => { video.currentTime = at; update(); }, { once: true });
    });
  }
  // 3. Play / Pause, from the button or a click on the picture
  const toggle = () => { paused = !paused; update(); };
  play.addEventListener("click", toggle);
  for (const video of videos) {
    video.addEventListener("click", toggle);
    video.addEventListener("timeupdate", () => {
      if (video === current && video.duration) progress.style.width = `${(video.currentTime / video.duration) * 100}%`;
    });
  }
  // 4. Sound on / off for both videos; turning the sound on also starts a paused video
  sound.addEventListener("click", () => {
    const on = videos[0].muted;
    for (const video of videos) video.muted = !on;
    sound.setAttribute("aria-pressed", String(on));
    sound.textContent = on ? "Sound off" : "Sound on";
    if (on && paused) { paused = false; update(); }
  });
  // 5. play while at least a third of the player is on screen
  new IntersectionObserver((entries) => {
    onScreen = entries[entries.length - 1].intersectionRatio >= 0.35;
    update();
  }, { threshold: 0.35 }).observe(demo.querySelector(".demo-frame"));
  label();
}

fitZoom();
setupCopy();
fillRelease();
setupCore();
playTurns();
lightNav();
openFolded();
deckMotion();
setupDemo();
