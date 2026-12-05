// LaTeX formulas -> SVG pictures, for the Quickshell answer reader (D229, jarvis/ipc/reader_qt.py).
//   echo '[{"tex": "x^2", "display": false}]' | node ui/web/tools/tex2svg.mjs
//   -> [{"svg": "<svg …>…</svg>"}]   or   [{"error": "Undefined control sequence \\foo"}] for a formula MathJax refuses
// Reads one JSON list on stdin and writes one JSON list on stdout, in the same order: Jarvis starts it once per
// answer with all the formulas it hasn't made before. MathJax (mathjax-full, bundled in ui/web/node_modules, nothing
// loads from outside) is used because it is the one library that turns any LaTeX into SVG; KaTeX makes HTML only.
// Each SVG stands alone (no shared glyph cache) and uses currentColor, which Jarvis replaces with the reader's ink.
import { createRequire } from "node:module";

// mathjax-full is CommonJS: load it with require, resolved from this file (ui/web/node_modules)
const require = createRequire(import.meta.url);
const { mathjax } = require("mathjax-full/js/mathjax.js");
const { TeX } = require("mathjax-full/js/input/tex.js");
const { SVG } = require("mathjax-full/js/output/svg.js");
const { liteAdaptor } = require("mathjax-full/js/adaptors/liteAdaptor.js");
const { RegisterHTMLHandler } = require("mathjax-full/js/handlers/html.js");
const { AllPackages } = require("mathjax-full/js/input/tex/AllPackages.js");

// 1. one MathJax document for all the formulas; a TeX error throws, so a bad formula is reported, not drawn red
const adaptor = liteAdaptor();
RegisterHTMLHandler(adaptor);
const tex = new TeX({ packages: AllPackages, formatError: (_jax, error) => { throw error; } });
const svg = new SVG({ fontCache: "none" });
const page = mathjax.document("", { InputJax: tex, OutputJax: svg });

// 2. read the whole list, 3. draw each formula, 4. answer in the same order
let input = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (chunk) => { input += chunk; });
process.stdin.on("end", () => {
  const out = JSON.parse(input || "[]").map(({ tex: source, display }) => {
    try {
      const node = page.convert(String(source), { display: Boolean(display) });
      return { svg: adaptor.innerHTML(node) };
    } catch (error) {
      return { error: String(error?.message || error) };
    }
  });
  process.stdout.write(JSON.stringify(out));
});
