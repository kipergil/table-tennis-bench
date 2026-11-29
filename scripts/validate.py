#!/usr/bin/env python3
"""Validate data/catalog.json.

  python3 scripts/validate.py                 # structure and value checks (offline, fast)
  python3 scripts/validate.py --online        # also checks every image URL loads and every
                                              # YouTube video still exists and can be embedded

Exits non-zero if anything is wrong. Run it before every commit that touches data.
"""
import json, re, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

PATH = "data/catalog.json"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
REQUIRED = ["id", "brand", "model", "price", "notes", "level", "status", "lastReviewed", "buy", "image", "videos"]
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
VID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def main():
    online = "--online" in sys.argv
    data = json.load(open(PATH))
    errors, warns = [], []
    ids = set()
    if not DATE.match(str(data.get("meta", {}).get("updated", ""))):
        errors.append("meta.updated must be YYYY-MM-DD")

    for ck, c in data["categories"].items():
        for f in ("label", "specs", "filters", "badges", "extra", "items"):
            if f not in c:
                errors.append(f"{ck}: missing '{f}'")
        spec_keys = {s["key"]: s for s in c.get("specs", [])}
        filter_opts = {fg["key"]: set(fg["options"]) for fg in c.get("filters", [])}
        extra_keys = [e["key"] for e in c.get("extra", [])]
        for it in c.get("items", []):
            where = f'{ck}/{it.get("id", "?")}'
            for f in REQUIRED:
                if f not in it:
                    errors.append(f"{where}: missing '{f}'")
            if it.get("id") in ids:
                errors.append(f"{where}: duplicate id")
            ids.add(it.get("id"))
            if not re.match(r"^[a-z0-9-]+$", str(it.get("id", ""))):
                errors.append(f"{where}: id must be lowercase letters, digits, dashes")
            for k, s in spec_keys.items():
                v = it.get(k)
                if not isinstance(v, (int, float)):
                    errors.append(f"{where}: spec '{k}' must be a number")
                elif v < 0 or (not s.get("raw") and v > s["max"]):
                    errors.append(f"{where}: spec '{k}'={v} out of range 0..{s['max']}")
            for k, opts in filter_opts.items():
                if it.get(k) not in opts:
                    errors.append(f"{where}: '{k}'={it.get(k)!r} is not one of the filter options {sorted(opts)}")
            for k in extra_keys:
                if it.get(k) in (None, ""):
                    errors.append(f"{where}: missing extra field '{k}'")
            if not isinstance(it.get("price"), (int, float)) or it["price"] <= 0:
                errors.append(f"{where}: price must be a positive number")
            if it.get("status") not in ("active", "discontinued"):
                errors.append(f"{where}: status must be active or discontinued")
            if not DATE.match(str(it.get("lastReviewed", ""))):
                errors.append(f"{where}: lastReviewed must be YYYY-MM-DD")
            for b in it.get("buy", []):
                if not str(b.get("url", "")).startswith("https://") or not b.get("name") or not b.get("region"):
                    errors.append(f"{where}: buy link needs name, region and an https url")
            if len(it.get("buy", [])) > 5:
                warns.append(f"{where}: more than 5 buy links (only 5 are shown)")
            img = it.get("image")
            if img is not None:
                if not (isinstance(img, dict) and str(img.get("url", "")).startswith("https://") and img.get("source") and img.get("page")):
                    errors.append(f"{where}: image must be null or {{url (https), source, page}}")
            for v in it.get("videos", []):
                if not VID.match(str(v.get("id", ""))) or not v.get("title") or not v.get("channel"):
                    errors.append(f"{where}: video needs an 11-char id, title and channel")
            if len(it.get("videos", [])) > 3:
                warns.append(f"{where}: more than 3 videos")

    if online:
        jobs = []
        for ck, c in data["categories"].items():
            for it in c["items"]:
                if it.get("image"):
                    jobs.append(("image", f'{ck}/{it["id"]}', it["image"]["url"]))
                for v in it.get("videos", []):
                    jobs.append(("video", f'{ck}/{it["id"]}', v["id"]))
        with ThreadPoolExecutor(8) as ex:
            for problem in ex.map(check_online, jobs):
                if problem:
                    errors.append(problem)

    for w in warns:
        print("warn:", w)
    for e in errors:
        print("error:", e)
    n = sum(len(c["items"]) for c in data["categories"].values())
    print(f"{n} items checked, {len(errors)} errors, {len(warns)} warnings")
    sys.exit(1 if errors else 0)


def check_online(job):
    kind, where, val = job
    try:
        if kind == "image":
            req = urllib.request.Request(val, headers=UA)
            with urllib.request.urlopen(req, timeout=25) as r:
                ctype = r.headers.get("Content-Type", "")
                if not ctype.startswith("image/"):
                    return f"{where}: image is not an image ({ctype})"
        else:
            url = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(f"https://www.youtube.com/watch?v={val}")
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
                json.load(r)
    except Exception as e:
        return f"{where}: {kind} {val} failed ({e})"
    return None


if __name__ == "__main__":
    main()
