#!/usr/bin/env python3
"""StudyHub server: library API + advanced player backend + download manager.
Stdlib only. Run: python3 server.py [--port 8899] [--host 127.0.0.1]
PW HLS streams are served by the existing PW-Player proxy on :8765
(start.sh starts it automatically if needed).
"""
import argparse, gzip, hashlib, json, os, re, shutil, socket, sqlite3, subprocess, sys
import threading, time, urllib.error, urllib.parse, urllib.request, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    import ai_pipeline as ai
except Exception as _ai_exc:  # keep the library API usable even if AI Notes deps are broken
    ai = None
    _AI_IMPORT_ERROR = str(_ai_exc)

try:
    import ai_study as study
except Exception as _study_exc:  # Study Suite (flashcards/quiz/ask/editor)
    study = None
    _STUDY_IMPORT_ERROR = str(_study_exc)

BASE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(BASE, "web")
DB = os.path.join(BASE, "library.sqlite")
DL_DIR = os.path.join(BASE, "downloads")
SLIDES_CACHE = os.path.join(BASE, "cache", "slides")
WHITEBOARD_CACHE = os.path.join(BASE, "cache", "whiteboard")
PW_PLAYER = os.path.join(BASE, "pw-player", "server.py")
# v2.2 cloud support: keep every runtime write in STUDYHUB_DATA_DIR when deployed
_SD = os.environ.get("STUDYHUB_DATA_DIR")
if _SD:
    try:
        os.makedirs(_SD, exist_ok=True)
        _lib_dst = os.path.join(_SD, "library.sqlite")
        if not os.path.isfile(_lib_dst) and os.path.isfile(DB):
            shutil.copy2(DB, _lib_dst)
        DB = _lib_dst
        DL_DIR = os.path.join(_SD, "downloads")
        SLIDES_CACHE = os.path.join(_SD, "cache", "slides")
        WHITEBOARD_CACHE = os.path.join(_SD, "cache", "whiteboard")
    except Exception:
        pass
os.makedirs(DL_DIR, exist_ok=True); os.makedirs(SLIDES_CACHE, exist_ok=True); os.makedirs(WHITEBOARD_CACHE, exist_ok=True)
MAX_DL = 2

def connect():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=30)
    con.row_factory = sqlite3.Row
    return con

def connect_rw():
    con = sqlite3.connect(DB, timeout=30)
    con.row_factory = sqlite3.Row
    return con

def row2dict(r): return dict(r) if r else None

def fmt_hours(sec): return round((sec or 0) / 3600.0, 1)

# ---------------------------------------------------------------- downloads
class DownloadManager:
    def __init__(self):
        self.lock = threading.Lock(); self.running = 0
        self.procs = {}; self._cancelled = set()
    def _set(self, job_id, **kw):
        con = connect_rw()
        for k, v in kw.items():
            con.execute(f"UPDATE dl_jobs SET {k}=?, updated_at=datetime('now') WHERE job_id=?", (v, job_id))
        con.commit(); con.close()
    def enqueue(self, lec):
        job_id = uuid.uuid4().hex[:12]
        fname = sanitize(f"{lec['course']} - {lec['title']}")[:170]
        lt = lec["link_type"]
        ext = {"WebM": ".webm", "YouTube": ".mp4", "HLS": ".mp4", "MP4": ".mp4",
               "PDF": ".pdf", "Text": ".txt", "Audio": ""}.get(lt, ".mp4")
        if lt == "Audio":
            ext = os.path.splitext(urllib.parse.urlparse(lec["play_url"] or "").path)[1].lower()
            if ext not in (".mp3", ".m4a", ".ogg", ".oga", ".opus", ".wav", ".flac", ".aac"):
                ext = ".mp3"
        elif lt == "Text":
            ext = os.path.splitext(urllib.parse.urlparse(lec["play_url"] or "").path)[1].lower()
            if ext not in (".txt", ".md", ".markdown", ".log", ".csv"):
                ext = ".txt"
        fpath = os.path.join(DL_DIR, fname + ext)
        i = 1
        while os.path.exists(fpath):
            fpath = os.path.join(DL_DIR, f"{fname} ({i}){ext}"); i += 1
        con = connect_rw()
        con.execute("INSERT INTO dl_jobs(job_id,lecture_id,title,platform,file_name,file_path) VALUES(?,?,?,?,?,?)",
                    (job_id, lec["id"], lec["title"], lec["platform"], os.path.basename(fpath), fpath))
        con.commit(); con.close()
        threading.Thread(target=self._worker, args=(job_id, dict(lec), fpath), daemon=True).start()
        return job_id
    def _worker(self, job_id, lec, fpath):
        with self.lock:
            if self.running >= MAX_DL:
                self._set(job_id, status="queued")
                while self.running >= MAX_DL and job_id not in self._cancelled:
                    time.sleep(2)
            self.running += 1
        self._set(job_id, status="downloading")
        # ffmpeg/yt-dlp infer format from extension: keep a real .mp4 suffix on the temp file
        direct = lec["link_type"] in ("WebM", "MP4", "Audio", "PDF", "Text")
        tmp = fpath + ".part" if direct else re.sub(r"\.[^.]+$", ".part.mp4", fpath)
        try:
            if job_id in self._cancelled: raise InterruptedError("cancelled")
            if lec["link_type"] == "WebM": self._dl_direct(job_id, lec["play_url"], tmp)
            elif lec["link_type"] in ("MP4", "Audio", "PDF", "Text"): self._dl_direct(job_id, lec["play_url"], tmp)
            elif lec["link_type"] == "YouTube": self._dl_yt(job_id, lec["play_url"], tmp)
            elif lec["link_type"] == "HLS": self._dl_ffmpeg(job_id, lec["play_url"], tmp, lec.get("platform", ""))
            else: raise RuntimeError(f"unsupported type {lec['link_type']}")
            if job_id in self._cancelled: raise InterruptedError("cancelled")
            os.replace(tmp, fpath)
            self._set(job_id, status="done", progress=100, speed="")
        except InterruptedError:
            self._set(job_id, status="cancelled", error="Cancelled")
            try: os.remove(tmp)
            except OSError: pass
        except Exception as e:
            self._set(job_id, status="error", error=str(e)[:300])
            try: os.remove(tmp)
            except OSError: pass
        finally:
            with self.lock: self.running -= 1
            self.procs.pop(job_id, None)
    def _dl_direct(self, job_id, url, tmp):
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            total = int(resp.headers.get("Content-Length") or 0); got = 0; last = time.time()
            with open(tmp, "wb") as f:
                while True:
                    if job_id in self._cancelled: raise InterruptedError("cancelled")
                    chunk = resp.read(1024 * 1024)
                    if not chunk: break
                    f.write(chunk); got += len(chunk); now = time.time()
                    if now - last > 1:
                        last = now
                        pct = round(got * 100 / total, 1) if total else 0
                        spd = f"{got/1e6:.0f} MB" + (f" / {total/1e6:.0f} MB" if total else "")
                        self._set(job_id, progress=pct, speed=spd)
        if total and got < total * 0.95: raise RuntimeError(f"incomplete download {got}/{total} bytes")
    def _dl_ffmpeg(self, job_id, url, tmp, platform=""):
        # PW HLS goes through the local PW-Player proxy (:8765); Apna College streams
        # are public Wistia HLS URLs, so ffmpeg fetches them directly.
        if platform == "pw" and not pw_player_alive():
            raise RuntimeError("PW stream helper is not running on :8765. Run ./start.sh (it starts ~/Downloads/PW-Player) and retry.")
        cmd = ["ffmpeg", "-y", "-nostdin", "-i", url, "-c", "copy", "-bsf:a", "aac_adtstoasc",
               "-movflags", "+faststart", tmp]
        self._run_progress(job_id, cmd)
    def _dl_yt(self, job_id, url, tmp):
        ytdlp = shutil.which("yt-dlp") or os.path.expanduser("~/.local/bin/yt-dlp")
        cmd = [ytdlp, "--no-playlist", "-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/best",
               "--merge-output-format", "mp4", "-o", tmp, url]
        self._run_progress(job_id, cmd, yt=True)
    def _run_progress(self, job_id, cmd, yt=False):
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        self.procs[job_id] = p
        dur = None; last = time.time(); tail = []
        for line in p.stdout:
            tail.append(line.strip()); tail = tail[-3:]
            if job_id in self._cancelled:
                p.terminate(); raise InterruptedError("cancelled")
            m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", line)
            if m: dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
            m = re.search(r"time=(\d+):(\d+):([\d.]+)", line) or re.search(r"(\d+\.\d+)%", line)
            now = time.time()
            if now - last < 1: continue
            last = now
            if yt and m and "%" in line:
                self._set(job_id, progress=float(m.group(1)), speed=line.split("at")[-1].strip()[:40] if "at" in line else "")
            elif dur and m and "time=" in line:
                t = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
                self._set(job_id, progress=round(t * 100 / dur, 1), speed=f"{t/60:.0f} / {dur/60:.0f} min")
        rc = p.wait()
        if rc != 0: raise RuntimeError(f"tool exited {rc}: {' | '.join(tail)[:220]}")
    def cancel(self, job_id):
        self._cancelled.add(job_id)
        p = self.procs.get(job_id)
        if p: p.terminate()
        self._set(job_id, status="cancelled")

