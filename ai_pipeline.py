#!/usr/bin/env python3
"""StudyHub AI Notes pipeline: storage, job queue, evidence extraction, multi-AI panel, merge.

Data lives outside library.sqlite (which build_db.py rebuilds):
  ai_notes.sqlite          notes, jobs, completions, merged
  ai_notes/<note_id>/      notebook.pdf, preview.png, notebook.html, assets/, content.json...
  ai_notes/merged/<id>/    merged notebook.pdf + preview.png + assets/
  cache/ai/jobs/<job_id>/  temporary video/audio (removed when a job ends)
  cache/ai/evidence/       cached transcripts + frames + OCR per lecture
  cache/ai/images/         Openverse illustration cache
  ai_config.json           provider keys + settings (managed by ai_providers.py)
"""
import hashlib, json, os, re, shutil, sqlite3, threading, time, traceback, uuid

import ai_agents as ag
import ai_evidence as ev
import ai_providers as ap
import ai_render as ar

BASE = os.path.dirname(os.path.abspath(__file__))
LIB_DB = os.path.join(BASE, "library.sqlite")
AI_DIR = os.path.join(BASE, "ai_notes")
MERGED_DIR = os.path.join(AI_DIR, "merged")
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
AI_CACHE = os.path.join(BASE, "cache", "ai")
JOBS_CACHE = os.path.join(AI_CACHE, "jobs")
for _d in (AI_DIR, MERGED_DIR, JOBS_CACHE, ev.EVIDENCE_CACHE, ev.IMAGE_CACHE):
    os.makedirs(_d, exist_ok=True)

AI_MAX = 2
PLAT_NAMES = {"pw": "Physics Wallah", "una": "Unacademy", "apna": "Apna College"}
TERMINAL = ("done", "error", "cancelled")

STEP_LABELS = {
    # note generation (labels are type-neutral; the per-step detail line says what happened)
    "download": "Get the lecture material",
    "audio": "Prepare the transcript input",
    "transcribe": "Turn the lecture into text",
    "frames": "Sample lecture frames",
    "ocr": "Read slides, board & code",
    "analyst": "Analyst AI studies the lecture",
    "writer": "Writer AI drafts the notes",
    "reviewer": "Reviewer AI fact-checks the draft",
    "editor": "Editor AI finalises the notes",
    "media": "Attach frames & find illustrations",
    "render": "Typeset the handwritten PDF",
    "save": "Save to your library",
    # merge
    "prepare": "Load the selected lecture notes",
    "normalise": "Structure the notes",
}
NOTE_STEPS = ["download", "audio", "transcribe", "frames", "ocr", "analyst", "writer", "reviewer", "editor", "media", "render", "save"]
MERGE_STEPS = ["prepare", "analyst", "writer", "reviewer", "editor", "media", "render", "save"]

_DB_LOCK = threading.RLock()
_JOBS_LOCK = threading.RLock()
_CANCEL = {}
_THREADS = {}
_GEN_SEM = threading.Semaphore(AI_MAX)


def log(*a):
    print("[ai]", *a, flush=True)


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def clock(sec):
    return ev.fmt_clock(sec)


# --------------------------------------------------------------------------- database
def _con():
    con = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def _rows(sql, args=()):
    con = _con()
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()


def _row(sql, args=()):
    rs = _rows(sql, args)
    return rs[0] if rs else None


def _exec(sql, args=()):
    con = _con()
    try:
        cur = con.execute(sql, args)
        con.commit()
        return cur.lastrowid
    finally:
        con.close()


