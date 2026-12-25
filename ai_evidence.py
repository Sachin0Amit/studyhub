#!/usr/bin/env python3
"""Evidence extraction for StudyHub AI Notes.

Turns a lecture into structured study evidence — fully ONLINE by default:
  lecture stream (PW / Unacademy / Apna HLS+WebM / YouTube) -> audio-only track
  captured straight from the network (opus, ~10 MB/hour — the video is NEVER
  downloaded to disk) -> transcript (faster-whisper) -> frames sampled one-by-one
  straight from the stream (only the segments around each timestamp are fetched)
  -> OCR (tesseract) -> contact sheets for vision models
  -> Openverse illustration search (free commercial licences, with attribution)

Legacy "download" mode (download the full video first) is still available as a
fallback for streams that cannot be read incrementally.
"""
import concurrent.futures, hashlib, html, json, math, os, re, shutil, socket, subprocess, threading, time, urllib.parse, urllib.request

import ai_providers as ap

BASE = os.path.dirname(os.path.abspath(__file__))
AI_CACHE = os.path.join(BASE, "cache", "ai")
EVIDENCE_CACHE = os.path.join(AI_CACHE, "evidence")
IMAGE_CACHE = os.path.join(AI_CACHE, "images")
for _d in (EVIDENCE_CACHE, IMAGE_CACHE):
    os.makedirs(_d, exist_ok=True)

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
OV_UA = "StudyHubAINotes/1.0 (local educational notes generator)"
WHISPER_ROOT = os.path.join(BASE, "cache", "ai_whisper")
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
WHISPER_MODELS = {}
WHISPER_LOCK = threading.Lock()


def _ctxcheck(ctx):
    if ctx is not None:
        ctx.check()


def _stage(ctx, key, pct, msg):
    if ctx is not None:
        ctx.set_stage(key, pct, msg)


def _run(cmd, timeout=600, ctx=None, on_line=None, cwd=None):
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    tail = []
    start = time.time()
    try:
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                tail.append(line)
                tail = tail[-8:]
                if on_line:
                    try: on_line(line)
                    except Exception: pass
            if ctx is not None and ctx.cancel.is_set():
                proc.terminate()
                try: proc.wait(timeout=3)
                except Exception: proc.kill()
                raise InterruptedError("cancelled")
            if time.time() - start > timeout:
                proc.kill()
                raise RuntimeError(f"{os.path.basename(cmd[0])} timed out after {int(timeout)}s")
        rc = proc.wait(timeout=10)
    finally:
        if proc.poll() is None:
            try: proc.kill()
            except Exception: pass
    if rc != 0:
        raise RuntimeError(f"{os.path.basename(cmd[0])} failed ({rc}): {' | '.join(tail[-4:])[:300]}")


def pw_alive():
    try:
        with socket.create_connection(("127.0.0.1", 8765), timeout=1):
            return True
    except OSError:
        return False


def _download_stream(url, dest, ctx=None, timeout=120, headers=None):
    h = {"User-Agent": UA}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:
        while True:
            _ctxcheck(ctx)
            chunk = r.read(1024 * 256)
            if not chunk:
                break
            f.write(chunk)


def _ffprobe_duration(path):
    try:
        out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                                      stderr=subprocess.DEVNULL, timeout=30, text=True).strip()
        return float(out)
    except Exception:
        return 0.0


DIRECT_TYPES = ("WebM", "MP4", "Audio", "PDF", "Text")   # any plain HTTP fetch
STREAMABLE_TYPES = ("HLS", "WebM", "MP4", "Audio")       # ffmpeg reads the URL directly
DOC_TYPES = ("PDF", "Text")                                 # the document IS the lecture


def download_video(lec, workdir, ctx=None):
    path = os.path.join(workdir, "video.mp4")
    lt = lec.get("link_type")
    url = lec.get("play_url") or ""
    dur = float(lec.get("duration_sec") or 0)
    if not url:
        raise RuntimeError("Lecture has no stream URL")
    _stage(ctx, "download", 6, "Downloading lecture video…")
    if lt == "HLS":
        if lec.get("platform") == "pw" and not pw_alive():
            raise RuntimeError("PW stream helper is not running on :8765. Run ./start.sh and retry.")
        timeout = min(2400, 240 + max(0, dur) * 2.0)
        cmd = ["ffmpeg", "-y", "-nostdin", "-loglevel", "error", "-stats", "-stats_period", "1", "-user_agent", UA,
               "-i", url, "-c", "copy", "-movflags", "+faststart", path]
        _run(cmd, timeout=timeout, ctx=ctx)
    elif lt == "YouTube":
        yt = shutil.which("yt-dlp") or os.path.expanduser("~/.local/bin/yt-dlp")
        timeout = min(2400, 300 + max(0, dur) * 3.0)
        _run([yt, "--no-playlist", "--newline", "--no-warnings", "-f",
              "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720][ext=mp4]/b[ext=mp4]/best",
              "--merge-output-format", "mp4", "-o", path, url], timeout=timeout, ctx=ctx)
    elif lt in DIRECT_TYPES:
        # direct media/document URL (Unacademy .webm, any .mp4, audio files, PDFs, text)
        _download_stream(url, path, ctx=ctx, timeout=min(600, 120 + dur))
    else:
        raise RuntimeError(f"Unsupported stream type: {lt}")
    if not os.path.isfile(path) or os.path.getsize(path) < 2000:
        raise RuntimeError("Video download produced no usable file")
    return path


def extract_audio(video, workdir, ctx=None):
    wav = os.path.join(workdir, "audio.wav")
    _stage(ctx, "audio", 27, "Extracting audio track…")
    _run(["ffmpeg", "-y", "-nostdin", "-loglevel", "error", "-i", video, "-vn", "-ac", "1", "-ar", "16000",
          "-c:a", "pcm_s16le", wav], timeout=900, ctx=ctx)
    if not os.path.isfile(wav) or os.path.getsize(wav) < 500:
        raise RuntimeError("Could not extract audio (lecture may have no voice track)")
    return wav


# --------------------------------------------------------------------------- ONLINE streaming evidence
_ENC_CACHE = {}


