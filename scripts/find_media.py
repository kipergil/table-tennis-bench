#!/usr/bin/env python3
"""Find candidate product photos and YouTube review videos for catalog items.

Usage:
  python3 scripts/find_media.py data/catalog.json            # only items missing media
  python3 scripts/find_media.py data/catalog.json --all      # re-check every item
  python3 scripts/find_media.py data/catalog.json --ids ten05,viscaria

It never invents media: every image URL is read from a real product page's
og:image tag and every video id comes from YouTube search results and is then
confirmed through YouTube's public oEmbed endpoint. Results are written back
into the catalog; anything not found stays null / empty so the site shows its
built-in placeholder instead. Review the diff before committing.
"""
import json, re, sys, time, urllib.parse, urllib.request, difflib, html

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
      "Accept-Language": "en-US,en;q=0.9"}
REVSPIN = {"rubbers": "rubber", "blades": "blade", "balls": "balls"}
TRUSTED = ["tabletennisdaily", "tom lodziak", "pingsunday", "expert table tennis", "racket insight", "table tennis gan",
           "emratthich", "ping pong ruler", "megaspin", "tt11", "tabletennis11", "pingskills", "dtt", "allforpingpong",
           "butterfly", "stiga", "joola", "xiom", "tibhar", "donic", "nittaku", "yasaka", "dhs", "killerspin",
           "power pong", "pongbot", "newgy", "cornilleau", "home leisure direct", "table tennis england", "pingpong"]
BLOCKED = re.compile(r"review spectrum|tech nexus|review(s)? hub|best ?buy ?review|mariselle|omslal|selamman|seramiik|happy heart|"
                     r"dvm news|go-bigger|happy life|top tech|techtrove|the best picks|cris cris|here to help|hd tech hacks", re.I)
TITLE_BLOCK = re.compile(r"\bdeal\b|#fyp|special offer|di jual|top \d+|best alternative|unboxing bet|quer montar|"
                         r"wisimmall|drinkhall|arcis|\d+ balls", re.I)
VARIANTS = {"hard", "soft", "fx", "max", "pro", "h", "plus", "zlc", "zlf", "super", "neo", "provincial", "national",
            "blue", "sponge", "2", "3", "5", "7", "05", "09c", "80", "64", "dhs", "ii", "iii", "c", "s", "x"}
VIDEO_HINT = {"rubbers": "rubber review", "blades": "blade review", "bats": "table tennis bat review",
              "tables": "table tennis table review", "balls": "table tennis ball review", "robots": "table tennis robot review"}