def _init_db():
    con = _con()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS jobs (
      id TEXT PRIMARY KEY, kind TEXT NOT NULL, status TEXT NOT NULL, stage TEXT DEFAULT '', progress REAL DEFAULT 0,
      message TEXT DEFAULT '', error TEXT DEFAULT '', lecture_id INTEGER, note_id TEXT, merge_id TEXT,
      created_at TEXT, updated_at TEXT, started_at TEXT, finished_at TEXT, cancel INTEGER DEFAULT 0,
      steps_json TEXT DEFAULT '[]', events_json TEXT DEFAULT '[]', meta_json TEXT DEFAULT '{}'
    );
    CREATE TABLE IF NOT EXISTS notes (
      id TEXT PRIMARY KEY, lecture_id INTEGER UNIQUE, platform TEXT, platform_label TEXT, course_uid TEXT, course TEXT,
      teacher TEXT, subject TEXT, goal TEXT, lecture_title TEXT, title TEXT, one_liner TEXT, duration_sec REAL,
      link_type TEXT, theme TEXT, language TEXT, source TEXT, created_at TEXT, updated_at TEXT, generated_at TEXT,
      pdf_pages INTEGER DEFAULT 0, frames_used INTEGER DEFAULT 0, images_used INTEGER DEFAULT 0,
      panel_json TEXT DEFAULT '{}', meta_json TEXT DEFAULT '{}', content_json TEXT DEFAULT '{}',
      assets_json TEXT DEFAULT '{}', evidence_json TEXT DEFAULT '{}', user_notes_json TEXT DEFAULT '[]'
    );
    CREATE TABLE IF NOT EXISTS completions (
      lecture_id INTEGER PRIMARY KEY, completed_at TEXT, updated_at TEXT, source TEXT,
      user_notes_json TEXT DEFAULT '[]', last_note_id TEXT
    );
    CREATE TABLE IF NOT EXISTS merged (
      id TEXT PRIMARY KEY, title TEXT, subtitle TEXT, course TEXT, note_ids_json TEXT, note_count INTEGER,
      job_id TEXT, status TEXT, error TEXT, created_at TEXT, updated_at TEXT, generated_at TEXT,
      pdf_pages INTEGER DEFAULT 0, panel_json TEXT DEFAULT '{}', meta_json TEXT DEFAULT '{}',
      content_json TEXT DEFAULT '{}', assets_json TEXT DEFAULT '{}', theme TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_notes_lecture ON notes(lecture_id);
    CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
    """)
    # Anything still marked active belongs to a previous server process.
    now = now_iso()
    con.execute("UPDATE jobs SET status='error', error='Interrupted by server restart', message='Interrupted', finished_at=?, updated_at=? WHERE status IN ('queued','running')", (now, now))
    con.execute("UPDATE merged SET status='error', error='Interrupted by server restart', updated_at=? WHERE status IN ('queued','generating')", (now,))
    con.commit()
    con.close()
    # stale temp dirs from interrupted jobs
    try:
        for name in os.listdir(JOBS_CACHE):
            shutil.rmtree(os.path.join(JOBS_CACHE, name), ignore_errors=True)
        for name in os.listdir(AI_DIR):
            if name.startswith(".stage_") or name.startswith(".old_"):
                shutil.rmtree(os.path.join(AI_DIR, name), ignore_errors=True)
        for name in os.listdir(MERGED_DIR):
            if name.startswith(".stage_") or name.startswith(".old_"):
                shutil.rmtree(os.path.join(MERGED_DIR, name), ignore_errors=True)
    except Exception:
        pass


_init_db()


def _lib_lec(lecture_id):
    try:
        con = sqlite3.connect(f"file:{LIB_DB}?mode=ro", uri=True, timeout=20)
        con.row_factory = sqlite3.Row
        try:
            r = con.execute("SELECT * FROM lectures WHERE id=?", (int(lecture_id),)).fetchone()
            return dict(r) if r else None
        finally:
            con.close()
    except Exception:
        return None


def _lec_or_raise(lecture_id):
    try:
        lid = int(lecture_id)
    except Exception:
        raise ValueError("invalid lecture id")
    lec = _lib_lec(lid)
    if not lec:
        raise ValueError(f"lecture {lid} not found in the library")
    return lec


# --------------------------------------------------------------------------- jobs
def _job_row(jid):
    return _row("SELECT * FROM jobs WHERE id=?", (jid,))


def _job_public(row, full=False):
    if not row:
        return None
    if isinstance(row, sqlite3.Row):
        row = dict(row)
    try:
        steps = json.loads(row.get("steps_json") or "[]")
    except Exception:
        steps = []
    try:
        events = json.loads(row.get("events_json") or "[]")
    except Exception:
        events = []
    try:
        meta = json.loads(row.get("meta_json") or "{}")
    except Exception:
        meta = {}
    active = row.get("status") not in TERMINAL
    return {
        "id": row["id"], "kind": row["kind"], "status": row["status"], "stage": row.get("stage") or "",
        "progress": round(float(row.get("progress") or 0), 1), "message": row.get("message") or "",
        "error": row.get("error") or "", "lecture_id": row.get("lecture_id"), "note_id": row.get("note_id"),
        "merge_id": row.get("merge_id"), "created_at": row.get("created_at"), "updated_at": row.get("updated_at"),
        "started_at": row.get("started_at"), "finished_at": row.get("finished_at"), "active": active,
        "steps": steps, "events": events, "meta": meta,
    }


def _set_job(jid, **kw):
    if not kw:
        return
    cols = ", ".join(f"{k}=?" for k in kw)
    vals = list(kw.values()) + [now_iso(), jid]
    _exec(f"UPDATE jobs SET {cols}, updated_at=? WHERE id=?", vals)


_LABEL_ROLE = {"analyst": "Analyst", "writer": "Writer", "reviewer": "Reviewer", "editor": "Editor"}


class JobCtx:
    """Cancellation + progress/steps/events writer for one background job."""

    def __init__(self, jid, steps, events=None, stage="", pct=0.0):
        self.job_id = jid
        self.cancel = _CANCEL[jid]
        self.lock = threading.RLock()
        self.steps = steps
        self.events = events or []
        self.current_stage = stage
        self.stage_pct = float(pct or 0)
        self._last_flush = 0.0

    def check(self):
        if self.cancel.is_set():
            raise InterruptedError("cancelled")

    def step(self, key):
        for s in self.steps:
            if s["key"] == key:
                return s
        s = {"key": key, "label": STEP_LABELS.get(key, key.replace("_", " ").title()), "status": "pending", "detail": ""}
        self.steps.append(s)
        return s

    def step_reset(self, key, detail="Waiting…"):
        with self.lock:
            s = self.step(key)
            s["status"] = "running"; s["detail"] = detail
            self.current_stage = key
            self._flush(force=True)

    def _flush(self, force=False):
        now = time.time()
        if not force and now - self._last_flush < 0.3:
            return
        self._last_flush = now
        try:
            _exec("UPDATE jobs SET stage=?, progress=?, message=?, steps_json=?, events_json=?, updated_at=? WHERE id=?",
                  (self.current_stage, round(max(0.0, min(100.0, self.stage_pct)), 1), self._message,
                   json.dumps(self.steps, ensure_ascii=False), json.dumps(self.events[-40:], ensure_ascii=False), now_iso(), self.job_id))
        except Exception as e:
            log("job flush failed", e)

    _message = ""

    def set_stage(self, stage, pct=None, message="", keep_done=False):
        self.check()
        with self.lock:
            if stage != self.current_stage:
                old = self.step(self.current_stage) if self.current_stage else None
                if old and old.get("status") == "running":
                    old["status"] = "done"
                elif old and old.get("status") == "error" and keep_done:
                    old["status"] = "error"
                self.current_stage = stage
            s = self.step(stage)
            if s.get("status") != "error":
                s["status"] = "running"
            if message:
                s["detail"] = message[:200]
                self._message = message[:200]
                self._active_detail = message[:200]
            if pct is not None:
                self.stage_pct = max(self.stage_pct, float(pct)) if stage == self.current_stage else float(pct)
                self.stage_pct = float(pct)
            self._flush(force=(stage != getattr(self, "_flushed_stage", None)))
            self._flushed_stage = stage

    def mark_step(self, key, status, detail=None):
        with self.lock:
            s = self.step(key)
            s["status"] = status
            if detail is not None:
                s["detail"] = str(detail)[:220]
            if status == "running":
                self.current_stage = key
            self._flush(force=True)

    def role_start(self, role, prov):
        self.check()
        with self.lock:
            s = self.step(role)
            if role != self.current_stage:
                old = self.step(self.current_stage) if self.current_stage else None
                if old and old.get("status") == "running":
                    old["status"] = "done"
                self.current_stage = role
            s["status"] = "running"
            s["detail"] = f"{prov.get('label') or prov.get('id')} is thinking…"
            self._message = f"{_LABEL_ROLE.get(role, role)} AI ({prov.get('label') or prov.get('id')}) is working…"
            self._flush(force=True)

    def role_done(self, role, rec, error=None):
        with self.lock:
            s = self.step(role)
            label = rec.get("label") or rec.get("provider_id") or "AI"
            ok = bool(rec.get("ok"))
            if ok:
                s["status"] = "done"
                s["detail"] = f"{label} · {rec.get('duration_ms', 0) / 1000.0:.1f}s"
            else:
                s["status"] = "error"
                s["detail"] = f"{label} failed: {(error or rec.get('error') or '')[:130]}"
            evt = {"ts": time.strftime("%H:%M:%S"), "role": role, "role_label": _LABEL_ROLE.get(role, role),
                   "provider_id": rec.get("provider_id"), "label": label, "model": rec.get("model") or "",
                   "type": rec.get("type") or "", "ok": ok, "duration_ms": rec.get("duration_ms", 0),
                   "chars": rec.get("chars", 0), "error": (error or rec.get("error") or "")[:240] if not ok else ""}
            self.events.append(evt)
            self._message = self._message  # unchanged
            self._flush(force=True)

    def complete(self, message="Done"):
        with self.lock:
            if self.current_stage:
                s = self.step(self.current_stage)
                if s.get("status") == "running":
                    s["status"] = "done"
            self.stage_pct = 100
            self._message = message
            _exec("UPDATE jobs SET status='done', stage=?, progress=100, message=?, error='', steps_json=?, events_json=?, finished_at=?, updated_at=? WHERE id=?",
                  (self.current_stage, message, json.dumps(self.steps, ensure_ascii=False), json.dumps(self.events[-40:], ensure_ascii=False), now_iso(), now_iso(), self.job_id))


def _ctx_for(jid):
    row = _job_row(jid)
    try:
        steps = json.loads(row.get("steps_json") or "[]")
    except Exception:
        steps = []
    try:
        events = json.loads(row.get("events_json") or "[]")
    except Exception:
        events = []
    ctx = JobCtx(jid, steps, events, row.get("stage") or "", row.get("progress") or 0)
    ctx._message = row.get("message") or ""
    return ctx


def _new_steps(keys):
    return [{"key": k, "label": STEP_LABELS.get(k, k), "status": "pending", "detail": "Waiting…"} for k in keys]


def _create_job(kind, steps, meta, lecture_id=None, note_id=None, merge_id=None):
    jid = "j_" + uuid.uuid4().hex[:10]
    now = now_iso()
    _CANCEL[jid] = threading.Event()
    _exec("""INSERT INTO jobs(id,kind,status,stage,progress,message,lecture_id,note_id,merge_id,created_at,updated_at,steps_json,events_json,meta_json)
             VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
          (jid, kind, "queued", "", 0, "Queued…", lecture_id, note_id, merge_id, now, now,
           json.dumps(steps, ensure_ascii=False), "[]", json.dumps(meta or {}, ensure_ascii=False)))
    return jid


def _step_state(jid, key, status, detail=None):
    """Used before the worker thread has acquired a slot (queued state)."""
    try:
        row = _job_row(jid)
        steps = json.loads(row.get("steps_json") or "[]")
        for s in steps:
            if s["key"] == key:
                s["status"] = status
                if detail is not None:
                    s["detail"] = detail
        _exec("UPDATE jobs SET steps_json=?, updated_at=? WHERE id=?", (json.dumps(steps, ensure_ascii=False), now_iso(), jid))
    except Exception:
        pass


def _launch(jid, target, args):
    def runner():
        acquired = False
        row = _job_row(jid)
        if not row:
            return
        try:
            # wait for a generation slot while staying cancellable
            while True:
                if _CANCEL[jid].is_set():
                    raise InterruptedError("cancelled")
                if _GEN_SEM.acquire(timeout=0.4):
                    acquired = True
                    break
            if _CANCEL[jid].is_set():
                raise InterruptedError("cancelled")
            if not _job_row(jid):
                raise InterruptedError("cancelled")
            _set_job(jid, status="running", started_at=now_iso(), message="Starting…")
            target(jid, *args)
        except InterruptedError:
            _set_job(jid, status="cancelled", error="Cancelled by user", message="Cancelled", finished_at=now_iso())
            _mark_steps_cancelled(jid)
        except Exception as e:
            traceback.print_exc()
            msg = str(e) or e.__class__.__name__
            _set_job(jid, status="error", error=msg[:700], message="Failed", finished_at=now_iso())
            _mark_steps_cancelled(jid, error=msg[:200])
        finally:
            if acquired:
                _GEN_SEM.release()
            _CANCEL.pop(jid, None)
            _THREADS.pop(jid, None)

    th = threading.Thread(target=runner, name="ai-" + jid, daemon=True)
    _THREADS[jid] = th
    th.start()


def _mark_steps_cancelled(jid, error=None):
    try:
        row = _job_row(jid)
        if not row:
            return
        steps = json.loads(row.get("steps_json") or "[]")
        for s in steps:
            if s["status"] == "running":
                s["status"] = "error" if error else "pending"
                if error:
                    s["detail"] = error
        _exec("UPDATE jobs SET steps_json=?, updated_at=? WHERE id=?", (json.dumps(steps, ensure_ascii=False), now_iso(), jid))
    except Exception:
        pass


# --------------------------------------------------------------------------- meta helpers
def _lecture_number(lec):
    """1-based position of this lecture inside its course (by date, then id)."""
    try:
        con = sqlite3.connect(f"file:{LIB_DB}?mode=ro", uri=True, timeout=20)
        try:
            if lec.get("course_uid"):
                rows = con.execute(
                    "SELECT id FROM lectures WHERE platform=? AND course_uid=? ORDER BY date ASC, id ASC",
                    (lec.get("platform") or "", lec.get("course_uid") or "")).fetchall()
            else:
                rows = con.execute(
                    "SELECT id FROM lectures WHERE platform=? AND course=? ORDER BY date ASC, id ASC",
                    (lec.get("platform") or "", lec.get("course") or "")).fetchall()
            ids = [r[0] for r in rows]
            if lec["id"] in ids:
                return ids.index(lec["id"]) + 1
            return len(ids) + 1 if ids else 1
        finally:
            con.close()
    except Exception:
        return 1


