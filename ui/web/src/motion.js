// Motion for the command deck (D253): the small helpers every view shares. Web Animations only (no library),
// so the CSP is happy and nothing is downloaded. Every helper does nothing under "reduce motion" and always
// leaves the final state showing (a hidden tab or a screenshot never sticks on an empty frame).
//
//   scramble(el, text)   decode text into place, terminal style (panel titles, a new agent's name)
//   countUp(el, to, fmt) count a number up from 0 (or from where it was)
//   pop(el)              a little elastic pop for a value that just changed
//   squash(el)           a pressed button squashes and springs back
//   burst(x, y, colour)  a ring and sparks at a point: the "approved" moment
//   enter(els, opts)     rows or cards rise into place one after another
//   settle(ms, step)     run step(p) with p going 0..1 over ms, ending on 1 even when frames stop
//   cardHover()          every card outside a Panel gets the panels' hover: brackets snap onto its corners and a
//                        light runs along its top and bottom edges (D258; wired once by App.vue)
import { reactive } from "vue";

export const REDUCE = matchMedia("(prefers-reduced-motion: reduce)").matches;
// the panel the mouse is over (Overview's leader lines light up for it)
export const hover = reactive({ key: null });

const GLYPHS = "ABCDEFGHJKLMNPRSTUVXYZ0123456789/<>_";
const easeOut = (p) => 1 - Math.pow(1 - p, 3);
export const expo = (p) => (p >= 1 ? 1 : 1 - Math.pow(2, -10 * p));

export function fx(el, frames, options) {
  // one Web Animation, or nothing when motion is reduced or the element is gone
  if (!el || REDUCE) return null;
  return el.animate(frames, options);
}

export function settle(ms, step) {
  // p from 0 to 1 over ms on animation frames; a timer makes sure the last step (p = 1) always runs
  if (REDUCE) { step(1); return () => {}; }
  let done = false, frame = 0;
  const start = performance.now();
  const run = (now) => {
    const p = Math.min(1, (now - start) / ms);
    step(p);
    if (p < 1) frame = requestAnimationFrame(run); else done = true;
  };
  frame = requestAnimationFrame(run);
  const fallback = setTimeout(() => { if (!done) { cancelAnimationFrame(frame); done = true; step(1); } }, ms + 120);
  return () => { done = true; cancelAnimationFrame(frame); clearTimeout(fallback); };
}

export function scramble(el, text, ms = 560) {
  // the text appears left to right; what isn't there yet is random glyphs (spaces stay spaces)
  if (!el) return;
  settle(ms, (p) => {
    const n = Math.floor(p * text.length);
    el.textContent = p >= 1 ? text
      : text.slice(0, n) + [...text.slice(n)].map((c) => (c === " " ? " " : GLYPHS[(Math.random() * GLYPHS.length) | 0])).join("");
  });
}

export function countUp(el, to, fmt = (v) => String(Math.round(v)), from = 0, ms = 900) {
  // a number counting up on a fast-then-slow curve
  if (!el) return;
  settle(ms, (p) => { el.textContent = fmt(from + (to - from) * expo(p)); });
}

export function pop(el) {
  // scale up quickly, then settle with a small wobble (an elastic ease drawn as keyframes)
  return fx(el, [{ transform: "scale(1)" }, { transform: "scale(1.22)", offset: 0.16 }, { transform: "scale(0.94)", offset: 0.45 },
                 { transform: "scale(1.03)", offset: 0.7 }, { transform: "scale(1)" }], { duration: 670 });
}

export function squash(el) {
  return fx(el, [{ transform: "scale(1)" }, { transform: "scale(0.92)", offset: 0.15 }, { transform: "scale(1.04)", offset: 0.5 },
                 { transform: "scale(0.99)", offset: 0.75 }, { transform: "scale(1)" }], { duration: 600 });
}

