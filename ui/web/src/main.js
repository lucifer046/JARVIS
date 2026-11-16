// Jarvis web UI start: theme + app, then connect to the daemon.
import { createApp } from "vue";
import "./theme.css";
import App from "./App.vue";
import { start } from "./jarvis.js";

createApp(App).mount("#app");
start();