def _meta_from_lecture(lec):
    dur = float(lec.get("duration_sec") or 0)
    ld = lec.get("date") or ""
    num = _lecture_number(lec)
    return {
        "lecture_number": num, "lecture_label": f"Lecture {num}",
        "lecture_id": lec["id"], "lecture_title": lec.get("title") or "Lecture",
        "title": lec.get("title") or "Lecture", "platform": lec.get("platform") or "",
        "platform_label": PLAT_NAMES.get(lec.get("platform") or "", lec.get("platform") or ""),
        "course": lec.get("course") or "", "course_uid": lec.get("course_uid") or "",
        "teacher": lec.get("teacher") or "", "subject": lec.get("subject") or "",
        "goal": lec.get("goal") or "", "duration_sec": dur, "duration_label": clock(dur),
        "date": ld, "lecture_date": _pretty_date(ld), "link_type": lec.get("link_type") or "",
    }


def _pretty_date(d):
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", d or "")
    if not m:
        return ""
    try:
        return time.strftime("%d %b %Y", time.strptime(m.group(0), "%Y-%m-%d"))
    except Exception:
        return d


def _viewer_url_path(lecture_id, platform=""):
    return f"/?lecture={int(lecture_id)}#/watch/{int(lecture_id)}"


def _norm_user_notes(v):
    out = []
    if not isinstance(v, list):
        return out
    for n in v[:120]:
        if not isinstance(n, dict):
            continue
        txt = re.sub(r"\s+", " ", str(n.get("text") or "")).strip()
        if not txt:
            continue
        try:
            t = float(n.get("t") if n.get("t") is not None else (n.get("timestamp") or 0))
        except Exception:
            t = 0.0
        out.append({"t": round(max(0.0, t), 2), "text": txt[:2000],
                    "kind": "bookmark" if n.get("kind") == "bookmark" else "note"})
    return out


# --------------------------------------------------------------------------- evidence (cached per lecture)
def _cache_key(lec):
    h = hashlib.sha1((str(lec.get("link_type")) + "|" + str(lec.get("play_url"))).encode()).hexdigest()[:10]
    return f"lec_{lec['id']}_{h}"


def _load_cached_transcript(cache_dir, model):
    p = os.path.join(cache_dir, "transcript.json")
    if not os.path.isfile(p):
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            c = json.load(f)
        if c.get("model") == model and c.get("segments"):
            return c
    except Exception:
        pass
    return None


def _frames_cache_ok(frames_dir, max_frames):
    p = os.path.join(frames_dir, "frames.json")
    if not os.path.isfile(p):
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            meta = json.load(f)
        if not isinstance(meta, list) or not meta or len(meta) > max(2, int(max_frames)) + 3:
            return None
        for m in meta:
            if "ocr" not in m or "blank" not in m:
                return None
            if not os.path.isfile(os.path.join(frames_dir, m["file"])):
                return None
        return meta
    except Exception:
        return None


def _build_evidence(lec, meta, settings, ctx, workdir, user_notes=None):
    include_frames = bool(settings.get("include_frames", True))
    max_frames = int(settings.get("max_frames") or 36)
    is_doc = (lec.get("link_type") or "") in ev.DOC_TYPES
    needs_frames = include_frames and (lec.get("link_type") == "PDF" or not is_doc)
    model = "document" if is_doc else (settings.get("whisper_model") or "base")
    mode = (settings.get("evidence_mode") or "stream").lower()
    cache_dir = os.path.join(ev.EVIDENCE_CACHE, _cache_key(lec))
    frames_dir = os.path.join(cache_dir, "frames")
    os.makedirs(frames_dir, exist_ok=True)
    tr = _load_cached_transcript(cache_dir, model)
    cached_frames = _frames_cache_ok(frames_dir, max_frames) if needs_frames else []
    if tr and (not needs_frames or cached_frames):
        ctx.mark_step("download", "done", "Reused cached lecture evidence")
        if is_doc:
            ctx.mark_step("audio", "done", "No audio — this lecture is a document")
            ctx.mark_step("transcribe", "done", f"{len(tr['segments'])} text chunks (cached)")
        else:
            ctx.mark_step("audio", "done", "Reused cached audio transcript")
            ctx.mark_step("transcribe", "done", f"{len(tr['segments'])} segments (cached)")
        if needs_frames:
            if cached_frames:
                ctx.mark_step("frames", "done", f"{len(cached_frames)} frames (cached)")
                ctx.mark_step("ocr", "done", "OCR (cached)")
            elif not include_frames:
                ctx.mark_step("frames", "done", "Skipped (frames disabled in settings)")
                ctx.mark_step("ocr", "done", "Skipped")
        else:
            ctx.mark_step("frames", "done", "No frames needed for this lecture type")
            ctx.mark_step("ocr", "done", "Skipped")
        ctx.set_stage("analyst", 54, "Evidence ready (cached)")
        evid = {"transcript": tr, "frames": cached_frames if needs_frames else [], "frames_dir": frames_dir,
                "sheets": [], "user_notes": user_notes or [], "workdir": workdir, "lecture": lec,
                "mode": "cached"}
        return _finish_sheets(evid, needs_frames, frames_dir, ctx)
    dur = float(lec.get("duration_sec") or 0)
    # ---- DOCUMENT LECTURES (PDF / Text): the document IS the lecture — no audio,
    # no video, the text layer plus rendered pages are the evidence.
    if is_doc:
        try:
            doc = ev.fetch_document(lec, workdir, ctx=ctx)
        except InterruptedError:
            raise
        except Exception as e:
            ctx.mark_step("download", "error", f"Document fetch failed ({str(e)[:110]})")
            raise
        ctx.mark_step("download", "done", doc["label"])
        ctx.mark_step("audio", "done", "No audio track — this lecture is a document")
        if not tr:
            tr = ev.doc_transcript(doc)
            os.makedirs(cache_dir, exist_ok=True)
            with open(os.path.join(cache_dir, "transcript.json.tmp"), "w", encoding="utf-8") as f:
                json.dump(tr, f, ensure_ascii=False)
            os.replace(os.path.join(cache_dir, "transcript.json.tmp"), os.path.join(cache_dir, "transcript.json"))
        ctx.mark_step("transcribe", "done", f"{len(tr['segments'])} text chunks · {len(tr['text'])} chars extracted")
        frames = []
        if lec.get("link_type") == "PDF" and include_frames:
            if cached_frames:
                frames = cached_frames
                ctx.mark_step("frames", "done", f"{len(frames)} pages (cached)")
                ctx.mark_step("ocr", "done", "PDF text layer already extracted")
            else:
                try:
                    frames = ev.doc_frames(doc["path"], frames_dir, min(max_frames, 24), cache_dir, ctx)
                    ctx.mark_step("frames", "done", f"{len(frames)} pages rendered for the AI panel")
                    ctx.mark_step("ocr", "done", "PDF text layer already extracted (no OCR needed)")
                except InterruptedError:
                    raise
                except Exception as e:
                    ctx.mark_step("frames", "error", f"Page rendering unavailable ({str(e)[:90]}) — notes continue from the text")
                    ctx.mark_step("ocr", "error", "Skipped")
        else:
            ctx.mark_step("frames", "done", "No frames needed for this lecture type")
            ctx.mark_step("ocr", "done", "Skipped")
        evid = {"transcript": tr, "frames": frames, "frames_dir": frames_dir, "sheets": [],
                "user_notes": user_notes or [], "workdir": workdir, "lecture": lec, "mode": "document",
                "doc_label": doc["label"]}
        return _finish_sheets(evid, include_frames and lec.get("link_type") == "PDF", frames_dir, ctx)
    # ---- ONLINE MODE (default): audio only from the stream, frames grabbed one by one.
    # The lecture video is NEVER downloaded to disk.
    if mode != "download":
        audio_path, audio_note = None, ""
        try:
            audio_path, audio_note = ev.stream_audio(lec, workdir, ctx=ctx)
            ctx.mark_step("download", "done", audio_note)
        except InterruptedError:
            raise
        except Exception as e:
            ctx.mark_step("download", "error", f"Online audio streaming unavailable ({str(e)[:90]}) — falling back to full download")
            audio_path = None
        if audio_path:
            ctx.mark_step("audio", "done", "Ready — 16 kHz mono voice track")
            tr = ev.transcribe(audio_path, cache_dir, model, ctx=ctx)
            try: os.remove(audio_path)
            except OSError: pass
            ctx.mark_step("transcribe", "done", f"{len(tr['segments'])} segments · {len(tr['text'])} chars")
            frames = []
            if include_frames:
                if cached_frames:
                    ctx.mark_step("frames", "done", f"{len(cached_frames)} frames (cached)")
                    ctx.mark_step("ocr", "done", "OCR (cached)")
                    frames = cached_frames
                elif lec.get("link_type") in ("HLS", "WebM", "MP4"):
                    try:
                        frames = ev.extract_frames(lec.get("play_url"), dur or tr.get("duration") or 0, frames_dir,
                                                    max_frames, cache_dir, ctx, is_url=True)
                        ctx.mark_step("frames", "done", f"{len(frames)} frames fetched from the stream")
                        ctx.mark_step("ocr", "done", f"{sum(1 for f in frames if f.get('ocr'))} frames with readable text")
                    except InterruptedError:
                        raise
                    except Exception as e:
                        ctx.mark_step("frames", "error", f"Stream frames unavailable ({str(e)[:90]}) — notes continue from audio")
                        ctx.mark_step("ocr", "error", "Skipped")
                else:
                    ctx.mark_step("frames", "error", "Frames not streamable for this lecture type — notes continue from audio")
                    ctx.mark_step("ocr", "error", "Skipped")
            else:
                ctx.mark_step("frames", "done", "Skipped (frames disabled in settings)")
                ctx.mark_step("ocr", "done", "Skipped")
            evid = {"transcript": tr, "frames": frames, "frames_dir": frames_dir, "sheets": [],
                    "user_notes": user_notes or [], "workdir": workdir, "lecture": lec, "mode": "stream"}
            return _finish_sheets(evid, include_frames, frames_dir, ctx)
    # ---- LEGACY DOWNLOAD MODE (or streaming failed): full video download, then extract.
    video = ev.download_video(lec, workdir, ctx=ctx)
    ctx.mark_step("download", "done", f"Downloaded {os.path.getsize(video) / 1e6:.1f} MB")
    dur = dur or ev._ffprobe_duration(video) or 0.0
    if not tr:
        ctx.set_stage("audio", 26, "Decoding the audio track…")
        ctx.mark_step("audio", "done", "Audio decoded straight from the video file (mono 16 kHz)")
        tr = ev.transcribe(video, cache_dir, model, ctx=ctx)
        ctx.mark_step("transcribe", "done", f"{len(tr['segments'])} segments · {len(tr['text'])} chars")
    else:
        ctx.mark_step("audio", "done", "Reused cached audio transcript")
        ctx.mark_step("transcribe", "done", f"{len(tr['segments'])} segments (cached)")
    frames = []
    if include_frames:
        if cached_frames:
            ctx.mark_step("frames", "done", f"{len(cached_frames)} frames (cached)")
            ctx.mark_step("ocr", "done", "OCR (cached)")
            frames = cached_frames
        else:
            fr = ev.extract_frames(video, dur, frames_dir, max_frames, cache_dir, ctx)
            ctx.mark_step("frames", "done", f"{len(fr)} frames sampled")
            ctx.mark_step("ocr", "done", f"{sum(1 for f in fr if f.get('ocr'))} frames with readable text")
            frames = fr
    else:
        ctx.mark_step("frames", "done", "Skipped (frames disabled in settings)")
        ctx.mark_step("ocr", "done", "Skipped")
    try: os.remove(video)
    except OSError: pass
    evid = {"transcript": tr, "frames": frames, "frames_dir": frames_dir, "sheets": [],
            "user_notes": user_notes or [], "workdir": workdir, "lecture": lec, "mode": "download"}
    return _finish_sheets(evid, include_frames, frames_dir, ctx)