export function burst(x, y, colour = "var(--signal-hi)") {
  // a ring that widens and fades, and ten sparks flying out; all removed when they finish
  if (REDUCE) return;
  const spawn = (cls) => {
    const el = document.createElement("span");
    el.className = cls;
    el.style.left = `${x}px`;
    el.style.top = `${y}px`;
    el.style.setProperty("--c", colour);
    document.body.appendChild(el);
    return el;
  };
  const ring = spawn("fx-burst");
  ring.animate([{ transform: "scale(0.2)", opacity: 1 }, { transform: "scale(4.2)", opacity: 0 }],
               { duration: 620, easing: "cubic-bezier(.2,.8,.2,1)" }).onfinish = () => ring.remove();
  for (let i = 0; i < 10; i++) {
    const spark = spawn("fx-spark");
    const angle = (i / 10) * Math.PI * 2 + Math.random() * 0.4, dist = 26 + Math.random() * 26;
    spark.animate([{ transform: "translate(0,0) scale(1)", opacity: 1 },
                   { transform: `translate(${Math.cos(angle) * dist}px,${Math.sin(angle) * dist}px) scale(0)`, opacity: 0 }],
                  { duration: 560 + Math.random() * 200, easing: "cubic-bezier(.2,.8,.2,1)" }).onfinish = () => spark.remove();
  }
}

export function enter(els, { x = 0, y = 10, step = 40, start = 0 } = {}) {
  // each element rises (or slides) in a little after the one before; hidden until its turn
  els.filter(Boolean).forEach((el, i) => fx(el, [{ opacity: 0, transform: `translate(${x}px,${y}px)` }, { opacity: 1, transform: "none" }],
    { duration: 560, delay: start + i * step, easing: "cubic-bezier(.16,1,.3,1)", fill: "backwards" }));
}

export function centre(el) {
  // the middle of an element on screen (where a burst starts)
  const r = el.getBoundingClientRect();
  return [r.left + r.width / 2, r.top + r.height / 2];
}

// every button squashes when pressed, and a navigation icon spins once (wired once by App.vue)
export function pressFeedback(event) {
  const button = event.target.closest?.(".btn,.seg button,.nv,.sv,.mtb,.pc,.tgl");
  if (!button) return;
  squash(button);
  const icon = (button.classList.contains("nv") || button.classList.contains("sv")) && button.querySelector("svg");
  // D258: a calmer turn, about a second, easing in and out (0.7 s with a fast start felt abrupt)
  if (icon) fx(icon, [{ transform: "rotate(0)" }, { transform: "rotate(360deg)" }], { duration: 1000, easing: "cubic-bezier(.45,0,.2,1)" });
}

// ---------- the panels' hover on every other card (D258) ----------
// Cards are clipped to their cut-corner shape, so brackets drawn inside a card would be cut off at two corners. One
// frame layer for the whole page sits on top instead: it moves to the card under the mouse (the innermost one, so a
// tile inside a card gets its own), the brackets snap in from just outside the corners and two edge lights run. The
// frame is on <body>, outside the zoomed deck (D257), so the card's on-screen box is used as it is.
let frame = null, current = null;
function place() {
  // keep the frame on its card while the page scrolls; drop it when the card is gone
  if (!current || !current.isConnected) { hide(); return; }
  const r = current.getBoundingClientRect();
  Object.assign(frame.style, { left: `${r.left}px`, top: `${r.top}px`, width: `${r.width}px`, height: `${r.height}px` });
}
function hide() {
  current = null;
  frame?.classList.remove("on");
}
function show(card) {
  current = card;
  place();
  frame.classList.remove("on");
  // a new pair of edge lights each time, so they run again on every card
  frame.querySelectorAll(".trace").forEach((t) => t.remove());
  if (!REDUCE) frame.insertAdjacentHTML("beforeend", '<i class="trace top"></i><i class="trace bottom"></i>');
  void frame.offsetWidth; // start the brackets from outside again
  frame.classList.add("on");
}
export function cardHover() {
  if (frame) return;
  frame = document.createElement("div");
  frame.className = "fx-frame";
  frame.setAttribute("aria-hidden", "true");
  frame.innerHTML = '<i class="bk tl"></i><i class="bk tr"></i><i class="bk bl"></i><i class="bk br"></i>';
  document.body.append(frame);
  document.addEventListener("pointerover", (e) => {
    // the innermost card under the mouse, inside a page; Panels have their own hover
    const card = e.target.closest?.(".view .card");
    if (card === current) return;
    if (card && !card.closest(".pn")) show(card); else hide();
  });
  document.addEventListener("pointerleave", hide);
  window.addEventListener("scroll", () => current && place(), { passive: true });
  window.addEventListener("resize", () => current && place());
}

export { easeOut };
