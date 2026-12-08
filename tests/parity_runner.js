// Runs the JS port (static/demo_rules.js) on a JSON fixture from stdin; prints JSON results. Used by tests/test_parity.py.
"use strict";
const R = require("../static/demo_rules.js");
const fx = JSON.parse(require("fs").readFileSync(0, "utf8"));
const withColour = (items) => items.map((i) => ({ ...i, color: R.describe(i.rgb) }));
const out = { suggest: [], complete: [], harmony: [], describe: [], round: [], cpw: [], dominant: [] };
for (const s of fx.suggest) out.suggest.push(R.suggest(withColour(fx.closets[s.closet]), s.weather, s.occasion, s.limit, fx.today));
for (const c of fx.complete) {
  const [cand] = withColour([c.candidate]);
  out.complete.push(R.completeTheLook(cand, withColour(fx.closets[c.closet]), c.weather, fx.today_real));
}
for (const [a, b] of fx.harmony) out.harmony.push(R.harmony(R.describe(a), R.describe(b)));
for (const rgb of fx.describe) out.describe.push(R.describe(rgb));
for (const [x, nd] of fx.round) out.round.push(R.pyRound(x, nd));
for (const [p, w] of fx.cpw) out.cpw.push(R.costPerWear(p, w));
for (const px of fx.pixels) out.dominant.push(R.dominantFromPixels(px));
process.stdout.write(JSON.stringify(out));
