// Jarvis web UI start: theme + light/dark look, the app, then connect to the daemon.
import { createApp } from "vue";
import "./theme.css";
import "./skins.css"; // the character themes (D123), after the base tokens
import App from "./App.vue";
import { addNames, start, startTheme } from "./jarvis.js";

startTheme(); // before mount, so the first paint already has the right look
const app = createApp(App);
addNames(app); // v1.42: {{ $name }} and $n() in every template
app.mount("#app");
start();
