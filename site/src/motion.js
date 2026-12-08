/* The site's motion and small page-wide jobs (D281, D284), plain JavaScript used by main.js and App.vue:
     1. the same proportions on a big screen: zoom the page past 1440 px wide (--z, like the web UI's deck, D257);
     2. Copy buttons: copy the command in their box, with the web UI's "done" burst (one listener for the whole app,
        so the buttons on every page and those the docs reader adds work alike);
     3. a pressed button squashes and springs back (motion.js squash in the web UI);
     4. a page's panels: brackets and edge lights on hover, and the parts below the first screen rise into place
        with their titles decrypting (Panel.vue). Run again for each page the router shows.
   Under "reduce motion" nothing moves: every part is simply there. */

// no window while the build draws a page (prerender.js): nothing moves there anyway
export const REDUCE = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const DESIGN_WIDTH = 1440;  // the widest the page is laid out for; wider screens zoom it
const GLYPHS = "ABCDEFGHJKLMNPRSTUVXYZ0123456789/<>_";

export const wait = (ms) => new Promise((done) => setTimeout(done, ms));

// ---------- 1. the same proportions on a big screen ----------
export function fitZoom() {
  // 1 up to 1440 px (the layout reflows below that); above it, the page grows with the screen, at most twice
  const set = () => {
    const z = Math.min(Math.max(window.innerWidth / DESIGN_WIDTH, 1), 2);
    document.documentElement.style.setProperty("--z", z.toFixed(4));
  };
  set();
  window.addEventListener("resize", set);
}

// ---------- 2. copy buttons ----------
export function setupCopy() {
  document.addEventListener("click", async (e) => {
    const button = e.target.closest?.(".copy");
    if (!button) return;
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

// ---------- 3. pressed buttons ----------
export function setupPress() {
  document.addEventListener("pointerdown", (e) => {
    const button = e.target.closest?.(".btn, .copy");
    if (button && !REDUCE) {
      button.animate([{ transform: "scale(1)" }, { transform: "scale(0.92)", offset: 0.15 }, { transform: "scale(1.04)", offset: 0.5 },
                      { transform: "scale(0.99)", offset: 0.75 }, { transform: "scale(1)" }], { duration: 600 });
    }
  });
  // after a rise, drop its transition so a hover's own transitions are not slowed by it
  // (transform is the longer of the two, so it ends last)
  document.addEventListener("transitionend", (e) => {
    if (e.propertyName === "transform") e.target.classList?.remove("rise");
  });
}

// ---------- 4. a page's panels ----------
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

/**
 * Dress the panels inside `root` (a page just shown): brackets on every card, edge lights on each hover, and the
 * parts below the first screen rising in as they are scrolled to. Returns a function that stops watching.
 */
export function pageMotion(root) {
  // 1. brackets and edge lights (Panel.vue); a card dressed before is left alone
  for (const card of root.querySelectorAll(".panel, .mini")) {
    if (card.dataset.dressed) continue;
    card.dataset.dressed = "1";
    card.insertAdjacentHTML("beforeend", '<i class="bk tl"></i><i class="bk tr"></i><i class="bk bl"></i><i class="bk br"></i>');
    if (REDUCE) continue;
    card.addEventListener("mouseenter", () => {
      card.querySelectorAll(":scope > .trace").forEach((t) => t.remove());
      card.insertAdjacentHTML("beforeend", '<i class="trace top"></i><i class="trace bottom"></i>');
    });
  }
  // 2. rise in, a little one after another, while their panel titles decrypt. Parts already on screen stay as
  //    they are, so nothing blinks.
  if (REDUCE || !("IntersectionObserver" in window)) return () => {};
  const parts = [...root.querySelectorAll(".block .eyebrow, .block > h2, .block > .sub, .panel, .mini, .flow li, .step, .facts li")];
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
  return () => seen.disconnect();
}