DM = DownloadManager()

def sanitize(s):
    return re.sub(r"[\\/:*?\"<>|]+", " ", str(s or "lecture")).strip() or "lecture"

def pw_player_alive():
    try:
        with socket.create_connection(("127.0.0.1", 8765), timeout=1): return True
    except OSError: return False

# ---------------------------------------------------------------- slides proxy
_slides_locks = {}
def fetch_slides(url):
    """Upstream resets full GETs: fetch in 256KiB Range chunks, cache to disk."""
    key = hashlib.sha1(url.encode()).hexdigest()[:20] + ".pdf"
    path = os.path.join(SLIDES_CACHE, key)
    if os.path.isfile(path) and os.path.getsize(path) > 1000: return path
    lock = _slides_locks.setdefault(key, threading.Lock())
    with lock:
        if os.path.isfile(path) and os.path.getsize(path) > 1000: return path
        CH = 256 * 1024; got = 0; total = None; tmp = path + ".part"
        with open(tmp, "wb") as out:
            while True:
                end = got + CH - 1
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Range": f"bytes={got}-{end}"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    if r.status == 200 and got == 0:  # range ignored
                        shutil.copyfileobj(r, out); break
                    cr = r.headers.get("Content-Range", "")
                    m = re.search(r"/(\d+)$", cr)
                    if m: total = int(m.group(1))
                    data = r.read()
                    if not data: break
                    out.write(data); got += len(data)
                    if total and got >= total: break
        os.replace(tmp, path)
    return path

# ---------------------------------------------------------------- whiteboard replay data (Unacademy)
_wb_locks = {}
WB_PLUGINS = {"dcn": 0, "cw": 1, "pl": 2, "ch": 3}

def _wb_flatten(node, out):
    if isinstance(node, list):
        for x in node: _wb_flatten(x, out)
    elif isinstance(node, dict):
        if node.get("plugin") or node.get("p_time") is not None: out.append(node)
        else:
            for v in node.values():
                if isinstance(v, list): _wb_flatten(v, out)

def build_whiteboard(raw):
    """Compact Unacademy whiteboard stream: [[ms, plugin_code, data], ...] (sorted by time)."""
    flat = []
    _wb_flatten(raw, flat)
    if not flat: return []
    def rt(e):
        try:
            v = e.get("p_time")
            return float(v if v is not None else (e.get("t") or 0))
        except Exception: return 0.0
    max_t = max((rt(e) for e in flat), default=0)
    if max_t > 1e6: to_ms = lambda v: int(round(v / 1000.0))      # microseconds
    elif max_t > 5e4: to_ms = lambda v: int(round(v))            # milliseconds
    else: to_ms = lambda v: int(round(v * 1000.0))               # seconds
    evs = []
    for i, e in enumerate(flat):
        code = WB_PLUGINS.get(e.get("plugin"))
        if code is None: continue
        d = e.get("data")
        if not isinstance(d, dict): continue
        evs.append((to_ms(rt(e)), i, code, d))
    evs.sort(key=lambda x: (x[0], x[1]))
    return [[t, code, d] for t, _, code, d in evs]