def _ffmpeg_has_encoder(name):
    """True if this ffmpeg build can encode `name` (cached)."""
    if name not in _ENC_CACHE:
        try:
            out = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=15).stdout
            _ENC_CACHE[name] = re.search(rf"\s{name}\s", out) is not None
        except Exception:
            _ENC_CACHE[name] = False
    return _ENC_CACHE[name]


def _audio_codec_args():
    """Smallest compressed 16 kHz mono voice format this ffmpeg supports."""
    if _ffmpeg_has_encoder("libopus"):
        return ["-c:a", "libopus", "-b:a", "24k"], ".opus"
    if _ffmpeg_has_encoder("libmp3lame"):
        return ["-c:a", "libmp3lame", "-b:a", "32k"], ".mp3"
    return ["-c:a", "aac", "-b:a", "40k"], ".m4a"


def stream_audio(lec, workdir, ctx=None):
    """ONLINE MODE: capture only the lecture audio straight from the network stream.

    No video file is ever written to disk — ffmpeg reads the stream, keeps the
    audio packets and discards the video as it goes (~10 MB per hour of lecture).
    Works for HLS (PW proxy / Apna Wistia), direct .webm/.mp4 videos and
    audio-only lectures (.mp3/.m4a/.ogg/.wav — the audio track IS the lecture).
    Returns (path, mime_label), or raises on failure.
    """
    lt = lec.get("link_type")
    url = lec.get("play_url") or ""
    dur = float(lec.get("duration_sec") or 0)
    if not url:
        raise RuntimeError("Lecture has no stream URL")
    _stage(ctx, "download", 6, "Streaming the lecture audio — no video download…")
    if lt == "YouTube":
        yt = shutil.which("yt-dlp") or os.path.expanduser("~/.local/bin/yt-dlp")
        if not os.path.isfile(yt):
            raise RuntimeError("yt-dlp not found — needed to stream YouTube audio")
        out_base = os.path.join(workdir, "audio")
        timeout = min(2400, 300 + max(0, dur) * 2.0)

        def on_line(line):
            m = re.search(r"(\d+\.\d+)%", line)
            if m and ctx is not None:
                ctx.set_stage("download", round(6 + 18 * float(m.group(1)) / 100.0, 1),
                              f"Streaming audio… {m.group(1)}%")
        _run([yt, "--no-playlist", "--newline", "--no-warnings", "--newline",
              "-f", "bestaudio[ext=m4a]/bestaudio/best", "-o", out_base + ".%(ext)s", url],
             timeout=timeout, ctx=ctx, on_line=on_line)
        got = [f for f in (os.path.join(workdir, n) for n in os.listdir(workdir))
               if n.startswith("audio") and os.path.isfile(f) and os.path.getsize(f) > 2000]
        if not got:
            raise RuntimeError("YouTube audio stream produced no file")
        return got[0], "audio only (downloaded via yt-dlp, no video)"
    # HLS (PW proxy / Apna Wistia), direct .webm/.mp4 videos and audio-only files:
    # ffmpeg reads the URL directly
    if lt not in STREAMABLE_TYPES:
        raise RuntimeError(f"Unsupported stream type for online mode: {lt}")
    if lec.get("platform") == "pw" and lt == "HLS" and not pw_alive():
        raise RuntimeError("PW stream helper is not running on :8765. Run ./start.sh and retry.")
    codec, ext = _audio_codec_args()
    path = os.path.join(workdir, "audio" + ext)
    timeout = min(2400, 240 + max(0, dur) * 1.6)
    dur_hint = ["-t", str(int(dur) + 30)] if dur > 0 else []

    def on_line(line):
        m = re.search(r"time=(\d+):(\d+):([\d.]+)", line)
        if m and ctx is not None and dur > 0:
            t = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
            ctx.set_stage("download", round(6 + 18 * min(1.0, t / dur), 1),
                          f"Streaming audio… {fmt_clock(t)} / {fmt_clock(dur)}")
    _run(["ffmpeg", "-y", "-nostdin", "-loglevel", "error", "-stats", "-stats_period", "5",
          "-user_agent", UA, "-i", url, "-vn", "-ac", "1", "-ar", "16000", *codec, *dur_hint, path],
         timeout=timeout, ctx=ctx, on_line=on_line)
    if not os.path.isfile(path) or os.path.getsize(path) < 2000:
        raise RuntimeError("Audio streaming produced no usable track")
    mb = os.path.getsize(path) / 1e6
    rate = mb / max(dur / 3600.0, 1 / 3600.0) if dur > 0 else 0.0
    if lt == "Audio":
        return path, f"audio lecture captured · {mb:.1f} MB (no video involved at all)"
    return path, f"opus voice track · {mb:.1f} MB (~{rate:.0f} MB per hour — video never downloaded)"


# --------------------------------------------------------------------------- document lectures (PDF / Text)
def fetch_document(lec, workdir, ctx=None, max_bytes=12 * 1024 * 1024):
    """ONLINE MODE for document lectures: fetch the PDF / text file that IS the
    lecture (a document was never a video, so nothing is "downloaded" beyond the
    lecture itself) and pull its text out.
    Returns {path, kind, text, pages, label}.
    """
    lt = lec.get("link_type")
    url = lec.get("play_url") or ""
    if lt not in DOC_TYPES:
        raise RuntimeError(f"Not a document lecture: {lt}")
    if not url:
        raise RuntimeError("Lecture has no document URL")
    ext = ".pdf" if lt == "PDF" else ".txt"
    path = os.path.join(workdir, "document" + ext)
    _stage(ctx, "download", 6, "Fetching the lecture document…")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    got = 0
    with urllib.request.urlopen(req, timeout=90) as r, open(path, "wb") as f:
        while True:
            _ctxcheck(ctx)
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            got += len(chunk)
            if got > max_bytes:
                raise RuntimeError(f"Document is larger than {max_bytes // (1024 * 1024)} MB")
            f.write(chunk)
    if got < 200:
        raise RuntimeError("Document download produced no usable file")
    if lt == "PDF":
        with open(path, "rb") as f:
            head = f.read(5)
        if head != b"%PDF-":
            raise RuntimeError("The URL did not return a PDF")
        # text layer via pdftotext (layout mode keeps columns readable)
        txt = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True,
                             timeout=120).stdout or ""
        pages = 0
        try:
            info = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=30).stdout
            m = re.search(r"^Pages:\s+(\d+)", info, re.M)
            if m:
                pages = int(m.group(1))
        except Exception:
            pass
        txt = _norm_doc_text(txt)
        if len(txt) < 120:
            raise RuntimeError("This PDF has no readable text layer (it may be scanned images only)")
        return {"path": path, "kind": "PDF", "text": txt, "pages": pages,
                "label": f"PDF lecture · {pages or '?'} pages · {len(txt.split())} words of text"}
    # plain text / markdown / html
    raw = open(path, "rb").read()
    try:
        txt = raw.decode("utf-8")
    except UnicodeDecodeError:
        txt = raw.decode("latin-1", "replace")
    stripped = txt.lstrip()
    if stripped[:1] == "<" and "</html>" in txt.lower():
        txt = _strip_html(txt)
    txt = _norm_doc_text(txt)
    if len(txt) < 120:
        raise RuntimeError("The text lecture has no readable content")
    return {"path": path, "kind": "Text", "text": txt, "pages": 0,
            "label": f"text lecture · {len(txt.split())} words"}


