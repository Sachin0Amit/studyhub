#!/usr/bin/env python3
"""Fetch the Apna College catalogue from AkkiStudyX's public Apna College source.

AkkiStudyX's Apna College section (skillhub.akkistudyx.in/app) reads the owner's
CORS-enabled public JSON:

    https://apnacollege.pages.dev/data/batches.json
    https://apnacollege.pages.dev/data/batch/<batch-id>.json

Every lecture is a Wistia HLS stream
(https://embed-ssl.wistia.com/deliveries/<hash>.m3u8).  Those batch files do
not carry durations, so we also cache Wistia media metadata
(https://fast.wistia.com/embed/medias/<sourceId>.json) for the unique media
ids — only a few thousand for all batches combined.

Everything is cached under ~/.cache/apna/:
    batches.json       catalogue (44 batches)
    batch/<id>.json    raw batch JSON (lectures + notes)
    meta.json          sourceId -> {"d": duration_sec, "s": size_bytes}

Run directly to refresh the cache:  python3 fetch_apna.py
`build_db.py` calls refresh() automatically and falls back to the cache offline.
"""
import concurrent.futures
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(BASE, "cache", "apna")
BATCH_DIR = os.path.join(CACHE, "batch")
CATALOG_URL = "https://apnacollege.pages.dev/data/batches.json"
BATCH_URL = "https://apnacollege.pages.dev/data/batch/%s.json"
WISTIA_URL = "https://fast.wistia.com/embed/medias/%s.json"
UA = "Mozilla/5.0 (X11; Linux x86_64) StudyHub/1.0"


def _get(url, timeout=35, tries=4):
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(0.6 * (attempt + 1))
    raise RuntimeError(f"GET {url} failed: {last}")


def _save(path, data):
    tmp = path + ".part"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def _read_json(path, default=None):
    try:
        with open(path, "rb") as f:
            return json.load(f)
    except Exception:
        return default


def _valid_batch(d, bid):
    return (isinstance(d, dict) and d.get("id") == bid and isinstance(d.get("lectures"), list)
            and isinstance(d.get("name"), str))


def _fetch_batch(b):
    bid, name = b["id"], b.get("name") or b["id"]
    path = os.path.join(BATCH_DIR, bid + ".json")
    try:
        raw = _get(BATCH_URL % bid)
        d = json.loads(raw)
        if not _valid_batch(d, bid):
            raise ValueError("invalid batch JSON")
        _save(path, raw)
        return bid, d, "ok"
    except Exception as e:  # noqa: BLE001
        cached = _read_json(path)
        if _valid_batch(cached, bid):
            return bid, cached, f"cached ({e})"
        return bid, None, f"FAILED: {e}"


def _fetch_media(sid):
    try:
        d = json.loads(_get(WISTIA_URL % sid, timeout=20, tries=3))
        m = d.get("media") or {}
        dur = m.get("duration")
        size = None
        best_h = -1
        for a in m.get("assets") or []:
            if not isinstance(a, dict) or "mp4" not in str(a.get("type") or "").lower():
                continue
            h = int(a.get("height") or 0)
            sz = a.get("size")
            if isinstance(sz, (int, float)) and sz > 0 and h >= best_h:
                best_h, size = h, int(sz)
        if size is None:
            for a in m.get("assets") or []:
                if a.get("type") == "original" and isinstance(a.get("size"), (int, float)):
                    size = int(a["size"]); break
        out = {}
        if isinstance(dur, (int, float)) and dur > 0:
            out["d"] = round(float(dur), 2)
        if size:
            out["s"] = size
        return sid, out
    except Exception:  # noqa: BLE001
        return sid, None


