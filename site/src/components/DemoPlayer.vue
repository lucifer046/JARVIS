<!-- The home page's demo videos (D282): three recordings of the real app with made-up data (D289: the owner's name is
     the one real detail; the desktop demo in a sandbox Omarchy-style Hyprland with the real deck, the real desktop
     character, real apps and OpenCode doing a real task; the real phone app built for Linux in a phone frame; the
     desktop character alone). The voices are Jarvis's own (Supertonic M1) and a second male voice (M5) for the person
     talking. Each video comes twice: AV1 (small; most browsers) and H.264 (the rest); the browser takes the first it
     can play. The chosen one plays while it is on screen, with sound by default (D290); Mute turns it off. A browser
     refuses sound before the visitor has clicked, tapped or pressed a key on the page, so then the video plays muted
     and the sound comes on at their first click, tap or key press anywhere (unless they chose Mute). The seek bar
     jumps to any moment: click or drag it, or use the arrow keys (5 s), Home and End. The files are in public/video/
     (usertests/site_videos.py films them again). -->
<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue";
import { REDUCE } from "../motion.js";

const video = `${import.meta.env.BASE_URL}video/`;
const root = ref(null);
let stop = () => {};
onMounted(() => { stop = setupDemo(root.value); });
onBeforeUnmount(() => stop());

// 83 -> "1:23"
const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

