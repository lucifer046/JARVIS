<!-- A wordmark drawn on a canvas in the deck's "inspector" style (D286): the home page's JARVIS. It behaves like
     React Bits' TechText as the owner configured it (reveal "letter", dashes 4/2, 15 specks, no intro, click kick,
     no guides; sweep, drag and labels on), but is written for this site: that component is React and its licence
     doesn't sit with Jarvis's MIT or GPL-3.0, so none of its code is used.
       1. A selection frame sits on one letter, which shows as its dashed outline; the frame has corner handles, a
          few specks blinking around it and two short trails running round its edge (no size label).
       2. While the mouse is away, the frame sweeps slowly to and fro across the word by itself.
       3. Drag a letter off the line: it follows, its dashed outline stays home with a dotted link to it, and the
          frame's label shows how far it moved. Let go and it springs home.
       4. A quick click kicks the letter up and the kick ripples out through its neighbours.
     Reduced motion: no sweep and no kicks (a letter can still be dragged; it then simply comes home).
     The canvas reaches PY px above and below the box (the label, the specks) and PX px at the sides (less, because
     a phone's page margin is only 18 px and the page must never scroll sideways).
     The page may be zoomed (--z, past 1440 px): the box's on-screen size over its layout size gives the zoom, which
     is used for sharp pixels and to place the mouse. Only draws while something moves, and only while on screen. -->
<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue";
import { REDUCE } from "../motion.js";

const props = defineProps({
  text: { type: String, required: true },
  maxSize: { type: Number, default: 150 },        // the largest letter size in px; a smaller box gets smaller letters
  tracking: { type: Number, default: -0.05 },     // space between letters, in em
  specks: { type: Number, default: 15 },
  bounce: { type: Number, default: 0.4 },         // how far a letter overshoots on its way home: 0 none, 1 a lot
  speed: { type: Number, default: 1 },            // of the idle sweep
});

const box = ref(null);
const canvas = ref(null);
let stop = () => {};

// ---------- small helpers ----------
const PY = 28, PX = 12;                             // px of canvas beyond the box: above and below, at the sides
const FONT = (size) => `600 ${size}px "Chakra Petch", sans-serif`;
const LABEL = '500 10px "JetBrains Mono", monospace';
const SPRING = 320;                                  // how hard a letter is pulled home
const RIPPLE = 0.62;                                 // each neighbour further out gets this share of the kick
/** Move `now` towards `goal`, the same share per second whatever the frame rate. */
const ease = (now, goal, dt, seconds) => now + (goal - now) * (1 - Math.exp(-dt / seconds));
/** A repeatable random number in [0, 1) for a few whole numbers: specks land in the same places each time. */
function chance(a, b, c, d = 0) {
  let h = Math.imul(a + 1, 0x9e3779b1) ^ Math.imul(b + 7, 0x85ebca6b) ^ Math.imul(c + 13, 0xc2b2ae35) ^ Math.imul(d + 29, 0x27d4eb2f);
  h = Math.imul(h ^ (h >>> 15), 0x2c1b3c6d);
  h = Math.imul(h ^ (h >>> 12), 0x297a2d39);
  return ((h ^ (h >>> 15)) >>> 0) / 4294967296;
}
const signed = (v) => (v > 0 ? `+${v}` : v < 0 ? `−${-v}` : "0");

function setup(el, cv) {
  const ctx = cv.getContext("2d");
  let width = 0, height = 0, scale = 1, k = 1;       // layout size, page zoom, pixels per layout px
  let letters = [], size = 0, left = 0, right = 0, top = 0, bottom = 0;
  let ink = "#fff", accent = "#888";
  let raf = 0, last = 0, pulse = 0, sweepClock = 0, visible = false, alive = true, placed = false;
  const damping = 2 * Math.sqrt(SPRING) * (1 - Math.min(1, Math.max(0, props.bounce)) * 0.96);
  const mouse = { x: 0, y: 0, inside: false };
  const lens = { x: 0, y: 0 };                       // where the frame is looking: the mouse, or the sweep
  const drag = { at: -1, x: 0, y: 0 };               // the letter held, and where on it it was taken
  const press = { x: 0, y: 0, time: 0, at: -1 };
  const frame = { x1: 0, y1: 0, x2: 0, y2: 0, alpha: 0, at: -1 };
  const kicks = [];                                  // { at: letter, when: pulse time, force }

  // ---------- 1. layout: where each letter sits, and its two pictures ----------
  /** A letter drawn alone on its own small canvas, filled or as a dashed outline of its silhouette only. */
  function picture(letter, outline) {
    const pad = 6;
    const x0 = letter.box.x1 - pad, y0 = letter.box.y1 - pad;
    const art = document.createElement("canvas");
    art.width = Math.ceil((letter.box.x2 - letter.box.x1 + pad * 2) * k);
    art.height = Math.ceil((letter.box.y2 - letter.box.y1 + pad * 2) * k);
    const c = art.getContext("2d");
    c.setTransform(k, 0, 0, k, -x0 * k, -y0 * k);
    c.font = FONT(size);
    if (outline) {
      // a 3 px dashed stroke, then the letter's own shape cut out of it: only the outer half of the line stays,
      // so the outline traces the silhouette and never crosses the letter
      c.lineWidth = 3;
      c.lineJoin = "round";
      c.strokeStyle = ink;
      c.setLineDash([4, 2]);
      c.strokeText(letter.char, letter.x, letter.base);
      c.globalCompositeOperation = "destination-out";
      c.fillText(letter.char, letter.x, letter.base);
    } else {
      c.fillStyle = ink;
      c.fillText(letter.char, letter.x, letter.base);
    }
    return { art, left: x0, top: y0 };
  }

  function layout() {
    width = el.clientWidth;
    height = el.clientHeight;
    const rect = el.getBoundingClientRect();
    scale = width ? rect.width / width : 1;          // the page's zoom (1 below 1440 px)
    k = Math.min(window.devicePixelRatio || 1, 2) * scale;
    cv.width = Math.round((width + PX * 2) * k);
    cv.height = Math.round((height + PY * 2) * k);
    const style = getComputedStyle(el);
    ink = style.color;
    accent = style.getPropertyValue("--second").trim() || ink;

    // 1. the size: as big as allowed, but never wider than the box or taller than 80% of it
    const chars = [...props.text];
    const advance = (s) => {
      ctx.font = FONT(s);
      return chars.reduce((sum, ch) => sum + ctx.measureText(ch).width, 0) + props.tracking * s * (chars.length - 1);
    };
    ctx.font = FONT(100);
    const cap = ctx.measureText("H").actualBoundingBoxAscent / 100;   // cap height per px of font size
    size = Math.min(props.maxSize, (props.maxSize * width) / advance(props.maxSize), (height * 0.8) / cap);
    ctx.font = FONT(size);

    // 2. the baseline: the capitals centred in the box, the first letter's ink on the box's left edge
    const base = (height + cap * size) / 2;
    let x = ctx.measureText(chars[0]).actualBoundingBoxLeft;

    // 3. each letter: its pen position, its ink box, its two pictures; one held or flying keeps its state
    const old = letters;
    letters = chars.map((char, i) => {
      const m = ctx.measureText(char);
      const letter = {
        char, x, base,
        box: { x1: x - m.actualBoundingBoxLeft, y1: base - m.actualBoundingBoxAscent,
               x2: x + m.actualBoundingBoxRight, y2: base + m.actualBoundingBoxDescent },
        off: old[i]?.off || { x: 0, y: 0 }, vel: old[i]?.vel || { x: 0, y: 0 }, outline: old[i]?.outline || 0,
      };
      x += m.width + props.tracking * size;
      letter.fill = picture(letter, false);
      letter.dash = picture(letter, true);
      return letter;
    });
    left = letters[0].box.x1;
    right = letters.at(-1).box.x2;
    top = Math.min(...letters.map((l) => l.box.y1));
    bottom = Math.max(...letters.map((l) => l.box.y2));
  }

  /** The letter nearest `x` (within 28 px, on the word's own lines), or -1. */
  function letterAt(x, y) {
    if (!letters.length || y < top - 24 || y > bottom + 24) return -1;
    let best = -1, gap = Infinity;
    letters.forEach((l, i) => {
      const x1 = l.box.x1 + l.off.x, x2 = l.box.x2 + l.off.x;
      const d = x < x1 ? x1 - x : x > x2 ? x - x2 : 0;
      if (d < gap) { gap = d; best = i; }
    });
    return gap < 28 ? best : -1;
  }

  // ---------- 2. drawing ----------
  /** Put a letter picture on the canvas, moved by (dx, dy) layout px. */
  const put = (p, dx, dy) => ctx.drawImage(p.art, Math.round((p.left + PX + dx) * k), Math.round((p.top + PY + dy) * k));
  // a 1 px line on a whole pixel: crisp (x and y have different margins)
  const crispX = (v) => (Math.round((v + PX) * k) + 0.5) / k - PX;
  const crispY = (v) => (Math.round((v + PY) * k) + 0.5) / k - PY;

  /** A point `d` px along the frame's edge, clockwise from its top-left corner, and the outward direction there. */
  function along(d, x1, y1, w, h) {
    const round = 2 * (w + h);
    d = ((d % round) + round) % round;
    if (d < w) return [x1 + d, y1, 0, -1];
    if ((d -= w) < h) return [x1 + w, y1 + d, 1, 0];
    if ((d -= h) < w) return [x1 + w - d, y1 + h, 0, 1];
    return [x1, y1 + h - (d - w), -1, 0];
  }

  /** Specks: small squares, some outlined, that pop up around the frame on a 3 px grid and blink, each in its own
   *  beat; and two short trails running round the frame's edge. */
  function drawSpecks(x1, y1, x2, y2, a) {
    const w = x2 - x1, h = y2 - y1, round = 2 * (w + h), seed = frame.at, grid = 3;
    for (let s = 0; s < props.specks; s++) {
      const beat = 0.5 + chance(seed, s, 1) * 1.2;
      const t = pulse / beat + chance(seed, s, 2);
      const n = Math.floor(t), life = t - n;
      if (life > 0.7) continue;                          // off for the rest of its beat
      const [px, py, nx, ny] = along(chance(seed, s, n, 3) * round, x1, y1, w, h);
      const pick = chance(seed, s, n, 4);
      const side = pick < 0.46 ? 2 : pick < 0.7 ? 3 : pick < 0.84 ? 5 : pick < 0.94 ? 8 : 11;
      const big = side >= 8;
      const out = (big ? 9 : 4) + Math.floor(chance(seed, s, n, 5) * 5) * grid;
      const x = x1 + Math.round((px + nx * out - x1) / grid) * grid;
      const y = y1 + Math.round((py + ny * out - y1) / grid) * grid;
      const tone = chance(seed, s, n, 6);
      const flicker = life < 0.06 || (life > 0.32 && life < 0.36) ? 0.35 : 1;   // two quick dips: a blink
      ctx.globalAlpha = a * (big ? 0.3 + 0.4 * tone : 0.3 + 0.6 * tone) * flicker;
      const sx = Math.round(x - side / 2), sy = Math.round(y - side / 2);
      if (tone < 0.26 || (big && tone < 0.78)) {
        ctx.strokeRect(sx + 0.5, sy + 0.5, side, side);
        if (big && tone > 0.5) ctx.fillRect(Math.round(x) - 1, Math.round(y) - 1, 2, 2);
      } else {
        ctx.fillRect(sx, sy, side, side);
      }
    }
    // the two trails: a bright head and three fading dots behind it, half a lap apart
    for (let j = 0; j < 2; j++) {
      const head = (pulse * 0.42 * props.speed + j * 0.5) * round;
      [0.95, 0.55, 0.32, 0.16].forEach((alpha, i) => {
        const [x, y] = along(head - i * 6, x1, y1, w, h);
        const side = i === 0 ? 3 : 2;
        ctx.globalAlpha = a * alpha;
        ctx.fillRect(Math.round(x - side / 2), Math.round(y - side / 2), side, side);
      });
    }
  }

  function drawFrame() {
    const letter = letters[frame.at];
    if (!letter || frame.alpha < 0.01) return;
    const a = frame.alpha;
    const x1 = crispX(frame.x1), y1 = crispY(frame.y1), x2 = crispX(frame.x2), y2 = crispY(frame.y2);
    ctx.save();
    ctx.setTransform(k, 0, 0, k, PX * k, PY * k);
    ctx.strokeStyle = ctx.fillStyle = accent;
    ctx.lineWidth = 1;
    // 1. a letter away from home: a dotted link from its home to it
    const moved = Math.hypot(letter.off.x, letter.off.y);
    if (moved > 1) {
      const hx = (letter.box.x1 + letter.box.x2) / 2, hy = (letter.box.y1 + letter.box.y2) / 2;
      ctx.setLineDash([3, 4]);
      ctx.globalAlpha = 0.45 * a;
      ctx.beginPath();
      ctx.moveTo(hx, hy);
      ctx.lineTo(hx + letter.off.x, hy + letter.off.y);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.globalAlpha = 0.7 * a;
      ctx.fillRect(Math.round(hx) - 2, Math.round(hy) - 2, 4, 4);
    }
    // 2. the box and its four handles
    ctx.globalAlpha = 0.5 * a;
    ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
    ctx.globalAlpha = 0.95 * a;
    for (const [cx, cy] of [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]) ctx.fillRect(Math.round(cx) - 2, Math.round(cy) - 2, 5, 5);
    // 3. specks and trails (not under reduced motion: they blink)
    if (!REDUCE && props.specks > 0) drawSpecks(x1, y1, x2, y2, a);
    // 4. the label, only while a letter is away from home: how far it has been moved (no size label: the owner
    //    found the letter's dimensions odd)
    if (moved > 1) {
      ctx.font = LABEL;
      ctx.textBaseline = "bottom";
      ctx.globalAlpha = 0.62 * a;
      ctx.fillText(`${signed(Math.round(letter.off.x))}, ${signed(Math.round(-letter.off.y))}`,
        Math.round(frame.x1), Math.round(frame.y1) - 7);
    }
    ctx.restore();
  }

  // ---------- 3. one frame ----------
  function tick(now) {
    raf = 0;
    const dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000));   // capped: a stalled tab can't fling letters
    last = now;
    pulse += dt;
    let busy = false;

    // 1. where the frame looks: the mouse, or (mouse away, nothing held) a slow sweep along the word
    const sweeping = !REDUCE && !mouse.inside && drag.at < 0;
    if (sweeping) sweepClock += dt * props.speed;
    const goal = sweeping
      ? [left + (right - left) * (0.5 - 0.5 * Math.cos(sweepClock * 0.45)), top + (bottom - top) * (0.45 + 0.1 * Math.sin(sweepClock * 0.8))]
      : [mouse.x, mouse.y];
    const active = mouse.inside || sweeping || drag.at >= 0;
    if (active && !placed) [lens.x, lens.y] = goal;     // start where it should be, not glide in from a corner
    if (active) {
      const lag = mouse.inside ? 0.05 : 0.22;
      lens.x = ease(lens.x, goal[0], dt, lag);
      lens.y = ease(lens.y, goal[1], dt, lag);
    }
    placed = active;

    // 2. kicks that are due push their letter up
    for (let i = kicks.length - 1; i >= 0; i--) {
      if (kicks[i].when > pulse) continue;
      letters[kicks[i].at].vel.y -= kicks[i].force;
      kicks.splice(i, 1);
    }
    if (kicks.length) busy = true;

    // 3. each letter: held ones follow the mouse, the rest are pulled home on a spring
    letters.forEach((l, i) => {
      if (i === drag.at) {
        // it follows the pointer, but never past the canvas's edges, where it would be cut off
        const x = Math.min(Math.max(mouse.x - drag.x, -PX - l.box.x1 + 2), width + PX - l.box.x2 - 2);
        const y = Math.min(Math.max(mouse.y - drag.y, -PY - l.box.y1 + 12), height + PY - l.box.y2 - 2);
        l.off.x = ease(l.off.x, x, dt, 0.03);
        l.off.y = ease(l.off.y, y, dt, 0.03);
        l.vel.x = l.vel.y = 0;
        busy = true;
        return;
      }
      if (Math.abs(l.off.x) < 0.05 && Math.abs(l.off.y) < 0.05 && Math.hypot(l.vel.x, l.vel.y) < 0.5) {
        l.off.x = l.off.y = l.vel.x = l.vel.y = 0;
        return;
      }
      l.vel.x += (-SPRING * l.off.x - damping * l.vel.x) * dt;
      l.vel.y += (-SPRING * l.off.y - damping * l.vel.y) * dt;
      l.off.x += l.vel.x * dt;
      l.off.y += l.vel.y * dt;
      busy = true;
    });

    // 4. the focused letter: the held one, or the one under the lens; the frame glides to it
    const focus = drag.at >= 0 ? drag.at : active ? letterAt(lens.x, lens.y) : -1;
    if (focus >= 0) {
      const l = letters[focus];
      const want = [l.box.x1 + l.off.x - 6, l.box.y1 + l.off.y - 6, l.box.x2 + l.off.x + 6, l.box.y2 + l.off.y + 6];
      if (frame.at < 0 || frame.alpha < 0.02) [frame.x1, frame.y1, frame.x2, frame.y2] = want;
      const glide = focus === drag.at ? 0.02 : 0.08;
      frame.x1 = ease(frame.x1, want[0], dt, glide); frame.y1 = ease(frame.y1, want[1], dt, glide);
      frame.x2 = ease(frame.x2, want[2], dt, glide); frame.y2 = ease(frame.y2, want[3], dt, glide);
      frame.at = focus;
    }
    frame.alpha = ease(frame.alpha, focus >= 0 ? 1 : 0, dt, 0.1);
    if (frame.alpha > 0.01 && frame.alpha < 0.99) busy = true;
    // the focused letter shows as its outline (not while held: then it stays solid and its outline stays home)
    letters.forEach((l, i) => {
      const want = i === focus && i !== drag.at ? 1 : 0;
      l.outline = ease(l.outline, want, dt, 0.09);
      if (Math.abs(l.outline - want) > 0.002) busy = true; else l.outline = want;
    });
    const over = focus >= 0 && mouse.inside;
    el.style.cursor = drag.at >= 0 ? "grabbing" : over ? "grab" : "";

    // 5. draw: outlines left at home by letters away from it, the letters, the frame
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, cv.width, cv.height);
    for (const l of letters) {
      const moved = Math.hypot(l.off.x, l.off.y);
      if (moved > 1) { ctx.globalAlpha = Math.min(1, moved / 24) * 0.55; put(l.dash, 0, 0); }
    }
    for (const l of letters) {
      if (l.outline < 1) { ctx.globalAlpha = 1 - l.outline; put(l.fill, l.off.x, l.off.y); }
      if (l.outline > 0) { ctx.globalAlpha = l.outline; put(l.dash, l.off.x, l.off.y); }
    }
    ctx.globalAlpha = 1;
    drawFrame();

    // keep going while the frame is looking somewhere (the sweep, the mouse, its specks) or anything moves
    if ((active || busy) && visible && alive) raf = requestAnimationFrame(tick);
  }

  const wake = () => { if (!raf && visible && alive) { last = performance.now(); raf = requestAnimationFrame(tick); } };

  // ---------- 4. the mouse and the finger ----------
  /** The pointer in the box's own layout px (the page's zoom taken out). */
  function locate(e) {
    const rect = el.getBoundingClientRect();
    mouse.x = (e.clientX - rect.left) / scale;
    mouse.y = (e.clientY - rect.top) / scale;
  }
  const onMove = (e) => { locate(e); mouse.inside = true; wake(); };
  const onLeave = () => { if (drag.at < 0) { mouse.inside = false; wake(); } };
  /** Press on a letter: take hold of it (it follows until let go). */
  function onDown(e) {
    locate(e);
    mouse.inside = true;
    const at = e.button === 0 || e.pointerType !== "mouse" ? letterAt(mouse.x, mouse.y) : -1;
    Object.assign(press, { x: mouse.x, y: mouse.y, time: performance.now(), at });
    if (at >= 0) {
      Object.assign(drag, { at, x: mouse.x - letters[at].off.x, y: mouse.y - letters[at].off.y });
      el.setPointerCapture?.(e.pointerId);
    }
    wake();
  }
  /** Let go: the letter springs home; a quick press that didn't move is a click, which kicks it up. */
  function onUp(e) {
    if (drag.at >= 0) {
      drag.at = -1;
      el.releasePointerCapture?.(e.pointerId);
      const rect = el.getBoundingClientRect();
      mouse.inside = e.clientX >= rect.left && e.clientX <= rect.right && e.clientY >= rect.top && e.clientY <= rect.bottom;
    }
    if (e.type === "pointerup" && press.at >= 0 && !REDUCE && performance.now() - press.time < 450) {
      locate(e);
      if (Math.hypot(mouse.x - press.x, mouse.y - press.y) < 6) kick(press.at);
    }
    press.at = -1;
    wake();
  }
  /** The kick: the letter gets the full push at once, each neighbour a smaller one a moment later. */
  function kick(at) {
    const force = size * 11;
    kicks.push({ at, when: pulse, force });
    for (let d = 1; d < letters.length; d++) {
      const push = force * RIPPLE ** d;
      if (push < 30) break;
      for (const j of [at - d, at + d]) if (j >= 0 && j < letters.length) kicks.push({ at: j, when: pulse + d * 0.055, force: push });
    }
  }
  el.addEventListener("pointermove", onMove, { passive: true });
  el.addEventListener("pointerenter", onMove, { passive: true });
  el.addEventListener("pointerleave", onLeave, { passive: true });
  el.addEventListener("pointerdown", onDown, { passive: true });
  el.addEventListener("pointerup", onUp, { passive: true });
  el.addEventListener("pointercancel", onUp, { passive: true });

  // ---------- 5. start: once the font is in; again on any resize; only while on screen ----------
  const relayout = () => { if (!alive) return; layout(); wake(); };
  const sized = new ResizeObserver(relayout);
  const seen = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; wake(); });
  document.fonts.load(FONT(64), props.text).catch(() => {}).then(() => {
    if (!alive) return;
    layout();
    sized.observe(el);
    seen.observe(el);
  });
  addEventListener("resize", relayout);   // the page's zoom changes the pixels needed, not always the box's size

  return () => {
    alive = false;
    cancelAnimationFrame(raf);
    sized.disconnect();
    seen.disconnect();
    removeEventListener("resize", relayout);
    for (const [name, fn] of [["pointermove", onMove], ["pointerenter", onMove], ["pointerleave", onLeave],
                              ["pointerdown", onDown], ["pointerup", onUp], ["pointercancel", onUp]]) {
      el.removeEventListener(name, fn);
    }
  };
}

onMounted(() => { stop = setup(box.value, canvas.value); });
onBeforeUnmount(() => stop());
</script>

<template>
  <div ref="box" class="tech-text" role="img" :aria-label="text">
    <canvas ref="canvas" class="tech-text-canvas" aria-hidden="true"></canvas>
  </div>
</template>

<style>
/* the box takes the page's layout; the canvas reaches past it so the frame and the label are never cut off.
   pan-y: a finger moving up or down still scrolls the page; sideways it drags a letter */
.tech-text { position: relative; width: 100%; color: var(--signal-hi); touch-action: pan-y; user-select: none; }
/* the canvas's margins are TechText's PX (sides) and PY (above, below) */
.tech-text-canvas { position: absolute; inset: -28px -12px; width: calc(100% + 24px); height: calc(100% + 56px); pointer-events: none; }
</style>
