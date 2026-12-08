"use strict";
// Wear What You Own front-end. Talks only to this app's own /api; the Clothsy key never reaches the browser.
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
let ITEMS = [], STATUS = {};

function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.add("show"); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("show"), 3500); }
async function api(path, opts = {}) {
  const r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts, body: opts.body ? JSON.stringify(opts.body) : undefined });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
const fileToDataURL = (f) => new Promise((ok, no) => {
  if (!f) return no(new Error("Choose an image"));
  if (f.size > 4 * 1024 * 1024) return no(new Error("Image must be 4 MB or smaller"));
  const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = no; r.readAsDataURL(f);
});
// image_url is set by the static demo (static/demo_api.js); the server version uses its /files route.
const img = (it) => it.image_url || `files/uploads/${encodeURIComponent(it.image)}`;
const byId = (id) => ITEMS.find((i) => i.id === id);

// ---- tabs (arrow keys move between tabs)
const tabs = [...document.querySelectorAll('[role="tab"]')];
function select(tab) {
  tabs.forEach((t) => { const on = t === tab; t.setAttribute("aria-selected", on); t.tabIndex = on ? 0 : -1; $("#" + t.getAttribute("aria-controls")).hidden = !on; });
  tab.focus();
  if (tab.id === "t-outfits") loadOutfits().catch((err) => toast(err.message));
}
tabs.forEach((t, i) => {
  t.addEventListener("click", () => select(t));
  t.addEventListener("keydown", (e) => {
    const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (d) { e.preventDefault(); select(tabs[(i + d + tabs.length) % tabs.length]); }
  });
});

async function loadStatus() {
  STATUS = await api("api/status");
  const m = $("#mode");
  m.classList.toggle("mock", STATUS.mock);
  m.textContent = STATUS.mock ? "Mock mode: try-ons are placeholders" : `Live Clothsy AI${STATUS.credits != null ? ` · ${STATUS.credits} credits` : ""}`;
  $("#me-status").innerHTML = STATUS.has_person ? `<span class="good">Photo saved. Ready for try-on.</span>` : "None yet.";
}

// ---- closet
async function loadCloset() {
  ITEMS = (await api("api/items")).items;
  $("#count").textContent = `(${ITEMS.length})`;
  const spent = ITEMS.reduce((s, i) => s + (i.price || 0), 0), wears = ITEMS.reduce((s, i) => s + i.wears, 0);
  $("#cpw-total").textContent = spent ? `$${spent.toFixed(0)} spent · ${wears} wears logged · $${(spent / Math.max(wears, 1)).toFixed(2)} per wear` : "";
  $("#closet").innerHTML = ITEMS.length ? ITEMS.map((i) => `
    <li class="item"><img src="${img(i)}" alt="${esc(i.title)}">
      <div class="body"><span class="t">${esc(i.title)}</span>
      <span class="meta"><span class="swatch" style="background:${esc(i.color.hex)}"></span>${esc(i.color.name)} · ${esc(i.category)}${i.tags.length ? " · " + esc(i.tags.join(", ")) : ""}</span>
      <span class="meta">Worn ${i.wears}x${i.last_worn ? ", last " + esc(i.last_worn) : ""}${i.cost_per_wear != null ? ` · $${i.cost_per_wear} per wear` : ""}</span>
      <div class="actions"><button class="ghost" data-wear="${i.id}" aria-label="Log a wear today for ${esc(i.title)}">Wore today</button>
      <button class="ghost" data-del="${i.id}" aria-label="Remove ${esc(i.title)}">Remove</button></div></div></li>`).join("")
    : `<li class="empty card">Your closet is empty. Add your first piece.</li>`;
}
$("#closet").addEventListener("click", async (e) => {
  const w = e.target.dataset.wear, d = e.target.dataset.del;
  try {
    if (w) { await api(`api/items/${w}/wear`, { method: "POST", body: {} }); toast("Wear logged"); }
    if (d && confirm("Remove this piece from your closet?")) { await api(`api/items/${d}`, { method: "DELETE" }); toast("Removed"); }
    if (w || d) loadCloset();
  } catch (err) { toast(err.message); }
});
$("#add-form").addEventListener("submit", async (e) => {
  e.preventDefault(); const f = e.target;
  try {
    const item = (await api("api/items", { method: "POST", body: {
      title: f.title.value, category: f.category.value, price: f.price.value,
      tags: f.tags.value.split(","), image: await fileToDataURL(f.image.files[0]) } })).item;
    toast(`Added. Detected colour: ${item.color.name}`); f.reset(); loadCloset();
  } catch (err) { toast(err.message); }
});