def _finish_sheets(evid, include_frames, frames_dir, ctx):
    sheets = []
    if include_frames and evid.get("frames"):
        try:
            sheets = ev.build_contact_sheets(evid["frames"], frames_dir, max_sheets=2, per_sheet=9, ctx=None)
        except Exception as e:
            log("contact sheet failed", e)
            sheets = []
    evid["sheets"] = sheets
    return evid


# --------------------------------------------------------------------------- note generation
def _evidence_summary(evidence):
    tr = evidence.get("transcript") or {}
    frames = evidence.get("frames") or []
    return {
        "transcript_segments": len(tr.get("segments") or []), "transcript_chars": len(tr.get("text") or ""),
        "transcript_language": tr.get("language") or "", "transcript_model": tr.get("model") or "",
        "frames": len(frames), "frames_read": sum(1 for f in frames if f.get("ocr")),
        "contact_sheets": len(evidence.get("sheets") or []),
        "user_notes": len(evidence.get("user_notes") or []),
        "mode": evidence.get("mode") or "",
    }


def _panel_public(panel_out):
    """Slim copy of panel_out for list/detail APIs (content stays in the PDF, not JSON)."""
    out = dict(panel_out)
    roles = {}
    for role, rec in (panel_out.get("roles") or {}).items():
        r = dict(rec)
        out_txt = r.pop("output", None)
        if out_txt is not None:
            r["output_chars"] = len(out_txt)
            r["output"] = out_txt if role in ("analyst", "reviewer") else ""
        roles[role] = r
    out["roles"] = roles
    return out


def _save_note_row(note_id, meta, content, assets, panel_out, stats, evidence, settings, source, lec, pages):
    now = now_iso()
    existing = _row("SELECT created_at FROM notes WHERE id=?", (note_id,))
    created = existing["created_at"] if existing else now
    # a previous different row for this lecture (should not normally happen)
    other = _row("SELECT id FROM notes WHERE lecture_id=? AND id<>?", (lec["id"], note_id))
    if other:
        try: shutil.rmtree(os.path.join(AI_DIR, other["id"]), ignore_errors=True)
        except Exception: pass
        _exec("DELETE FROM notes WHERE id=?", (other["id"],))
    evsum = _evidence_summary(evidence)
    evsum["stats"] = stats
    render_meta = dict(meta)
    render_meta["theme"] = settings.get("ink_style") or "blue"
    con = _con()
    con.execute("""INSERT INTO notes(id, lecture_id, platform, platform_label, course_uid, course, teacher, subject, goal,
        lecture_title, title, one_liner, duration_sec, link_type, theme, language, source, created_at, updated_at, generated_at,
        pdf_pages, frames_used, images_used, panel_json, meta_json, content_json, assets_json, evidence_json, user_notes_json)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET title=excluded.title, one_liner=excluded.one_liner, theme=excluded.theme,
          language=excluded.language, source=excluded.source, updated_at=excluded.updated_at, generated_at=excluded.generated_at,
          pdf_pages=excluded.pdf_pages, frames_used=excluded.frames_used, images_used=excluded.images_used,
          panel_json=excluded.panel_json, meta_json=excluded.meta_json, content_json=excluded.content_json,
          assets_json=excluded.assets_json, evidence_json=excluded.evidence_json, user_notes_json=excluded.user_notes_json""",
        (note_id, lec["id"], meta.get("platform"), meta.get("platform_label"), meta.get("course_uid"), meta.get("course"),
         meta.get("teacher"), meta.get("subject"), meta.get("goal"), meta.get("lecture_title"), content.get("title") or meta.get("lecture_title"),
         content.get("one_liner") or "", float(meta.get("duration_sec") or 0), meta.get("link_type"), render_meta["theme"],
         settings.get("language") or "English", source, created, now, now, int(pages or 0),
         int(stats.get("frames_used") or 0), int(stats.get("images_used") or 0),
         json.dumps(_panel_public(panel_out), ensure_ascii=False), json.dumps(render_meta, ensure_ascii=False),
         json.dumps(content, ensure_ascii=False), json.dumps(assets, ensure_ascii=False),
         json.dumps(evsum, ensure_ascii=False), json.dumps(evidence.get("user_notes") or [], ensure_ascii=False)))
    con.execute("UPDATE completions SET last_note_id=? WHERE lecture_id=?", (note_id, lec["id"]))
    con.commit(); con.close()



# --------------------------------------------------------------------------- branding scrub
_BRAND_WORDS = ("studyhub", "ai notes", "ai-generated", "ai generated", "chatgpt", "openai", "deepseek",
                "gemini", "claude", "anthropic", "openai codex", "opencode", "z.ai", "zai", "glm",
                "physics wallah", "unacademy", "apna college", "pw", "youtube", "channel")

def _scrub_text(t, names):
    """Remove batch/course/teacher/platform/AI names and frame references from a string."""
    if not isinstance(t, str) or not t:
        return t
    out = t
    for nm in names:
        if nm and len(nm) >= 3:
            out = re.sub(re.escape(nm), "", out, flags=re.I)
    for w in _BRAND_WORDS:
        out = re.sub(r"\b" + re.escape(w) + r"\b", "", out, flags=re.I)
    # frame / screenshot references
    out = re.sub(r"\b(as (seen|shown) (in|on) the (frame|screenshot|slide|screen)|in the (frame|screenshot)|"
                 r"the (frame|screenshot) (shows|at)|see (the )?(frame|screenshot)|"
                 r"from the (frame|screenshot))\b", "", out, flags=re.I)
    out = re.sub(r"\s{2,}", " ", out)
    out = re.sub(r"\s+([,.;:])", r"\1", out)
    return out.strip(" ,;:-—·")

def _scrub_block(b, names):
    if not isinstance(b, dict):
        return b
    for k in ("text", "title", "caption", "note", "formula", "code", "language"):
        if isinstance(b.get(k), str):
            b[k] = _scrub_text(b[k], names)
    if isinstance(b.get("items"), list):
        b["items"] = [_scrub_text(x, names) if isinstance(x, str) else x for x in b["items"]]
    if isinstance(b.get("headers"), list):
        b["headers"] = [_scrub_text(x, names) if isinstance(x, str) else x for x in b["headers"]]
    if isinstance(b.get("rows"), list):
        b["rows"] = [[_scrub_text(c, names) if isinstance(c, str) else c for c in row] for row in b["rows"]]
    if isinstance(b.get("nodes"), list):
        for n in b["nodes"]:
            if isinstance(n, dict):
                n["label"] = _scrub_text(n.get("label") or "", names)
                n["detail"] = _scrub_text(n.get("detail") or "", names)
    return b

