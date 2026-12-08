"use strict";
// Static demo only (GitHub Pages build, see scripts/build_pages.py). Answers the SPA's api/* calls inside the
// browser: closet and wear log in localStorage, outfit rules from demo_rules.js, try-ons from a pre-computed
// manifest. Nothing here talks to Clothsy and no photo or garment image is ever sent anywhere.
(function () {
  const R = window.WWYO_RULES;
  const KEY = "wwyo-demo-v1";
  const AI_LABEL = "AI-generated try-on (Clothsy AI). Not a photograph.";
  const MOCK_LABEL = "MOCK preview: not a real try-on";
  const realFetch = window.fetch.bind(window);
  let state = null, manifest = { entries: [] }, seed = null;

  const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
  const nowIso = () => new Date().toISOString().slice(0, 19);
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { throw new HttpError(507, "Browser storage is full. Remove a piece or use Reset demo.", "storage_full"); } };
  class HttpError extends Error { constructor(status, msg, code) { super(msg); this.status = status; this.code = code; } }
  const bad = (msg) => new HttpError(400, msg, "bad_request");

  function freshState() {
    return { v: 1, next_id: seed.items.length + 1, person: null, wears: [],
      items: seed.items.map((s) => ({ ...s, owned: true, created: nowIso() })) };
  }
  const ready = (async () => {
    [seed, manifest] = await Promise.all([
      realFetch("demo/seed.json").then((r) => r.json()),
      realFetch("demo/tryons/manifest.json").then((r) => r.json()),
    ]);
    try { state = JSON.parse(localStorage.getItem(KEY) || "null"); } catch (e) { state = null; }
    if (!state || state.v !== 1) { state = freshState(); save(); }
  })();

  function view(it) { // same shape as app/db.py items()
    const ws = state.wears.filter((w) => w.item_id === it.id).map((w) => w.day);
    const wears = ws.length, last = ws.length ? ws.reduce((a, b) => (b > a ? b : a)) : null;
    const { garment_sha256, ...rest } = it;
    return { ...rest, owned: it.owned ? 1 : 0, wears, last_worn: last, cost_per_wear: R.costPerWear(it.price, wears) };
  }
  const items = (owned = true) => state.items.filter((i) => !!i.owned === owned).sort((a, b) => a.id - b.id).map(view);
  const item = (id) => { const i = state.items.find((x) => x.id === id); return i ? view(i) : null; };

  // ---- images: decode, hash, colour, downscale (all local)
  function decodeImage(s) {
    if (!s) throw bad("image required");
    const m = /^data:image\/(png|jpeg|jpg);base64,(.*)$/s.exec(s);
    if (!m) throw bad("image must be a PNG or JPEG data URL");
    const bin = atob(m[2]); const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    if (bytes.length > 4 * 1024 * 1024) throw bad("image must be 4 MB or smaller");
    return { bytes, dataUrl: s };
  }
  async function sha256(bytes) {
    const h = await crypto.subtle.digest("SHA-256", bytes);
    return [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, "0")).join("");
  }
  const loadImg = (src) => new Promise((ok, no) => { const im = new Image(); im.onload = () => ok(im); im.onerror = () => no(bad("could not read that image")); im.src = src; });
  function canvasOf(im, max) {
    const s = Math.min(1, max / Math.max(im.width, im.height));
    const c = document.createElement("canvas");
    c.width = Math.max(1, Math.round(im.width * s)); c.height = Math.max(1, Math.round(im.height * s));
    const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height); g.drawImage(im, 0, 0, c.width, c.height);
    return c;
  }
  async function processGarment(dataUrl, bytes) {
    const im = await loadImg(dataUrl);
    const small = canvasOf(im, 64), d = small.getContext("2d").getImageData(0, 0, small.width, small.height).data;
    const px = [];
    for (let i = 0; i < d.length; i += 4) px.push([d[i], d[i + 1], d[i + 2]]);
    return { color: R.dominantFromPixels(px), image_url: canvasOf(im, 384).toDataURL("image/jpeg", 0.85), garment_sha256: await sha256(bytes) };
  }
  async function addItem(title, category, img, tags = [], price = null, owned = true) {
    if (!R.CATEGORIES.includes(category)) throw bad(`category must be one of ${R.CATEGORIES.join(", ")}`);
    if (!String(title || "").trim()) throw bad("title required");
    const g = await processGarment(img.dataUrl, img.bytes);
    const id = state.next_id++;
    state.items.push({ id, title: title.trim().slice(0, 80), category, color: g.color, tags, price, image: `local-${id}`,
      image_url: g.image_url, garment_sha256: g.garment_sha256, owned, created: nowIso() });
    save();
    return item(id);
  }
  const num = (v) => { const n = Number(v); if (!Number.isFinite(n)) throw bad(`could not convert string to float: '${v}'`); return n; };

  // ---- routes (mirror app/server.py)
  async function route(method, path, q, b) {
    if (method === "GET" && path === "status")
      return [200, { mock: !manifest.entries.some((e) => !e.mock), demo: true, has_person: !!state.person,
        real_spent: 0, max_real: 0, ai_label: AI_LABEL, credits: null }];
    if (method === "GET" && path === "items") return [200, { items: items((q.get("owned") ?? "1") === "1") }];
    if (method === "POST" && path === "items") {
      const price = b.price !== undefined && b.price !== null && b.price !== "" ? num(b.price) : null;
      const tags = (b.tags || []).map((t) => String(t).trim().toLowerCase()).filter(Boolean).slice(0, 6);
      return [201, { item: await addItem(b.title || "", b.category || "", decodeImage(b.image || ""), tags, price) }];
    }
    const m = /^items\/(\d+)(\/wear|\/own)?$/.exec(path);
    if (m) {
      const id = Number(m[1]), it = state.items.find((x) => x.id === id);
      if (!it) return [404, { error: "no such item", code: "not_found" }];
      if (method === "DELETE" && !m[2]) {
        state.items = state.items.filter((x) => x.id !== id); state.wears = state.wears.filter((w) => w.item_id !== id); save();
        return [200, { ok: true }];
      }
      if (method === "POST" && m[2] === "/wear") { state.wears.push({ item_id: id, day: b.day || today() }); save(); return [200, { item: item(id) }]; }
      if (method === "POST" && m[2] === "/own") { it.owned = true; save(); return [200, { item: item(id) }]; }
    }
    if (method === "GET" && path === "outfits")
      return [200, { outfits: R.suggest(items(true), q.get("weather") || "mild", q.get("occasion") || null, 6, today()) }];
    if (method === "POST" && path === "complete") {
      const cand = await addItem(b.title || "", b.category || "", decodeImage(b.image || ""), [], b.price ? num(b.price) : null, false);
      return [200, { candidate: cand, ...R.completeTheLook(cand, items(true), b.weather || "mild", today()) }];
    }
    if (method === "POST" && path === "person") {
      if (b.consent !== true)
        return [400, { error: "Tick the consent box first: you are an adult and agree to photo processing.", code: "consent_required" }];
      // Only a SHA-256 fingerprint is kept (to look up pre-computed results). The photo itself is not stored or sent.
      state.person = { kind: "upload", sha256: await sha256(decodeImage(b.image || "").bytes) }; save();
      return [200, { ok: true }];
    }
    if (method === "POST" && path === "person/mannequin") { state.person = { kind: "mannequin", sha256: seed.mannequin.sha256 }; save(); return [200, { ok: true }]; }
    if (method === "POST" && path === "tryon") {
      if (b.consent !== true) return [400, { error: "Consent is required before any try-on.", code: "consent_required" }];
      if (!state.person) return [400, { error: "Add your photo first.", code: "no_person" }];
      const it = state.items.find((x) => x.id === Number(b.item_id || 0));
      if (!it) return [404, { error: "no such item", code: "not_found" }];
      const title = it.title.trim().toLowerCase();
      const pair = manifest.entries.filter((e) => e.person_sha256 === state.person.sha256 && e.garment_sha256 === it.garment_sha256);
      const e = pair.find((x) => x.title.trim().toLowerCase() === title) || pair[0];
      if (!e) return [404, { error: "No pre-computed try-on for this photo and garment in the static demo. Use the drawn mannequin with a demo garment or sample product, or run the server version for live try-ons.", code: "not_precomputed" }];
      return [200, { key: e.key, cached: true, precomputed: true, mock: e.mock, ms: 0, item_id: it.id,
        url: "demo/tryons/" + e.file, label: e.mock ? MOCK_LABEL : AI_LABEL }];
    }
    return [404, { error: "not found", code: "not_found" }];
  }

  window.fetch = async function (input, opts = {}) {
    const url = new URL(typeof input === "string" ? input : input.url, location.href);
    const m = url.origin === location.origin && /\/api\/(.+)$/.exec(url.pathname);
    if (!m) return realFetch(input, opts);
    await ready;
    let status, obj;
    try {
      const body = opts.body ? JSON.parse(opts.body) : {};
      [status, obj] = await route((opts.method || "GET").toUpperCase(), m[1], url.searchParams, body);
    } catch (e) {
      status = e instanceof HttpError ? e.status : 400;
      obj = { error: e.message, code: e.code || "bad_request" };
    }
    return new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json" } });
  };

  document.addEventListener("click", (e) => {
    if (e.target.id === "demo-reset" && confirm("Reset the demo closet and wear log in this browser?")) {
      localStorage.removeItem(KEY); location.reload();
    }
  });
})();
