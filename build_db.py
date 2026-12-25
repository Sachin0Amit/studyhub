#!/usr/bin/env python3
"""Build StudyHub SQLite library from your Excel sheets.

PW:      ~/Downloads/PW-Latest-Completed-Lectures.xlsx was generated from
         ~/.cache/pw_excel/build.sqlite (table `rows`). We import the
         `playable` rows from that source DB (identical count to the Excel's
         Playable sheets: 2,116,567) because it also carries folder/youtube_id.
UNA:     parsed directly from Unacademy-Latest-Completed-Lectures.xlsx
         (Lecture Links 1..7).
APNA:    Apna College catalogue extracted from AkkiStudyX's public Apna
         College source (fetch_apna.py caches 44 batches under ~/.cache/apna).

Re-run anytime:  python3 build_db.py
"""
import os, sqlite3, sys, time

BASE = os.path.dirname(os.path.abspath(__file__))
PW_BUILD_DB = os.path.join(BASE, "sources", "build.sqlite")
PW_TSV_GZ = os.path.join(BASE, "sources", "pw_lectures.tsv.gz")
UNA_XLSX = os.path.join(BASE, "sources", "Unacademy-Latest-Completed-Lectures.xlsx")
OUT = os.path.join(BASE, "library.sqlite")

SCHEMA = """
CREATE TABLE lectures(
  id INTEGER PRIMARY KEY,
  platform TEXT NOT NULL,          -- 'pw' | 'una' | 'apna'
  goal TEXT, teacher TEXT, subject TEXT,
  course TEXT, course_uid TEXT,
  title TEXT, date TEXT, duration_sec REAL,
  link_type TEXT,                  -- 'HLS' | 'YouTube' | 'WebM'
  play_url TEXT,                   -- direct stream / watch url
  extra_url TEXT,                  -- slides PDF (UNA)
  media_id TEXT,                   -- folder uuid | youtube id | video uid
  size_mb REAL
);
CREATE TABLE dl_jobs(
  job_id TEXT PRIMARY KEY, lecture_id INTEGER, title TEXT, platform TEXT,
  status TEXT DEFAULT 'queued', progress REAL DEFAULT 0, speed TEXT DEFAULT '',
  file_name TEXT, file_path TEXT, error TEXT DEFAULT '', created_at TEXT, updated_at TEXT
);
CREATE INDEX idx_course ON lectures(platform, course_uid, date, id);
CREATE INDEX idx_goal ON lectures(platform, goal);
CREATE INDEX idx_teacher ON lectures(platform, goal, teacher);
CREATE INDEX idx_subject ON lectures(platform, goal, teacher, subject);
CREATE INDEX idx_course_name ON lectures(platform, course);
"""

def log(*a): print(f"[{time.strftime('%H:%M:%S')}]", *a, flush=True)

