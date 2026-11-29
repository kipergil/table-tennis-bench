# Maintaining TT Bench

This is the playbook for keeping the catalog current, whether a person or the
weekly automated refresh does the work. Data and code are kept apart:
routine updates only ever touch `data/catalog.json`.

## Project layout

| Path | What it is |
| --- | --- |
| `index.html` | Page markup (Vue template). No data in here. |
| `assets/theme.css` | The theme. Section 1 holds every design token (colours, type, radii, spacing, shadows) for light and dark mode. Re-skin the site by editing tokens only. |
| `assets/app.js` | Behaviour: loading data, filters, compare, details, scores, theme switch. |
| `data/catalog.json` | All products, category settings, photos, videos and buy links. |
| `scripts/validate.py` | Checks the catalog. `--online` also loads every photo and checks every video. |
| `scripts/find_media.py` | Finds photos (Revspin, then product pages) and YouTube reviews for items that lack them. |

Preview locally with `python3 -m http.server` and open http://localhost:8000.
The page loads its data with `fetch`, so it won't load from a `file://` URL.

## Item format

```jsonc
{
  "id": "ten05",                 // unique across the whole catalog, lowercase-dashes, never change it once published
  "brand": "Butterfly",
  "model": "Tenergy 05",
  // one numeric field per entry in the category's "specs" (e.g. speed, spin, control, durability: 0–max)
  // one field per entry in "filters"; the value MUST be one of that filter's options
  // one field per entry in "extra" (shown in the details and compare views)
  "level": "Advanced",
  "price": 80,                   // approximate street price in USD (per ball for balls)
  "notes": "One or two sentences: what it is, who it suits, any catch.",
  "status": "active",            // or "discontinued"
  "lastReviewed": "2026-11-29",  // date someone last checked this item's facts
  "image": { "url": "https://…", "source": "Revspin", "page": "https://… page the photo came from" },  // or null
  "videos": [ { "id": "11-char YouTube id", "title": "…", "channel": "…" } ],  // 0–3
  "buy": [ { "name": "TableTennis11", "region": "EU / Global", "url": "https://… exact product page" } ]  // 0–5
}
```

The bench score is worked out in the browser from the spec values and each
spec's weight `w`, so never store a score.

## Weekly refresh: rules

The refresh runs once a week and opens a pull request. It never pushes to `main`.

### 1. Update what's there
- **Prices.** Change a price only if current prices at two or more big sellers
  are clearly different (more than about 10%). Round to sensible numbers.
- **Status.** Mark an item `discontinued` only when the maker or several big
  sellers say so. Keep discontinued items for at least 6 months before you
  remove them, and say in `notes` what replaced them.
- **Ratings.** Change a spec value only when community data (Revspin) or two
  or more specialist reviews clearly disagree with it. Move by 0.1–0.3 at a
  time unless it was plainly wrong.
- **Notes.** Keep them short, factual and in the existing voice. No marketing copy.
- Set `lastReviewed` to today on every item you actually checked.

### 2. Media
- Run `python3 scripts/find_media.py data/catalog.json` to fill in missing
  photos and videos, then look at the diff by hand. The script only uses
  real pages and checked video ids, but its matching is fuzzy:
  - Drop a video if it's about a different product or variant (for example
    "Hard", "Pro", "Carbon" or "FL" versions when the item isn't that one), a
    reseller ad, a compilation or "top 10" list, or spam from a channel made of
    AI voice-overs.
  - Favour TableTennisDaily, TableTennis11, PingSunday / EmRatThich, Tom Lodziak,
    Expert Table Tennis, Racket Insight, Table Tennis Gan and makers' own channels.
  - A photo must show the product itself. Drop logos, banners and wrong variants.
- Never type in a video id or image URL you haven't seen working.
  `validate.py --online` must pass.

### 3. Add new items (use judgement)
Add a product only if **all** of these are true:
1. It fits one of the six categories and is sold by at least one big seller now.
2. It's notable: a new release that reviewers are talking about, or a product
   that's popular and long established but missing here.
3. There's enough reliable information to fill every required field honestly
   (specs from Revspin, maker data or two or more reviews).
4. It isn't a near-copy of an item already here (a different sponge thickness
   or colour isn't a new product).

Add at most **5 new items per week** and at most **2 per category**. Fill in
photo, videos and buy links in the same change. Prefer items that fill a gap,
such as a price band or level a category lacks. New filter options or specs
change category settings. Make those only if needed, and explain why in the PR.

### 4. Check, then open the PR
1. `python3 scripts/validate.py --online` must report 0 errors.
2. Bump `meta.updated` to today.
3. Branch `data-refresh/YYYY-MM-DD`, then commit and open a PR to `main` titled
   `Weekly data refresh YYYY-MM-DD`. The PR body lists: items added (with one
   line of reasoning and sources each), prices, status and ratings changed
   (old → new, with source), media added or removed, and anything you weren't
   sure about and left alone.
4. If nothing needed changing, don't open a PR. Just report that.
