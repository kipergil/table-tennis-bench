# TT Bench

Search, filter and compare popular table tennis equipment (rubbers, blades,
pre-made bats, tables, balls and robots) with product photos, embedded review
videos and checked places to buy.

- **Run locally:** `python3 -m http.server` then open http://localhost:8000
- **Data:** everything lives in [`data/catalog.json`](data/catalog.json)
- **Theme:** design tokens at the top of [`assets/theme.css`](assets/theme.css) (light and dark)
- **Keeping it current:** see [`docs/MAINTAINING.md`](docs/MAINTAINING.md). A scheduled
  job reviews the catalog every week and opens a pull request with updates and new items.
- **Check data:** `python3 scripts/validate.py --online`
