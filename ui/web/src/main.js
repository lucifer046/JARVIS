// Jarvis web UI start: theme + light/dark look, the app, then connect to the daemon.
import { createApp } from "vue";
import "./theme.css";
import "./skins.css"; // the character themes (D123), after the base tokens
import App from "./App.vue";
import { start, startTheme } from "./jarvis.js";

startTheme(); // before mount, so the first paint already has the right look
createApp(App).mount("#app");
start();
