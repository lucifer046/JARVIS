<!-- The home page's demo videos (D282): three recordings of the real app with made-up data, never the owner's (the
     desktop demo in a sandbox Omarchy-style Hyprland with the real deck, the real desktop character, real apps and
     OpenCode doing a real task; the real phone app built for Linux in a phone frame; the desktop character alone). The
     voices are Jarvis's own (Supertonic M1) and a second male voice (M5) for the person talking. Each video comes
     twice: AV1 (small; most browsers) and H.264 (the rest); the browser takes the first it can play. The chosen one
     plays, muted, while it is on screen (a browser only autoplays without sound); Sound on unmutes. The files are in
     public/video/ (usertests/site_videos.py films them again). -->
<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue";
import { REDUCE } from "../motion.js";

const video = `${import.meta.env.BASE_URL}video/`;
const root = ref(null);
let stop = () => {};
onMounted(() => { stop = setupDemo(root.value); });
onBeforeUnmount(() => stop());

function setupDemo(demo) {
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
  const watch = new IntersectionObserver((entries) => {
    onScreen = entries[entries.length - 1].intersectionRatio >= 0.35;
    update();
  }, { threshold: 0.35 });
  watch.observe(demo.querySelector(".demo-frame"));
  label();
  // leaving the page: stop watching and stop the video
  return () => { watch.disconnect(); for (const video of videos) video.pause(); };
}
</script>

<template>
<div class="demo" ref="root">
  <div class="demo-tabs" role="tablist" aria-label="Choose a video">
    <button type="button" role="tab" aria-selected="true" aria-controls="demo-desk" data-demo="desk">
      <span>Desktop demo</span><small>1:58 · apps, OpenCode, update, shut down</small></button>
    <button type="button" role="tab" aria-selected="false" aria-controls="demo-phone" data-demo="phone">
      <span>Phone app</span><small>0:42 · talk, approve, files</small></button>
    <button type="button" role="tab" aria-selected="false" aria-controls="demo-bot" data-demo="bot">
      <span>Hover bot</span><small>0:35 · the character</small></button>
  </div>
  <div class="panel demo-frame">
    <video id="demo-desk" class="demo-video" data-video="desk" role="tabpanel" controls muted loop playsinline
           preload="none" width="1920" height="1080" :poster="`${video}jarvis-demo.jpg`"
           aria-label="Jarvis on an Omarchy desktop: it answers, opens GitHub on workspace 4, puts Files and a terminal side by side, has OpenCode write and run tests, shows the coding agents, installs an update and restarts, then closes every app before shutting down">
      <source :src="`${video}jarvis-demo.av1.mp4`" type='video/mp4; codecs="av01.0.08M.08, mp4a.40.2"'>
      <source :src="`${video}jarvis-demo.mp4`" type="video/mp4">
    </video>
    <video id="demo-phone" class="demo-video" data-video="phone" role="tabpanel" controls muted loop playsinline hidden
           preload="none" width="1920" height="1080" :poster="`${video}jarvis-phone.jpg`"
           aria-label="The Jarvis phone app: talking to the PC, approving a question, the chat, the PC's status and its files">
      <source :src="`${video}jarvis-phone.av1.mp4`" type='video/mp4; codecs="av01.0.08M.08, mp4a.40.2"'>
      <source :src="`${video}jarvis-phone.mp4`" type="video/mp4">
    </video>
    <video id="demo-bot" class="demo-video" data-video="bot" role="tabpanel" controls muted loop playsinline hidden
           preload="none" width="1280" height="720" :poster="`${video}jarvis-hover-bot.jpg`"
           aria-label="Jarvis's desktop character: it says hello, opens YouTube with the mouse, sets a reminder and asks before closing windows">
      <source :src="`${video}jarvis-hover-bot.av1.mp4`" type='video/mp4; codecs="av01.0.05M.08, mp4a.40.2"'>
      <source :src="`${video}jarvis-hover-bot.mp4`" type="video/mp4">
    </video>
    <div class="demo-bar">
      <button type="button" class="demo-btn" data-play aria-label="Pause">Pause</button>
      <span class="demo-track" aria-hidden="true"><i data-progress></i></span>
      <button type="button" class="demo-btn" data-sound aria-pressed="false">Sound on</button>
    </div>
  </div>
</div>
</template>