function setupDemo(demo) {
  const videos = [...demo.querySelectorAll("video")];
  const tabs = [...demo.querySelectorAll("[data-demo]")];
  const play = demo.querySelector("[data-play]"), sound = demo.querySelector("[data-sound]");
  const seek = demo.querySelector("[data-seek]"), time = demo.querySelector("[data-time]");
  let current = videos[0], onScreen = false, paused = REDUCE;
  // wantSound: the visitor's choice (on until they press Mute); blocked: the browser refused sound before a gesture
  let wantSound = true, blocked = false, unblockedAt = 0, dragging = false;
  // our own bar replaces the browser's controls (kept in the HTML for a page without JavaScript)
  for (const video of videos) video.controls = false;
  demo.classList.add("ready");

  const length = () => (Number.isFinite(current.duration) ? current.duration : 0);
  const applySound = () => {
    for (const video of videos) video.muted = !wantSound || blocked;
    const audible = wantSound && !blocked;
    sound.textContent = audible ? "Mute" : "Unmute";
    sound.setAttribute("aria-pressed", String(!audible));
    sound.setAttribute("aria-label", audible ? "Turn the sound off" : "Turn the sound on");
    sound.classList.toggle("nudge", blocked && wantSound);  // lit while a click would bring the sound
  };
  const update = () => {
    for (const video of videos) if (video !== current) video.pause();
    if (onScreen && !paused) {
      current.preload = "auto";
      current.play().catch((error) => {
        if (error.name === "NotAllowedError" && !current.muted) {
          blocked = true;  // sound refused until a gesture: play muted meanwhile
          applySound();
          current.play().catch(() => { paused = true; label(); });
        } else if (error.name === "NotAllowedError") {
          paused = true;  // no autoplay at all: wait for Play
          label();
        }
      });
    } else {
      current.pause();
    }
    label();
  };
  const label = () => {
    play.textContent = paused ? "Play" : "Pause";
    play.setAttribute("aria-label", paused ? "Play the video" : "Pause the video");
  };
  const showTime = () => {
    const total = length(), at = Math.min(current.currentTime, total || 0);
    if (!dragging) seek.value = total ? String((at / total) * 1000) : "0";
    seek.style.setProperty("--p", `${Number(seek.value) / 10}%`);
    time.textContent = `${clock(at)} / ${total ? clock(total) : current.dataset.length}`;
    seek.setAttribute("aria-valuetext", `${clock(at)} of ${total ? clock(total) : current.dataset.length}`);
  };
  // jump the current video to `seconds` (loading it first if it hasn't been yet)
  const jump = (seconds) => {
    const go = () => { current.currentTime = Math.max(0, Math.min(seconds, length() - 0.05)); showTime(); };
    if (length()) go();
    else { current.preload = "auto"; current.addEventListener("loadedmetadata", go, { once: true }); current.load(); }
  };

  // 1. the tabs: show the chosen video from its start
  for (const tab of tabs) {
    tab.addEventListener("click", () => {
      for (const other of tabs) other.setAttribute("aria-selected", String(other === tab));
      current = videos.find((video) => video.dataset.video === tab.dataset.demo) || videos[0];
      for (const video of videos) video.hidden = video !== current;
      current.currentTime = 0;
      showTime();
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
  // 3. Play / Pause, from the button or a click on the picture (not the click that only brought the sound)
  const toggle = () => { paused = !paused; update(); };
  play.addEventListener("click", toggle);
  for (const video of videos) {
    video.addEventListener("click", () => { if (performance.now() - unblockedAt > 600) toggle(); });
    for (const name of ["timeupdate", "loadedmetadata", "seeked"]) {
      video.addEventListener(name, () => { if (video === current) showTime(); });
    }
  }
  // 4. the seek bar: drag or click (input), arrow keys 5 s, Home / End
  seek.addEventListener("input", () => {
    dragging = true;
    if (length()) current.currentTime = (Number(seek.value) / 1000) * length();
    showTime();
  });
  seek.addEventListener("change", () => { dragging = false; jump((Number(seek.value) / 1000) * length()); });
  seek.addEventListener("keydown", (e) => {
    const step = { ArrowRight: 5, ArrowUp: 5, ArrowLeft: -5, ArrowDown: -5 }[e.key];
    if (step) jump(current.currentTime + step);
    else if (e.key === "Home") jump(0);
    else if (e.key === "End") jump(length());
    else return;
    e.preventDefault();  // the range's own tiny steps would fight ours
  });
  // 5. Mute / Unmute for every video; unmuting also starts a paused video
  sound.addEventListener("click", () => {
    const audible = wantSound && !blocked;
    wantSound = !audible;
    blocked = false;  // this click is the gesture the browser waits for
    applySound();
    if (wantSound && paused) { paused = false; update(); }
  });
  // 6. the first click, tap or key press anywhere on the page lets the sound play (if Mute wasn't chosen)
  const gesture = () => {
    if (!blocked) return;
    blocked = false;
    unblockedAt = performance.now();
    applySound();
  };
  for (const name of ["pointerdown", "keydown"]) document.addEventListener(name, gesture, true);
  // 7. play while at least a third of the player is on screen
  const watch = new IntersectionObserver((entries) => {
    onScreen = entries[entries.length - 1].intersectionRatio >= 0.35;
    update();
  }, { threshold: 0.35 });
  watch.observe(demo.querySelector(".demo-frame"));
  applySound();
  showTime();
  label();
  // leaving the page: stop watching and listening, and stop the video
  return () => {
    watch.disconnect();
    for (const name of ["pointerdown", "keydown"]) document.removeEventListener(name, gesture, true);
    for (const video of videos) video.pause();
  };
}
</script>

<template>
<div class="demo" ref="root">
  <div class="demo-tabs" role="tablist" aria-label="Choose a video">
    <button type="button" role="tab" aria-selected="true" aria-controls="demo-desk" data-demo="desk">
      <span>Desktop demo</span><small>2:23 · apps, OpenCode, memory, research, update</small></button>
    <button type="button" role="tab" aria-selected="false" aria-controls="demo-phone" data-demo="phone">
      <span>Phone app</span><small>0:42 · talk, approve, files</small></button>
    <button type="button" role="tab" aria-selected="false" aria-controls="demo-bot" data-demo="bot">
      <span>Hover bot</span><small>0:35 · the character</small></button>
  </div>
  <div class="panel demo-frame">
    <video id="demo-desk" class="demo-video" data-video="desk" data-length="2:23" role="tabpanel" controls loop playsinline
           preload="none" width="1920" height="1080" :poster="`${video}jarvis-demo.jpg`"
           aria-label="Jarvis on an Omarchy desktop: it answers, opens GitHub on workspace 4, puts Files and a terminal side by side, has OpenCode write and run tests, shows the coding agents, remembers something, writes a research report, installs an update and restarts, then closes every app before shutting down">
      <source :src="`${video}jarvis-demo.av1.mp4`" type='video/mp4; codecs="av01.0.08M.08, mp4a.40.2"'>
      <source :src="`${video}jarvis-demo.mp4`" type="video/mp4">
    </video>
    <video id="demo-phone" class="demo-video" data-video="phone" data-length="0:42" role="tabpanel" controls loop playsinline hidden
           preload="none" width="1920" height="1080" :poster="`${video}jarvis-phone.jpg`"
           aria-label="The Jarvis phone app: talking to the PC, approving a question, the chat, the PC's status and its files">
      <source :src="`${video}jarvis-phone.av1.mp4`" type='video/mp4; codecs="av01.0.08M.08, mp4a.40.2"'>
      <source :src="`${video}jarvis-phone.mp4`" type="video/mp4">
    </video>
    <video id="demo-bot" class="demo-video" data-video="bot" data-length="0:35" role="tabpanel" controls loop playsinline hidden
           preload="none" width="1280" height="720" :poster="`${video}jarvis-hover-bot.jpg`"
           aria-label="Jarvis's desktop character: it says hello, opens YouTube with the mouse, sets a reminder and asks before closing windows">
      <source :src="`${video}jarvis-hover-bot.av1.mp4`" type='video/mp4; codecs="av01.0.05M.08, mp4a.40.2"'>
      <source :src="`${video}jarvis-hover-bot.mp4`" type="video/mp4">
    </video>
    <div class="demo-bar">
      <button type="button" class="demo-btn" data-play aria-label="Pause">Pause</button>
      <input type="range" class="demo-seek" data-seek min="0" max="1000" step="1" value="0" aria-label="Jump to a moment">
      <span class="demo-time" data-time aria-hidden="true">0:00 / 2:23</span>
      <button type="button" class="demo-btn" data-sound aria-pressed="false">Mute</button>
    </div>
  </div>
</div>
</template>
