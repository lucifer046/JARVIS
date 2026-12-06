<!-- AreaChart: smooth lines over a soft area fill, with a hover read-out, the unit on the top gridline and a few
     of the labels (times) along the bottom. F162: no drawing-in animation any more.
     series = [{ name, color, values: [numbers], fill: true|false }], labels = [x labels], unit = " ms". -->
<script setup>
import { computed, onMounted, onUnmounted, ref } from "vue";

const props = defineProps({
  series: { type: Array, default: () => [] },
  labels: { type: Array, default: () => [] },
  unit: { type: String, default: "" },
  height: { type: Number, default: 220 },
});
const PAD = { l: 38, r: 10, t: 22, b: 24 }; // t: room for the unit above the top gridline
// The drawing is as wide as its box in real pixels (measured), so lines, dots and labels are never
// stretched. Before the first measure it uses 600, the old fixed width.
const box = ref(null);
const W = ref(600);
let watcher = null;
onMounted(() => {
  watcher = new ResizeObserver(([entry]) => { if (entry.contentRect.width) W.value = Math.round(entry.contentRect.width); });
  watcher.observe(box.value);
});
onUnmounted(() => watcher?.disconnect());
// SVG ids must be unique on the page and contain no spaces ("first words" broke the fill: it went black)
const uid = `chart${Math.random().toString(36).slice(2, 8)}`;
const hover = ref(-1);

const count = computed(() => Math.max(1, ...props.series.map((s) => s.values.length)));
const top = computed(() => {
  // A round number just above the biggest value, so gridlines read nicely (0, 250, 500 …).
  const max = Math.max(1, ...props.series.flatMap((s) => s.values.filter((v) => v != null)));
  const step = Math.pow(10, Math.floor(Math.log10(max)));
  return Math.ceil(max / step) * step;
});
const x = (i) => PAD.l + (count.value <= 1 ? 0 : (i * (W.value - PAD.l - PAD.r)) / (count.value - 1));
const y = (v) => PAD.t + (1 - v / top.value) * (props.height - PAD.t - PAD.b);

function smooth(points) {
  // Catmull-Rom -> cubic Bézier: a calm curve through every point (the "fluid" look of the reference).
  if (points.length < 2) return points.length ? `M${points[0][0]},${points[0][1]}` : "";
  let d = `M${points[0][0]},${points[0][1]}`;
  for (let i = 0; i < points.length - 1; i++) {
    const [p0, p1, p2, p3] = [points[i - 1] || points[i], points[i], points[i + 1], points[i + 2] || points[i + 1]];
    // keep control points between the two ends' heights, so the curve never dips past a value (no overshoot)
    const lo = Math.min(p1[1], p2[1]), hi = Math.max(p1[1], p2[1]);
    const clamp = (v) => Math.min(hi, Math.max(lo, v));
    const c1 = [p1[0] + (p2[0] - p0[0]) / 6, clamp(p1[1] + (p2[1] - p0[1]) / 6)];
    const c2 = [p2[0] - (p3[0] - p1[0]) / 6, clamp(p2[1] - (p3[1] - p1[1]) / 6)];
    d += ` C${c1[0]},${c1[1]} ${c2[0]},${c2[1]} ${p2[0]},${p2[1]}`;
  }
  return d;
}
const paths = computed(() => props.series.map((s, i) => {
  const pts = s.values.map((v, i) => [x(i), y(v ?? 0)]);
  const line = smooth(pts);
  const base = props.height - PAD.b;
  const area = pts.length ? `${line} L${pts[pts.length - 1][0]},${base} L${pts[0][0]},${base} Z` : "";
  return { ...s, line, area, fillId: `${uid}-${i}` };
}));
const grid = computed(() => [0, 0.25, 0.5, 0.75, 1].map((f) => ({ v: Math.round(top.value * f), y: y(top.value * f) })));
// F162: up to 5 labels along the bottom (first, last and evenly between), so you can tell when each point was
const ticks = computed(() => {
  const n = props.labels.length;
  if (!n) return [];
  const at = n <= 5 ? [...Array(n).keys()] : [0, 1, 2, 3, 4].map((k) => Math.round((k * (n - 1)) / 4));
  return at.map((i) => ({ i, text: props.labels[i], anchor: i === 0 ? "start" : i === n - 1 ? "end" : "middle" }));
});

