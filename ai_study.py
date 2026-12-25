#!/usr/bin/env python3
"""StudyHub Study Suite v2.2 — flashcards, quiz, ask-the-notes, notes editor.

Layered on top of the AI Notes database (ai_notes.sqlite):
  study_cards     generated flashcards + SM-2-lite scheduling state
  study_reviews   every graded answer (for stats)
  study_quiz      quiz attempt history
  study_qa        ask-the-notes conversations
  note_revisions  snapshots of content_json before each edit (restore supported)

Offline-first design: decks, quizzes and retrieval answers are derived
deterministically from note content, so everything works with zero AI
providers. When a provider IS connected, "ask" upgrades to a synthesised
answer grounded in the retrieved passages.
"""
import csv, io, json, math, os, random, re, sqlite3, time

import ai_providers as ap

BASE = os.path.dirname(os.path.abspath(__file__))
AI_DB_SRC = os.path.join(BASE, "ai_notes.sqlite")
# v2.2 cloud support: writable data dir (copy-on-first-run) when deployed
_SD = os.environ.get("STUDYHUB_DATA_DIR")
if _SD:
    try:
        os.makedirs(_SD, exist_ok=True)
        if not os.path.isfile(os.path.join(_SD, "ai_notes.sqlite")) and os.path.isfile(AI_DB_SRC):
            shutil.copy2(AI_DB_SRC, os.path.join(_SD, "ai_notes.sqlite"))
        DB_PATH = os.path.join(_SD, "ai_notes.sqlite")
    except Exception:
        DB_PATH = AI_DB_SRC
else:
    DB_PATH = AI_DB_SRC

GRADES = ("again", "hard", "good", "easy")
DAY = 86400.0


