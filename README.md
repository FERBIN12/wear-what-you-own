# Wear What You Own

A digital closet and outfit planner that helps you get more out of the clothes you already have,
and buy only what completes them. HackTheFashion Global'26, Styling & Wardrobe track.

![Closet](docs/01-closet.png)

**Try it:** https://ferbin12.github.io/wear-what-you-own/ is a static demo that runs the closet, outfit rules, complete-the-look,
wear log and consent gate entirely in your browser (data stays in localStorage, photos are never uploaded); it makes no
Clothsy calls, so its try-ons are pre-computed MOCK placeholders for the demo garments and the drawn mannequin only.

Screenshots are from mock mode (drawn demo garments, a drawn mannequin, placeholder try-ons marked MOCK).

## What it does

- **Closet.** Add photos of garments you own (title, category: top / bottom / outer / dress / shoes, tags, price).
  The main colour is extracted from the photo automatically (Pillow + a small k-means that ignores the light backdrop).
- **Outfits.** Suggests complete outfits from owned pieces with simple, explainable rules, each shown with its reasons:
  category completeness (top + bottom or dress, plus shoes, plus a coat when cold), colour harmony
  (neutrals, tonal, complementary; clashing hues are flagged), pieces worn in the last 3 days rest, and occasion tags.
- **Complete the look.** Paste a product you are thinking of buying. The app says how many owned pieces and outfits it
  completes ("Goes with 7 things you own") and shows a return-risk note when it matches nothing.
  Then it runs a Clothsy virtual try-on of that product on your photo, side by side with an owned piece of the same category.
- **Wear log and cost per wear.** "Wore today" on a piece or a whole outfit; each item shows its cost per wear.

| Outfits | Complete the look |
|---|---|
| ![Outfits](docs/02-outfits.png) | ![Complete the look](docs/03-complete-the-look.png) |

## How Clothsy is used

All Clothsy calls happen on the server (`app/clothsy.py`). The browser only talks to this app's own `/api`.

| Step | Clothsy endpoint |
|---|---|
| Upload the person photo and the garment image | `POST /images` (JPEG/PNG up to 4 MB) -> `{id}` |
| Start the try-on with the product title | `POST /tryons` `{person:{imageId}, garment:{imageId}, title, consent:true}` -> `202 {id, status}` |
| Poll every 2.5 s until `success` or `failed` | `GET /tryons/{id}`; the `resultUrl` image is downloaded and stored locally (the URL expires after 24 h) |
| Show remaining credits | `GET /account` |

- **Consent.** Saving a photo and every try-on require an explicit checkbox: the person is 18 or older and agrees
  to the photo being processed. The server refuses any try-on without `consent: true`.
- **AI label.** Every real result is shown with the label "AI-generated try-on (Clothsy AI). Not a photograph."
- **Caching.** Each result is cached under `sha256(person bytes + garment bytes + title)`, so the same pair never costs a credit twice.
- **Credit guard.** At most `CLOTHSY_MAX_REAL_TRYONS` (default 2) real try-ons are spent per data folder; raise it on purpose.
- **Mock mode.** `CLOTHSY_MOCK=1` (the default) returns a placeholder composite watermarked "MOCK" and costs nothing. Tests and development use it.
- **Key safety.** `CLOTHSY_API_KEY` is read from `.env` on the server only. It is never sent to the browser, logged, or committed.
  Clothsy error bodies are redacted before they are surfaced. A test greps every served page and API response for the key.

## Quick start

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m app.server --seed-demo        # mock mode, demo closet of drawn garments
# open http://127.0.0.1:8000
```

Live try-ons: put `CLOTHSY_API_KEY=...` in `.env` and start with `CLOTHSY_MOCK=0 .venv/bin/python -m app.server`.

Tests: `.venv/bin/python -m pytest -q` (the parity tests need `node` and check that the browser port of the rules in
`static/demo_rules.js` gives the same outfits, reasons and counts as `app/outfits.py`).

Static demo: `.venv/bin/python scripts/build_pages.py` writes `web/` (serve it with any static server);
`scripts/deploy_pages.sh` pushes it to the `gh-pages` branch. `static/demo_api.js` answers the SPA's `api/*` calls in the
browser and is loaded only in that build. Try-ons come from `web/demo/tryons/manifest.json`; `--real-cache data/tryons`
adds real cached Clothsy results for the same demo pairs when they exist.

## Stack

Python 3 standard-library HTTP server, SQLite (`data/`, gitignored), Pillow. Front end: one HTML page, vanilla JS and CSS,
no build step, responsive, keyboard accessible (arrow keys move between tabs, visible focus, live regions).

## AI disclosure

Built with Claude Code (an AI coding agent) directed by Ferbin Richard.

## Licence

MIT, see `LICENSE`. Asset sources: `ASSETS.md`.