def fetch_whiteboard(uid):
    """Fetch + compact + cache a Unacademy data.json. Returns gzipped JSON bytes, or None if unavailable."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{2,96}", uid or ""): return None
    path = os.path.join(WHITEBOARD_CACHE, uid + ".json.gz")
    if os.path.isfile(path) and os.path.getsize(path) > 32:
        with open(path, "rb") as f: return f.read()
    lock = _wb_locks.setdefault(uid, threading.Lock())
    with lock:
        if os.path.isfile(path) and os.path.getsize(path) > 32:
            with open(path, "rb") as f: return f.read()
        url = f"https://uamedia.uacdn.net/lesson-raw/{uid}/data.json"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip"})
        with urllib.request.urlopen(req, timeout=45) as r:
            body = r.read(); enc = (r.headers.get("Content-Encoding") or "").lower()
        if enc == "gzip" or body[:2] == b"\x1f\x8b": body = gzip.decompress(body)
        raw = json.loads(body)
        events = build_whiteboard(raw)
        has_wb = any((ev[1] == 1 and isinstance(ev[2].get("data"), dict) and ev[2]["data"].get("e") in ("d", "m", "u"))
                     or (ev[1] == 0 and (ev[2].get("e") in ("as", "sc") or (isinstance(ev[2].get("s"), dict) and ev[2]["s"].get("e") == "as")))
                     for ev in events)
        if not events or not has_wb: return None
        out = {"v": 1, "available": True, "uid": uid, "events": events}
        gz = gzip.compress(json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode(), compresslevel=6)
        tmp = path + ".part"
        with open(tmp, "wb") as f: f.write(gz)
        os.replace(tmp, path)
        return gz

# ---------------------------------------------------------------- HTTP
LEC_COLS = "id,platform,goal,teacher,subject,course,course_uid,title,date,duration_sec,link_type,play_url,extra_url,media_id,size_mb"
TEXTY = (".html", ".js", ".css", ".json", ".webmanifest", ".svg")  # gzip/ETag-eligible static types

def _etag(path):
    try:
        st = os.stat(path)
        return f'W/"{int(st.st_mtime * 1000):x}-{st.st_size:x}"'
    except OSError:
        return ""

class Handler(BaseHTTPRequestHandler):
    server_version = "StudyHub/2.0"
    def log_message(self, fmt, *args): sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))
    def _common_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
    def _accepts_gzip(self):
        return "gzip" in (self.headers.get("Accept-Encoding") or "").lower()
    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        headers = [("Content-Type", "application/json; charset=utf-8")]
        if len(body) > 1024 and self._accepts_gzip():
            body = gzip.compress(body, compresslevel=5)
            headers.append(("Content-Encoding", "gzip"))
        self.send_response(code)
        for k, v in headers:
            self.send_header(k, v)
        self._common_headers()
        self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)
    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try: return json.loads(self.rfile.read(n) or b"{}")
        except Exception: return {}
    def do_OPTIONS(self):
        self.send_response(204); self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,DELETE,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type,Range"); self.end_headers()

    # ---- routing
    def do_GET(self):
        u = urllib.parse.urlparse(self.path); p = u.path
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        try:
            if p == "/api/health": return self.api_health()
            if p == "/api/stats": return self.api_stats()
            if p == "/api/goals": return self.api_goals(q)
            if p == "/api/teachers": return self.api_facet(q, "teacher")
            if p == "/api/subjects": return self.api_facet(q, "subject")
            if p == "/api/courses": return self.api_courses(q)
            if p == "/api/course-meta": return self.api_course_meta(q)
            if p == "/api/lectures": return self.api_lectures(q)
            if p == "/api/search": return self.api_search(q)
            m = re.match(r"^/api/lecture/(\d+)$", p)
            if m: return self.api_lecture(int(m.group(1)))
            if p == "/api/downloads": return self.api_dl_list()
            m = re.match(r"^/api/downloads/([a-zA-Z0-9]+)/file$", p)
            if m: return self.api_dl_file(m.group(1))
            if p == "/api/slides": return self.api_slides(q)
            if p == "/api/text": return self.api_text(q)
            m = re.match(r"^/api/whiteboard/(\d+)$", p)
            if m: return self.api_whiteboard(int(m.group(1)))
            if p.startswith("/api/ai/") or p == "/api/ai":
                return self.ai_get(p, q)
            if p.startswith("/vendor/"): return self.serve_file(os.path.join(BASE, p.lstrip("/")))
            if p == "/" or p == "/index.html": return self.serve_file(os.path.join(WEB, "index.html"))
            fpath = os.path.normpath(os.path.join(WEB, p.lstrip("/")))
            if fpath.startswith(WEB) and os.path.isfile(fpath): return self.serve_file(fpath)
            return self._json({"error": "not found"}, 404)
        except BrokenPipeError: pass
        except Exception as e: return self._json({"error": str(e)}, 500)

    def do_POST(self):
        p = urllib.parse.urlparse(self.path).path; b = self._body()
        try:
            if p == "/api/downloads": return self.api_dl_create(b)
            m = re.match(r"^/api/downloads/([a-zA-Z0-9]+)/cancel$", p)
            if m: DM.cancel(m.group(1)); return self._json({"ok": True})
            if p.startswith("/api/ai/"):
                return self.ai_post(p, b)
            if p == "/api/open-downloads":
                subprocess.Popen(["xdg-open", DL_DIR], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return self._json({"ok": True, "dir": DL_DIR})
            return self._json({"error": "not found"}, 404)
        except Exception as e: return self._json({"error": str(e)}, 500)

    def do_DELETE(self):
        p = urllib.parse.urlparse(self.path).path
        if p.startswith("/api/ai/"):
            return self.ai_delete(p)
        m = re.match(r"^/api/downloads/([a-zA-Z0-9]+)$", p)
        if not m: return self._json({"error": "not found"}, 404)
        DM.cancel(m.group(1))
        con = connect_rw()
        r = con.execute("SELECT file_path FROM dl_jobs WHERE job_id=?", (m.group(1),)).fetchone()
        con.execute("DELETE FROM dl_jobs WHERE job_id=?", (m.group(1),)); con.commit(); con.close()
        if r and r["file_path"]:
            try: os.remove(r["file_path"])
            except OSError: pass
        return self._json({"ok": True})

    # ---- AI Notes API
    def _ai_call(self, fn, *args):
        if ai is None:
            return self._json({"error": "AI Notes backend failed to load: " + _AI_IMPORT_ERROR}, 500)
        try:
            return self._json(fn(*args))
        except ValueError as e:
            msg = str(e)
            return self._json({"error": msg}, 404 if "not found" in msg else 400)
        except BrokenPipeError:
            pass
        except Exception as e:
            import traceback; traceback.print_exc()
            return self._json({"error": str(e)}, 500)

    def _ai_file(self, path_fn, *args, download_name=None):
        if ai is None:
            return self._json({"error": "AI Notes backend failed to load: " + _AI_IMPORT_ERROR}, 500)
        try:
            path = path_fn(*args)
        except ValueError as e:
            return self._json({"error": str(e)}, 404)
        except Exception as e:
            return self._json({"error": str(e)}, 500)
        ctype = "image/png" if path.endswith(".png") else "application/pdf"
        return self.serve_file(path, ctype, download_name=download_name)

    def ai_get(self, p, q):
        # ---- Study Suite (flashcards / quiz / ask / editor) ----------------
        if p.startswith("/api/ai/study") or p.endswith("/revisions") or p == "/api/ai/study/export.csv":
            if study is None:
                return self._json({"error": "Study Suite failed to load: " + _STUDY_IMPORT_ERROR}, 500)
            if p == "/api/ai/study": return self._ai_call(study.study_overview)
            m = re.match(r"^/api/ai/study/deck/([a-zA-Z0-9_-]+)$", p)
            if m: return self._ai_call(study.deck_get, m.group(1))
            m = re.match(r"^/api/ai/study/quiz/([a-zA-Z0-9_-]+)$", p)
            if m: return self._ai_call(study.quiz_get, m.group(1), q)
            m = re.match(r"^/api/ai/study/ask/([a-zA-Z0-9_-]+)$", p)
            if m: return self._ai_call(study.qa_history, m.group(1))
            m = re.match(r"^/api/ai/notes/([a-zA-Z0-9_-]+)/revisions$", p)
            if m: return self._ai_call(study.note_revisions, m.group(1))
            if p == "/api/ai/study/export.csv":
                try: csv_text = study.cards_export(q)
                except Exception as e: return self._json({"error": str(e)}, 500)
                body = csv_text.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="studyhub-flashcards.csv"')
                self._common_headers()
                self.send_header("Content-Length", str(len(body))); self.end_headers()
                self.wfile.write(body)
                return
            return self._json({"error": "not found"}, 404)
        if ai is None:
            return self._json({"error": "AI Notes backend failed to load: " + _AI_IMPORT_ERROR}, 500)
        if p in ("/api/ai", "/api/ai/status"): return self._ai_call(ai.get_status)
        if p == "/api/ai/jobs": return self._ai_call(ai.list_jobs)
        m = re.match(r"^/api/ai/jobs/([a-zA-Z0-9_]+)$", p)
        if m: return self._ai_call(ai.get_job, m.group(1))
        if p == "/api/ai/notes": return self._ai_call(ai.list_notes, q)
        m = re.match(r"^/api/ai/notes/lecture/(\d+)$", p)
        if m: return self._ai_call(ai.note_by_lecture, int(m.group(1)))
        m = re.match(r"^/api/ai/notes/([a-zA-Z0-9_-]+)/pdf$", p)
        if m:
            dl = ("download" in q or q.get("dl") in ("1", "true"))
            return self._ai_file(ai.note_pdf_path, m.group(1), download_name=(f"StudyHub-notes-{m.group(1)}.pdf" if dl else None))
        m = re.match(r"^/api/ai/notes/([a-zA-Z0-9_-]+)/preview\.png$", p)
        if m: return self._ai_file(ai.note_pdf_path, m.group(1), True)
        m = re.match(r"^/api/ai/notes/([a-zA-Z0-9_-]+)$", p)
        if m: return self._ai_call(ai.get_note, m.group(1))
        if p == "/api/ai/merged": return self._ai_call(ai.list_merged, q)
        m = re.match(r"^/api/ai/merged/([a-zA-Z0-9_-]+)/pdf$", p)
        if m:
            dl = ("download" in q or q.get("dl") in ("1", "true"))
            return self._ai_file(ai.merged_pdf_path, m.group(1), download_name=(f"StudyHub-merged-{m.group(1)}.pdf" if dl else None))
        m = re.match(r"^/api/ai/merged/([a-zA-Z0-9_-]+)/preview\.png$", p)
        if m: return self._ai_file(ai.merged_pdf_path, m.group(1), True)
        m = re.match(r"^/api/ai/merged/([a-zA-Z0-9_-]+)$", p)
        if m: return self._ai_call(ai.get_merged, m.group(1))
        if p == "/api/ai/codex-login/status": return self._ai_call(ai.codex_login_status)
        return self._json({"error": "not found"}, 404)

    def ai_post(self, p, b):
        # ---- Study Suite POST (flashcards / quiz / ask / editor) ------------
        if p.startswith("/api/ai/study") or p.startswith("/api/ai/notes/") and (
                p.endswith("/edit") or p.endswith("/restore")):
            if study is None:
                return self._json({"error": "Study Suite failed to load: " + _STUDY_IMPORT_ERROR}, 500)
            if p == "/api/ai/study/review": return self._ai_call(study.card_review, b)
            m = re.match(r"^/api/ai/study/deck/([a-zA-Z0-9_-]+)/generate$", p)
            if m: return self._ai_call(study.deck_generate, m.group(1), b.get("force") or False)
            m = re.match(r"^/api/ai/study/quiz/([a-zA-Z0-9_-]+)/attempt$", p)
            if m: return self._ai_call(study.quiz_attempt, b)
            m = re.match(r"^/api/ai/study/ask/([a-zA-Z0-9_-]+)$", p)
            if m: return self._ai_call(study.qa_ask, m.group(1), b)
            m = re.match(r"^/api/ai/notes/([a-zA-Z0-9_-]+)/edit$", p)
            if m: return self._ai_call(study.note_edit, b)
            m = re.match(r"^/api/ai/notes/([a-zA-Z0-9_-]+)/revisions/restore$", p)
            if m: return self._ai_call(study.note_restore, b)
            return self._json({"error": "not found"}, 404)
        if ai is None:
            return self._json({"error": "AI Notes backend failed to load: " + _AI_IMPORT_ERROR}, 500)
        if p == "/api/ai/settings": return self._ai_call(ai.save_settings, b)
        if p == "/api/ai/providers": return self._ai_call(ai.save_provider, b)
        if p == "/api/ai/providers/test": return self._ai_call(ai.test_provider_endpoint, b)
        if p == "/api/ai/codex-login/start": return self._ai_call(ai.codex_login_start)
        if p == "/api/ai/codex-login/cancel": return self._ai_call(ai.codex_login_cancel)
        if p == "/api/ai/complete": return self._ai_call(ai.complete_lecture, b)
        if p == "/api/ai/notes/generate": return self._ai_call(ai.start_generate, b)
        if p == "/api/ai/notes/merge": return self._ai_call(ai.start_merge, b)
        m = re.match(r"^/api/ai/jobs/([a-zA-Z0-9_]+)/cancel$", p)
        if m: return self._ai_call(ai.cancel_job, m.group(1))
        return self._json({"error": "not found"}, 404)

    def ai_delete(self, p):
        if ai is None:
            return self._json({"error": "AI Notes backend failed to load: " + _AI_IMPORT_ERROR}, 500)
        m = re.match(r"^/api/ai/notes/([a-zA-Z0-9_-]+)$", p)
        if m: return self._ai_call(ai.delete_note, m.group(1))
        m = re.match(r"^/api/ai/merged/([a-zA-Z0-9_-]+)$", p)
        if m: return self._ai_call(ai.delete_merged, m.group(1))
        return self._json({"error": "not found"}, 404)

    # ---- file serving with Range + ETag caching
    def serve_file(self, path, ctype=None, download_name=None):
        if not os.path.isfile(path): return self._json({"error": "file missing"}, 404)
        size = os.path.getsize(path)
        ext = os.path.splitext(path)[1].lower()
        ctype = ctype or {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
                          ".css": "text/css; charset=utf-8", ".json": "application/json",
                          ".webmanifest": "application/manifest+json", ".pdf": "application/pdf",
                          ".mp4": "video/mp4", ".webm": "video/webm", ".png": "image/png",
                          ".jpg": "image/jpeg", ".woff2": "font/woff2"}.get(ext, "application/octet-stream")
        etag = _etag(path)
        # ETag revalidation (static assets only — downloads/PDFs skip so range requests stay simple)
        if etag and ext in TEXTY and self.headers.get("If-None-Match") == etag:
            self.send_response(304); self._common_headers()
            self.send_header("ETag", etag); self.end_headers(); return
        rng = self.headers.get("Range", "")
        m = re.match(r"bytes=(\d*)-(\d*)$", rng or "")
        start, end = (0, size - 1)
        if m:
            start = int(m.group(1)) if m.group(1) else 0
            end = int(m.group(2)) if m.group(2) else size - 1
            end = min(end, size - 1)
        length = max(0, end - start + 1)
        # gzip small text assets when no Range is requested
        gz = None
        if not m and ext in TEXTY and size > 2048 and self._accepts_gzip() and not download_name:
            with open(path, "rb") as f:
                gz = gzip.compress(f.read(), compresslevel=5)
            if len(gz) >= size: gz = None
        self.send_response(206 if m else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        if m: self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(len(gz) if gz is not None else length))
        self._common_headers()
        if etag and ext in TEXTY:
            self.send_header("ETag", etag)
            # html/css/js revalidate cheaply via ETag (304); images/fonts cache hard
            self.send_header("Cache-Control", "no-cache" if ext != ".webmanifest" else "max-age=3600")
        elif ext in (".png", ".jpg", ".woff2", ".svg", ".ico"):
            self.send_header("Cache-Control", "max-age=604800")
        if download_name:
            self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
        if gz is not None:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        if gz is not None:
            self.wfile.write(gz); return
        with open(path, "rb") as f:
            f.seek(start); remaining = length
            while remaining > 0:
                chunk = f.read(min(1024 * 1024, remaining))
                if not chunk: break
                self.wfile.write(chunk); remaining -= len(chunk)

    # ---- API
    def api_health(self):
        con = connect(); total = con.execute("SELECT COUNT(*) FROM lectures").fetchone()[0]; con.close()
        self._json({"ok": True, "lectures": total, "version": "2.2",
                    "ai_notes": ai is not None, "pw_player_8765": pw_player_alive()})
    _cache = {}
    def api_stats(self):
        if "stats" in Handler._cache: return self._json(Handler._cache["stats"])
        con = connect(); out = {}
        for r in con.execute("""SELECT platform,COUNT(*) n,SUM(duration_sec) sec,
            COUNT(DISTINCT course_uid) courses,COUNT(DISTINCT goal) goals,
            COUNT(DISTINCT teacher) teachers,COUNT(DISTINCT subject) subjects
            FROM lectures GROUP BY platform"""):
            d = dict(r); d["hours"] = fmt_hours(d.pop("sec")); d["types"] = {}
            out[r["platform"]] = d
        for r in con.execute("SELECT platform,link_type,COUNT(*) c FROM lectures GROUP BY platform,link_type"):
            if r["platform"] in out:
                out[r["platform"]]["types"][r["link_type"]] = r["c"]
        out["total"] = {"lectures": sum(v["n"] for v in out.values())}
        con.close(); Handler._cache["stats"] = out; self._json(out)
    def _where(self, q, cols=("platform", "goal", "teacher", "subject", "course_uid", "course", "link_type")):
        conds, args = [], []
        for c in cols:
            if q.get(c):
                conds.append(f"{c}=?"); args.append(q[c])
        return (" WHERE " + " AND ".join(conds)) if conds else "", args
    def api_goals(self, q):
        ck = ("goals", q.get("platform", ""))
        if ck in Handler._cache: return self._json(Handler._cache[ck])
        w, a = self._where(q, ("platform",))
        con = connect()
        rows = [dict(r) for r in con.execute(
            f"SELECT platform,goal,COUNT(*) lectures,COUNT(DISTINCT course_uid) courses,SUM(duration_sec) sec FROM lectures{w} GROUP BY platform,goal ORDER BY lectures DESC", a)]
        con.close()
        for r in rows: r["hours"] = fmt_hours(r.pop("sec"))
        Handler._cache[ck] = rows; self._json(rows)
    def api_facet(self, q, col):
        w, a = self._where(q, ("platform", "goal", "teacher") if col == "subject" else ("platform", "goal"))
        con = connect()
        rows = [dict(r) for r in con.execute(
            f"SELECT {col} name,COUNT(*) lectures,COUNT(DISTINCT course_uid) courses,SUM(duration_sec) sec FROM lectures{w} AND {col} IS NOT NULL GROUP BY {col} ORDER BY lectures DESC LIMIT 800"
            if w else f"SELECT {col} name,COUNT(*) lectures,COUNT(DISTINCT course_uid) courses,SUM(duration_sec) sec FROM lectures WHERE {col} IS NOT NULL GROUP BY {col} ORDER BY lectures DESC LIMIT 800", a)]
        con.close()
        for r in rows: r["hours"] = fmt_hours(r.pop("sec"))
        self._json(rows)
    _courses_cache = {}
    _courses_cache_rows = [0]
    _courses_lock = threading.Lock()
    COURSE_AGG = """SELECT platform,goal,course,course_uid,COUNT(*) lectures,SUM(duration_sec) sec,
        MIN(date) start_date,MAX(date) end_date,
        (SELECT teacher FROM lectures l2 WHERE l2.platform=lectures.platform AND l2.course_uid=lectures.course_uid LIMIT 1) teacher,
        (SELECT subject FROM lectures l3 WHERE l3.platform=lectures.platform AND l3.course_uid=lectures.course_uid LIMIT 1) subject,
        (SELECT link_type FROM lectures l4 WHERE l4.platform=lectures.platform AND l4.course_uid=lectures.course_uid LIMIT 1) link_type
        FROM lectures{w} GROUP BY platform,course_uid,course"""
    COURSE_SORTS = {"lectures": "lectures DESC", "title": "course ASC", "new": "MAX(date) DESC",
                    "old": "MIN(date) ASC", "hours": "sec DESC"}
    def api_courses(self, q):
        page = max(1, int(q.get("page", 1))); per = min(96, int(q.get("per", 24)))
        sort_key = q.get("sort", "lectures")
        qtext = (q.get("q") or "").strip()
        if qtext:
            # free-text search over course + lecture titles (not cached)
            conds, args = [], []
            for c in ("platform", "goal", "teacher", "subject", "course_uid"):
                if q.get(c): conds.append(f"{c}=?"); args.append(q[c])
            conds.append("(course LIKE ? OR title LIKE ?)"); args += [f"%{qtext}%"] * 2
            w = " WHERE " + " AND ".join(conds)
            sort = self.COURSE_SORTS.get(sort_key, "lectures DESC")
            con = connect()
            total = con.execute(f"SELECT COUNT(*) FROM (SELECT 1 FROM lectures{w} GROUP BY platform,course_uid,course)", args).fetchone()[0]
            rows = [dict(r) for r in con.execute(self.COURSE_AGG.format(w=w) + f" ORDER BY {sort} LIMIT ? OFFSET ?", args + [per, (page - 1) * per])]
            con.close()
            for r in rows: r["hours"] = fmt_hours(r.pop("sec") or 0)
            return self._json({"total": total, "page": page, "per": per, "items": rows})
        key = tuple(q.get(c, "") for c in ("platform", "goal", "teacher", "subject", "course_uid"))
        rows = Handler._courses_cache.get(key)
        if rows is None:
            with Handler._courses_lock:
                rows = Handler._courses_cache.get(key)
                if rows is None:
                    conds, args = [], []
                    for c, v in zip(("platform", "goal", "teacher", "subject", "course_uid"), key):
                        if v: conds.append(f"{c}=?"); args.append(v)
                    w = (" WHERE " + " AND ".join(conds)) if conds else ""
                    con = connect()
                    rows = [dict(r) for r in con.execute(self.COURSE_AGG.format(w=w), args)]
                    con.close()
                    total_rows = Handler._courses_cache_rows[0] + len(rows)
                    while Handler._courses_cache and total_rows > 70000:
                        oldk = next(iter(Handler._courses_cache))
                        total_rows -= len(Handler._courses_cache.pop(oldk))
                    Handler._courses_cache[key] = rows
                    Handler._courses_cache_rows[0] = total_rows
        if sort_key == "title": srows = sorted(rows, key=lambda r: (r["course"] or "").lower())
        elif sort_key == "new": srows = sorted(rows, key=lambda r: r["end_date"] or "", reverse=True)
        elif sort_key == "old": srows = sorted(rows, key=lambda r: r["start_date"] or "")
        elif sort_key == "hours": srows = sorted(rows, key=lambda r: r["sec"] or 0, reverse=True)
        else: srows = sorted(rows, key=lambda r: (-(r["lectures"] or 0), (r["course"] or "").lower()))
        total = len(srows)
        items = []
        for r in srows[(page - 1) * per: page * per]:
            d = dict(r); d["hours"] = fmt_hours(d.pop("sec", 0) or 0); items.append(d)
        self._json({"total": total, "page": page, "per": per, "items": items})
    def api_course_meta(self, q):
        platform = q.get("platform", ""); uid = q.get("course_uid", "")
        if not platform or not uid: return self._json({"error": "platform and course_uid required"}, 400)
        con = connect()
        agg = con.execute(
            """SELECT platform,goal,course,course_uid,COUNT(*) lectures,SUM(duration_sec) sec,
               MIN(date) start_date,MAX(date) end_date
               FROM lectures WHERE platform=? AND course_uid=?""", (platform, uid)).fetchone()
        if not agg or not agg["lectures"]:
            con.close(); return self._json({"error": "course not found"}, 404)
        d = dict(agg); d["hours"] = fmt_hours(d.pop("sec"))
        d["subjects"] = [dict(r) for r in con.execute(
            "SELECT subject name,COUNT(*) count FROM lectures WHERE platform=? AND course_uid=? AND subject IS NOT NULL AND subject!='' GROUP BY subject ORDER BY count DESC LIMIT 40",
            (platform, uid))]
        d["teachers"] = [dict(r) for r in con.execute(
            "SELECT teacher name,COUNT(*) count FROM lectures WHERE platform=? AND course_uid=? AND teacher IS NOT NULL AND teacher!='' GROUP BY teacher ORDER BY count DESC LIMIT 40",
            (platform, uid))]
        d["link_types"] = [dict(r) for r in con.execute(
            "SELECT link_type name,COUNT(*) count FROM lectures WHERE platform=? AND course_uid=? GROUP BY link_type ORDER BY count DESC",
            (platform, uid))]
        d["first_id"] = con.execute(
            "SELECT id FROM lectures WHERE platform=? AND course_uid=? ORDER BY date ASC,id ASC LIMIT 1",
            (platform, uid)).fetchone()["id"]
        d["teacher"] = d["teachers"][0]["name"] if d["teachers"] else ""
        d["subject"] = d["subjects"][0]["name"] if d["subjects"] else ""
        d["link_type"] = d["link_types"][0]["name"] if d["link_types"] else ""
        con.close(); self._json(d)
    def api_lectures(self, q):
        if q.get("q") and not q.get("course_uid") and not q.get("course"):
            return self.api_search(q)
        page = max(1, int(q.get("page", 1))); per = min(200, int(q.get("per", 40)))
        w, a = self._where(q)
        if q.get("q"):
            w = (w + " AND " if w else " WHERE ") + "(title LIKE ? OR course LIKE ? OR teacher LIKE ?)"
            a += [f"%{q['q']}%"] * 3
        sort = {"date_desc": "date DESC,id DESC", "date_asc": "date ASC,id ASC", "title": "title ASC",
                "duration_desc": "duration_sec DESC", "duration_asc": "duration_sec ASC"}.get(q.get("sort", "date_asc"), "date ASC,id ASC")
        con = connect()
        total = con.execute(f"SELECT COUNT(*) FROM lectures{w}", a).fetchone()[0]
        rows = [dict(r) for r in con.execute(
            f"SELECT {LEC_COLS} FROM lectures{w} ORDER BY {sort} LIMIT ? OFFSET ?", a + [per, (page - 1) * per])]
        con.close(); self._json({"total": total, "page": page, "per": per, "items": rows})
    def api_search(self, q):
        query = (q.get("q") or "").strip()
        page = max(1, int(q.get("page", 1))); per = min(200, int(q.get("per", 40)))
        conds, args = [], []
        for c in ("platform", "goal", "teacher", "subject", "link_type"):
            if q.get(c): conds.append(f"l.{c}=?"); args.append(q[c])
        w = (" AND " + " AND ".join(conds)) if conds else ""
        toks = re.findall(r"[A-Za-z0-9]+", query)
        con = connect()
        if toks:
            parts = ['"' + t.replace('"', "") + '"' for t in toks[:-1]] + [toks[-1].replace('"', "") + "*"]
            match = " AND ".join(parts)
            total = con.execute(f"SELECT COUNT(*) FROM fts JOIN lectures l ON l.id=fts.rowid WHERE fts MATCH ?{w}", [match] + args).fetchone()[0]
            rows = [dict(r) for r in con.execute(
                f"SELECT {','.join('l.'+c for c in LEC_COLS.split(','))} FROM fts JOIN lectures l ON l.id=fts.rowid WHERE fts MATCH ?{w} ORDER BY l.date DESC LIMIT ? OFFSET ?",
                [match] + args + [per, (page - 1) * per])]
        else:
            total = con.execute(f"SELECT COUNT(*) FROM lectures l WHERE 1=1{w.replace('l.','')}", args).fetchone()[0] if False else 0
            rows = []
        con.close(); self._json({"total": total, "page": page, "per": per, "items": rows})
    def api_lecture(self, lid):
        con = connect()
        lec = con.execute(f"SELECT {LEC_COLS} FROM lectures WHERE id=?", (lid,)).fetchone()
        if not lec: con.close(); return self._json({"error": "not found"}, 404)
        d = dict(lec)
        key = "course_uid=?" if d["course_uid"] else "course=?"
        kval = d["course_uid"] or d["course"]
        base = "platform=? AND " + key
        prev = con.execute(f"SELECT id FROM lectures WHERE {base} AND (date<? OR (date=? AND id<?)) ORDER BY date DESC,id DESC LIMIT 1",
                           (d["platform"], kval, d["date"], d["date"], lid)).fetchone()
        nxt = con.execute(f"SELECT id FROM lectures WHERE {base} AND (date>? OR (date=? AND id>?)) ORDER BY date ASC,id ASC LIMIT 1",
                          (d["platform"], kval, d["date"], d["date"], lid)).fetchone()
        d["prev_id"] = prev["id"] if prev else None; d["next_id"] = nxt["id"] if nxt else None
        d["course_lectures"] = con.execute(f"SELECT COUNT(*) FROM lectures WHERE {base}", (d["platform"], kval)).fetchone()[0]
        con.close(); self._json(d)
    def api_slides(self, q):
        url = q.get("u", "")
        if not url.startswith("http"): return self._json({"error": "bad url"}, 400)
        try: path = fetch_slides(url)
        except Exception as e: return self._json({"error": f"slides fetch failed: {e}"}, 502)
        self.serve_file(path, ctype="application/pdf")
    def api_text(self, q):
        """Proxy a text/markdown/html lecture into clean plain text (CORS-safe reader)."""
        url = q.get("u", "")
        if not url.startswith("http"): return self._json({"error": "bad url"}, 400)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=45) as r:
                raw = r.read(6 * 1024 * 1024)
            try: txt = raw.decode("utf-8")
            except UnicodeDecodeError: txt = raw.decode("latin-1", "replace")
            ctype = (r.headers.get("Content-Type") or "").lower()
            if "html" in ctype or (txt.lstrip()[:1] == "<" and "</html>" in txt.lower()):
                body = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", txt)
                body = re.sub(r"(?s)<br\s*/?>|</p>", "\n", body)
                m = re.search(r"(?is)<title[^>]*>(.*?)</title>", txt)
                title = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
                body = re.sub(r"<[^>]+>", " ", body)
                import html as _h
                body = _h.unescape(body)
                txt = body
            txt = txt.replace("\r\n", "\n").replace("\r", "\n")
            txt = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]{2,}", " ", txt)).strip()
            if len(txt) < 50: raise RuntimeError("the URL returned no readable text")
        except urllib.error.HTTPError as e:
            return self._json({"error": f"upstream HTTP {e.code}"}, 502)
        except Exception as e:
            return self._json({"error": f"text fetch failed: {e}"}, 502)
        words = len(txt.split())
        self._json({"url": url, "chars": len(txt), "words": words,
                    "minutes": max(1, round(words / 220)), "text": txt})
    def api_whiteboard(self, lid):
        con = connect()
        row = con.execute("SELECT platform,media_id,play_url FROM lectures WHERE id=?", (lid,)).fetchone()
        con.close()
        if not row: return self._json({"error": "not found"}, 404)
        if row["platform"] != "una": return self._json({"available": False, "reason": "not-unacademy"})
        uid = (row["media_id"] or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{2,96}", uid):
            mm = re.search(r"/lesson-raw/([A-Za-z0-9_-]+)/", row["play_url"] or "")
            uid = mm.group(1) if mm else ""
        if not uid: return self._json({"available": False, "reason": "no-uid"})
        try:
            gz = fetch_whiteboard(uid)
        except urllib.error.HTTPError as e:
            return self._json({"available": False, "reason": f"upstream {e.code}"})
        except Exception as e:
            return self._json({"available": False, "reason": str(e)[:140]})
        if not gz: return self._json({"available": False, "reason": "no-whiteboard-events"})
        wants_gz = "gzip" in (self.headers.get("Accept-Encoding") or "").lower()
        body = gz if wants_gz else gzip.decompress(gz)
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if wants_gz: self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "private, max-age=3600")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)
    def api_dl_create(self, b):
        lid = b.get("id") or b.get("lecture_id")
        if not lid: return self._json({"error": "id required"}, 400)
        con = connect(); lec = con.execute(f"SELECT {LEC_COLS} FROM lectures WHERE id=?", (lid,)).fetchone(); con.close()
        if not lec: return self._json({"error": "lecture not found"}, 404)
        job_id = DM.enqueue(dict(lec))
        self._json({"job_id": job_id, "status": "queued"}, 201)
    def api_dl_list(self):
        con = connect_rw()
        rows = [dict(r) for r in con.execute("SELECT * FROM dl_jobs ORDER BY created_at DESC LIMIT 200")]
        con.close()
        for r in rows:
            r["exists"] = bool(r["file_path"] and os.path.isfile(r["file_path"]))
            r["size_mb"] = round(os.path.getsize(r["file_path"]) / 1e6, 1) if r["exists"] else None
        self._json(rows)
    def api_dl_file(self, job_id):
        con = connect(); r = con.execute("SELECT file_path,file_name FROM dl_jobs WHERE job_id=?", (job_id,)).fetchone(); con.close()
        if not r or not os.path.isfile(r["file_path"]): return self._json({"error": "file not ready"}, 404)
        self.serve_file(r["file_path"], download_name=r["file_name"])

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=None); ap.add_argument("--host", default=None)
    a = ap.parse_args()
    if a.port is None:
        try: a.port = int(os.environ.get("PORT") or os.environ.get("STUDYHUB_PORT") or 8899)
        except ValueError: a.port = 8899
    if a.host is None:
        a.host = os.environ.get("STUDYHUB_HOST") or "127.0.0.1"
    if not os.path.isfile(DB):
        print(f"library.sqlite missing — run: python3 {os.path.join(BASE,'build_db.py')}", flush=True); sys.exit(1)
    try:
        con = connect_rw()
        con.execute("UPDATE dl_jobs SET status='error', error='interrupted by restart' WHERE status IN ('downloading','queued')")
        con.commit(); con.close()
    except Exception as _dl_exc:  # read-only deployment without STUDYHUB_DATA_DIR
        print(f"dl-jobs cleanup skipped: {_dl_exc}", flush=True)
    # auto-start PW-Player proxy if down
    if not pw_player_alive() and os.path.isfile(PW_PLAYER):
        print("Starting PW-Player proxy on :8765 ...", flush=True)
        subprocess.Popen([sys.executable, PW_PLAYER, "--port", "8765"],
                         stdout=open("/tmp/studyhub-pw8765.log", "a"), stderr=subprocess.STDOUT, start_new_session=True)
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f"StudyHub running at http://{a.host}:{a.port}/  (PW proxy 8765: {pw_player_alive()})", flush=True)
    try: srv.serve_forever()
    except KeyboardInterrupt: print("\nstopped")

if __name__ == "__main__":
    main()