def refresh(log=print, refresh_meta=True, workers_batch=8, workers_meta=16):
    """Refresh catalogue, batch JSONs and Wistia metadata. Falls back to cache offline.

    Returns (batches, meta) where batches is the ordered list of validated batch
    dicts and meta maps sourceId -> {"d": seconds, "s": bytes}.
    """
    os.makedirs(BATCH_DIR, exist_ok=True)
    cat_path = os.path.join(CACHE, "batches.json")
    meta_path = os.path.join(CACHE, "meta.json")

    cat = None
    try:
        raw = _get(CATALOG_URL)
        parsed = json.loads(raw)
        if not isinstance(parsed, list) or not parsed:
            raise ValueError("empty catalogue")
        _save(cat_path, raw)
        cat = parsed
        log(f"Apna catalogue: {len(cat)} batches (live)")
    except Exception as e:  # noqa: BLE001
        cat = _read_json(cat_path)
        if not isinstance(cat, list) or not cat:
            raise RuntimeError(f"Apna catalogue unavailable and no cache: {e}")
        log(f"Apna catalogue: {len(cat)} batches (cached — live fetch failed: {e})")

    # de-duplicate by batch id, preserving catalogue order
    items, seen = [], set()
    for b in cat:
        if isinstance(b, dict) and isinstance(b.get("id"), str) and b["id"] not in seen:
            seen.add(b["id"]); items.append(b)

    batches = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers_batch) as ex:
        for bid, d, status in ex.map(_fetch_batch, items):
            if d is None:
                log(f"  ! Apna batch {bid}: {status}")
                continue
            batches.append(d)
            if status != "ok":
                log(f"  ! Apna batch {bid}: {status}")
    missing = [b["id"] for b in items if b["id"] not in {x["id"] for x in batches}]
    if missing:
        raise RuntimeError(f"missing Apna batch data: {missing}")

    meta = _read_json(meta_path, {}) or {}
    if refresh_meta:
        uniq = []
        seen_ids = set()
        for d in batches:
            for lec in d.get("lectures") or []:
                sid = lec.get("sourceId")
                if isinstance(sid, str) and sid and sid not in seen_ids:
                    seen_ids.add(sid); uniq.append(sid)
        todo = [sid for sid in uniq if not (isinstance(meta.get(sid), dict) and meta[sid].get("d"))]
        if todo:
            log(f"Apna metadata: fetching durations for {len(todo)} Wistia media ids …")
            t0 = time.time(); done = 0; ok = 0; last_save = time.time()
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers_meta) as ex:
                futs = [ex.submit(_fetch_media, sid) for sid in todo]
                for fut in concurrent.futures.as_completed(futs):
                    sid, out = fut.result(); done += 1
                    if out:
                        meta[sid] = out; ok += 1
                    if time.time() - last_save > 10:
                        _save(meta_path, json.dumps(meta, separators=(",", ":")).encode())
                        last_save = time.time()
                    if done % 250 == 0 or done == len(todo):
                        log(f"  meta {done}/{len(todo)} ({ok} ok) in {time.time()-t0:.0f}s")
            _save(meta_path, json.dumps(meta, separators=(",", ":")).encode())
        else:
            log(f"Apna metadata: {len(uniq)} media ids cached")
    return batches, meta


def load_cached():
    """Load cached batches + metadata without any network access."""
    cat = _read_json(os.path.join(CACHE, "batches.json"), []) or []
    meta = _read_json(os.path.join(CACHE, "meta.json"), {}) or {}
    batches = []
    for b in cat:
        if isinstance(b, dict) and isinstance(b.get("id"), str):
            d = _read_json(os.path.join(BATCH_DIR, b["id"] + ".json"))
            if _valid_batch(d, b["id"]):
                batches.append(d)
    return batches, meta


def main():
    t0 = time.time()
    batches, meta = refresh()
    lecs = sum(len(d.get("lectures") or []) for d in batches)
    dur = sum((meta.get(l.get("sourceId")) or {}).get("d") or 0 for d in batches for l in d.get("lectures") or [])
    print(f"Apna College: {len(batches)} batches, {lecs:,} lectures, {len(meta)} media metadata, "
          f"{dur/3600:,.1f} course-hours, {time.time()-t0:.1f}s")
    for d in batches:
        ls = d.get("lectures") or []
        h = sum((meta.get(l.get("sourceId")) or {}).get("d") or 0 for l in ls) / 3600
        print(f"  {d['id']:24s} {len(ls):3d} lectures  {h:6.1f}h  {d.get('name')}")


if __name__ == "__main__":
    main()