def build():
    if os.path.exists(OUT): os.remove(OUT)
    con = sqlite3.connect(OUT)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.executescript(SCHEMA)
    cur = con.cursor()
    BATCH = []

    def flush():
        if BATCH:
            cur.executemany(
                "INSERT INTO lectures(platform,goal,teacher,subject,course,course_uid,title,date,duration_sec,link_type,play_url,extra_url,media_id,size_mb)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", BATCH)
            BATCH.clear()

    # ---------- PW ----------
    t0 = time.time(); n_pw = 0
    if os.path.isfile(PW_BUILD_DB):
        pw = sqlite3.connect(f"file:{PW_BUILD_DB}?mode=ro", uri=True)
        q = ("SELECT goal_name,teacher_name,subject_name,batch_name,batch_uid,title,lecture_date,"
             "duration_sec,link_kind,stream_url,play_url,folder,youtube_id,rendition FROM rows "
             "WHERE status='playable'")
        pw_rows = pw.execute(q)
    elif os.path.isfile(PW_TSV_GZ):
        import csv, gzip
        pw = gzip.open(PW_TSV_GZ, "rt", encoding="utf-8", newline="")
        r = csv.reader(pw, delimiter="\t")
        next(r, None)
        pw_rows = ((g, t, s, c, cu, ti, d, float(dur) if dur else 0.0, k, st or None, pl or None, fo or None, yt or None, re or None)
                   for g, t, s, c, cu, ti, d, dur, k, st, pl, fo, yt, re in r)
    else:
        raise FileNotFoundError(f"Missing both {PW_BUILD_DB} and {PW_TSV_GZ}")
    for (goal, teacher, subj, course, cuid, title, date, dur, kind,
         stream, play, folder, ytid, rend) in pw_rows:
        if kind == "YouTube":
            url = f"https://www.youtube.com/watch?v={ytid}" if ytid else play
            BATCH.append(("pw", goal, teacher, subj, course, cuid, title, date, dur,
                          "YouTube", url, None, ytid, None))
        else:  # CloudFront HLS via local PW-Player proxy :8765
            url = stream or f"http://localhost:8765/hls/{folder}/{rend or 720}/main.m3u8"
            BATCH.append(("pw", goal, teacher, subj, course, cuid, title, date, dur,
                          "HLS", url, None, folder, None))
        n_pw += 1
        if len(BATCH) >= 20000:
            flush(); con.commit()
            if n_pw % 400000 == 0: log(f"PW {n_pw:,} ...")
    flush(); con.commit(); pw.close()
    log(f"PW imported {n_pw:,} in {time.time()-t0:.0f}s")

    # ---------- Unacademy (from the Excel sheet) ----------
    import openpyxl
    t0 = time.time(); n_una = 0
    wb = openpyxl.load_workbook(UNA_XLSX, read_only=True, data_only=True)
    sheets = [s for s in wb.sheetnames if s.startswith("Lecture Links")]
    log("UNA sheets:", sheets)
    for name in sheets:
        ws = wb[name]
        rows = ws.iter_rows(values_only=True)
        header = next(rows)
        idx = {h: i for i, h in enumerate(header)}
        for r in rows:
            if not r or r[idx["#"]] is None: continue
            dur_min = r[idx["Duration (min)"]] or 0
            BATCH.append(("una", r[idx["Goal"]], r[idx["Teacher"]], r[idx["Subject"]],
                          r[idx["Course"]], r[idx["Course UID"]], r[idx["Lecture Title"]],
                          str(r[idx["Date"]] or "")[:10], float(dur_min) * 60,
                          "WebM", r[idx["Direct Video Link (.webm)"]],
                          r[idx["Slides PDF"]] or None, r[idx["Video UID"]],
                          r[idx["Size (MB)"]] and float(r[idx["Size (MB)"]])))
            n_una += 1
            if len(BATCH) >= 20000:
                flush(); con.commit()
        log(f"  {name} done, UNA so far {n_una:,}")
    wb.close(); flush(); con.commit()
    log(f"UNA imported {n_una:,} in {time.time()-t0:.0f}s")

    # ---------- Apna College (extracted from AkkiStudyX's public source) ----------
    import fetch_apna
    t0 = time.time(); n_apna = 0
    apna_batches, apna_meta = fetch_apna.refresh(log=log)
    APNA_WEB = {"sigma-4", "sigma-6", "sigma-8", "sigma-10", "sigma-12", "sigma-feb24", "sigma-prime", "sigma-11-dev"}
    APNA_AI = {"prime-ai", "prime-2", "ai-batch-army"}
    APNA_CPP = {"alpha-plus-5-cpp", "alpha-plus-6-cpp", "alpha-plus-7-cpp", "cpp-dsa", "sigma-11-dsa-cpp"}
    APNA_JAVA = {"alpha-plus-7-java", "placement-course-java"}
    for b in apna_batches:
        bid, bname = b["id"], b.get("name") or b["id"]
        if bid in APNA_AI:
            goal, subj = "AI / Machine Learning", "AI / Machine Learning"
        elif bid.startswith("delta") or bid in APNA_WEB:
            goal, subj = "Web Development", "Web Development"
        else:
            goal = "DSA"
            subj = "C++" if bid in APNA_CPP else ("Java" if bid in APNA_JAVA else "DSA")
        lecs = []
        for i, lec in enumerate(b.get("lectures") or []):
            if not isinstance(lec, dict) or lec.get("isLocked") is True or lec.get("drmProtected") is True:
                continue
            url = str(lec.get("link") or "")
            if not (url.startswith("https://embed-ssl.wistia.com/deliveries/") and url.endswith(".m3u8")):
                continue
            title = str(lec.get("title") or "").strip() or f"Lecture {i + 1}"
            order = lec.get("orderIdx") if isinstance(lec.get("orderIdx"), int) else i
            sid = str(lec.get("sourceId") or "")
            lecs.append((order, i, title, url, sid))
        lecs.sort(key=lambda x: (x[0], x[1]))
        for order, i, title, url, sid in lecs:
            mi = apna_meta.get(sid) or {}
            dur = mi.get("d") or 0.0
            size_mb = round(mi["s"] / 1e6, 1) if mi.get("s") else None
            # date is "" (not NULL): keeps course order via id and avoids fake dates
            BATCH.append(("apna", goal, "Apna College", subj, bname, bid, title, "",
                          float(dur), "HLS", url, None, sid, size_mb))
            n_apna += 1
            if len(BATCH) >= 20000:
                flush(); con.commit()
        log(f"  APNA {bid}: {len(lecs)} lectures [{goal} · {subj}]")
    flush(); con.commit()
    log(f"APNA imported {n_apna:,} in {time.time()-t0:.0f}s")

    # ---------- FTS5 ----------
    t0 = time.time()
    log("Building FTS index ...")
    con.execute("CREATE VIRTUAL TABLE fts USING fts5(title, course, teacher, subject, goal)")
    con.execute("""INSERT INTO fts(rowid,title,course,teacher,subject,goal)
                   SELECT id,title,course,teacher,subject,goal FROM lectures""")
    con.execute("INSERT INTO fts(fts) VALUES('optimize')")
    con.commit()
    log(f"FTS built in {time.time()-t0:.0f}s")

    for row in con.execute("SELECT platform,COUNT(*),ROUND(SUM(duration_sec)/3600) FROM lectures GROUP BY platform"):
        log("TOTAL", row)
    con.execute("ANALYZE"); con.commit(); con.close()
    exp_pw, exp_una = 2116567, 146862
    log(f"Expected PW={exp_pw:,} (xlsx playable) UNA={exp_una:,} -> match PW:{n_pw==exp_pw} UNA:{n_una==exp_una} APNA:{n_apna:,}")
    log(f"DB: {OUT} ({os.path.getsize(OUT)/1e6:.0f} MB)")

if __name__ == "__main__":
    build()