def scrub_content(content, meta):
    """Guarantee the notebook carries no batch/course/teacher/platform/AI names and no frame blocks."""
    if not isinstance(content, dict):
        return content
    names = []
    for k in ("course", "teacher", "platform_label", "goal", "subject"):
        v = str(meta.get(k) or "").strip()
        if v and v.lower() not in ("(unspecified teacher)", "notices"):
            names.append(v)
    names = sorted(set(names), key=len, reverse=True)
    for k in ("title", "one_liner", "summary", "subtitle", "intro"):
        if isinstance(content.get(k), str):
            content[k] = _scrub_text(content[k], names)
    for k in ("learning_objectives", "revision_checklist", "connections"):
        if isinstance(content.get(k), list):
            content[k] = [_scrub_text(x, names) if isinstance(x, str) else x for x in content[k]]
    if isinstance(content.get("key_terms"), list):
        for t in content["key_terms"]:
            if isinstance(t, dict):
                t["term"] = _scrub_text(t.get("term") or "", names)
                t["definition"] = _scrub_text(t.get("definition") or "", names)
    if isinstance(content.get("exam_questions"), list):
        for q in content["exam_questions"]:
            if isinstance(q, dict):
                q["q"] = _scrub_text(q.get("q") or "", names)
                q["a"] = _scrub_text(q.get("a") or "", names)
    for sec_key in ("sections", "chapters"):
        for sec in content.get(sec_key) or []:
            if not isinstance(sec, dict):
                continue
            sec["title"] = _scrub_text(sec.get("title") or "", names)
            if isinstance(sec.get("lecture_titles"), list):
                sec["lecture_titles"] = [_scrub_text(x, names) if isinstance(x, str) else x for x in sec["lecture_titles"]]
            blocks = []
            for b in sec.get("blocks") or []:
                if isinstance(b, dict) and b.get("type") == "snapshot":
                    continue
                blocks.append(_scrub_block(b, names))
            sec["blocks"] = blocks
    content.pop("snapshots", None)
    return content

def _generate_worker(jid, lecture_id, note_id, user_notes, override_panel, source):
    ctx = _ctx_for(jid)
    lec = _lec_or_raise(lecture_id)
    meta = _meta_from_lecture(lec)
    if not user_notes:
        comp = _row("SELECT user_notes_json FROM completions WHERE lecture_id=?", (lec["id"],))
        if comp:
            try: user_notes = json.loads(comp.get("user_notes_json") or "[]")
            except Exception: user_notes = []
    settings = ap.load_config().get("settings") or {}
    wd = os.path.join(JOBS_CACHE, jid); os.makedirs(wd, exist_ok=True)
    stage_dir = os.path.join(AI_DIR, ".stage_" + jid)
    out_dir = os.path.join(AI_DIR, note_id)
    try:
        evidence = _build_evidence(lec, meta, settings, ctx, wd, user_notes=user_notes)
        ctx.set_stage("analyst", 54, "Analyst AI is studying the transcript, frames and your notes…")
        raw, panel_out = ag.run_note_panel(meta, evidence, settings, ctx, wd, override_panel)
        content = ar.normalize_content(raw, meta)
        content = scrub_content(content, meta)
        if not content.get("sections"):
            raise RuntimeError("The AI returned notes without any usable sections. Please regenerate.")
        ctx.stage_pct = max(ctx.stage_pct, 82)
        ctx.set_stage("media", 84, "Finishing the notes…")
        content, assets, stats = ag.attach_note_media(content, evidence, settings, ctx, stage_dir)
        if not content.get("sections"):
            raise RuntimeError("The generated notes had no renderable content after media processing.")
        panel_chips = {}
        for r in ap.ROLES:
            pr = (panel_out.get("panel") or {}).get(r) or {}
            panel_chips[r] = {"label": pr.get("label") or r, "id": pr.get("id") or ""}
        theme = settings.get("ink_style") or "blue"
        render_meta = dict(meta); render_meta["theme"] = theme
        ctx.mark_step("media", "done", f"{stats['images_used']} illustration(s)")
        ctx.set_stage("render", 92, "Typesetting the handwritten-style PDF…")
        os.makedirs(stage_dir, exist_ok=True)
        res = ar.render_note_pdf(content, render_meta, assets, panel_chips, stage_dir, theme)
        ctx.mark_step("render", "done", f"{res['pages']} handwritten page(s)")
        ctx.set_stage("save", 98, "Saving to your AI Notes library…")
        ctx.check()
        old_dir = None
        if os.path.isdir(out_dir):
            old_dir = os.path.join(AI_DIR, ".old_" + jid)
            shutil.move(out_dir, old_dir)
        shutil.move(stage_dir, out_dir)
        if old_dir:
            shutil.rmtree(old_dir, ignore_errors=True)
        for a in assets.values():
            p = a.get("path") or ""
            if p.startswith(stage_dir):
                a["path"] = out_dir + p[len(stage_dir):]
        _save_note_row(note_id, meta, content, assets, panel_out, stats, evidence, settings, source, lec, res["pages"])
        ctx.mark_step("save", "done", f"Saved · {res['pages']} pages")
        ctx.complete("Handwritten notes ready — open them in AI Notes")
    finally:
        shutil.rmtree(wd, ignore_errors=True)
        if os.path.isdir(stage_dir):
            shutil.rmtree(stage_dir, ignore_errors=True)


# --------------------------------------------------------------------------- merge worker
def _default_merge_title(notes):
    """A subject-based title — never the batch/course name."""
    subs = []
    for n in notes:
        for key in ("subject", "goal"):
            v = (n.get(key) or "").strip()
            if v and v.lower() not in ("notices", "(unspecified teacher)") and v not in subs:
                subs.append(v)
        if subs:
            break
    if subs:
        return subs[0] + " — Combined Notes"
    return "Combined Notes"


def _merge_course_label(notes):
    courses = []
    for n in notes:
        c = (n.get("course") or "").strip()
        if c and c not in courses:
            courses.append(c)
    if len(courses) == 1:
        return courses[0]
    if len(courses) > 1:
        return f"{len(courses)} courses"
    return "Mixed"


def _ordered_note_rows(rows):
    ids = [r["lecture_id"] for r in rows]
    dates = {}
    try:
        con = sqlite3.connect(f"file:{LIB_DB}?mode=ro", uri=True, timeout=20)
        try:
            qs = ",".join("?" * len(ids))
            for lid, dt in con.execute(f"SELECT id, date FROM lectures WHERE id IN ({qs})", ids):
                dates[lid] = dt or ""
        finally:
            con.close()
    except Exception:
        pass
    return sorted(rows, key=lambda r: ((r.get("course") or "").lower(), dates.get(r["lecture_id"], ""), int(r["lecture_id"] or 0)))


