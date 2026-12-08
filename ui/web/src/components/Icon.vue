<!-- Icon: small line icons drawn as inline SVG (no icon font, nothing loaded from outside).
     <Icon name="home" /> ; size follows the font size; colour follows the text colour. -->
<script setup>
defineProps({ name: { type: String, required: true }, size: { type: Number, default: 18 } });

// Each icon is one or more SVG path strings on a 24x24 grid, stroked with the current colour.
const PATHS = {
  home: ["M4 11.5 12 5l8 6.5", "M6 10v9h12v-9"],
  code: ["M9 7.5 4.5 12 9 16.5", "M15 7.5l4.5 4.5-4.5 4.5", "M13 5.5l-2 13"],
  globe: ["M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16z", "M4 12h16", "M12 4c2.5 2.2 2.5 13.8 0 16", "M12 4c-2.5 2.2-2.5 13.8 0 16"],
  chat: ["M5 6h14v9H9l-4 3.5z"],
  timeline: ["M4 18h16", "M5 15l4-5 4 3 6-7"],
  shield: ["M12 3.5 19 6v5.5c0 4.4-3 7.6-7 9-4-1.4-7-4.6-7-9V6z", "M9 12l2 2 4-4"],
  settings: ["M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
    "M19 12a7 7 0 0 0-.1-1.2l2-1.5-2-3.4-2.3.9a7 7 0 0 0-2-1.2L14.2 3h-4.4l-.4 2.6a7 7 0 0 0-2 1.2l-2.3-.9-2 3.4 2 1.5a7 7 0 0 0 0 2.4l-2 1.5 2 3.4 2.3-.9a7 7 0 0 0 2 1.2l.4 2.6h4.4l.4-2.6a7 7 0 0 0 2-1.2l2.3.9 2-3.4-2-1.5c.1-.4.1-.8.1-1.2z"],
  mic: ["M12 4a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V7a3 3 0 0 0-3-3z", "M6 11a6 6 0 0 0 12 0", "M12 17v3"],
  stop: ["M7 7h10v10H7z"],
  undo: ["M9 7 5 11l4 4", "M5 11h9a5 5 0 0 1 0 10h-3"],
  text: ["M5 7V5h14v2", "M12 5v14", "M9 19h6"],
  plus: ["M12 5v14", "M5 12h14"],
  bolt: ["M13 3 5 13h6l-1 8 8-10h-6z"],
  ear: ["M8 18c1 2 4 2 5 0 1-3 5-4 5-9a6 6 0 0 0-12 0", "M10 9a2 2 0 0 1 4 0c0 2-2 2-2 4"],
  clock: ["M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16z", "M12 8v4l3 2"],
  download: ["M12 4v11", "M7 10l5 5 5-5", "M5 20h14"],
  play: ["M8 5.5v13l10-6.5z"],
  check: ["M5 12.5l4.5 4.5L19 7.5"],
  x: ["M6 6l12 12", "M18 6 6 18"],
  wave: ["M4 12h2", "M8 8v8", "M12 5v14", "M16 8v8", "M20 12h0"],
  cloud: ["M7 18h10a4 4 0 0 0 .5-8A6 6 0 0 0 6 9.5 4.3 4.3 0 0 0 7 18z"],
  cpu: ["M8 8h8v8H8z", "M10 4v4M14 4v4M10 16v4M14 16v4M4 10h4M4 14h4M16 10h4M16 14h4"],
  key: ["M14 10a4 4 0 1 1-1.2-2.8", "M13 9l7 7", "M17 13l2 2"],
  user: ["M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z", "M5 20a7 7 0 0 1 14 0"],
  group: ["M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6z", "M3.5 19a5.5 5.5 0 0 1 11 0", "M16 11a2.5 2.5 0 1 0 0-5", "M17 14a4.5 4.5 0 0 1 3.5 5"],
  bell: ["M6 17h12l-1.5-2v-4a4.5 4.5 0 0 0-9 0v4z", "M10 20h4"],
  pencil: ["M5 19l1-4 9-9 3 3-9 9z", "M14 7l3 3"],
  moon: ["M19 14.5A7.5 7.5 0 0 1 9.5 5a7.5 7.5 0 1 0 9.5 9.5z"],
  sun: ["M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z",
    "M12 2.5v2M12 19.5v2M4.6 4.6 6 6M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4 6 18M18 6l1.4-1.4"],
  history: ["M4.5 12a7.5 7.5 0 1 0 2.2-5.3", "M4.5 4.5v3.5H8", "M12 8.5V12l2.5 2"],
  // F162: clearer icons for the tab bar and the rail (the owner couldn't tell Memory, Research and Tasks apart)
  // Research: a page with a magnifier on its corner
  research: ["M13 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h5", "M13 3l5 5v2", "M9 9h3", "M9 13h2",
    "M17 13a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z", "M19.6 19.6 21.5 21.5"],
  // Memory: a bookmark (things kept for later)
  bookmark: ["M7 4h10a1 1 0 0 1 1 1v15l-6-4-6 4V5a1 1 0 0 1 1-1z"],
  // Tasks: a checklist
  tasks: ["M10 6.5h10", "M10 12h10", "M10 17.5h10", "M4 6.5l1.2 1.2L7.5 5.3", "M4 12l1.2 1.2 2.3-2.4",
    "M4 17.5l1.2 1.2 2.3-2.4"],
  // Text only: a speech bubble that is spoken no more (the rail's "text only / voice on" switch)
  quiet: ["M5 6h14v9H9l-4 3.5z", "M4 4l16 16"],
  // a phone (the Devices page, v1.28): its body and the home bar
  phone: ["M8.5 3h7a1.5 1.5 0 0 1 1.5 1.5v15a1.5 1.5 0 0 1-1.5 1.5h-7A1.5 1.5 0 0 1 7 19.5v-15A1.5 1.5 0 0 1 8.5 3z",
    "M10.5 18h3"],
  // an open hand (the gesture switch): four fingers, a thumb and the palm
  // the answer reader (D214): earlier / newer answer, copy
  // the command deck (D253)
  target: ["M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16z", "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z", "M12 2v3M12 19v3M2 12h3M19 12h3"],
  eye: ["M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z", "M12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z"],
  search: ["M11 5a6 6 0 1 0 0 12 6 6 0 0 0 0-12z", "M20 20l-4.5-4.5"],
  menu: ["M4 7h16", "M4 12h16", "M4 17h16"],
  sliders: ["M4 7h10M18 7h2M4 17h4M12 17h8", "M16 5v4M10 15v4"],
  left: ["M15 6l-6 6 6 6"],
  right: ["M9 6l6 6-6 6"],
  down: ["M6 9l6 6 6-6"], // D275: a dropdown's caret
  copy: ["M9 9h10v10H9z", "M5 15V5h10"],
  folder: ["M4 6.5h6l2 2h8V18H4z"],
  hand: ["M8 12V6.5a1.5 1.5 0 0 1 3 0V11", "M11 10.5V5a1.5 1.5 0 0 1 3 0v6", "M14 10.5V6.5a1.5 1.5 0 0 1 3 0V14",
    "M8 12.5V10a1.5 1.5 0 0 0-3 0v4.5a6.5 6.5 0 0 0 6.5 6.5h.5a5 5 0 0 0 5-5v-2"],
};
</script>

<template>
  <svg :width="size" :height="size" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
       stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path v-for="(d, i) in PATHS[name] || []" :key="i" :d="d" />
  </svg>
</template>