// ---- outfits
function lookCard(o, i) {
  const pieces = o.items.map(byId).filter(Boolean);
  return `<li class="card look"><div class="row between"><h3>Outfit ${i + 1}</h3><span class="score" aria-label="score">${Math.round(o.score * 100)}</span></div>
    <div class="pieces">${pieces.map((p) => `<img src="${img(p)}" alt="${esc(p.title)}" title="${esc(p.title)}">`).join("")}</div>
    <p class="muted">${pieces.map((p) => esc(p.title)).join(" + ")}</p>
    <ul class="why">${o.reasons.map((r) => `<li>${esc(r)}</li>`).join("")}${o.warnings.map((w) => `<li class="w">${esc(w)}</li>`).join("")}</ul>
    <button class="ghost" data-wearlook="${o.items.join(",")}">Wearing this today</button></li>`;
}
async function loadOutfits() {
  const f = $("#outfit-form"), el = $("#outfits");
  el.innerHTML = `<li><span class="spin"></span> Thinking...</li>`;
  await loadCloset();
  const q = new URLSearchParams({ weather: f.weather.value, occasion: f.occasion.value });
  const { outfits } = await api("api/outfits?" + q);
  el.innerHTML = outfits.length ? outfits.map(lookCard).join("") : `<li class="empty card">Add at least a top, a bottom (or a dress) and shoes.</li>`;
}
$("#outfit-form").addEventListener("submit", (e) => { e.preventDefault(); loadOutfits().catch((err) => toast(err.message)); });
$("#outfits").addEventListener("click", async (e) => {
  const ids = e.target.dataset.wearlook; if (!ids) return;
  for (const id of ids.split(",")) await api(`api/items/${id}/wear`, { method: "POST", body: {} });
  toast("Logged. These pieces rest for a few days in suggestions."); loadOutfits();
});

// ---- complete the look + try-on
function consentBox(id) {
  return `<label class="check"><input type="checkbox" id="${id}"> I am 18 or older and agree to my photo being processed by Clothsy AI for this try-on.</label>`;
}
$("#cand-form").addEventListener("submit", async (e) => {
  e.preventDefault(); const f = e.target, v = $("#verdict");
  v.innerHTML = `<div class="card"><span class="spin"></span> Checking against your closet...</div>`;
  try {
    const r = await api("api/complete", { method: "POST", body: {
      title: f.title.value, category: f.category.value, price: f.price.value, image: await fileToDataURL(f.image.files[0]) } });
    await loadCloset();
    const c = r.candidate;
    // Side-by-side partner: an owned piece of the same category (what it would replace), else its best pairing.
    const partner = ITEMS.find((p) => p.category === c.category) || byId(r.partner_ids[0]);
    v.innerHTML = `<div class="card">
      <div class="row"><img src="${img(c)}" alt="${esc(c.title)}" style="width:96px;border-radius:10px;background:#faf9f7">
      <div><p class="big">${esc(r.headline)}</p><p class="muted"><span class="swatch" style="background:${esc(c.color.hex)}"></span>${esc(c.color.name)} ${esc(c.category)}</p></div></div>
      ${r.return_risk ? `<p class="risk" role="alert">${esc(r.return_risk)}</p>` : `<p class="good">Pairs with: ${r.partner_ids.map(byId).filter(Boolean).map((p) => esc(p.title)).join(", ")}</p>`}
      <h3>Try it on</h3>
      ${STATUS.has_person ? consentBox("tryon-consent") + `<button class="primary" id="go-tryon">Try on side by side</button>` : `<p class="muted">Add your photo in the "My photo" tab to try this on.</p>`}
      <div class="pair" id="pair" aria-live="polite"></div></div>`;
    const go = $("#go-tryon");
    if (go) go.addEventListener("click", () => runPair(c, partner));
  } catch (err) { v.innerHTML = ""; toast(err.message); }
});
async function tryOne(item, slot) {
  slot.innerHTML = `<span class="spin"></span> Generating try-on of ${esc(item.title)}...`;
  let r;
  try { r = await api("api/tryon", { method: "POST", body: { item_id: item.id, consent: $("#tryon-consent").checked } }); }
  catch (err) { slot.innerHTML = `<p class="risk" role="alert">${esc(item.title)}: ${esc(err.message)}</p>`; throw err; }
  slot.innerHTML = `<img src="${r.url}" alt="${esc(r.label)}: ${esc(item.title)}"><figcaption><strong>${esc(item.title)}</strong>
    ${r.cached ? " · cached, no credit used" : ` · ${(r.ms / 1000).toFixed(1)} s`}<br><span class="ailabel ${r.mock ? "mock" : ""}">${esc(r.label)}</span></figcaption>`;
}
async function runPair(cand, owned) {
  if (!$("#tryon-consent").checked) { toast("Tick the consent box first"); $("#tryon-consent").focus(); return; }
  const pair = $("#pair");
  pair.innerHTML = `<figure id="s1"></figure>${owned ? `<figure id="s2"></figure>` : ""}`;
  try {
    await tryOne(cand, $("#s1"));
    if (owned) await tryOne(owned, $("#s2"));
    loadStatus();
  } catch (err) { toast(err.message); }
}

// ---- my photo
$("#me-form").addEventListener("submit", async (e) => {
  e.preventDefault(); const f = e.target;
  if (!f.consent.checked) { toast("Consent is required"); return; }
  try { await api("api/person", { method: "POST", body: { consent: true, image: await fileToDataURL(f.image.files[0]) } }); toast("Photo saved"); f.reset(); loadStatus(); }
  catch (err) { toast(err.message); }
});
$("#mannequin").addEventListener("click", async () => {
  try { await api("api/person/mannequin", { method: "POST" }); toast("Mannequin set"); loadStatus(); } catch (err) { toast(err.message); }
});

loadStatus().then(loadCloset).catch((err) => toast(err.message));
