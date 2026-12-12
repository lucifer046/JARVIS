<!-- The website's frame (D284): the top bar, the page the router shows, and the footer. The bar lights the page you
     are on (a document lights Docs); on phones and tablets the pages fold into a menu.
     Each page, once drawn, gets the deck's motion (motion.js pageMotion). -->
<script setup>
import { nextTick, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { pageMotion } from "./motion.js";

const GH = "https://github.com/lucifer046/JARVIS";
// the developer, credited on every page (D287: the owner's own choice, an exception to D243 for these three links)
const DEV = [
  ["GitHub", "@lucifer046", "https://github.com/lucifer046"],
  ["LinkedIn", "Connect", "https://www.linkedin.com/in/divya-prakash-5b564b273/"],
  ["Instagram", "@divy.prakash9521", "https://www.instagram.com/divy.prakash9521/"],
];
const base = import.meta.env.BASE_URL;  // "/JARVIS/": files in public/ are served under it
const PAGES = [["/features", "Features"], ["/install", "Install"], ["/download", "Download"], ["/use", "Use"],
               ["/help", "Help"], ["/docs", "Docs"]];

const route = useRoute();
const router = useRouter();
const open = ref(false);   // the menu on narrow screens
const main = ref(null);
let stopMotion = () => {};

/** The page you are on, or the one it belongs to (/docs/user-manual is under Docs). */
const here = (to) => route.path === to || route.path.startsWith(`${to}/`);

/** Dress the panels of the page just drawn. */
async function dress() {
  stopMotion();
  await nextTick();
  if (main.value) stopMotion = pageMotion(main.value);
}

// 1. the first page, once the router has drawn it; then each new page closes the menu and is dressed
onMounted(() => {
  router.isReady().then(dress);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") open.value = false; });  // 2. Escape closes the menu
});
watch(() => route.path, () => {
  open.value = false;
  dress();
});
</script>

<template>
  <a class="skip" href="#main">Skip to the content</a>

  <!-- ---------- top bar ---------- -->
  <header class="bar" :class="{ open }">
    <div class="bar-in">
      <RouterLink class="brand" to="/" aria-label="Jarvis, the home page">
        <img :src="`${base}img/favicon.svg`" alt="" width="30" height="30">
        <span>JARVIS</span>
      </RouterLink>
      <nav class="nav" id="sections" aria-label="Pages">
        <RouterLink v-for="[to, name] in PAGES" :key="to" :to="to" :class="{ here: here(to) }">{{ name }}</RouterLink>
        <a class="in-menu" :href="GH">GitHub</a>
      </nav>
      <a class="btn small" :href="GH">GitHub</a>
      <button class="btn small menu" type="button" :aria-expanded="String(open)" aria-controls="sections"
              @click="open = !open">Menu</button>
    </div>
  </header>

  <main id="main" ref="main" :class="{ reader: route.meta.reader }">
    <RouterView />
  </main>

  <!-- ---------- who built it (D287) ---------- -->
  <section class="credit" aria-label="Who built Jarvis">
    <div class="credit-in">
      <img class="credit-photo" :src="`${base}img/developer.jpg`" width="96" height="96" alt="The developer"
           loading="lazy" decoding="async">
      <div class="credit-who">
        <p class="eyebrow">Built by</p>
        <p class="credit-name">Divya Prakash</p>
        <p class="credit-line">Jarvis is made by one developer, in the open. Say hello, or follow along.</p>
      </div>
      <nav class="credit-links" aria-label="The developer elsewhere">
        <a v-for="[name, handle, href] in DEV" :key="name" class="credit-link" :href="href" rel="me noopener">
          <span class="credit-site">{{ name }}</span><span class="credit-handle">{{ handle }}</span>
        </a>
      </nav>
    </div>
  </section>

  <!-- ---------- footer ---------- -->
  <footer class="foot">
    <div class="foot-cols">
      <div><h4>Documentation</h4>
        <RouterLink to="/docs/readme">README and setup guide</RouterLink>
        <RouterLink to="/docs/features">Features</RouterLink>
        <RouterLink to="/docs/user-manual">User manual</RouterLink></div>
      <div><h4>Project</h4>
        <a :href="GH">Source on GitHub</a>
        <a :href="`${GH}/releases`">Releases</a>
        <RouterLink to="/docs/changelog">Changelog</RouterLink></div>
      <div><h4>Community</h4>
        <RouterLink to="/docs/contributing">Contributing</RouterLink>
        <RouterLink to="/docs/code-of-conduct">Code of conduct</RouterLink>
        <RouterLink to="/docs/security">Security</RouterLink></div>
    </div>
    <p class="fine">Runs on Arch Linux (Omarchy, Hyprland) and macOS 13 or newer (beta).</p>
    <p class="fine">Jarvis is dual licensed under the <RouterLink to="/docs/license-mit">MIT License</RouterLink>
      or the <RouterLink to="/docs/license-gpl">GNU GPL v3.0</RouterLink>, whichever you choose.
      Fonts: Saira, Chakra Petch and JetBrains Mono, under the
      <a :href="`${base}fonts/LICENSE-fonts.txt`">SIL Open Font License</a>.</p>
  </footer>
</template>