def _merge_worker(jid, merge_id, note_ids, title_override, instructions, override_panel):
    ctx = _ctx_for(jid)
    mrow = _row("SELECT * FROM merged WHERE id=?", (merge_id,))
    if not mrow:
        raise RuntimeError("merged notebook record missing")
    settings = ap.load_config().get("settings") or {}
    notes = []
    for nid in note_ids:
        r = _row("SELECT * FROM notes WHERE id=?", (nid,))
        if not r:
            raise RuntimeError("A selected note was deleted before the merge started")
        try:
            c = json.loads(r.get("content_json") or "{}")
        except Exception:
            c = {}
        notes.append({"id": r["id"], "title": r["title"] or r["lecture_title"], "lecture_title": r["lecture_title"],
                      "course": r.get("course") or "", "teacher": r.get("teacher") or "", "subject": r.get("subject") or "",
                      "platform": r.get("platform") or "", "platform_label": r.get("platform_label") or "",
                      "duration_sec": r.get("duration_sec") or 0, "content": c})
    ctx.set_stage("prepare", 5, f"Loading {len(notes)} selected lecture notes…")
    title = (title_override or "").strip() or _default_merge_title(notes)
    course_label = _merge_course_label(notes)
    slices = [{"title": n["title"] or n["lecture_title"], "course": n["course"]} for n in notes]
    meta_in = {"title": title, "course": course_label, "instructions": instructions or "", "notes": slices}
    wd = os.path.join(JOBS_CACHE, jid); os.makedirs(wd, exist_ok=True)
    stage_dir = os.path.join(MERGED_DIR, ".stage_" + jid)
    out_dir = os.path.join(MERGED_DIR, merge_id)
    try:
        secs = sum(len((n["content"].get("sections") or [])) for n in notes)
        ctx.mark_step("prepare", "done", f"{len(notes)} lectures · {secs} note sections loaded")
        ctx.set_stage("analyst", 16, "Planner AI is outlining the combined notebook…")
        raw, panel_out, fallback_used = ag.run_merge_panel(notes, meta_in, settings, ctx, wd, override_panel)
        content = None
        if not fallback_used and raw is not None:
            content = ar.normalize_merge(raw, slices, meta_in)
            if not content.get("chapters"):
                content = None
                fallback_used = True
        if content is None:
            panel_out["fallback_used"] = True
            content = ar.fallback_merge(notes, {**meta_in, "title": title})
            ctx.mark_step("media", "running", "Fallback merge selected")
        else:
            pass
        scrub_meta = {"course": course_label, "teacher": notes[0].get("teacher") if notes else "",
                      "platform_label": notes[0].get("platform_label") if notes else "",
                      "subject": notes[0].get("subject") if notes else "", "goal": notes[0].get("goal") if notes else ""}
        content = scrub_content(content, scrub_meta)
        if title_override:
            content["title"] = title_override
        if not content.get("subtitle"):
            content["subtitle"] = f"{len(notes)} lectures merged into one handwritten revision notebook"
        ctx.set_stage("media", 84, "Finding illustrations for the merged notebook…")
        content, assets = ag.attach_merge_media(content, settings, ctx, stage_dir)
        if not content.get("chapters"):
            raise RuntimeError("The merged notebook ended up with no chapters")
        ctx.mark_step("media", "done", f"{len(assets)} illustration(s)")
        theme = settings.get("ink_style") or "blue"
        render_meta = {"title": content["title"], "subtitle": content.get("subtitle") or "", "theme": theme,
                       "course": "", "date_label": "",
                       "notes": [{"title": n["title"] or n["lecture_title"], "course": ""} for n in notes]}
        ctx.set_stage("render", 92, "Typesetting the combined handwritten PDF…")
        os.makedirs(stage_dir, exist_ok=True)
        res = ar.render_merge_pdf(content, render_meta, assets, panel_out, stage_dir, theme)
        ctx.mark_step("render", "done", f"{res['pages']} handwritten page(s)")
        ctx.set_stage("save", 98, "Saving the combined notebook…")
        ctx.check()
        old_dir = None
        if os.path.isdir(out_dir):
            old_dir = os.path.join(MERGED_DIR, ".old_" + jid)
            shutil.move(out_dir, old_dir)
        shutil.move(stage_dir, out_dir)
        if old_dir:
            shutil.rmtree(old_dir, ignore_errors=True)
        for a in assets.values():
            p = a.get("path") or ""
            if p.startswith(stage_dir):
                a["path"] = out_dir + p[len(stage_dir):]
        now = now_iso()
        meta_full = {"title": content["title"], "course": course_label, "date_label": render_meta["date_label"],
                     "notes": render_meta["notes"], "subtitle": content.get("subtitle") or "",
                     "stats": {"pages": res["pages"], "images": len(assets)}, "instructions": instructions or "",
                     "fallback_used": bool(panel_out.get("fallback_used"))}
        con = _con()
        con.execute("""UPDATE merged SET title=?, subtitle=?, course=?, status='done', error='', generated_at=?, updated_at=?,
                       pdf_pages=?, panel_json=?, meta_json=?, content_json=?, assets_json=?, theme=? WHERE id=?""",
                    (content["title"], content.get("subtitle") or "", course_label, now, now, res["pages"],
                     json.dumps(_panel_public(panel_out), ensure_ascii=False), json.dumps(meta_full, ensure_ascii=False),
                     json.dumps(content, ensure_ascii=False), json.dumps(assets, ensure_ascii=False), theme, merge_id))
        con.commit(); con.close()
        ctx.mark_step("save", "done", f"Saved · {res['pages']} pages")
        ctx.complete("Merged notebook ready — open it in your library")
    except InterruptedError:
        _exec("UPDATE merged SET status='cancelled', error='Cancelled', updated_at=? WHERE id=?", (now_iso(), merge_id))
        raise
    except Exception as e:
        _exec("UPDATE merged SET status='error', error=?, updated_at=? WHERE id=?", (str(e)[:500], now_iso(), merge_id))
        raise
    finally:
        shutil.rmtree(wd, ignore_errors=True)
        if os.path.isdir(stage_dir):
            shutil.rmtree(stage_dir, ignore_errors=True)


# --------------------------------------------------------------------------- public: completion + generate + merge
def _active_job_for_lecture(lid):
    return _row("SELECT * FROM jobs WHERE lecture_id=? AND kind='note_generate' AND status IN ('queued','running') ORDER BY datetime(created_at) DESC, rowid DESC LIMIT 1", (lid,))


def _start_note_job(lec, user_notes, existing_note_id, override_panel, source):
    note_id = existing_note_id or ("n_" + uuid.uuid4().hex[:10])
    meta = _meta_from_lecture(lec)
    jmeta = {k: meta[k] for k in ("lecture_id", "title", "course", "teacher", "subject", "goal", "platform", "platform_label", "duration_sec", "duration_label")}
    jmeta["note_id"] = note_id
    jid = _create_job("note_generate", _new_steps(NOTE_STEPS), jmeta, lecture_id=lec["id"], note_id=note_id)
    _launch(jid, _generate_worker, (lec["id"], note_id, user_notes or [], override_panel, source or "manual"))
    return _job_public(_job_row(jid))


def complete_lecture(body):
    """Called when a lecture is marked complete (manual button or watched to the end).
    Always records completion + user notes; auto-generates notes unless they already exist or auto_generate is off."""
    lid = body.get("lecture_id")
    lec = _lec_or_raise(lid)
    has_notes_field = ("user_notes" in body) or ("notes" in body)
    un = _norm_user_notes(body.get("user_notes") if "user_notes" in body else body.get("notes"))
    source = str(body.get("source") or "manual")[:20]
    cfg = ap.load_config()
    auto = bool((cfg.get("settings") or {}).get("auto_generate", True))
    now = now_iso()
    with _JOBS_LOCK:
        comp = _row("SELECT * FROM completions WHERE lecture_id=?", (lec["id"],))
        if comp:
            if not has_notes_field:
                try: un = json.loads(comp.get("user_notes_json") or "[]")
                except Exception: un = []
            _exec("UPDATE completions SET updated_at=?, source=?, user_notes_json=? WHERE lecture_id=?",
                  (now, source, json.dumps(un, ensure_ascii=False), lec["id"]))
        else:
            _exec("INSERT INTO completions(lecture_id, completed_at, updated_at, source, user_notes_json, last_note_id) VALUES(?,?,?,?,?,NULL)",
                  (lec["id"], now, now, source, json.dumps(un, ensure_ascii=False)))
        active = _active_job_for_lecture(lec["id"])
        if active:
            return {"ok": True, "completed": True, "lecture_id": lec["id"], "note_id": active.get("note_id"), "existing": False,
                    "job": _job_public(active), "job_id": active["id"], "active": True, "auto_generate": auto}
        existing = _row("SELECT id FROM notes WHERE lecture_id=?", (lec["id"],))
        force = bool(body.get("force") or body.get("regenerate"))
        if existing and not force:
            return {"ok": True, "completed": True, "lecture_id": lec["id"], "note_id": existing["id"], "existing": True,
                    "job": None, "auto_generate": auto}
        if not auto and not force:
            return {"ok": True, "completed": True, "lecture_id": lec["id"], "note_id": existing["id"] if existing else None,
                    "existing": bool(existing), "job": None, "auto_generate": False}
        panel = body.get("panel") if isinstance(body.get("panel"), dict) else None
        try:
            job = _start_note_job(lec, un, existing["id"] if existing else None, panel, source)
        except Exception as e:
            return {"ok": True, "completed": True, "lecture_id": lec["id"], "note_id": existing["id"] if existing else None,
                    "existing": False, "job": None, "auto_generate": auto, "error": str(e)[:300]}
        return {"ok": True, "completed": True, "lecture_id": lec["id"], "note_id": job["note_id"], "existing": False,
                "job": job, "job_id": job["id"], "auto_generate": auto}


def start_generate(body):
    lec = _lec_or_raise(body.get("lecture_id"))
    has_notes_field = ("user_notes" in body) or ("notes" in body)
    un = _norm_user_notes(body.get("user_notes") if "user_notes" in body else body.get("notes"))
    force = bool(body.get("regenerate", body.get("force", False)))
    panel = body.get("panel") if isinstance(body.get("panel"), dict) else None
    with _JOBS_LOCK:
        active = _active_job_for_lecture(lec["id"])
        if active:
            return {"ok": True, "lecture_id": lec["id"], "note_id": active.get("note_id"), "job": _job_public(active),
                    "job_id": active["id"], "existing": False, "active": True}
        existing = _row("SELECT id FROM notes WHERE lecture_id=?", (lec["id"],))
        if has_notes_field:
            comp = _row("SELECT lecture_id FROM completions WHERE lecture_id=?", (lec["id"],))
            if comp:
                _exec("UPDATE completions SET updated_at=?, user_notes_json=? WHERE lecture_id=?",
                      (now_iso(), json.dumps(un, ensure_ascii=False), lec["id"]))
        if existing and not force:
            return {"ok": True, "lecture_id": lec["id"], "note_id": existing["id"], "existing": True, "job": None}
        if not existing and not has_notes_field:
            comp = _row("SELECT user_notes_json FROM completions WHERE lecture_id=?", (lec["id"],))
            if comp:
                try: un = json.loads(comp.get("user_notes_json") or "[]")
                except Exception: un = []
        job = _start_note_job(lec, un, existing["id"] if existing else None, panel, "manual")
        return {"ok": True, "lecture_id": lec["id"], "note_id": job["note_id"], "job": job, "job_id": job["id"], "existing": False}