def _norm_doc_text(t):
    t = (t or "").replace("\r\n", "\n").replace("\r", "\n")
    t = re.sub(r"\n{3,}", "\n\n", t)
    t = re.sub(r"[ \t]{2,}", " ", t)
    return t.strip()


def doc_transcript(doc, ctx=None):
    """Turn document text into the same shape Whisper returns: chunked into
    segments with page-timed pseudo-timestamps (1 page ≈ 1 minute of reading)."""
    text = doc.get("text") or ""
    paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, cur = [], ""
    for p in paras:
        if len(cur) + len(p) + 1 > 1100 and cur:
            chunks.append(cur)
            cur = p
        else:
            cur = (cur + "\n" + p).strip()
    if cur.strip():
        chunks.append(cur)
    if not chunks:
        raise RuntimeError("No readable text in this document")
    segs = []
    page_step = 60.0 if doc.get("kind") == "PDF" else 55.0
    for i, ch in enumerate(chunks):
        segs.append({"start": round(i * page_step, 2), "end": round((i + 1) * page_step, 2), "text": ch[:2000]})
    out = {"segments": segs, "text": " ".join(s["text"] for s in segs), "language": "",
           "duration": round(len(segs) * page_step, 2), "model": "document"}
    return out


def doc_frames(pdf_path, out_dir, max_frames=24, cache_dir=None, ctx=None):
    """Render PDF pages as the "frames" of a document lecture (first + evenly
    spread pages, e.g. 24 pages max). Same metadata shape as video frames so
    contact sheets and vision prompts work unchanged."""
    from PIL import Image
    os.makedirs(out_dir, exist_ok=True)
    cache_dir = cache_dir or out_dir
    cache_path = os.path.join(out_dir, "frames.json")
    if os.path.isfile(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
            if meta and all(os.path.isfile(os.path.join(out_dir, os.path.basename(m["file"]))) for m in meta) \
                    and len(meta) <= max_frames:
                _stage(ctx, "frames", 46, f"Reusing {len(meta)} cached page renders…")
                return meta
        except Exception:
            pass
    _stage(ctx, "frames", 45, "Rendering document pages for the AI panel…")
    pages = 0
    try:
        info = subprocess.run(["pdfinfo", pdf_path], capture_output=True, text=True, timeout=30).stdout
        m = re.search(r"^Pages:\s+(\d+)", info, re.M)
        if m:
            pages = int(m.group(1))
    except Exception:
        pass
    if pages <= 0:
        return []
    n = max(1, min(int(max_frames), pages))
    idxs = sorted(set([1] + [max(1, min(pages, round(1 + i * (pages - 1) / max(1, n - 1)))) for i in range(n)]))
    frames = []
    done = [0]
    for pno in idxs:
        _ctxcheck(ctx)
        base = os.path.join(out_dir, f"p_{pno:03d}")
        try:
            _run(["pdftoppm", "-f", str(pno), "-l", str(pno), "-jpeg", "-r", "110", "-scale-to", "960", pdf_path, base],
                 timeout=60, ctx=ctx)
        except InterruptedError:
            raise
        except Exception:
            continue
        cands = [fn for fn in os.listdir(out_dir) if fn.startswith(f"p_{pno:03d}") and fn.endswith(".jpg")]
        if not cands:
            continue
        p = os.path.join(out_dir, cands[0])
        try:
            im = Image.open(p)
            mean, std = _img_stats(im)
            frames.append({"i": len(frames), "t": float(pno * 60), "file": os.path.basename(p),
                           "w": im.size[0], "h": im.size[1], "hash": f"{_ahash(im):016x}",
                           "mean": mean, "std": std, "blank": bool(std < 7.0), "ocr": "", "page": pno})
        except Exception:
            continue
        finally:
            done[0] += 1
            if ctx is not None:
                ctx.set_stage("frames", round(45 + 3 * done[0] / max(1, len(idxs)), 1),
                              f"Rendering pages… {done[0]}/{len(idxs)}")
    if frames:
        os.makedirs(cache_dir, exist_ok=True)
        with open(cache_path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(frames, f, ensure_ascii=False)
        os.replace(cache_path + ".tmp", cache_path)
    return frames


def _get_whisper(model_name):
    with WHISPER_LOCK:
        m = WHISPER_MODELS.get(model_name)
        if m is None:
            from faster_whisper import WhisperModel
            m = WhisperModel(model_name or "base", device="cpu", compute_type="int8",
                             download_root=WHISPER_ROOT, cpu_threads=8)
            WHISPER_MODELS[model_name] = m
        return m


def _load_audio_array(path, ctx=None):
    """Decode any audio file to a 16 kHz mono float32 numpy array with ffmpeg.
    Bypasses PyAV entirely — some PyAV builds reject faster-whisper's
    `metadata_errors` kwarg and crash on decode_audio()."""
    import wave
    import numpy as np
    wav = os.path.splitext(path)[0] + ".whisper16k.wav"
    _run(["ffmpeg", "-y", "-nostdin", "-loglevel", "error", "-i", path,
          "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav], timeout=600, ctx=ctx)
    try:
        with wave.open(wav, "rb") as w:
            raw = w.readframes(w.getnframes())
        return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    finally:
        try: os.remove(wav)
        except OSError: pass


def transcribe(audio, cache_dir, model_name="base", ctx=None, language_hint=None):
    """Returns {segments:[{start,end,text}], text, language, duration, model}. Cached per cache_dir/model."""
    cache_path = os.path.join(cache_dir, "transcript.json")
    model_name = model_name or "base"
    if os.path.isfile(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                c = json.load(f)
            if c.get("model") == model_name and c.get("segments"):
                _stage(ctx, "transcribe", 44, "Reusing cached transcript…")
                return c
        except Exception:
            pass
    _stage(ctx, "transcribe", 30, "Transcribing lecture with Whisper…")
    model = _get_whisper(model_name)
    segs = []
    dur = _ffprobe_duration(audio)

    def collect(segments):
        out = []
        for s in segments:
            _ctxcheck(ctx)
            txt = re.sub(r"\s+", " ", s.text or "").strip()
            if not txt:
                continue
            out.append({"start": round(float(s.start), 2), "end": round(float(s.end), 2), "text": txt})
            if ctx is not None and dur:
                pct = 30 + min(13, 13 * float(s.end) / dur)
                ctx.set_stage("transcribe", round(pct, 1), f"Transcribing… {fmt_clock(s.end)} / {fmt_clock(dur)}")
        return out

    with WHISPER_LOCK:
        _ctxcheck(ctx)
        # English decoding gives clean, fast transcripts even for Hinglish lectures (Whisper
        # translates Hindi speech to English); the AI then writes notes in the chosen language.
        a_in = audio
        # VAD trims music/silence and speeds up long lectures, but sparse speech
        # (quiet voices over music beds) can be filtered away entirely → retry without it.
        for use_vad in (True, False):
            def _run_model(a):
                return model.transcribe(a, vad_filter=use_vad, beam_size=1, condition_on_previous_text=False,
                                        language=language_hint or "en",
                                        vad_parameters={"min_silence_duration_ms": 400})
            try:
                segments, info = _run_model(a_in)
            except TypeError as te:
                # PyAV build mismatch (metadata_errors kwarg) → decode to a raw array with ffmpeg
                if "metadata_errors" not in str(te):
                    raise
                _stage(ctx, "transcribe", 32, "Decoding the audio track with ffmpeg…")
                a_in = _load_audio_array(audio, ctx=ctx)
                segments, info = _run_model(a_in)
            segs = collect(segments)
            if segs:
                break
            if use_vad:
                _stage(ctx, "transcribe", 31, "Sparse speech — re-listening without the voice filter…")
    if not segs:
        raise RuntimeError("Whisper found no speech in this lecture")
    out = {"segments": segs, "text": " ".join(x["text"] for x in segs),
           "language": getattr(info, "language", "") or "", "duration": round(dur or float(info.duration or 0), 2),
           "model": model_name}
    os.makedirs(cache_dir, exist_ok=True)
    with open(cache_path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    os.replace(cache_path + ".tmp", cache_path)
    return out


def fmt_clock(sec):
    sec = max(0, int(round(float(sec or 0))))
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# --------------------------------------------------------------------------- frames
def _ahash(img):
    g = img.convert("L").resize((8, 8))
    px = list(g.getdata())
    avg = sum(px) / 64.0
    v = 0
    for i, p in enumerate(px):
        if p >= avg:
            v |= (1 << i)
    return v


def _hamming(a, b):
    return bin((a or 0) ^ (b or 0)).count("1")


def _img_stats(img):
    from PIL import ImageStat
    st = ImageStat.Stat(img.convert("L"))
    return round(st.mean[0], 1), round(st.stddev[0], 1)


def _grab_frame(source, t, out, ctx=None, is_url=False, headers=True):
    """Grab one frame at time t. `source` is a local video file, or a stream URL
    (is_url=True) — for URLs ffmpeg seeks into the stream and fetches only the
    segments around t, so no video is ever written to disk."""
    cmd = ["ffmpeg", "-y", "-nostdin", "-loglevel", "error"]
    if is_url and headers:
        cmd += ["-user_agent", UA]
    if is_url:
        cmd += ["-seekable", "1"]
    cmd += ["-ss", f"{max(0.0, t):.2f}", "-i", source,
            "-frames:v", "1", "-vf", "scale='min(960,iw)':-2", "-q:v", "4", out]
    _run(cmd, timeout=90 if is_url else 45, ctx=ctx)
    return os.path.isfile(out) and os.path.getsize(out) > 800


def _clean_ocr(text):
    lines = []
    for ln in (text or "").splitlines():
        ln = re.sub(r"[ \t]+", " ", ln).strip()
        if len(ln) < 2:
            continue
        letters = sum(c.isalnum() for c in ln)
        if letters < max(2, len(ln) * 0.45):
            continue
        if ln.lower() in lines:
            continue
        lines.append(ln)
    return "\n".join(lines)[:1500]


def _ocr_frame(path):
    try:
        p = subprocess.run(["tesseract", path, "stdout", "--psm", "6", "-l", "eng"], stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, text=True, timeout=25)
        return _clean_ocr(p.stdout)
    except Exception:
        return ""


def extract_frames(source, duration, out_dir, max_frames=36, cache_dir=None, ctx=None, is_url=False):
    """Extract up to max_frames evenly spaced frames, compute hashes/stats, OCR them, return metadata list.

    `source` is either a local video file (is_url=False) or the lecture stream URL
    (is_url=True) — in online mode each frame is fetched straight from the stream,
    so the video is never downloaded."""
    from PIL import Image
    os.makedirs(out_dir, exist_ok=True)
    cache_dir = cache_dir or out_dir
    cache_path = os.path.join(out_dir, "frames.json")
    if os.path.isfile(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
            if meta and all(os.path.isfile(os.path.join(out_dir, os.path.basename(m["file"]))) for m in meta) and \
                    all("ocr" in m and "blank" in m for m in meta) and len(meta) <= max_frames:
                _stage(ctx, "frames", 46, f"Reusing {len(meta)} cached lecture frames…")
                return meta
        except Exception:
            pass
    _stage(ctx, "frames", 45, "Sampling lecture frames straight from the stream…" if is_url else "Sampling lecture frames…")
    dur = float(duration or 0)
    if dur <= 0 and not is_url:
        dur = _ffprobe_duration(source) or 0.0
    if dur <= 0:
        raise RuntimeError("Could not determine lecture duration for frame sampling")
    n = max(1, min(int(max_frames), int(math.ceil(dur / 2.0)), 48))
    times = [round(((i + 0.5) / n) * dur, 2) for i in range(n)]
    times = [min(t, max(0.0, dur - 0.4)) for t in times]
    names = [f"f_{i:03d}.jpg" for i in range(n)]
    done = [0]
    lock = threading.Lock()
    workers = 3 if is_url else 4

    def work(i):
        _ctxcheck(ctx)
        ok = False
        try:
            ok = _grab_frame(source, times[i], os.path.join(out_dir, names[i]), ctx=ctx, is_url=is_url)
        except InterruptedError:
            raise
        except Exception:
            ok = False
        with lock:
            done[0] += 1
            if ctx is not None:
                ctx.set_stage("frames", round(45 + 3 * done[0] / max(1, n), 1), f"Sampling frames… {done[0]}/{n}")
        return i, ok

    got = set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        for i, ok in ex.map(work, range(n)):
            if ok:
                got.add(i)
    frames = []
    for i in range(n):
        if i not in got:
            continue
        p = os.path.join(out_dir, names[i])
        try:
            im = Image.open(p)
            mean, std = _img_stats(im)
            h = _ahash(im)
            w, hh = im.size
            frames.append({"i": len(frames), "t": times[i], "file": names[i], "w": w, "h": hh,
                           "hash": f"{h:016x}", "mean": mean, "std": std, "blank": bool(std < 7.0), "ocr": ""})
        except Exception:
            continue
    if not frames:
        raise RuntimeError("No frames could be extracted from the lecture video")
    # OCR non-blank frames in parallel; near-identical frames reuse the representative's OCR
    _stage(ctx, "ocr", 48, "Reading on-screen text from frames…")
    reps, dups = [], []
    for f in frames:
        if f["blank"]:
            continue
        h = int(f["hash"], 16)
        rep = next((r for r in reps if _hamming(h, int(r["hash"], 16)) <= 4), None)
        if rep is not None:
            f["dup_of"] = rep["i"]; dups.append(f)
        else:
            reps.append(f)
    ocr_jobs = reps

    def ocr_one(f):
        _ctxcheck(ctx)
        return f, _ocr_frame(os.path.join(out_dir, f["file"]))

    done_n = [0]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(ocr_one, f) for f in ocr_jobs]
        for fut in concurrent.futures.as_completed(futs):
            try:
                f, text = fut.result()
                f["ocr"] = text
            except InterruptedError:
                raise
            except Exception:
                pass
            done_n[0] += 1
            if ctx is not None:
                ctx.set_stage("ocr", round(48 + 3 * done_n[0] / max(1, len(ocr_jobs)), 1),
                              f"Reading on-screen text… {done_n[0]}/{len(ocr_jobs)}")
    by_i = {f["i"]: f for f in frames}
    for f in dups:
        f["ocr"] = by_i.get(f.get("dup_of"), {}).get("ocr", "")
    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
        tmp = cache_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(frames, f, ensure_ascii=False)
        os.replace(tmp, cache_path)
    return frames


def pick_informative_frames(frames, limit=12, prefer_ocr=True):
    """Distinct, text-rich, non-blank frames ordered by a heuristic score (for contact sheets/snapshots)."""
    cands = [f for f in frames if not f.get("blank")]
    if not cands:
        cands = list(frames)
    scored = sorted(cands, key=lambda f: (-(len(f.get("ocr") or "") if prefer_ocr else 0) - (30 if f.get("std", 0) > 18 else 0),
                                          f["t"]))
    picked = []
    seen_hash = []
    for f in scored:
        h = int(f["hash"], 16) if isinstance(f.get("hash"), str) else (f.get("hash") or 0)
        if any(_hamming(h, g) <= 5 for g in seen_hash):
            continue
        if any(abs(f["t"] - p["t"]) < 1.2 for p in picked):
            continue
        picked.append(f)
        seen_hash.append(h)
        if len(picked) >= limit:
            break
    return sorted(picked, key=lambda f: f["t"])


def build_contact_sheets(frames, out_dir, max_sheets=2, per_sheet=9, ctx=None):
    """Compose up to max_sheets labelled contact sheets (3x3) of the most informative frames."""
    from PIL import Image, ImageDraw, ImageFont
    _stage(ctx, "frames", 52, "Building frame contact sheets for the AI panel…")
    chosen = pick_informative_frames(frames, limit=max_sheets * per_sheet)
    if not chosen:
        return []
    try:
        font = ImageFont.truetype(FONT_BOLD, 24)
    except Exception:
        font = ImageFont.load_default()
    TW, TH, LAB, PAD, COLS = 600, 338, 40, 10, 3
    paths = []
    for si in range(0, len(chosen), per_sheet):
        chunk = chosen[si:si + per_sheet]
        rows = math.ceil(len(chunk) / COLS)
        W = COLS * TW + (COLS + 1) * PAD
        H = rows * (TH + LAB) + (rows + 1) * PAD
        sheet = Image.new("RGB", (W, H), (18, 22, 32))
        dr = ImageDraw.Draw(sheet)
        for j, f in enumerate(chunk):
            r, c = divmod(j, COLS)
            x, y = PAD + c * (TW + PAD), PAD + r * (TH + LAB + PAD)
            try:
                im = Image.open(os.path.join(out_dir, f["file"])).convert("RGB")
                im.thumbnail((TW, TH))
                ox = x + (TW - im.width) // 2
                oy = y + (TH - im.height) // 2
                sheet.paste(im, (ox, oy))
            except Exception:
                continue
            dr.rectangle([x, y, x + TW, y + TH], outline=(70, 84, 120), width=2)
            dr.rectangle([x, y + TH, x + TW, y + TH + LAB], fill=(28, 34, 52))
            dr.text((x + 12, y + TH + 6), f"Frame @ {fmt_clock(f['t'])}  (t={f['t']}s)", font=font, fill=(255, 224, 130))
        p = os.path.join(out_dir, f"contact_{len(paths) + 1}.jpg")
        sheet.save(p, "JPEG", quality=80)
        paths.append(p)
    return paths


# --------------------------------------------------------------------------- Openverse illustrations
IMAGE_LOCKS = {}
_IMG_LOCK = threading.Lock()


def _clean_query(q):
    q = re.sub(r"[^\w\s\-&+./]", " ", str(q or ""))
    q = re.sub(r"\s+", " ", q).strip()
    return q[:90]


_IMG_STOP = {
    "the", "and", "for", "with", "using", "use", "used", "taking", "take", "into", "from", "that", "this",
    "diagram", "illustration", "image", "photo", "picture", "concept", "explained", "example", "examples",
    "simple", "clean", "basic", "overview", "explanation", "showing", "show", "about", "over", "under",
    "a", "an", "of", "in", "on", "to", "how", "what", "why", "at", "by", "is", "are", "or", "vs",
}


def _img_terms(q):
    out = []
    for w in re.findall(r"[a-z0-9+#]+", str(q or "").lower()):
        if len(w) < 2 or w in _IMG_STOP:
            continue
        stem = w[:5] if len(w) > 5 else w
        if stem not in out:
            out.append(stem)
    return out


def _img_score(text, terms, weight=1):
    t = (text or "").lower()
    if not t or not terms:
        return 0
    return weight * sum(1 for s in terms if s in t)


def _strip_html(s):
    s = re.sub(r"<[^>]+>", " ", str(s or ""))
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def _fallback_queries(q):
    words = [w for w in re.split(r"\s+", q) if len(w) > 2 and w.lower() not in
             ("the", "and", "for", "with", "diagram", "illustration", "image", "photo", "concept", "explained", "example")]
    out = []
    if len(words) > 2:
        out.append(" ".join(words[:3]))
    if len(words) > 1:
        out.append(" ".join(words[:2]))
    return out


WIKI_UA = "StudyHubAINotes/1.0 (local educational notes generator; studyhub@example.local)"
_SOURCE_COOLDOWN = {"commons": 0.0, "openverse": 0.0}
_COOLDOWN_LOCK = threading.Lock()


def _cooling(name):
    with _COOLDOWN_LOCK:
        return time.time() < _SOURCE_COOLDOWN.get(name, 0.0)


def _cool(name, seconds):
    with _COOLDOWN_LOCK:
        _SOURCE_COOLDOWN[name] = max(_SOURCE_COOLDOWN.get(name, 0.0), time.time() + seconds)


def _wiki_json(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": WIKI_UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if r.headers.get("mediawiki-api-error"):
            raise RuntimeError("mediawiki-api-error: " + str(r.headers.get("mediawiki-api-error")))
        return json.loads(r.read().decode("utf-8", "replace"))


def _wikimedia_search(q, limit=12):
    if _cooling("commons"):
        return []
    params = urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrsearch": "filetype:bitmap " + q,
        "gsrnamespace": 6, "gsrlimit": limit, "prop": "imageinfo",
        "iiprop": "url|mime|size|extmetadata", "iiurlwidth": 1100, "format": "json",
    })
    try:
        data = _wiki_json("https://commons.wikimedia.org/w/api.php?" + params)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            _cool("commons", 180)
            return []
        raise
    except RuntimeError:
        _cool("commons", 180)
        raise
    pages = (data.get("query") or {}).get("pages") or {}
    out = []
    for p in sorted(pages.values(), key=lambda x: x.get("index", 99)):
        ii = (p.get("imageinfo") or [{}])[0]
        mime = (ii.get("mime") or "").lower()
        if mime not in ("image/jpeg", "image/png", "image/webp", "image/gif"):
            continue
        w, h = int(ii.get("width") or 0), int(ii.get("height") or 0)
        if w and h and (min(w, h) < 260 or max(w, h) / max(1, min(w, h)) > 5.2):
            continue
        em = ii.get("extmetadata") or {}
        title = re.sub(r"^File:", "", p.get("title") or "")
        title = re.sub(r"\.(png|jpe?g|gif|webp)$", "", title, flags=re.I).replace("_", " ").strip()
        artist = _strip_html((em.get("Artist") or {}).get("value"))
        lic = _strip_html((em.get("LicenseShortName") or {}).get("value")) or "Free license"
        desc = _strip_html((em.get("ImageDescription") or {}).get("value"))
        credit = _strip_html((em.get("Credit") or {}).get("value"))
        out.append({
            "source_name": "Wikimedia Commons",
            "title": title[:120], "desc": desc[:300], "creator": (artist or "Wikimedia contributor")[:70],
            "license": lic[:30], "license_version": "",
            "url": (ii.get("thumburl") or ii.get("url") or "").split("?")[0],
            "landing": ii.get("descriptionurl") or "",
            "width": w, "height": h, "mime": mime,
            "text": " ".join([title, desc, credit]),
            "referer": "https://commons.wikimedia.org/",
        })
    return out


def _openverse_search(q, page_size=12):
    if _cooling("openverse"):
        return []
    params = urllib.parse.urlencode({"q": q, "license_type": "commercial", "page_size": page_size})
    url = "https://api.openverse.org/v1/images/?" + params
    req = urllib.request.Request(url, headers={"User-Agent": OV_UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        if e.code == 429:
            ra = 0
            try: ra = int(e.headers.get("Retry-After") or 0)
            except Exception: ra = 0
            _cool("openverse", max(90, min(600, ra or 90)))
            return []
        raise
    out = []
    for item in data.get("results") or []:
        if not isinstance(item, dict):
            continue
        iurl = item.get("url") or ""
        ft = (item.get("filetype") or os.path.splitext(urllib.parse.urlparse(iurl).path)[1].lstrip(".")).lower()
        if not iurl or ft in ("svg", "gif", "tiff", "tif", "bmp"):
            continue
        if iurl.lower().split("?")[0].endswith((".svg", ".gif", ".tif", ".tiff", ".bmp")):
            continue
        w, h = item.get("width") or 0, item.get("height") or 0
        if w and h and (min(w, h) < 280 or max(w, h) / max(1, min(w, h)) > 5.2):
            continue
        tags = " ".join((t.get("name") or "") for t in (item.get("tags") or []) if isinstance(t, dict))
        out.append({
            "source_name": (item.get("source") or "Openverse"),
            "title": item.get("title") or "",
            "creator": item.get("creator") or "",
            "license": (item.get("license") or "").upper().replace("-", " "),
            "license_version": item.get("license_version") or "",
            "url": iurl, "landing": item.get("foreign_landing_url") or "",
            "width": w, "height": h, "mime": ft,
            "text": " ".join([item.get("title") or "", tags, item.get("creator") or ""]),
            "referer": item.get("foreign_landing_url") or "https://openverse.org/",
        })
    return out


def _commons_file_info(file_title):
    """Metadata + large PNG/JPEG thumb for one Commons file (single-title lookup, not search)."""
    params = urllib.parse.urlencode({"action": "query", "titles": file_title, "prop": "imageinfo",
                                     "iiprop": "url|mime|size|extmetadata", "iiurlwidth": 1100, "format": "json"})
    try:
        data = _wiki_json("https://commons.wikimedia.org/w/api.php?" + params)
    except Exception:
        return None
    pages = (data.get("query") or {}).get("pages") or {}
    page = next(iter(pages.values()), None)
    if not page or page.get("missing") is not None:
        return None
    ii = (page.get("imageinfo") or [{}])[0]
    mime = (ii.get("mime") or "").lower()
    url = (ii.get("thumburl") or ii.get("url") or "").split("?")[0]
    if mime not in ("image/jpeg", "image/png", "image/webp", "image/gif", "image/svg+xml"):
        return None
    if mime == "image/svg+xml" and url.lower().endswith(".svg"):
        return None
    w, h = int(ii.get("thumbwidth") or ii.get("width") or 0), int(ii.get("thumbheight") or ii.get("height") or 0)
    if w and h and (min(w, h) < 180 or max(w, h) / max(1, min(w, h)) > 5.2):
        return None
    em = ii.get("extmetadata") or {}
    title = re.sub(r"^File:", "", page.get("title") or file_title)
    title = re.sub(r"\.(png|jpe?g|gif|webp|svg)$", "", title, flags=re.I).replace("_", " ").strip()
    artist = _strip_html((em.get("Artist") or {}).get("value"))
    artist = re.sub(r"^No machine-readable author provided\.?\s*", "", artist)
    artist = re.sub(r"\s*assumed \(based on copyright claims\)\.?", "", artist).strip(" .;,")
    lic = _strip_html((em.get("LicenseShortName") or {}).get("value")) or "Free license"
    desc = _strip_html((em.get("ImageDescription") or {}).get("value")) or _strip_html((em.get("ObjectName") or {}).get("value"))
    return {
        "source_name": "Wikipedia / Wikimedia Commons",
        "title": title[:120] or file_title, "desc": desc[:300], "creator": (artist or "Wikimedia contributor")[:70],
        "license": lic[:30], "license_version": "",
        "url": url, "landing": ii.get("descriptionurl") or "",
        "width": w, "height": h, "text": " ".join([title, desc]),
        "referer": "https://commons.wikimedia.org/",
    }


def _wiki_article_image(q, terms):
    """Find the best-matching English Wikipedia article and use a real image from it (reliable, no search rate limit on REST)."""
    need = max(1, math.ceil(len(terms) * 0.6))
    try:
        data = _wiki_json("https://en.wikipedia.org/w/rest.php/v1/search/page?" + urllib.parse.urlencode({"q": q, "limit": 4}))
    except Exception:
        return None
    for p in data.get("pages") or []:
        title = p.get("title") or ""
        desc = p.get("description") or ""
        excerpt = _strip_html(p.get("excerpt") or "")
        if _img_score(" ".join([title, desc, excerpt]), terms) < need:
            continue
        key = p.get("key") or ""
        if not key:
            continue
        try:
            ml = _wiki_json("https://en.wikipedia.org/api/rest_v1/page/media-list/" + urllib.parse.quote(key, safe=""))
        except Exception:
            continue
        items = [it for it in (ml.get("items") or []) if it.get("type") == "image"]
        ranked = []
        for idx, it in enumerate(items):
            ft = it.get("title") or ""
            low = ft.lower()
            if any(w in low for w in ("icon", "logo", "flag", "symbol", "barnstar", "edit-clear", "question_book", "wiki", "commons", "portal", "edit-")):
                continue
            cap = (it.get("caption") or {}).get("text") if isinstance(it.get("caption"), dict) else ""
            clean_ft = re.sub(r"^File:", "", ft).replace("_", " ")
            sc = _img_score(" ".join([clean_ft, cap or ""]), terms)
            if sc < 1:
                continue  # don't trust an unrelated lead image (e.g. a stray photo on the article)
            ranked.append((-sc, 0 if it.get("leadImage") else 1, idx, it))
        ranked.sort(key=lambda x: (x[0], x[1], x[2]))
        for _, _, _, it in ranked[:8]:
            ft = it.get("title") or ""
            info = _commons_file_info(ft)
            if info:
                cap = (it.get("caption") or {}).get("text") if isinstance(it.get("caption"), dict) else ""
                if cap and not info.get("desc"):
                    info["desc"] = cap[:300]
                return info
    return None


def _save_image_as_jpeg(raw, ipath):
    from PIL import Image
    im = Image.open(raw)
    try:
        if getattr(im, "is_animated", False):
            im.seek(0)
    except Exception:
        pass
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert("RGB")
    if im.width < 220 or im.height < 140:
        raise RuntimeError("image too small")
    if im.width > 1000:
        im = im.resize((1000, int(im.height * 1000 / im.width)), Image.LANCZOS)
    im.save(ipath, "JPEG", quality=84)



# --------------------------------------------------------------------------- watermark rejection
_WM_WORDS = ("watermark", "watermarked", "shutterstock", "getty images", "gettyimages", "istock",
             "dreamstime", "123rf", "alamy", "depositphotos", "vecteezy", "freepik", "adobe stock",
             "stock photo", "stockphoto", "canstock", "bigstock", "pond5", "storyblocks", "envato",
             "zoonar", "agefotostock", "superstock", "photodune", "crushpixel", "pngtree", "cleanpng",
             "seekpng", "pngwing", "kisspng", "clipartmax", "clipground")
_WM_OCR = ("shutterstock", "getty", "istock", "dreamstime", "123rf", "alamy", "depositphotos",
           "vecteezy", "freepik", "adobe stock", "watermark", "canstock", "bigstock", "pond5",
           "storyblocks", "envato", "pngtree", "cleanpng", "seekpng", "pngwing", "kisspng",
           "sample", "preview", "©", "(c)")

def _meta_watermarked(it):
    """Reject candidates whose title/description/credit/source advertises a stock or watermark site."""
    blob = " ".join(str(it.get(k) or "") for k in ("title", "desc", "text", "creator", "source_name",
                                                   "landing", "url", "license")).lower()
    return any(w in blob for w in _WM_WORDS)

def _ocr_watermarked(path):
    """OCR the image and reject it if a stock-site name or watermark marker is burned into the pixels."""
    try:
        out = subprocess.run(["tesseract", path, "stdout", "--psm", "11", "-l", "eng"],
                             capture_output=True, text=True, timeout=25)
        txt = (out.stdout or "").lower()
    except Exception:
        return False
    if not txt.strip():
        return False
    return any(w in txt for w in _WM_OCR)

def _has_watermark_band(path):
    """Cheap heuristic: a flat, high-contrast strip along the bottom edge often marks a watermark bar."""
    try:
        from PIL import Image
        im = Image.open(path).convert("L")
        w, h = im.size
        if h < 120 or w < 120:
            return False
        band = im.crop((0, int(h * 0.90), w, h))
        px = list(band.getdata())
        if not px:
            return False
        mean = sum(px) / len(px)
        var = sum((p - mean) ** 2 for p in px) / len(px)
        # very low variance + very light or very dark = a solid bar, not photo content
        return var < 90 and (mean > 235 or mean < 30)
    except Exception:
        return False

def _image_is_clean(path, it):
    if _meta_watermarked(it):
        return False
    if _ocr_watermarked(path):
        return False
    if _has_watermark_band(path):
        return False
    return True

def search_image(query, ctx=None):
    """Search + download one relevant illustration for `query` (cached).
    Order: best-matching Wikipedia article image -> Wikimedia Commons search -> keyword-checked Openverse."""
    q = _clean_query(query)
    if not q:
        return None
    key = hashlib.sha1(("v3|" + q.lower()).encode()).hexdigest()[:20]
    jpath = os.path.join(IMAGE_CACHE, key + ".json")
    ipath = os.path.join(IMAGE_CACHE, key + ".jpg")
    with _IMG_LOCK:
        lock = IMAGE_LOCKS.setdefault(key, threading.Lock())
    with lock:
        if os.path.isfile(jpath) and (os.path.isfile(ipath) or _peek_negative(jpath)):
            try:
                with open(jpath, "r", encoding="utf-8") as f:
                    c = json.load(f)
                if c.get("none"):
                    if time.time() - c.get("ts", 0) < 3 * 86400:
                        return None
                elif os.path.isfile(ipath):
                    c["path"] = ipath
                    return c
            except Exception:
                pass
        _ctxcheck(ctx)
        terms = _img_terms(q)
        need = max(1, math.ceil(len(terms) * 0.6)) if terms else 1
        attempts = [q]
        if len(terms) >= 2:
            j = " ".join(terms[:3])
            if j not in attempts: attempts.append(j)
        if len(terms) >= 3:
            j = " ".join(terms[:2])
            if j not in attempts: attempts.append(j)
        seen, result, transient = set(), None, False
        for qq in attempts:
            if result:
                break
            candidates = []
            try:
                wi = _wiki_article_image(qq, terms)
            except InterruptedError:
                raise
            except Exception:
                wi = None
            if wi:
                candidates.append(wi)
            try:
                for it in _wikimedia_search(qq):
                    if _img_score(it.get("text"), terms) >= need:
                        candidates.append(it)
            except InterruptedError:
                raise
            except Exception:
                pass
            if _cooling("openverse"):
                transient = True
            try:
                for it in _openverse_search(qq):
                    if _img_score(it.get("text"), terms) >= max(need, 2 if len(terms) >= 2 else 1):
                        candidates.append(it)
            except InterruptedError:
                raise
            except Exception:
                pass
            for it in candidates[:5]:
                _ctxcheck(ctx)
                if _meta_watermarked(it):
                    continue
                url = it.get("url") or ""
                if not url or url in seen:
                    continue
                seen.add(url)
                raw = os.path.join(IMAGE_CACHE, key + ".raw")
                try:
                    _download_stream(url, raw, ctx=ctx, timeout=35,
                                     headers={"User-Agent": WIKI_UA,
                                              "Referer": it.get("referer") or "https://commons.wikimedia.org/",
                                              "Accept": "image/avif,image/webp,image/*,*/*;q=0.8"})
                    if not _image_is_clean(raw, it):
                        try: os.remove(raw)
                        except OSError: pass
                        continue
                    _save_image_as_jpeg(raw, ipath)
                    try: os.remove(raw)
                    except OSError: pass
                    lic = (it.get("license") or "").strip()
                    licv = it.get("license_version") or ""
                    creator = (it.get("creator") or "Unknown creator").strip()[:60]
                    src = (it.get("source_name") or "Wikimedia Commons").strip()[:40]
                    lic_txt = (lic + (" " + str(licv) if licv and licv not in lic else "")).strip()
                    result = {"path": ipath, "query": q, "matched_query": qq,
                              "title": (it.get("title") or q).strip()[:120] or q,
                              "creator": creator, "license": lic_txt, "source": src,
                              "landing": it.get("landing") or "",
                              "credit": f"Image: {creator} · {lic_txt} · {src}".strip(" ·")}
                    break
                except InterruptedError:
                    raise
                except Exception:
                    transient = True
                    try: os.remove(raw)
                    except Exception: pass
                    continue
        _ctxcheck(ctx)
        if result:
            with open(jpath + ".tmp", "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False)
            os.replace(jpath + ".tmp", jpath)
        elif not transient:
            with open(jpath + ".tmp", "w", encoding="utf-8") as f:
                json.dump({"none": True, "ts": time.time()}, f)
            os.replace(jpath + ".tmp", jpath)
        return result


def _peek_negative(jpath):
    try:
        with open(jpath, "r", encoding="utf-8") as f:
            return bool(json.load(f).get("none"))
    except Exception:
        return False