# ------------------------------------------------------------------ storage
def _con():
    con = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def _init_db():
    con = _con()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS study_cards (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      note_id TEXT NOT NULL,
      kind TEXT NOT NULL,
      front TEXT NOT NULL,
      back TEXT NOT NULL,
      created_at REAL NOT NULL,
      due REAL DEFAULT 0, interval_days REAL DEFAULT 0, ease REAL DEFAULT 2.5,
      reps INTEGER DEFAULT 0, lapses INTEGER DEFAULT 0,
      UNIQUE(note_id, front)
    );
    CREATE INDEX IF NOT EXISTS ix_cards_note ON study_cards(note_id);
    CREATE INDEX IF NOT EXISTS ix_cards_due ON study_cards(due);
    CREATE TABLE IF NOT EXISTS study_reviews (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      card_id INTEGER NOT NULL, note_id TEXT NOT NULL,
      grade TEXT NOT NULL, reviewed_at REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_reviews_time ON study_reviews(reviewed_at);
    CREATE TABLE IF NOT EXISTS study_quiz (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      note_id TEXT NOT NULL, score INTEGER NOT NULL, total INTEGER NOT NULL,
      created_at REAL NOT NULL, detail TEXT DEFAULT '[]'
    );
    CREATE INDEX IF NOT EXISTS ix_quiz_note ON study_quiz(note_id);
    CREATE TABLE IF NOT EXISTS study_qa (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      note_id TEXT NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL,
      sources TEXT DEFAULT '[]', provider TEXT DEFAULT 'local',
      created_at REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_qa_note ON study_qa(note_id);
    CREATE TABLE IF NOT EXISTS note_revisions (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      note_id TEXT NOT NULL, label TEXT DEFAULT '', created_at REAL NOT NULL,
      content_json TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_rev_note ON note_revisions(note_id);
    """)
    con.commit()
    con.close()


_init_db()


def _note(note_id):
    con = _con()
    try:
        r = con.execute(
            "SELECT id, lecture_id, platform, course, teacher, subject, goal,"
            " lecture_title, title, one_liner, duration_sec, created_at, updated_at,"
            " content_json FROM notes WHERE id=?", (note_id,)).fetchone()
    finally:
        con.close()
    if not r:
        raise ValueError(f"note {note_id} not found")
    row = dict(r)
    try:
        row["content"] = json.loads(row.pop("content_json") or "{}")
    except Exception:
        row["content"] = {}
    return row


def _note_head(r, cards=None, quiz_best=None):
    return {
        "note_id": r["id"], "lecture_id": r["lecture_id"], "platform": r["platform"],
        "course": r["course"], "teacher": r["teacher"], "subject": r["subject"],
        "goal": r["goal"], "title": r["title"], "one_liner": r["one_liner"],
        "duration_sec": r["duration_sec"],
        "cards": cards, "quiz_best": quiz_best,
    }


# ------------------------------------------------------------ card derivation
def _clean(t):
    t = re.sub(r"\s+", " ", (t or "").replace("**", "").replace("`", "")).strip()
    return t


def _cut(t, n):
    t = _clean(t)
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def _section_text(s):
    out = []
    for b in s.get("blocks") or []:
        if b.get("type") == "text":
            out.append(_clean(b.get("text", "")))
        elif b.get("type") in ("code", "formula"):
            out.append("`" + _clean(b.get("text", b.get("formula", ""))) + "`")
    return " ".join(x for x in out if x)


def _derive_cards(content):
    cards = []
    for t in content.get("key_terms") or []:
        term, dfn = _clean(t.get("term")), _clean(t.get("definition"))
        if term and dfn:
            cards.append(("term", f"Define: {term}", dfn))
    for f in content.get("formula_sheet") or []:
        name, fx = _clean(f.get("name")), _clean(f.get("formula"))
        if name and fx:
            back = fx if not f.get("note") else f"{fx} — {_cut(f.get('note'), 140)}"
            cards.append(("formula", f"Formula: {name}", back))
    for q in content.get("exam_questions") or []:
        qq, aa = _clean(q.get("q")), _clean(q.get("a"))
        if qq and aa:
            cards.append(("exam", qq, aa))
    for s in content.get("sections") or []:
        body = _section_text(s)
        title = _clean(s.get("title"))
        if title and len(body) > 150:
            cards.append(("concept", f"Recall the key idea of: {title}", _cut(body, 320)))
    seen, uniq = set(), []
    for k, f, b in cards:
        if f.lower() in seen:
            continue
        seen.add(f.lower())
        uniq.append((k, f, b))
    return uniq[: 48]


def deck_generate(note_id, force=False):
    r = _note(note_id)
    derived = _derive_cards(r["content"])
    if not derived:
        raise ValueError("this note has no derivable study material")
    now = time.time()
    con = _con()
    try:
        if force:
            con.execute("DELETE FROM study_cards WHERE note_id=?", (note_id,))
        have = {row["front"].lower() for row in
                con.execute("SELECT front FROM study_cards WHERE note_id=?", (note_id,)).fetchall()}
        added = 0
        for kind, front, back in derived:
            if front.lower() in have:
                continue
            con.execute(
                "INSERT OR IGNORE INTO study_cards(note_id,kind,front,back,created_at,due)"
                " VALUES(?,?,?,?,?,?)", (note_id, kind, front, back, now, 0.0))
            added += 1
        con.commit()
        total = con.execute("SELECT COUNT(*) c FROM study_cards WHERE note_id=?",
                            (note_id,)).fetchone()["c"]
    finally:
        con.close()
    return {"ok": True, "added": added, "total": total, "note_id": note_id}


def deck_get(note_id):
    r = _note(note_id)
    now = time.time()
    con = _con()
    try:
        cards = [dict(x) for x in con.execute(
            "SELECT * FROM study_cards WHERE note_id=?", (note_id,)).fetchall()]
        attempts = con.execute(
            "SELECT MAX(score*100.0/total) best FROM study_quiz WHERE note_id=?",
            (note_id,)).fetchone()["best"]
    finally:
        con.close()
    for c in cards:
        c["state"] = "new" if c["reps"] == 0 else ("due" if c["due"] <= now + 60 else "later")
    cards.sort(key=lambda c: (0 if c["state"] == "due" else 1 if c["state"] == "new" else 2, c["created_at"]))
    return {"note": _note_head(r, cards=cards, quiz_best=round(attempts) if attempts is not None else None)}


def card_review(body):
    card_id = int(body.get("card_id") or 0)
    grade = str(body.get("grade") or "").lower()
    if not card_id:
        raise ValueError("card_id required")
    if grade not in GRADES:
        raise ValueError("grade must be one of " + ", ".join(GRADES))
    now = time.time()
    con = _con()
    try:
        c = con.execute("SELECT * FROM study_cards WHERE id=?", (card_id,)).fetchone()
        if not c:
            raise ValueError("card not found")
        ease, iv, reps = c["ease"], c["interval_days"], c["reps"]
        if grade == "again":
            reps, lapses, ease, iv = 0, c["lapses"] + 1, max(1.3, ease - 0.20), 0.007
        elif grade == "hard":
            iv = 0.5 if reps == 0 else max(0.5, iv * 1.2)
            ease = max(1.3, ease - 0.15); reps += 1
        elif grade == "good":
            iv = 1.0 if reps == 0 else iv * ease
            reps += 1
        else:  # easy
            iv = 1.0 if reps == 0 else iv * ease * 1.3
            ease += 0.15; reps += 1
        iv = min(iv, 365.0)
        due = now + iv * DAY
        con.execute("UPDATE study_cards SET ease=?, interval_days=?, reps=?, lapses=?, due=? WHERE id=?",
                   (ease, iv, reps, lapses if grade == "again" else c["lapses"], due, card_id))
        con.execute("INSERT INTO study_reviews(card_id,note_id,grade,reviewed_at) VALUES(?,?,?,?)",
                    (card_id, c["note_id"], grade, now))
        con.commit()
        return {"ok": True, "card_id": card_id, "due": due, "interval_days": round(iv, 3),
                "ease": round(ease, 2), "reps": reps}
    finally:
        con.close()


# ------------------------------------------------------------------- quiz
def _mcq_options(items, correct, key_fn, n=4):
    pool = [key_fn(x) for x in items if key_fn(x) and key_fn(x) != correct]
    random.shuffle(pool)
    opts = pool[: n - 1] + [correct]
    random.shuffle(opts)
    return opts, opts.index(correct)


def quiz_get(note_id, q=None):
    r = _note(note_id)
    content = r["content"]
    q = q or {}
    n_target = max(4, min(int(q.get("count") or 10), 20))
    terms = [t for t in (content.get("key_terms") or [])
             if _clean(t.get("term")) and _clean(t.get("definition"))]
    mcqs = []
    for t in terms:
        term, dfn = _clean(t["term"]), _cut(t["definition"], 150)
        if len(terms) >= 4:
            opts, idx = _mcq_options(terms, term, lambda x: _clean(x["term"]))
            mcqs.append({"q": f"Which term matches: “{dfn}”", "options": opts, "answer": idx,
                         "why": f"{term} — {_cut(t['definition'], 220)}"})
            opts2, idx2 = _mcq_options(terms, dfn, lambda x: _cut(x["definition"], 150))
            mcqs.append({"q": f"What best defines “{term}”?", "options": opts2, "answer": idx2,
                         "why": _cut(t["definition"], 220)})
    random.shuffle(mcqs)
    mcqs = mcqs[: n_target]
    selfcheck = [{"q": _clean(x.get("q")), "a": _clean(x.get("a"))}
                 for x in (content.get("exam_questions") or [])
                 if _clean(x.get("q")) and _clean(x.get("a"))][: 5]
    return {"note": _note_head(r), "mcq": mcqs, "selfcheck": selfcheck,
            "total": len(mcqs)}


def quiz_attempt(body):
    note_id = str(body.get("note_id") or "")
    score, total = int(body.get("score") or 0), int(body.get("total") or 0)
    if not note_id or total <= 0:
        raise ValueError("note_id, score and total are required")
    now = time.time()
    con = _con()
    try:
        cur = con.execute(
            "INSERT INTO study_quiz(note_id,score,total,created_at,detail) VALUES(?,?,?,?,?)",
            (note_id, score, total, now, json.dumps(body.get("detail") or [])[: 4000]))
        con.commit()
        row = con.execute("SELECT * FROM study_quiz WHERE id=?", (cur.lastrowid,)).fetchone()
    finally:
        con.close()
    return {"ok": True, "attempt": dict(row)}


# --------------------------------------------------------- ask the notes
_TOKEN_RE = re.compile(r"[a-z0-9']+")


def _passages(content):
    ps = []
    for s in content.get("sections") or []:
        txt = _section_text(s)
        if txt:
            title = _clean(s.get("title")) or "Section"
            for i in range(0, len(txt), 700):
                chunk = txt[i: i + 700]
                if len(chunk) > 90:
                    ps.append({"title": title, "text": chunk})
    for t in content.get("key_terms") or []:
        if t.get("term"):
            ps.append({"title": "Key terms", "text": f"{_clean(t['term'])}: {_clean(t.get('definition',''))}"})
    if content.get("summary"):
        ps.append({"title": "Summary", "text": _clean(content["summary"])})
    return ps


def _score(passage, qtokens, idf):
    toks = set(_TOKEN_RE.findall(passage["text"].lower()))
    if not toks:
        return 0.0
    qset = set(qtokens)
    s = sum(idf.get(t, 1.0) for t in qset if t in toks)
    s *= 1.0 + 0.02 * len(toks & qset)
    title_toks = set(_TOKEN_RE.findall(passage["title"].lower()))
    s *= 1.0 + 0.4 * len(qset & title_toks)
    return s


def _retrieve(passages, question, k=4):
    qtokens = [t for t in _TOKEN_RE.findall(question.lower()) if len(t) > 2]
    if not qtokens:
        return passages[:k]
    df = {}
    for p in passages:
        for t in set(_TOKEN_RE.findall(p["text"].lower())):
            df[t] = df.get(t, 0) + 1
    idf = {t: math.log(1 + len(passages) / df[t]) for t in df}
    scored = sorted(((_score(p, qtokens, idf), p) for p in passages), key=lambda x: -x[0])
    return [p for s, p in scored[:k] if s > 0] or passages[:2]


def _local_answer(question, hits):
    lines = [f"From “{h['title']}”: {_cut(h['text'], 420)}" for h in hits[:3]]
    return "Here is what the notebook says:\n\n" + "\n\n".join(lines)


def qa_ask(note_id, body):
    question = _clean(body.get("question"))
    if len(question) < 3:
        raise ValueError("ask a longer question")
    r = _note(note_id)
    passages = _passages(r["content"])
    if not passages:
        raise ValueError("this note has no text passages to search")
    hits = _retrieve(passages, question)
    provider_used, answer = "local", _local_answer(question, hits)
    try:
        p = next((x for x in ap.load_config()["providers"] if ap.provider_available(x)), None)
    except Exception:
        p = None
    if p:
        ctx = "\n\n".join(f"[{h['title']}]\n{h['text']}" for h in hits)
        prompt = (f"You are a study tutor. Answer the student's question using ONLY the notebook "
                  f"passages below. Answer in 2-5 sentences, plain language. If the passages do "
                  f"not cover it, say so and answer from the passages' general topic.\n\n"
                  f"Question: {question}\n\nNotebook title: {r['title']}\n\nPassages:\n{ctx}")
        try:
            res = ap.call_provider(p, prompt, timeout=120)
            if res and res.get("text", "").strip():
                answer, provider_used = res["text"].strip(), p.get("id", "ai")
        except Exception:
            pass
    now = time.time()
    sources = [{"title": h["title"], "text": _cut(h["text"], 300)} for h in hits]
    con = _con()
    try:
        con.execute("INSERT INTO study_qa(note_id,question,answer,sources,provider,created_at)"
                    " VALUES(?,?,?,?,?,?)",
                    (note_id, question, answer, json.dumps(sources), provider_used, now))
        con.commit()
        rows = [dict(x) for x in con.execute(
            "SELECT id,question,answer,provider,created_at FROM study_qa WHERE note_id=?"
            " ORDER BY created_at DESC LIMIT 20", (note_id,)).fetchall()]
    finally:
        con.close()
    return {"ok": True, "answer": answer, "provider": provider_used,
            "sources": sources, "history": rows}


def qa_history(note_id):
    con = _con()
    try:
        rows = [dict(x) for x in con.execute(
            "SELECT id,question,answer,provider,created_at FROM study_qa WHERE note_id=?"
            " ORDER BY created_at DESC LIMIT 30", (note_id,)).fetchall()]
    finally:
        con.close()
    return {"history": rows}


# ------------------------------------------------------- notes editor
def note_edit(body):
    note_id = str(body.get("note_id") or "")
    edits = body.get("edits") or {}
    r = _note(note_id)
    content = r["content"]
    if not content:
        raise ValueError("this note has no structured content to edit")
    con = _con()
    try:
        con.execute("INSERT INTO note_revisions(note_id,label,created_at,content_json) VALUES(?,?,?,?)",
                    (note_id, "before edit", time.time(), json.dumps(content, ensure_ascii=False)))
        title = _clean(edits.get("title")) or r["title"]
        one_liner = _clean(edits.get("one_liner")) or r["one_liner"] or ""
        sections = edits.get("sections") or []
        if isinstance(sections, list):
            for i, se in enumerate(sections):
                if i < len(content.get("sections") or []):
                    tgt = content["sections"][i]
                    if _clean(se.get("title")):
                        tgt["title"] = _clean(se["title"])
                    if se.get("text") is not None:
                        merged = []
                        kept = False
                        for b in tgt.get("blocks") or []:
                            if b.get("type") == "text" and not kept:
                                b = dict(b); b["text"] = str(se["text"]); kept = True
                            merged.append(b)
                        if not kept:
                            merged.append({"type": "text", "text": str(se["text"])})
                        tgt["blocks"] = merged
        content["title"] = title
        content["one_liner"] = one_liner
        now_iso = time.strftime("%Y-%m-%dT%H:%M:%S")
        con.execute("UPDATE notes SET title=?, one_liner=?, content_json=?, updated_at=? WHERE id=?",
                    (title, one_liner, json.dumps(content, ensure_ascii=False), now_iso, note_id))
        # keep derived cards fresh with the edited text
        con.execute("UPDATE study_cards SET front=?, back=? WHERE note_id=? AND kind='term' AND front=?",
                    (f"Define: {title}", one_liner or title, note_id, f"Define: {r['title']}"))
        con.commit()
        revs = [dict(x) for x in con.execute(
            "SELECT id,label,created_at FROM note_revisions WHERE note_id=? ORDER BY created_at DESC",
            (note_id,)).fetchall()]
    finally:
        con.close()
    return {"ok": True, "title": title, "one_liner": one_liner, "revisions": revs}


def note_revisions(note_id):
    con = _con()
    try:
        rows = [dict(x) for x in con.execute(
            "SELECT id,label,created_at FROM note_revisions WHERE note_id=?"
            " ORDER BY created_at DESC", (note_id,)).fetchall()]
    finally:
        con.close()
    return {"revisions": rows}


def note_restore(body):
    note_id = str(body.get("note_id") or "")
    rev_id = int(body.get("revision_id") or 0)
    con = _con()
    try:
        rev = con.execute("SELECT * FROM note_revisions WHERE id=? AND note_id=?",
                          (rev_id, note_id)).fetchone()
        if not rev:
            raise ValueError("revision not found")
        cur = con.execute("SELECT content_json FROM notes WHERE id=?", (note_id,)).fetchone()
        con.execute("INSERT INTO note_revisions(note_id,label,created_at,content_json) VALUES(?,?,?,?)",
                    (note_id, "before restore", time.time(), cur["content_json"]))
        content = json.loads(rev["content_json"])
        now_iso = time.strftime("%Y-%m-%dT%H:%M:%S")
        con.execute("UPDATE notes SET title=?, one_liner=?, content_json=?, updated_at=? WHERE id=?",
                    (content.get("title", ""), content.get("one_liner", ""),
                     rev["content_json"], now_iso, note_id))
        con.execute("DELETE FROM note_revisions WHERE id=?", (rev_id,))
        con.commit()
    finally:
        con.close()
    return {"ok": True, "restored": rev_id}


# ------------------------------------------------------------- overview
def study_overview():
    now = time.time()
    day_start = now - (time.time() % DAY)  # last 24h window
    con = _con()
    try:
        cards_total = con.execute("SELECT COUNT(*) c FROM study_cards").fetchone()["c"]
        due_now = con.execute("SELECT COUNT(*) c FROM study_cards WHERE due<=? AND reps>0",
                              (now,)).fetchone()["c"]
        new_cards = con.execute("SELECT COUNT(*) c FROM study_cards WHERE reps=0").fetchone()["c"]
        reviews_24h = con.execute("SELECT COUNT(*) c FROM study_reviews WHERE reviewed_at>?",
                                  (day_start,)).fetchone()["c"]
        decks = [dict(x) for x in con.execute("""
            SELECT n.id note_id, n.title, n.one_liner, n.platform, n.course, n.teacher,
                   n.lecture_id, COUNT(c.id) cards,
                   SUM(CASE WHEN c.due<=? AND c.reps>0 THEN 1 ELSE 0 END) due,
                   SUM(CASE WHEN c.reps=0 THEN 1 ELSE 0 END) fresh
            FROM notes n JOIN study_cards c ON c.note_id=n.id
            GROUP BY n.id ORDER BY due DESC, cards DESC""", (now,)).fetchall()]
        # also list notes without decks yet (candidates to generate)
        no_deck = [dict(x) for x in con.execute("""
            SELECT n.id note_id, n.title, n.one_liner, n.platform, n.course, n.teacher, n.lecture_id
            FROM notes n WHERE NOT EXISTS(SELECT 1 FROM study_cards c WHERE c.note_id=n.id)
            ORDER BY n.updated_at DESC LIMIT 12""").fetchall()]
        recent = [dict(x) for x in con.execute("""
            SELECT r.grade, r.reviewed_at, c.front, c.note_id, n.title
            FROM study_reviews r JOIN study_cards c ON c.id=r.card_id
                 LEFT JOIN notes n ON n.id=c.note_id
            ORDER BY r.reviewed_at DESC LIMIT 12""").fetchall()]
        quizzes = [dict(x) for x in con.execute("""
            SELECT q.id, q.note_id, q.score, q.total, q.created_at, n.title
            FROM study_quiz q LEFT JOIN notes n ON n.id=q.note_id
            ORDER BY q.created_at DESC LIMIT 8""").fetchall()]
        best = {}
        for row in con.execute("SELECT note_id, MAX(score*100.0/total) b FROM study_quiz GROUP BY note_id"):
            best[row["note_id"]] = round(row["b"])
        for d in decks:
            d["quiz_best"] = best.get(d["note_id"])
    finally:
        con.close()
    # streak: consecutive days ending today/yesterday with reviews
    def _day(t):
        return time.strftime("%Y-%m-%d", time.localtime(t))
    today = _day(now); yest = _day(now - DAY)
    streak = 0
    daysets = None
    con = _con()
    try:
        daysets = {row["d"] for row in con.execute(
            "SELECT DISTINCT date(reviewed_at,'unixepoch','localtime') d FROM study_reviews")}
    finally:
        con.close()
    d = today if today in daysets else (yest if yest in daysets else None)
    while d and d in daysets:
        streak += 1
        d = time.strftime("%Y-%m-%d", time.localtime(time.mktime(time.strptime(d, "%Y-%m-%d")) - DAY))
    return {
        "stats": {"cards": cards_total, "due": due_now, "new": new_cards,
                  "reviews_24h": reviews_24h, "streak": streak,
                  "decks": len(decks), "quiz_attempts": len(quizzes)},
        "decks": decks, "no_deck": no_deck, "recent": recent, "quizzes": quizzes,
    }


def cards_export(q=None):
    con = _con()
    try:
        rows = con.execute("""
            SELECT n.title note_title, c.front, c.back FROM study_cards c
            LEFT JOIN notes n ON n.id=c.note_id""").fetchall()
    finally:
        con.close()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Deck", "Front", "Back"])
    for r in rows:
        w.writerow([(r["note_title"] or "StudyHub").replace('"', "'"),
                     r["front"], r["back"].replace("\n", " ")])
    return buf.getvalue()


if __name__ == "__main__":
    print(json.dumps(study_overview(), indent=2)[: 1500])
