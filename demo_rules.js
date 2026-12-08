"use strict";
// Browser/Node port of app/colors.py (naming, harmony, k-means) and app/outfits.py (outfit rules).
// Used only by the static GitHub Pages demo. tests/test_parity.py checks it gives the same answers as the Python.
(function (root) {
  const NAMED = {
    black: [20, 20, 20], white: [245, 245, 245], grey: [128, 128, 128],
    navy: [25, 35, 80], blue: [50, 100, 200], "light blue": [150, 190, 230],
    red: [190, 30, 40], burgundy: [110, 25, 45], pink: [230, 150, 170],
    orange: [230, 120, 40], yellow: [235, 200, 50], mustard: [200, 160, 40],
    green: [50, 140, 70], olive: [110, 115, 50], teal: [30, 130, 130],
    purple: [110, 60, 150], brown: [110, 70, 40], tan: [200, 165, 120],
    beige: [225, 210, 180], cream: [240, 230, 205],
  };
  const NEUTRALS = new Set(["black", "white", "grey", "navy", "beige", "cream", "tan", "brown"]);
  const CATEGORIES = ["top", "bottom", "outer", "dress", "shoes"];
  const MIN_HARMONY = 0.5, RECENT_DAYS = 3;

  // Python round(x, nd): exact decimal value of the double, ties to even.
  function pyRound(x, nd) {
    const exact = Math.abs(x).toFixed(100);
    const [ip, fp] = exact.split(".");
    const tail = fp.slice(nd);
    if (tail[0] === "5" && /^0*$/.test(tail.slice(1))) {
      const digits = BigInt(ip + fp.slice(0, nd));
      const n = digits % 2n === 0n ? digits : digits + 1n;
      const v = Number(n) / 10 ** nd;
      return x < 0 ? -v : v;
    }
    return Number(x.toFixed(nd));
  }
  const pyMod = (a, b) => { const m = a % b; return m !== 0 && (m < 0) !== (b < 0) ? m + b : m; };

  function nearestName(rgb) {
    let best = null, bd = Infinity;
    for (const [n, c] of Object.entries(NAMED)) {
      const d = (c[0] - rgb[0]) ** 2 + (c[1] - rgb[1]) ** 2 + (c[2] - rgb[2]) ** 2;
      if (d < bd) { bd = d; best = n; }
    }
    return best;
  }
  function describe(rgb) {
    const name = nearestName(rgb);
    return { hex: "#" + rgb.map((v) => v.toString(16).padStart(2, "0")).join(""), rgb: [...rgb], name,
      family: NEUTRALS.has(name) ? "neutral" : "colour" };
  }
  function hue(rgb) { // colorsys.rgb_to_hls hue, in degrees
    const [r, g, b] = rgb.map((c) => c / 255);
    const maxc = Math.max(r, g, b), minc = Math.min(r, g, b);
    if (minc === maxc) return 0;
    const rangec = maxc - minc;
    const rc = (maxc - r) / rangec, gc = (maxc - g) / rangec, bc = (maxc - b) / rangec;
    let h;
    if (r === maxc) h = bc - gc; else if (g === maxc) h = 2.0 + rc - bc; else h = 4.0 + gc - rc;
    return pyMod(h / 6.0, 1.0) * 360;
  }
  function harmony(a, b) {
    if (a.family === "neutral" || b.family === "neutral") return [1.0, `${a.name} + ${b.name}: a neutral goes with anything`];
    let d = pyMod(Math.abs(hue(a.rgb) - hue(b.rgb)), 360);
    d = Math.min(d, 360 - d);
    if (d < 30) return [0.85, `${a.name} + ${b.name}: tonal (similar hues)`];
    if (d >= 150 && d <= 210) return [0.8, `${a.name} + ${b.name}: complementary`];
    if (d >= 100 && d < 150) return [0.6, `${a.name} + ${b.name}: split contrast`];
    return [0.25, `${a.name} + ${b.name}: hues compete`];
  }

  // Same k-means idea as app/colors.py; the seeded start differs (no Python Mersenne Twister here).
  function mulberry32(a) { return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
  function kmeans(pixels, k = 3, iters = 10, seed = 0) {
    if (!pixels.length) return [];
    const rnd = mulberry32(seed);
    const seen = new Map();
    for (const p of pixels) { const key = p.join(","); if (!seen.has(key)) seen.set(key, p); }
    const uniq = [...seen.values()];
    k = Math.max(1, Math.min(k, uniq.length));
    const pool = uniq.slice();
    let cents = [];
    for (let j = 0; j < k; j++) { const i = Math.floor(rnd() * pool.length); cents.push(pool.splice(i, 1)[0].map(Number)); }
    const assign = new Array(pixels.length).fill(0);
    for (let it = 0; it < iters; it++) {
      pixels.forEach((p, i) => {
        let bj = 0, bd = Infinity;
        for (let j = 0; j < k; j++) { const c = cents[j]; const d = (p[0] - c[0]) ** 2 + (p[1] - c[1]) ** 2 + (p[2] - c[2]) ** 2; if (d < bd) { bd = d; bj = j; } }
        assign[i] = bj;
      });
      const sums = Array.from({ length: k }, () => [0, 0, 0, 0]);
      pixels.forEach((p, i) => { const s = sums[assign[i]]; s[0] += p[0]; s[1] += p[1]; s[2] += p[2]; s[3] += 1; });
      const next = sums.map((s, j) => (s[3] ? [s[0] / s[3], s[1] / s[3], s[2] / s[3]] : cents[j]));
      if (next.every((c, j) => c.every((v, x) => v === cents[j][x]))) break;
      cents = next;
    }
    const counts = new Array(k).fill(0);
    assign.forEach((a) => counts[a]++);
    const out = [];
    for (let j = 0; j < k; j++) if (counts[j]) out.push([cents[j].map((v) => pyRound(v, 0)), counts[j] / pixels.length]);
    return out.sort((a, b) => b[1] - a[1]);
  }
  const isBackground = (p) => Math.min(...p) > 235 && Math.max(...p) - Math.min(...p) < 12;
  function dominantFromPixels(px, k = 3) {
    const fg = px.filter((p) => !isBackground(p));
    return describe(kmeans(fg.length ? fg : px, k)[0][0]);
  }

  // ---- outfits (app/outfits.py)
  function product(...lists) { return lists.reduce((acc, l) => acc.flatMap((a) => l.map((x) => [...a, x])), [[]]); }
  function daysSince(lastWorn, today) {
    if (!lastWorn) return null;
    const ms = (s) => { const [y, m, d] = s.slice(0, 10).split("-").map(Number); return Date.UTC(y, m - 1, d); };
    return Math.round((ms(today) - ms(lastWorn)) / 86400000);
  }
  function candidateSets(items, weather = "mild") {
    const by = Object.fromEntries(CATEGORIES.map((c) => [c, items.filter((i) => i.category === c)]));
    const shoes = by.shoes.length ? by.shoes : [null];
    let outers = weather === "cold" ? by.outer : [null];
    if (weather === "cold" && !outers.length) outers = [null];
    const bases = product(by.top, by.bottom).concat(by.dress.map((d) => [d]));
    return product(bases, shoes, outers).map(([base, s, o]) => base.concat([s, o].filter((x) => x !== null)));
  }
  function combinations2(a) { const out = []; for (let i = 0; i < a.length; i++) for (let j = i + 1; j < a.length; j++) out.push([a[i], a[j]]); return out; }
  function scoreOutfit(look, weather = "mild", occasion = null, today) {
    const reasons = [], penalties = [];
    const cats = new Set(look.map((i) => i.category));
    const complete = (cats.has("dress") || (cats.has("top") && cats.has("bottom"))) && cats.has("shoes");
    if (weather === "cold" && !cats.has("outer")) penalties.push("cold day but no outer layer owned");
    if (!complete) penalties.push("missing " + (!cats.has("shoes") ? "shoes" : "a top or bottom"));
    const pairScores = [];
    for (const [a, b] of combinations2(look)) {
      const [s, why] = harmony(a.color, b.color);
      pairScores.push(s);
      if (s < MIN_HARMONY) penalties.push(why);
    }
    const colour = pairScores.length ? Math.min(...pairScores) : 1.0;
    if (colour >= MIN_HARMONY) {
      const loud = look.filter((i) => i.color.family === "colour").map((i) => i.color.name);
      reasons.push("colours work: " + (loud.length ? loud.join(", ") + " on neutrals" : "all neutrals"));
    }
    let fresh = 1.0;
    for (const i of look) {
      const d = daysSince(i.last_worn, today);
      if (d !== null && d < RECENT_DAYS) { fresh -= 0.3; penalties.push(`${i.title} worn ${d} day(s) ago`); }
    }
    let occ = 1.0;
    if (occasion) {
      const tagged = look.filter((i) => (i.tags || []).includes(occasion));
      occ = 0.5 + 0.5 * tagged.length / look.length;
      if (tagged.length) reasons.push(`${tagged.length}/${look.length} pieces tagged '${occasion}'`);
    }
    const score = pyRound((0.5 * colour + 0.3 * Math.max(fresh, 0) + 0.2 * occ) * (complete ? 1 : 0.4), 3);
    return { items: look.map((i) => i.id), score, complete, reasons, warnings: penalties };
  }
  const cmpIds = (a, b) => { for (let i = 0; i < Math.min(a.length, b.length); i++) if (a[i] !== b[i]) return a[i] - b[i]; return a.length - b.length; };
  function suggest(items, weather = "mild", occasion = null, limit = 6, today) {
    const looks = candidateSets(items, weather).map((l) => scoreOutfit(l, weather, occasion, today));
    looks.sort((a, b) => b.score - a.score || cmpIds(a.items, b.items));
    return looks.slice(0, limit);
  }
  function completeTheLook(candidate, items, weather = "mild", today) {
    const pool = items.filter((i) => i.id !== candidate.id).concat([candidate]);
    const good = [], partners = new Map();
    for (const look of candidateSets(pool, weather)) {
      if (!look.includes(candidate)) continue;
      const o = scoreOutfit(look, weather, null, today);
      if (o.complete && !o.warnings.some((w) => w.includes("compete"))) {
        good.push(o);
        for (const i of look) if (i !== candidate) partners.set(i.id, i);
      }
    }
    good.sort((a, b) => b.score - a.score);
    const n = partners.size;
    let note;
    if (!good.length) {
      const same = items.filter((i) => i.category === candidate.category);
      note = "Return risk: this piece completes no outfit with what you own"
        + (same.length ? ` (you already own ${same.length} ${candidate.category} piece(s)).` : ".");
    } else if (good.length <= 1) note = "Low versatility: only one outfit uses it. Think twice before buying.";
    else note = null;
    return { outfits: good.length, goes_with: n, partner_ids: [...partners.keys()].sort((a, b) => a - b),
      top: good.slice(0, 3), return_risk: note,
      headline: `Goes with ${n} thing${n !== 1 ? "s" : ""} you own (${good.length} outfit${good.length !== 1 ? "s" : ""})` };
  }
  function costPerWear(price, wears) { return price && wears ? pyRound(price / wears, 2) : price; }

  const api = { NAMED, CATEGORIES, pyRound, describe, nearestName, hue, harmony, kmeans, dominantFromPixels,
    candidateSets, scoreOutfit, suggest, completeTheLook, costPerWear };
  root.WWYO_RULES = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof globalThis !== "undefined" ? globalThis : window);