def get(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def norm(s):
    s = s.lower().replace("&", "and").replace("★", " star ")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def og_image(page):
    for pat in (r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)',
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image'):
        m = re.search(pat, page, re.I)
        if m and re.search(r"\.(jpe?g|png|webp|gif)(\?|$)", m.group(1), re.I):
            return html.unescape(m.group(1)).replace("%2520", "%20")
    return None


_rev_cache = {}


def revspin_index(kind):
    if kind not in _rev_cache:
        page = get(f"https://revspin.net/{kind}/")
        link_kind = kind
        slugs = sorted(set(re.findall(rf'href="/?(?:\.\./)?{link_kind}/([a-z0-9\-]+)\.html"', page)))
        _rev_cache[kind] = (link_kind, slugs)
    return _rev_cache[kind]


def revspin_image(cat, item):
    kind = REVSPIN.get(cat)
    if not kind:
        return None
    link_kind, slugs = revspin_index(kind)
    want = norm(item["brand"] + " " + item["model"]).replace(" ", "-")
    brand = norm(item["brand"]).replace(" ", "-")
    pool = [s for s in slugs if s.startswith(brand)] or slugs
    best = difflib.get_close_matches(want, pool, n=1, cutoff=0.72)
    if not best:
        return None
    page_url = f"https://revspin.net/{link_kind}/{best[0]}.html"
    img = og_image(get(page_url))
    if not img or "logo" in img:
        return None
    return {"url": img, "source": "Revspin", "page": page_url}


def retailer_image(item):
    for link in item.get("buy", []):
        try:
            img = og_image(get(link["url"]))
        except Exception:
            continue
        if img and not re.search(r"logo|placeholder|default", img, re.I):
            if img.startswith("//"):
                img = "https:" + img
            return {"url": img.replace("http://", "https://", 1), "source": link["name"], "page": link["url"]}
    return None


def youtube_search(q):
    page = get("https://www.youtube.com/results?search_query=" + urllib.parse.quote(q) + "&sp=EgIQAQ%253D%253D")
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", page, re.S)
    if not m:
        return []
    data = json.loads(m.group(1))
    out = []

    def walk(o):
        if isinstance(o, dict):
            if "videoRenderer" in o:
                v = o["videoRenderer"]
                title = "".join(r.get("text", "") for r in v.get("title", {}).get("runs", []))
                owner = "".join(r.get("text", "") for r in v.get("ownerText", {}).get("runs", []))
                length = v.get("lengthText", {}).get("simpleText", "")
                out.append({"id": v.get("videoId"), "title": title, "channel": owner, "length": length})
            else:
                for x in o.values():
                    walk(x)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(data)
    return out


def minutes(length):
    parts = [int(p) for p in length.split(":") if p.isdigit()]
    if not parts:
        return 0
    while len(parts) < 3:
        parts.insert(0, 0)
    return parts[0] * 60 + parts[1] + parts[2] / 60


def oembed(vid):
    try:
        raw = get("https://www.youtube.com/oembed?format=json&url=" +
                  urllib.parse.quote(f"https://www.youtube.com/watch?v={vid}"))
        return json.loads(raw)
    except Exception:
        return None


def find_videos(cat, item, limit=2):
    model_tokens = [t for t in norm(item["model"]).split() if t not in {"the", "and", "table", "tennis", "outdoor", "commercial", "training", "3", "star"}]
    brand = norm(item["brand"])
    queries = [f'{item["brand"]} {item["model"]} {VIDEO_HINT[cat]}', f'{item["brand"]} {item["model"]} review']
    model_set = set(norm(item["model"]).split())
    cands = []
    seen_titles = set()
    results = []
    for q in queries:
        results += [r for r in youtube_search(q)[:20] if r["id"] not in {x["id"] for x in results}]
    for rank, v in enumerate(results):
        t = norm(v["title"])
        if not v["id"] or not (2 <= minutes(v["length"]) <= 45) or BLOCKED.search(v["channel"]) or TITLE_BLOCK.search(v["title"]):
            continue
        if t in seen_titles:
            continue
        words = set(t.split())
        if any(w in VARIANTS and w not in model_set for w in words & VARIANTS if w in t.split()[t.split().index(model_tokens[-1]) + 1:][:2]) if model_tokens and model_tokens[-1] in t.split() else False:
            continue
        if not all(tok in t.split() or tok in t.replace(" ", "") for tok in model_tokens):
            continue
        if brand not in t and brand.split()[0] not in t and len(model_tokens) < 2:
            continue
        seen_titles.add(t)
        trusted = any(k in v["channel"].lower() for k in TRUSTED)
        cands.append((0 if trusted else 1, rank, v))
    picks = []
    for _, _, v in sorted(cands, key=lambda c: (c[0], c[1])):
        meta = oembed(v["id"])
        if not meta:
            continue
        picks.append({"id": v["id"], "title": meta.get("title", v["title"]), "channel": meta.get("author_name", v["channel"])})
        if len(picks) >= limit:
            break
        time.sleep(0.3)
    return picks


def main():
    path = sys.argv[1]
    every = "--all" in sys.argv
    only = None
    if "--ids" in sys.argv:
        only = set(sys.argv[sys.argv.index("--ids") + 1].split(","))
    cat_data = json.load(open(path))
    for cat, c in cat_data["categories"].items():
        for item in c["items"]:
            if only and item["id"] not in only:
                continue
            label = f'{cat}/{item["id"]}'
            if every or not item.get("image"):
                try:
                    item["image"] = revspin_image(cat, item) or retailer_image(item) or item.get("image")
                except Exception as e:
                    print(label, "image error", e, file=sys.stderr)
            if every or not item.get("videos"):
                try:
                    item["videos"] = find_videos(cat, item) or item.get("videos", [])
                except Exception as e:
                    print(label, "video error", e, file=sys.stderr)
            print(f'{label:28} img={"Y" if item.get("image") else "-"} vids={len(item.get("videos", []))}', flush=True)
            time.sleep(0.5)
    with open(path, "w") as f:
        json.dump(cat_data, f, indent=2, ensure_ascii=False)
        f.write("\n")


if __name__ == "__main__":
    main()