// the tooltip follows the cursor but stays inside the card at both ends
const tipLeft = computed(() => Math.min(Math.max(x(hover.value), 80), W.value - 80));

function move(event) {
  // Which point is under the mouse (nearest x)?
  const px = event.clientX - event.currentTarget.getBoundingClientRect().left; // 1 unit = 1 px now
  hover.value = Math.max(0, Math.min(count.value - 1, Math.round(((px - PAD.l) / (W.value - PAD.l - PAD.r)) * (count.value - 1))));
}
</script>

<template>
  <div class="chart" ref="box">
    <svg :viewBox="`0 0 ${W} ${height}`" :style="{ height: height + 'px' }"
         @mousemove="move" @mouseleave="hover = -1" role="img" :aria-label="series.map((s) => s.name).join(', ')">
      <defs>
        <linearGradient v-for="s in paths" :key="s.fillId" :id="s.fillId" x1="0" x2="0" y1="0" y2="1">
          <!-- colours as style, not attributes: only style understands theme tokens like var(--coral) -->
          <stop offset="0%" :style="{ stopColor: s.color, stopOpacity: 0.32 }" />
          <stop offset="100%" :style="{ stopColor: s.color, stopOpacity: 0.02 }" />
        </linearGradient>
      </defs>
      <g class="grid">
        <line v-for="g in grid" :key="g.v" :x1="PAD.l" :x2="W - PAD.r" :y1="g.y" :y2="g.y" />
        <text v-for="g in grid" :key="'t' + g.v" :x="PAD.l - 6" :y="g.y + 4" text-anchor="end">{{ g.v }}</text>
        <text v-if="unit" :x="PAD.l - 6" :y="PAD.t - 10" text-anchor="end" class="unit">{{ unit.trim() }}</text>
        <text v-for="t in ticks" :key="'x' + t.i" :x="x(t.i)" :y="height - 6" :text-anchor="t.anchor">{{ t.text }}</text>
      </g>
      <g>
        <path v-for="s in paths.filter((p) => p.fill)" :key="'a' + s.name" class="area" :d="s.area" :fill="`url(#${s.fillId})`" />
        <path v-for="s in paths" :key="'l' + s.name" class="line" :d="s.line" :style="{ stroke: s.color }" />
      </g>
      <g v-if="hover >= 0">
        <line class="cursor" :x1="x(hover)" :x2="x(hover)" :y1="PAD.t" :y2="height - PAD.b" />
        <circle v-for="s in series" :key="'c' + s.name" :cx="x(hover)" :cy="y(s.values[hover] ?? 0)" r="4.5"
                :style="{ fill: s.color }" class="dot" />
      </g>
    </svg>
    <div class="tip card" v-if="hover >= 0" :style="{ left: `${tipLeft}px` }">
      <div class="faint">{{ labels[hover] }}</div>
      <div v-for="s in series" :key="s.name"><i :style="{ background: s.color }"></i>{{ s.name }}
        <b>{{ s.values[hover] ?? "–" }}{{ unit }}</b></div>
    </div>
  </div>
</template>

<style scoped>
.chart { position: relative; }
svg { width: 100%; display: block; overflow: visible; }
.grid line { stroke: var(--line); }
.grid text { font-size: 11px; fill: var(--ink-3); }
.grid .unit { font-weight: 600; }
.line { fill: none; stroke-width: 2.6; stroke-linecap: round; vector-effect: non-scaling-stroke; }
.cursor { stroke: var(--ink-3); stroke-dasharray: 3 3; }
.dot { stroke: var(--card-a); stroke-width: 2; }
.tip { position: absolute; top: 6px; transform: translateX(-50%); padding: 8px 12px; font-size: 12px;
       pointer-events: none; white-space: nowrap; display: grid; gap: 3px; }
.tip i { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; }
.tip b { margin-left: 8px; font-variant-numeric: tabular-nums; }
</style>