def start_merge(body):
    raw_ids = body.get("note_ids") or []
    ids = list(dict.fromkeys(str(x) for x in raw_ids if x))
    if len(ids) < 2:
        raise ValueError("Select at least two lecture notes to merge")
    rows = []
    for nid in ids:
        r = _row("SELECT * FROM notes WHERE id=?", (nid,))
        if not r:
            raise ValueError("A selected note no longer exists — refresh the library")
        rows.append(r)
    rows = _ordered_note_rows(rows)
    ordered_ids = [r["id"] for r in rows]
    title_override = str(body.get("title") or "").strip()[:110]
    instructions = str(body.get("instructions") or body.get("focus") or "").strip()[:500]
    override_panel = body.get("panel") if isinstance(body.get("panel"), dict) else None
    with _JOBS_LOCK:
        want = sorted(ordered_ids)
        for mrow in _rows("SELECT * FROM merged WHERE status IN ('queued','generating')"):
            try:
                if sorted(json.loads(mrow.get("note_ids_json") or "[]")) == want:
                    job = _row("SELECT * FROM jobs WHERE merge_id=? ORDER BY datetime(created_at) DESC, rowid DESC LIMIT 1", (mrow["id"],))
                    return {"ok": True, "merge_id": mrow["id"], "job": _job_public(job), "job_id": job["id"] if job else None,
                            "existing": True, "note_ids": json.loads(mrow.get("note_ids_json") or "[]")}
            except Exception:
                pass
        now = now_iso()
        merge_id = "m_" + uuid.uuid4().hex[:10]
        default_title = _default_merge_title(rows)
        title = title_override or default_title
        course_label = _merge_course_label(rows)
        notes_slim = [{"id": r["id"], "lecture_id": r["lecture_id"], "title": r["title"] or r["lecture_title"],
                       "lecture_title": r["lecture_title"], "course": r.get("course") or "", "teacher": r.get("teacher") or "",
                       "subject": r.get("subject") or "", "platform": r.get("platform") or "", "platform_label": r.get("platform_label") or "",
                       "duration_sec": r.get("duration_sec") or 0} for r in rows]
        meta = {"title": title, "title_default": default_title, "title_override": title_override, "course": course_label,
                "instructions": instructions, "notes": notes_slim, "note_count": len(rows)}
        jmeta = {"merge_id": merge_id, "title": title, "course": course_label, "note_count": len(rows),
                 "lecture_titles": [n["title"] for n in notes_slim][:8], "instructions": instructions[:300]}
        jid = _create_job("merge", _new_steps(MERGE_STEPS), jmeta, merge_id=merge_id)
        con = _con()
        con.execute("""INSERT INTO merged(id, title, subtitle, course, note_ids_json, note_count, job_id, status, error,
                       created_at, updated_at, meta_json) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (merge_id, title, "", course_label, json.dumps(ordered_ids, ensure_ascii=False), len(rows), jid, "queued", "", now, now,
                     json.dumps(meta, ensure_ascii=False)))
        con.commit(); con.close()
        _launch(jid, _merge_worker, (merge_id, ordered_ids, title_override, instructions, override_panel))
        return {"ok": True, "merge_id": merge_id, "job": _job_public(_job_row(jid)), "job_id": jid, "note_ids": ordered_ids}


# --------------------------------------------------------------------------- public: library reads
def _jp(raw, default):
    try:
        v = json.loads(raw) if raw else default
        return v if isinstance(v, type(default)) else default
    except Exception:
        return default


def _slim_panel(pj):
    out = {}
    for role, rec in ((pj or {}).get("roles") or {}).items():
        r = dict(rec)
        if "output" in r:
            r["output_chars"] = len(r.get("output") or "")
            r["output"] = r.get("output") if role in ("analyst", "reviewer") else ""
        out[role] = r
    return {"roles": out, "panel": (pj or {}).get("panel") or {}, "distinct_providers": (pj or {}).get("distinct_providers"),
            "cross_review": (pj or {}).get("cross_review"), "fallback_used": (pj or {}).get("fallback_used")}


def _version(r):
    return re.sub(r"\D", "", r.get("generated_at") or r.get("updated_at") or "")[-14:] or "1"


def _note_summary(r):
    content = _jp(r.get("content_json"), {})
    try:
        pj = json.loads(r.get("panel_json") or "{}")
    except Exception:
        pj = {}
    panel = {}
    for role, rec in (pj.get("roles") or {}).items():
        panel[role] = {k: rec.get(k) for k in ("provider_id", "label", "model", "type", "ok", "duration_ms", "verdict", "score", "fallback", "error") if rec.get(k) is not None}
    v = _version(r)
    return {
        "id": r["id"], "lecture_id": r["lecture_id"], "platform": r.get("platform"), "platform_label": r.get("platform_label"),
        "course": r.get("course") or "", "course_uid": r.get("course_uid") or "", "teacher": r.get("teacher") or "",
        "subject": r.get("subject") or "", "goal": r.get("goal") or "", "lecture_title": r.get("lecture_title") or "",
        "title": r.get("title") or "Lecture Notes", "one_liner": r.get("one_liner") or "",
        "duration_sec": r.get("duration_sec") or 0, "duration_label": clock(r.get("duration_sec") or 0),
        "pages": r.get("pdf_pages") or 0, "frames_used": r.get("frames_used") or 0, "images_used": r.get("images_used") or 0,
        "theme": r.get("theme") or "blue", "language": r.get("language") or "English", "source": r.get("source") or "",
        "created_at": r.get("created_at"), "updated_at": r.get("updated_at"), "generated_at": r.get("generated_at"),
        "sections": len(content.get("sections") or []), "panel": panel, "has_pdf": True,
        "pdf_url": f"/api/ai/notes/{r['id']}/pdf", "download_url": f"/api/ai/notes/{r['id']}/pdf?dl=1",
        "preview_url": f"/api/ai/notes/{r['id']}/preview.png?v={v}", "viewer_url": f"#/note/{r['id']}",
        "watch_url": f"#/watch/{r['lecture_id']}",
    }


def _facets():
    def f(col, limit=80):
        return [{"value": r["v"], "count": r["c"]} for r in _rows(
            f"SELECT {col} v, COUNT(*) c FROM notes WHERE {col} IS NOT NULL AND {col}<>'' GROUP BY {col} ORDER BY c DESC, v ASC LIMIT {int(limit)}")]
    plats = _rows("SELECT platform v, platform_label l, COUNT(*) c FROM notes WHERE platform IS NOT NULL AND platform<>'' GROUP BY platform ORDER BY c DESC")
    return {
        "platforms": [{"value": r["v"], "label": r.get("l") or PLAT_NAMES.get(r["v"], r["v"]), "count": r["c"]} for r in plats],
        "goals": f("goal"), "teachers": f("teacher"), "subjects": f("subject"), "courses": f("course"),
    }


def _recent_jobs(limit=20, kinds=None):
    active = _rows("SELECT * FROM jobs WHERE status IN ('queued','running') ORDER BY datetime(created_at) ASC")
    seen = {r["id"] for r in active}
    recent = [r for r in _rows("SELECT * FROM jobs ORDER BY datetime(updated_at) DESC, rowid DESC LIMIT ?", (int(limit) + len(seen),)) if r["id"] not in seen]
    out = active + recent[:int(limit)]
    if kinds:
        out = [r for r in out if r["kind"] in kinds]
    return [_job_public(r) for r in out]


def list_notes(q=None):
    q = q or {}
    where, args = ["1=1"], []
    for col in ("platform", "goal", "teacher", "subject", "course", "course_uid", "lecture_id"):
        v = str(q.get(col) or "").strip()
        if v:
            if col == "lecture_id":
                try: args.append(int(v))
                except Exception: continue
            else:
                args.append(v)
            where.append(f"{col}=?")
    s = str(q.get("search") or q.get("q") or "").strip()
    if s:
        like = "%" + s.replace("%", "").replace("_", " ")[:80] + "%"
        where.append("(title LIKE ? OR lecture_title LIKE ? OR one_liner LIKE ? OR course LIKE ? OR teacher LIKE ? OR subject LIKE ? OR goal LIKE ?)")
        args += [like] * 7
    rows = _rows("SELECT * FROM notes WHERE " + " AND ".join(where) + " ORDER BY datetime(generated_at) DESC, rowid DESC", args)
    merged_count = _row("SELECT COUNT(*) c FROM merged WHERE status='done'")["c"]
    active_merges = _row("SELECT COUNT(*) c FROM merged WHERE status IN ('queued','generating')")["c"]
    return {"ok": True, "notes": [_note_summary(r) for r in rows], "total": len(rows), "facets": _facets(),
            "merged_count": merged_count, "active_merges": active_merges, "jobs": _recent_jobs(24, kinds=("note_generate", "merge"))}


def get_note(note_id):
    r = _row("SELECT * FROM notes WHERE id=?", (note_id,))
    if not r:
        raise ValueError("note not found")
    d = _note_summary(r)
    d.update({"meta": _jp(r.get("meta_json"), {}), "content": _jp(r.get("content_json"), {}),
              "evidence": _jp(r.get("evidence_json"), {}), "user_notes": _jp(r.get("user_notes_json"), []),
              "panel_full": _slim_panel(_jp(r.get("panel_json"), {}))})
    assets = _jp(r.get("assets_json"), {})
    d["assets"] = [{"kind": a.get("kind") or "image", "credit": a.get("credit") or "", "caption": a.get("caption") or "",
                    "title": a.get("title") or "", "query": a.get("query") or "", "ts_label": a.get("ts_label") or "",
                    "t": a.get("t")} for a in (assets.values() if isinstance(assets, dict) else [])]
    lec = _lib_lec(r["lecture_id"])
    d["lecture"] = ({"id": lec["id"], "title": lec["title"], "platform": lec["platform"], "course": lec["course"],
                     "teacher": lec["teacher"], "subject": lec["subject"], "duration_sec": lec["duration_sec"],
                     "link_type": lec["link_type"], "play_url": lec["play_url"]} if lec else None)
    return {"ok": True, "note": d, "pdf_url": d["pdf_url"], "preview_url": d["preview_url"]}


def note_by_lecture(lecture_id):
    lid = int(lecture_id)
    r = _row("SELECT * FROM notes WHERE lecture_id=?", (lid,))
    active = _active_job_for_lecture(lid)
    comp = _row("SELECT * FROM completions WHERE lecture_id=?", (lid,))
    last_job = _row("SELECT * FROM jobs WHERE lecture_id=? AND kind='note_generate' ORDER BY datetime(created_at) DESC, rowid DESC LIMIT 1", (lid,))
    return {"ok": True, "lecture_id": lid, "note": _note_summary(r) if r else None,
            "active_job": _job_public(active) if active else None,
            "last_job": _job_public(last_job) if last_job else None,
            "completion": ({"completed_at": comp["completed_at"], "updated_at": comp["updated_at"], "source": comp["source"],
                            "user_notes": _jp(comp.get("user_notes_json"), [])} if comp else None)}


def note_pdf_path(note_id, preview=False):
    row = _row("SELECT id FROM notes WHERE id=?", (note_id,))
    if not row:
        raise ValueError("note not found")
    p = os.path.join(AI_DIR, note_id, "preview.png" if preview else "notebook.pdf")
    if not os.path.isfile(p):
        raise ValueError("PDF is missing on disk — please regenerate this note")
    return p


def delete_note(note_id):
    r = _row("SELECT * FROM notes WHERE id=?", (note_id,))
    if not r:
        raise ValueError("note not found")
    _exec("UPDATE completions SET last_note_id=NULL WHERE lecture_id=?", (r["lecture_id"],))
    _exec("DELETE FROM notes WHERE id=?", (note_id,))
    shutil.rmtree(os.path.join(AI_DIR, note_id), ignore_errors=True)
    return {"ok": True}


# --------------------------------------------------------------------------- public: merged notebooks
def _merged_summary(r):
    content = _jp(r.get("content_json"), {})
    meta = _jp(r.get("meta_json"), {})
    pj = {}
    try: pj = json.loads(r.get("panel_json") or "{}")
    except Exception: pass
    v = _version(r)
    m = {
        "id": r["id"], "title": r.get("title") or "Combined Notes", "subtitle": r.get("subtitle") or "",
        "course": r.get("course") or "", "note_count": r.get("note_count") or 0,
        "note_ids": _jp(r.get("note_ids_json"), []), "job_id": r.get("job_id"),
        "status": r.get("status") or "queued", "error": r.get("error") or "",
        "created_at": r.get("created_at"), "updated_at": r.get("updated_at"), "generated_at": r.get("generated_at"),
        "pages": r.get("pdf_pages") or 0, "chapters": len(content.get("chapters") or []),
        "chapter_titles": [ch.get("title") or f"Chapter {i + 1}" for i, ch in enumerate(content.get("chapters") or [])],
        "notes": meta.get("notes") or [], "theme": r.get("theme") or "blue",
        "panel": _slim_panel(pj).get("roles") or pj.get("roles") or {}, "fallback_used": bool(meta.get("fallback_used")),
        "pdf_url": f"/api/ai/merged/{r['id']}/pdf", "download_url": f"/api/ai/merged/{r['id']}/pdf?dl=1",
        "preview_url": f"/api/ai/merged/{r['id']}/preview.png?v={v}", "viewer_url": f"#/merged/{r['id']}",
    }
    return m


def list_merged(q=None):
    q = q or {}
    where, args = ["status='done'"], []
    s = str(q.get("search") or q.get("q") or "").strip()
    if s:
        like = "%" + s.replace("%", "").replace("_", " ")[:80] + "%"
        where.append("(title LIKE ? OR subtitle LIKE ? OR course LIKE ?)")
        args += [like] * 3
    rows = _rows("SELECT * FROM merged WHERE " + " AND ".join(where) + " ORDER BY datetime(generated_at) DESC, rowid DESC", args)
    all_rows = _rows("SELECT * FROM merged ORDER BY datetime(created_at) DESC, rowid DESC LIMIT 30")
    return {"ok": True, "merged": [_merged_summary(r) for r in rows], "total": len(rows),
            "jobs": _recent_jobs(16, kinds=("merge",)),
            "active": [_merged_summary(r) for r in all_rows if r.get("status") in ("queued", "generating")],
            "failed": [_merged_summary(r) for r in all_rows if r.get("status") in ("error", "cancelled")][:6]}


def get_merged(merge_id):
    r = _row("SELECT * FROM merged WHERE id=?", (merge_id,))
    if not r:
        raise ValueError("merged notebook not found")
    d = _merged_summary(r)
    d.update({"meta": _jp(r.get("meta_json"), {}), "content": _jp(r.get("content_json"), {}),
              "panel_full": _slim_panel(_jp(r.get("panel_json"), {})),
              "assets": [{"kind": a.get("kind") or "image", "credit": a.get("credit") or "", "caption": a.get("caption") or "",
                          "title": a.get("title") or "", "query": a.get("query") or ""}
                         for a in _jp(r.get("assets_json"), {}).values()]})
    return {"ok": True, "merged": d, "pdf_url": d["pdf_url"], "preview_url": d["preview_url"]}


def merged_pdf_path(merge_id, preview=False):
    r = _row("SELECT status, error FROM merged WHERE id=?", (merge_id,))
    if not r:
        raise ValueError("merged notebook not found")
    p = os.path.join(MERGED_DIR, merge_id, "preview.png" if preview else "notebook.pdf")
    if not os.path.isfile(p):
        raise ValueError(r.get("error") or "Merged PDF is not ready")
    return p


def delete_merged(merge_id):
    r = _row("SELECT * FROM merged WHERE id=?", (merge_id,))
    if not r:
        raise ValueError("merged notebook not found")
    jid = r.get("job_id")
    if jid and jid in _CANCEL:
        _CANCEL[jid].set()
    _exec("DELETE FROM merged WHERE id=?", (merge_id,))
    if jid:
        _exec("DELETE FROM jobs WHERE id=? AND status IN ('queued','running')", (jid,))
    shutil.rmtree(os.path.join(MERGED_DIR, merge_id), ignore_errors=True)
    return {"ok": True}


# --------------------------------------------------------------------------- public: jobs + settings
def list_jobs():
    return {"ok": True, "jobs": _recent_jobs(30)}


def get_job(jid):
    r = _job_row(jid)
    if not r:
        raise ValueError("job not found")
    return {"ok": True, "job": _job_public(r)}


def cancel_job(jid):
    r = _job_row(jid)
    if not r:
        raise ValueError("job not found")
    if r["status"] in TERMINAL:
        return {"ok": True, "job": _job_public(r)}
    evt = _CANCEL.get(jid)
    if evt:
        evt.set()
    _exec("UPDATE jobs SET cancel=1, message='Cancelling…', updated_at=? WHERE id=?", (now_iso(), jid))
    if r["status"] == "queued" or evt is None:
        _set_job(jid, status="cancelled", error="Cancelled by user", message="Cancelled", finished_at=now_iso())
        if r.get("merge_id"):
            _exec("UPDATE merged SET status='cancelled', error='Cancelled', updated_at=? WHERE id=? AND status IN ('queued','generating')",
                  (now_iso(), r["merge_id"]))
    return {"ok": True, "job": _job_public(_job_row(jid))}


def _panel_preview():
    try:
        panel = ap.resolve_panel()
        return {r: {"id": panel[r]["id"], "label": panel[r].get("label") or panel[r]["id"], "model": panel[r].get("model") or ""}
                for r in ap.ROLES}
    except Exception:
        return None


def get_status():
    cfg = ap.public_config()
    active = _rows("SELECT * FROM jobs WHERE status IN ('queued','running') ORDER BY datetime(created_at) ASC")
    return {
        "ok": True, "config": cfg, "panel_preview": _panel_preview(),
        "counts": {"notes": _row("SELECT COUNT(*) c FROM notes")["c"],
                   "merged": _row("SELECT COUNT(*) c FROM merged WHERE status='done'")["c"],
                   "completions": _row("SELECT COUNT(*) c FROM completions")["c"],
                   "active_jobs": len(active)},
        "active_jobs": [_job_public(r) for r in active],
        "recent_jobs": _recent_jobs(8), "pw_player_8765": ev.pw_alive(), "max_concurrent": AI_MAX,
    }


def save_settings(body):
    cfg = ap.update_config_payload(body or {})
    return {"ok": True, "config": cfg, "panel_preview": _panel_preview()}


def save_provider(body):
    rec = ap.update_provider(body or {})
    return {"ok": True, "provider": rec, "config": ap.public_config(), "panel_preview": _panel_preview()}


def test_provider_endpoint(body):
    body = body or {}
    inline = body if any(k in body for k in ("type", "model", "base_url", "api_key")) else None
    res = ap.test_provider(body.get("id"), inline)
    return {"ok": True, **res}


def codex_login_start():
    return {"ok": True, "login": ap.CODEX_LOGIN.start()}


def codex_login_status():
    return {"ok": True, "login": ap.CODEX_LOGIN.status(), "config": ap.public_config()}


def codex_login_cancel():
    return {"ok": True, "login": ap.CODEX_LOGIN.cancel()}
