<!-- The home page's hero deck: the core, a copy of the web UI's Core (ui/web/src/components/Core.vue), and the
     "Live turn" card under it. The rings power on one after another, then each turns at its own speed. The script
     plays made-up turns (the core listening, thinking and speaking as in the web UI); the crosshair and readout follow
     the mouse (data-parts: the middle, then one slice per part clockwise from the top), and a click pings and plays
     the next turn. Leaving the page stops the turns. -->
<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue";
import { REDUCE, wait } from "../motion.js";

const root = ref(null);
let stopReserve = () => {};
onMounted(() => { setupCore(root.value); playTurns(root.value); });
onBeforeUnmount(() => { alive = false; skipRest?.(); stopReserve(); });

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
let alive = true;      // false once the page is left: the turns stop

/** Type `text` into `el` one letter at a time, with a blinking cursor while it types; `each` runs per letter. */
async function type(el, text, speed, each = () => {}) {
  el.classList.add("typing");
  el.textContent = "";
  for (const letter of text) {
    if (!alive) return;
    el.textContent += letter;
    each();
    await wait(speed);
  }
  el.classList.remove("typing");
}

/**
 * Give the card's "You" and "Jarvis" lines the height of the longest example at the card's current width, so a
 * reply that wraps onto a second line never makes the card grow (and the core above it jump) mid-turn.
 * Measures a hidden copy of each line, so the turn that is typing is left alone.
 */
function reserveTurnHeight(said, reply) {
  for (const [el, column] of [[said, 0], [reply, 1]]) {
    const line = el.parentElement;
    line.style.minHeight = "";
    const copy = line.cloneNode(true);
    Object.assign(copy.style, { position: "absolute", visibility: "hidden", width: `${line.offsetWidth}px` });
    line.parentElement.append(copy);
    const text = copy.querySelector(el.dataset.said !== undefined ? "[data-said]" : "[data-reply]");
    let tallest = 0;
    for (const turn of TURNS) {
      text.textContent = turn[column];
      tallest = Math.max(tallest, copy.offsetHeight);
    }
    copy.remove();
    line.style.minHeight = `${tallest}px`;
  }
}

async function playTurns(deck) {
  const said = deck.querySelector("[data-said]");
  const reply = deck.querySelector("[data-reply]");
  const state = deck.querySelector("[data-state]");
  const core = deck.querySelector(".core");
  // the card keeps one height at any width; measured again when the window changes width (fonts may load late too)
  const reserve = () => reserveTurnHeight(said, reply);
  reserve();
  document.fonts?.ready.then(reserve);
  addEventListener("resize", reserve);
  stopReserve = () => removeEventListener("resize", reserve);
  if (REDUCE) return;  // reduce motion: the first turn, already in the HTML, stays
  const show = (word, cls) => {
    state.textContent = word;
    core.classList.remove("listening", "thinking", "speaking");
    if (cls) core.classList.add(cls);
  };
  await wait(1200);  // let the rings power on first
  // 1. listen while "you" speak, 2. think (the blocks spin, the scanner sweeps), 3. speak the reply with the disc
  //    swelling like a voice, 4. rest, then the next one
  for (let i = 1; alive; i = (i + 1) % TURNS.length) {
    await Promise.race([wait(3400), new Promise((done) => { skipRest = done; })]);
    if (!alive) return;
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
function setupCore(deck) {
  const core = deck.querySelector(".core");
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
</script>

<template>
<div class="hero-deck" ref="root" aria-label="An example of talking to Jarvis">
  <button class="core" type="button" data-parts="CORE,HEARING,BRAIN,VOICE,SAFETY GATE,HANDS,BROWSER,PHONE"
          aria-label="Jarvis's core. Click to play the next example.">
    <svg class="rings" viewBox="0 0 400 400" aria-hidden="true">
      <defs>
        <radialGradient id="disc">
          <stop offset="0" class="s-void"/><stop offset="0.7" class="s-void2"/><stop offset="0.86" class="s-sig"/>
          <stop offset="0.96" class="s-hi"/><stop offset="1" class="s-none"/>
        </radialGradient>
        <path id="ring-path" d="M200,6 a194,194 0 1,1 -0.1,0"/>
      </defs>
      <g class="boot d560"><circle cx="200" cy="200" r="186" class="thin"/></g>
      <g class="boot d600"><g class="turn t120"><text class="words"><textPath href="#ring-path">JARVIS CORE // HEARING // BRAIN // VOICE // SAFETY GATE // HANDS // BROWSER // PHONE //</textPath></text></g></g>
      <g class="boot d500"><circle cx="200" cy="200" r="174" class="ticks" pathLength="120"/></g>
      <g class="boot d400"><g class="turn t90 blocks"><circle cx="200" cy="200" r="150" class="blk" pathLength="100"/>
        <circle cx="200" cy="200" r="150" class="blk-hi" pathLength="100"/></g></g>
      <g class="boot d320"><g class="turn t140 back dash"><circle cx="200" cy="200" r="124" class="dashed" pathLength="100"/></g></g>
      <circle cx="200" cy="200" r="137" class="scan" pathLength="100"/>
      <g class="boot d260"><circle cx="200" cy="200" r="110" class="thin"/></g>
      <g class="boot d200"><g class="turn t60 blocks"><circle cx="200" cy="200" r="98" class="segs" pathLength="100"/></g></g>
      <g class="boot"><circle cx="200" cy="200" r="80" class="disc" fill="url(#disc)"/></g>
      <g class="boot d40"><circle cx="200" cy="200" r="80" class="rim"/></g>
      <g class="boot d60"><g class="turn t30 back"><circle cx="200" cy="200" r="66" class="dots"/></g></g>
      <circle cx="200" cy="200" r="82" class="halo"/>
    </svg>
    <span class="cross" aria-hidden="true"><i class="h"></i><i class="v"></i></span>
    <span class="reticle" aria-hidden="true"></span>
    <span class="readout" aria-hidden="true"></span>
    <span class="mid" aria-hidden="true">
      <span class="label" data-state>READY</span>
      <span class="value">0.6 s</span>
      <span class="sub">to first words</span>
    </span>
  </button>
  <div class="panel talk" aria-live="off">
    <div class="panel-head"><span>Live turn</span><span class="tag">Super+Z</span></div>
    <p class="said"><span class="who">You</span><span data-said>what's my battery?</span></p>
    <p class="reply"><span class="who">Jarvis</span><span data-reply>84 percent, about five hours left.</span></p>
  </div>
</div>
</template>
