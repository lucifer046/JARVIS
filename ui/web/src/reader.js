// Jarvis answer reader start (D214): the same theme and connection as the web UI, then the Reader page.
// It shares jarvis.js (login, the live connection, the look), so it follows your character and light/dark too.
import { createApp } from "vue";
import "katex/dist/katex.min.css"; // KaTeX's own styles and fonts, bundled (nothing loads from outside)
import "./theme.css";
import "./skins.css";
import Reader from "./Reader.vue";
import { addNames, start, startTheme } from "./jarvis.js";

startTheme(); // before mount, so the first paint already has the right look
const app = createApp(Reader);
addNames(app); // v1.42: the assistant's own name in the reader too
app.mount("#app");
start();
