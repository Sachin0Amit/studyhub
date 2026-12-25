#!/usr/bin/env python3
"""AI provider abstraction for StudyHub AI Notes.

Supported providers:
  * codex     — OpenAI Codex CLI (ChatGPT login, or API key via env)
  * opencode  — OpenCode CLI (`opencode run -m <provider/model>`), uses logins already stored by OpenCode
  * OpenAI-compatible HTTP APIs (OpenAI, OpenRouter, DeepSeek, Groq, Mistral, xAI, Ollama, custom)
  * Anthropic Messages API
  * Google Gemini REST API

Config lives in ./ai_config.json (chmod 0600). API keys never leave the server;
the public API only exposes a masked hint.
"""
import base64, glob, json, os, re, shutil, socket, subprocess, threading, time, uuid
import requests

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE, "ai_config.json")
# v2.2 cloud support: keep all writes in a writable data dir when deployed
_SD = os.environ.get("STUDYHUB_DATA_DIR")
if _SD:
    try:
        os.makedirs(_SD, exist_ok=True)
        _cfg_dst = os.path.join(_SD, "ai_config.json")
        if not os.path.isfile(_cfg_dst) and os.path.isfile(CONFIG_PATH):
            shutil.copy2(CONFIG_PATH, _cfg_dst)
        CONFIG_PATH = _cfg_dst
    except Exception:
        pass
_CFG_LOCK = threading.RLock()
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")

# --------------------------------------------------------------------------- defaults
def _home(*p): return os.path.expanduser(os.path.join("~", *p))

def default_providers():
    oc = bool(_find_bin("opencode"))
    return [
        {"id": "codex", "type": "codex", "label": "ChatGPT · Codex CLI", "enabled": True, "model": "",
         "api_key": "", "base_url": "", "timeout": 300,
         "hint": "Uses the ChatGPT account you log into with Codex (device login below)."},
        {"id": "zai-cli", "type": "zaicli", "label": "Z.AI CLI (GLM)", "enabled": bool(_find_bin("z-ai")), "model": "",
         "api_key": "", "base_url": "", "timeout": 300,
         "hint": "Runs through the installed z-ai command-line tool — GLM chat + vision, no API key needed. Reads images, so it can study lecture frames."},
        {"id": "oc-deepseek", "type": "opencode", "label": "DeepSeek V4.1 · OpenCode", "enabled": oc,
         "model": "opencode/deepseek-v4.1-flash-free", "api_key": "", "base_url": "", "timeout": 300,
         "hint": "Runs through the OpenCode CLI and its built-in free model — no API key needed."},
        {"id": "oc-gemini", "type": "opencode", "label": "Google Gemini 3.1 Flash · OpenCode", "enabled": oc,
         "model": "google/gemini-3.1-flash-lite", "api_key": "", "base_url": "", "timeout": 300,
         "hint": "Runs through the OpenCode CLI using the Google account already connected to OpenCode. Supports images."},
        {"id": "openai", "type": "openai", "label": "OpenAI API", "enabled": False, "model": "gpt-4o-mini",
         "api_key": "", "base_url": "https://api.openai.com/v1", "timeout": 240,
         "hint": "Platform API key from platform.openai.com."},
        {"id": "anthropic", "type": "anthropic", "label": "Anthropic Claude API", "enabled": False,
         "model": "claude-sonnet-4-5", "api_key": "", "base_url": "https://api.anthropic.com", "timeout": 240,
         "hint": "API key from console.anthropic.com."},
        {"id": "gemini-api", "type": "gemini", "label": "Google Gemini API", "enabled": False,
         "model": "gemini-2.0-flash", "api_key": "", "base_url": "https://generativelanguage.googleapis.com",
         "timeout": 240, "hint": "API key from Google AI Studio (supports images)."},
        {"id": "zai", "type": "openai", "label": "Z.AI (GLM)", "enabled": False,
         "model": "glm-5.4", "api_key": "", "base_url": "https://api.z.ai/api/paas/v4", "timeout": 240,
         "hint": "Z.AI platform API key from z.ai (API Keys page). OpenAI-compatible; glm-5.4 and glm-5.3-flash read images. If you have a GLM Coding Plan key, use https://api.z.ai/api/coding/paas/v4 instead."},
        {"id": "openrouter", "type": "openai", "label": "OpenRouter", "enabled": False,
         "model": "openai/gpt-4o-mini", "api_key": "", "base_url": "https://openrouter.ai/api/v1", "timeout": 240,
         "hint": "One key for hundreds of models at openrouter.ai."},
        {"id": "deepseek", "type": "openai", "label": "DeepSeek API", "enabled": False,
         "model": "deepseek-chat", "api_key": "", "base_url": "https://api.deepseek.com/v1", "timeout": 240,
         "hint": "API key from platform.deepseek.com."},
        {"id": "groq", "type": "openai", "label": "Groq", "enabled": False,
         "model": "llama-3.3-70b-versatile", "api_key": "", "base_url": "https://api.groq.com/openai/v1", "timeout": 240,
         "hint": "Very fast inference at console.groq.com."},
        {"id": "mistral", "type": "openai", "label": "Mistral AI", "enabled": False,
         "model": "mistral-small-latest", "api_key": "", "base_url": "https://api.mistral.ai/v1", "timeout": 240,
         "hint": "API key from console.mistral.ai."},
        {"id": "xai", "type": "openai", "label": "xAI Grok", "enabled": False,
         "model": "grok-2-latest", "api_key": "", "base_url": "https://api.x.ai/v1", "timeout": 240,
         "hint": "API key from console.x.ai."},
        {"id": "ollama", "type": "openai", "label": "Ollama (local)", "enabled": False,
         "model": "llama3.2", "api_key": "ollama", "base_url": "http://127.0.0.1:11434/v1", "timeout": 300,
         "hint": "Runs open models locally. Start with `ollama serve` and pull a model."},
        {"id": "custom", "type": "openai", "label": "Custom OpenAI-compatible", "enabled": False,
         "model": "", "api_key": "", "base_url": "", "timeout": 240,
         "hint": "Any /v1/chat/completions endpoint (vLLM, LM Studio, LiteLLM, a proxy…)."},
    ]

DEFAULT_SETTINGS = {
    "auto_generate": True,
    "evidence_mode": "stream",
    "include_frames": True,
    "include_images": True,
    "ai_images": True,
    "language": "English",
    "ink_style": "blue",
    "whisper_model": "base",
    "max_frames": 36,
    "max_images": 3,
    "max_snapshots": 3,
}

DEFAULT_PANEL = {"analyst": "auto", "writer": "auto", "reviewer": "auto", "editor": "auto"}

def _find_bin(name):
    extra = []
    if name == "opencode":
        extra = [_home(".opencode", "bin", "opencode"), "/usr/local/bin/opencode", "/usr/bin/opencode"]
    elif name == "codex":
        extra = ["/usr/local/bin/codex", "/usr/bin/codex", "/usr/lib/chatgpt/resources/codex"]
    found = shutil.which(name)
    if found: return found
    for p in extra:
        if os.path.isfile(p) and os.access(p, os.X_OK): return p
    for p in glob.glob(_home(".nvm", "versions", "node", "*", "bin", name)):
        if os.access(p, os.X_OK): return p
    for p in glob.glob(_home(".local", "bin", name)) + glob.glob(_home(".bun", "bin", name)):
        if os.path.isfile(p) and os.access(p, os.X_OK): return p
    return None

def _child_env():
    env = dict(os.environ)
    extra = [_home(".opencode", "bin"), "/usr/local/bin", "/usr/bin"]
    for name in ("codex", "opencode"):
        b = _find_bin(name)
        if b: extra.append(os.path.dirname(b))
    extra += glob.glob(_home(".nvm", "versions", "node", "*", "bin"))
    path = env.get("PATH", "").split(":")
    env["PATH"] = ":".join([p for p in extra if p] + [p for p in path if p and p not in extra])
    env.setdefault("HOME", os.path.expanduser("~"))
    env["NO_COLOR"] = "1"; env["TERM"] = "dumb"
    return env

# --------------------------------------------------------------------------- config
def _new_config():
    return {"providers": default_providers(), "settings": dict(DEFAULT_SETTINGS), "panel": dict(DEFAULT_PANEL)}

def _merge_defaults(cfg):
    if not isinstance(cfg, dict): cfg = {}
    cfg.setdefault("providers", [])
    have = {p.get("id") for p in cfg["providers"] if isinstance(p, dict)}
    for dp in default_providers():
        if dp["id"] not in have: cfg["providers"].append(dp)
    st = cfg.setdefault("settings", {})
    for k, v in DEFAULT_SETTINGS.items():
        if k not in st: st[k] = v
    pn = cfg.setdefault("panel", {})
    for k, v in DEFAULT_PANEL.items():
        if k not in pn: pn[k] = v
    return cfg

def load_config():
    with _CFG_LOCK:
        cfg = None
        if os.path.isfile(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f: cfg = json.load(f)
            except Exception: cfg = None
        fresh = cfg is None
        cfg = _merge_defaults(cfg)
        if fresh: save_config(cfg)
        return cfg

def save_config(cfg):
    with _CFG_LOCK:
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f: json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.chmod(tmp, 0o600)
        os.replace(tmp, CONFIG_PATH)

# --------------------------------------------------------------------------- codex status / login
def _jwt_payload(tok):
    try:
        part = tok.split(".")[1]; part += "=" * (-len(part) % 4)
        return json.loads(base64.urlsafe_b64decode(part))
    except Exception:
        return {}

def codex_status():
    exe = _find_bin("codex")
    out = {"installed": bool(exe), "logged_in": False, "mode": "", "email": "", "plan": "",
           "detail": "Codex CLI not installed", "model": ""}
    if exe:
        try:
            out["version"] = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=8).stdout.strip()
        except Exception: pass
    auth_path = _home(".codex", "auth.json")
    if os.path.isfile(auth_path):
        try:
            with open(auth_path, "r", encoding="utf-8") as f: d = json.load(f)
            mode = d.get("auth_mode") or ("chatgpt" if d.get("tokens") else "apikey")
            tokens = d.get("tokens") or {}
            logged = bool(tokens.get("access_token") or tokens.get("id_token") or d.get("OPENAI_API_KEY"))
            out["mode"] = mode
            out["logged_in"] = logged
            if mode == "chatgpt":
                idt = tokens.get("id_token") or ""
                claims = _jwt_payload(idt)
                email = claims.get("email") or ""
                if not email:
                    try:
                        at = _jwt_payload(tokens.get("access_token") or "")
                        email = at.get("email") or ""
                    except Exception: pass
                out["email"] = email or d.get("email") or ""
                auth_claims = claims.get("https://api.openai.com/auth") or {}
                out["plan"] = auth_claims.get("chatgpt_plan_type") or ""
                out["detail"] = "Logged in with ChatGPT" + (f" · {out['email']}" if out["email"] else "")
            elif logged:
                out["detail"] = "Logged in with an OpenAI API key"
            else:
                out["detail"] = "Codex is not logged in"
        except Exception as e:
            out["detail"] = f"Could not read Codex credentials: {e}"
    elif exe:
        out["detail"] = "Not logged in — use “Login with ChatGPT” to connect"
    # model in user config.toml (informational only)
    try:
        with open(_home(".codex", "config.toml"), "r", encoding="utf-8") as f:
            m = re.search(r'^\s*model\s*=\s*"([^"]+)"', f.read(), re.M)
            if m: out["model"] = m.group(1)
    except Exception: pass
    return out

class CodexLogin:
    """Drives `codex login --device-auth` headlessly and exposes the one-time code + URL."""
    def __init__(self):
        self.lock = threading.Lock()
        self.proc = None
        self.state = {"status": "idle", "url": "", "code": "", "detail": "", "log": []}
    def start(self):
        with self.lock:
            if self.proc and self.proc.poll() is None:
                return dict(self.state)
            exe = _find_bin("codex")
            if not exe: return {"status": "error", "detail": "Codex CLI is not installed on this machine."}
            self.state = {"status": "starting", "url": "https://auth.openai.com/codex/device", "code": "", "detail": "Requesting a one-time code…", "log": []}
            try:
                self.proc = subprocess.Popen([exe, "login", "--device-auth"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                             stderr=subprocess.STDOUT, text=True, bufsize=1, env=_child_env())
            except Exception as e:
                self.state.update(status="error", detail=str(e)); return dict(self.state)
            threading.Thread(target=self._reader, args=(self.proc,), daemon=True).start()
            return dict(self.state)
    def _reader(self, proc):
        try:
            for raw in proc.stdout:
                line = ANSI_RE.sub("", raw).strip()
                if not line: continue
                with self.lock:
                    self.state["log"] = (self.state["log"] + [line])[-12:]
                    mu = re.search(r"https?://\S+", line)
                    if mu and "auth.openai.com" in mu.group(0): self.state["url"] = mu.group(0).rstrip(".,)")
                    mc = re.search(r"\b([A-Z0-9]{4,5}-[A-Z0-9]{4,5})\b", line)
                    if mc and not self.state["code"]:
                        self.state["code"] = mc.group(1)
                    if self.state["code"]:
                        self.state["status"] = "waiting"
                        self.state["detail"] = "Open the link, sign in, and enter the one-time code."
            rc = proc.wait()
        except Exception as e:
            rc = -1
            with self.lock: self.state.update(status="error", detail=str(e))
        with self.lock:
            if self.state.get("cancelled"):
                self.state.update(status="idle", detail="Login cancelled", code="")
            elif rc == 0 and codex_status().get("logged_in"):
                self.state.update(status="done", detail="Logged in with ChatGPT — Codex is ready.")
            elif rc == 0:
                self.state.update(status="done", detail="Login finished, but Codex still reports no credentials. Try again.")
            else:
                if self.state["status"] != "error":
                    self.state.update(status="error", detail=f"Login process exited ({rc}). The code may have expired — start again.")
            self.proc = None
    def status(self):
        with self.lock:
            st = dict(self.state); st["log"] = list(st.get("log") or [])
        st["codex"] = codex_status()
        if st["status"] in ("idle", "done", "error") and st["codex"].get("logged_in") and st["status"] != "error":
            st["status"] = "done" if st["status"] == "done" else st["status"]
        return st
    def cancel(self):
        with self.lock:
            p = self.proc
            if p and p.poll() is None:
                self.state["cancelled"] = True
                try: p.terminate()
                except Exception: pass
            self.state.update(status="idle", code="", detail="Login cancelled", cancelled=False)
        return self.status()

CODEX_LOGIN = CodexLogin()

# --------------------------------------------------------------------------- connectivity
def _key_of(p): return (p.get("api_key") or "").strip()

def provider_connected(p):
    t = p.get("type")
    if t == "codex": return bool(codex_status().get("logged_in"))
    if t == "zaicli": return bool(_find_bin("z-ai"))
    if t == "opencode":
        return bool(_find_bin("opencode")) and bool((p.get("model") or "").strip())
    if t in ("openai", "anthropic", "gemini"):
        if p.get("id") == "ollama":
            host = (p.get("base_url") or "").split("//")[-1].split("/")[0]
            h, _, port = host.partition(":")
            try:
                with socket.create_connection((h or "127.0.0.1", int(port or 11434)), timeout=0.4): return True
            except Exception: return False
        if p.get("id") == "custom": return bool(_key_of(p) and (p.get("base_url") or "").strip() and (p.get("model") or "").strip())
        return bool(_key_of(p))
    return False

def provider_available(p): return bool(p.get("enabled")) and provider_connected(p)

def provider_public(p):
    q = {k: v for k, v in p.items() if k != "api_key"}
    key = _key_of(p)
    q["has_key"] = bool(key)
    q["key_hint"] = ("…" + key[-4:]) if len(key) >= 8 else ("••••" if key and p.get("id") != "ollama" else "")
    q["connected"] = provider_connected(p)
    q["available"] = provider_available(p)
    if p.get("type") == "codex":
        st = codex_status()
        q["connected"] = bool(st.get("logged_in"))
        q["codex"] = st
    return q

def public_config():
    cfg = load_config()
    provs = [provider_public(p) for p in cfg["providers"]]
    return {"providers": provs, "settings": cfg["settings"], "panel": cfg["panel"],
            "codex": codex_status(),
            "connected": [p["id"] for p in provs if p.get("available")],
            "roles": ["analyst", "writer", "reviewer", "editor"]}

def update_config_payload(b):
    """POST /api/ai/settings — partial update of settings / panel."""
    cfg = load_config()
    if isinstance(b.get("settings"), dict):
        for k, v in b["settings"].items():
            if k in DEFAULT_SETTINGS:
                if k in ("auto_generate", "include_frames", "include_images", "ai_images"): v = bool(v)
                elif k in ("max_frames", "max_images", "max_snapshots"): v = max(0, min(48, int(v or 0)))
                elif k == "evidence_mode": v = "download" if str(v).lower() == "download" else "stream"
                cfg["settings"][k] = v
    if isinstance(b.get("panel"), dict):
        ids = {p["id"] for p in cfg["providers"]}
        for role in ("analyst", "writer", "reviewer", "editor"):
            v = b["panel"].get(role)
            if v == "auto" or v in ids: cfg["panel"][role] = v
    save_config(cfg)
    return public_config()

def update_provider(b):
    """Create or update a provider entry. Blank api_key keeps the stored key."""
    cfg = load_config()
    pid = (b.get("id") or "").strip()
    entry = next((p for p in cfg["providers"] if p.get("id") == pid), None) if pid else None
    if entry is None:
        if not b.get("type"): raise ValueError("type required")
        pid = pid or (re.sub(r"[^a-z0-9_-]", "", (b.get("type") or "custom").lower()) + "-" + uuid.uuid4().hex[:6])
        entry = {"id": pid, "type": b["type"], "label": b.get("label") or pid, "enabled": True,
                 "model": b.get("model") or "", "api_key": "", "base_url": b.get("base_url") or "", "timeout": 240}
        cfg["providers"].append(entry)
    for k in ("label", "model", "base_url", "hint"):
        if k in b and b[k] is not None and k != "id": entry[k] = str(b[k]).strip() if isinstance(b[k], str) else b[k]
    if "enabled" in b: entry["enabled"] = bool(b["enabled"])
    if "timeout" in b:
        try: entry["timeout"] = max(30, min(900, int(b["timeout"])))
        except Exception: pass
    if b.get("clear_key"): entry["api_key"] = ""
    elif isinstance(b.get("api_key"), str) and b["api_key"].strip(): entry["api_key"] = b["api_key"].strip()
    if entry["type"] == "codex": entry["enabled"] = bool(b.get("enabled", entry.get("enabled", True)))
    save_config(cfg)
    return provider_public(entry)

def mask_config_for_export(cfg): return public_config()

# --------------------------------------------------------------------------- panel resolution
ROLES = ["analyst", "writer", "reviewer", "editor"]

def _pick_auto(avail, n):
    if n <= 0: return []
    A = avail[0]
    if n == 1: return [A, A, A, A]
    B = avail[1]
    analyst, writer = A, B
    reviewer = avail[2] if n >= 3 else A
    editor = avail[3] if n >= 4 else (B if n == 2 else A)
    return [analyst, writer, reviewer, editor]

def resolve_panel(cfg=None, override=None):
    cfg = cfg or load_config()
    avail = [p for p in cfg["providers"] if provider_available(p)]
    if not avail:
        raise RuntimeError("No AI provider is connected. Open AI Settings → connect ChatGPT/Codex login or add an API key (or use the built-in OpenCode models).")
    auto = _pick_auto(avail, len(avail))
    by_id = {p["id"]: p for p in avail}
    panel = cfg.get("panel") or {}
    out = {}
    for i, role in enumerate(ROLES):
        want = panel.get(role, "auto")
        if override and override.get(role) in by_id: out[role] = by_id[override[role]]
        elif want != "auto" and want in by_id: out[role] = by_id[want]
        else: out[role] = auto[i]
    return out

def panel_summary(panel):
    return {r: {"id": panel[r]["id"], "label": panel[r].get("label") or panel[r]["id"], "model": panel[r].get("model") or ""} for r in ROLES}

# --------------------------------------------------------------------------- subprocess helper
def _run_proc(cmd, cwd=None, input_text=None, timeout=300, cancel=None):
    env = _child_env()
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
    out_chunks, err_chunks = [], []
    def reader(stream, buf):
        try:
            for line in stream: buf.append(line)
        except Exception: pass
    t1 = threading.Thread(target=reader, args=(proc.stdout, out_chunks), daemon=True)
    t2 = threading.Thread(target=reader, args=(proc.stderr, err_chunks), daemon=True)
    t1.start(); t2.start()
    if input_text is not None:
        try:
            proc.stdin.write(input_text); proc.stdin.close()
        except Exception: pass
    deadline = time.time() + max(10, timeout)
    stop_reason = ""
    while proc.poll() is None:
        if cancel is not None and cancel.is_set(): stop_reason = "cancelled"; break
        if time.time() > deadline: stop_reason = "timeout"; break
        time.sleep(0.2)
    if stop_reason:
        try: proc.terminate()
        except Exception: pass
        try: proc.wait(timeout=3)
        except Exception:
            try: proc.kill()
            except Exception: pass
    try: proc.wait(timeout=5)
    except Exception: pass
    t1.join(timeout=2); t2.join(timeout=2)
    out = "".join(out_chunks); err = "".join(err_chunks)
    if stop_reason == "cancelled": raise InterruptedError("cancelled")
    if stop_reason == "timeout": raise TimeoutError(f"AI call timed out after {int(timeout)}s")
    return proc.returncode or 0, out, err

# --------------------------------------------------------------------------- calls
def _strip(s): return ANSI_RE.sub("", s or "").strip()

def _call_codex(p, prompt, images, workdir, timeout, cancel):
    exe = _find_bin("codex")
    if not exe: raise RuntimeError("Codex CLI is not installed")
    if not codex_status().get("logged_in"):
        raise RuntimeError("ChatGPT/Codex is not logged in. Open AI Settings → Login with ChatGPT, then retry (or enable another provider).")
    wd = workdir or "/tmp"
    os.makedirs(wd, exist_ok=True)
    outfile = os.path.join(wd, f"codex_last_{uuid.uuid4().hex[:8]}.txt")
    cmd = [exe, "exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only",
           "--color", "never", "-C", wd, "-o", outfile]
    if (p.get("model") or "").strip(): cmd += ["-m", p["model"].strip()]
    for im in images or []:
        if im and os.path.isfile(im): cmd += ["-i", os.path.abspath(im)]
    cmd += ["-"]
    rc, out, err = _run_proc(cmd, cwd=wd, input_text=prompt, timeout=timeout, cancel=cancel)
    text = ""
    if os.path.isfile(outfile):
        try:
            with open(outfile, "r", encoding="utf-8", errors="replace") as f: text = f.read().strip()
        finally:
            try: os.remove(outfile)
            except OSError: pass
    if not text:
        # best-effort fallback: last non-log chunk of stdout after the echoed prompt
        clean = _strip(out)
        text = clean.split("\ncodex\n")[-1].split("\ntokens used")[0].strip() if "\ncodex\n" in clean else ""
    if rc != 0 and not text:
        raise RuntimeError("Codex CLI failed: " + (_strip(err) or _strip(out))[-400:])
    if not text: raise RuntimeError("Codex CLI returned an empty response")
    return text

def _call_opencode(p, prompt, images, workdir, timeout, cancel):
    exe = _find_bin("opencode")
    if not exe: raise RuntimeError("OpenCode CLI is not installed")
    model = (p.get("model") or "").strip()
    if not model: raise RuntimeError("OpenCode provider has no model configured")
    wd = workdir or "/tmp"
    cmd = [exe, "run", "-m", model, "--format", "json", "--archived"]
    for im in images or []:
        if im and os.path.isfile(im): cmd += ["-f", os.path.abspath(im)]
    cmd += [prompt]
    rc, out, err = _run_proc(cmd, cwd=wd, timeout=timeout, cancel=cancel)
    texts, errors = [], []
    for line in (out or "").splitlines():
        line = line.strip()
        if not line.startswith("{"): continue
        try: ev = json.loads(line)
        except Exception: continue
        typ = ev.get("type")
        part = ev.get("part") or {}
        if typ == "text" and isinstance(part.get("text"), str): texts.append(part["text"])
        elif typ == "error":
            msg = part.get("error") or ev.get("error") or part.get("message") or part
            if isinstance(msg, dict): msg = msg.get("data", {}).get("message") or msg.get("message") or json.dumps(msg)[:300]
            errors.append(str(msg))
    text = "".join(texts).strip()
    if not text and rc != 0:
        raise RuntimeError(_strip(err)[-400:] or " | ".join(errors)[-400:] or f"OpenCode CLI exited {rc}")
    if not text:
        raise RuntimeError(" | ".join(errors)[-400:] or _strip(out)[-400:] or "OpenCode CLI returned an empty response")
    return text

def _call_zaicli(p, prompt, images, workdir, timeout, cancel):
    """Z.AI CLI (z-ai): `z-ai chat` / `z-ai vision` with a JSON output file.
    No API key — the CLI carries its own credentials."""
    exe = _find_bin("z-ai")
    if not exe:
        raise RuntimeError("The z-ai CLI is not installed (or not on PATH)")
    wd = workdir or "/tmp"
    os.makedirs(wd, exist_ok=True)
    out_json = os.path.join(wd, f"zai_{uuid.uuid4().hex[:8]}.json")
    cmd = [exe, "vision" if images else "chat", "-p", prompt, "-o", out_json]
    for im in images or []:
        if im and os.path.isfile(im):
            cmd += ["-i", os.path.abspath(im)]
    rc, out, err = _run_proc(cmd, cwd=wd, timeout=timeout, cancel=cancel)
    text = ""
    try:
        if os.path.isfile(out_json):
            with open(out_json, "r", encoding="utf-8") as f:
                d = json.load(f)
            msg = ((d.get("choices") or [{}])[0].get("message") or {})
            c = msg.get("content")
            if isinstance(c, list):
                c = "".join(x.get("text", "") for x in c if isinstance(x, dict))
            text = (c or "").strip()
    finally:
        try: os.remove(out_json)
        except OSError: pass
    if not text:
        raise RuntimeError("z-ai CLI returned an empty response: " + (_strip(err) or _strip(out))[-300:])
    return text


def _data_url(path):
    ext = os.path.splitext(path)[1].lower().lstrip(".") or "jpeg"
    mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif"}.get(ext, "image/jpeg")
    with open(path, "rb") as f: b = base64.b64encode(f.read()).decode()
    return f"data:{mime};base64,{b}", mime

def _call_openai_compat(p, prompt, images, timeout, cancel):
    base = (p.get("base_url") or "").strip().rstrip("/")
    if not base: raise RuntimeError("base_url is required for this provider")
    model = (p.get("model") or "").strip()
    if not model: raise RuntimeError("model is required for this provider")
    key = _key_of(p)
    url = base + "/chat/completions"
    if images:
        content = [{"type": "text", "text": prompt}]
        for im in images:
            du, _ = _data_url(im)
            content.append({"type": "image_url", "image_url": {"url": du}})
    else:
        content = prompt
    payload = {"model": model, "messages": [{"role": "user", "content": content}], "stream": False, "temperature": 0.35, "max_tokens": 6000}
    headers = {"Content-Type": "application/json"}
    if key and p.get("id") != "ollama": headers["Authorization"] = f"Bearer {key}"
    if "openrouter.ai" in base:
        headers["HTTP-Referer"] = "http://localhost:8899"; headers["X-Title"] = "StudyHub AI Notes"
    t0 = time.time()
    while True:
        if cancel is not None and cancel.is_set(): raise InterruptedError("cancelled")
        r = requests.post(url, headers=headers, json=payload, timeout=(12, max(20, timeout - (time.time() - t0))))
        if r.status_code < 400: break
        body = r.text[:500]
        # some modern reasoning models reject temperature/max_tokens → retry with their preferred params
        if r.status_code == 400 and ("temperature" in body or "max_tokens" in body) and (time.time() - t0) < timeout - 10:
            payload.pop("temperature", None)
            if "max_tokens" in body:
                payload.pop("max_tokens", None); payload["max_completion_tokens"] = 6000
            continue
        if r.status_code == 400 and "max_completion_tokens" in body and "max_tokens" in payload:
            payload.pop("max_tokens", None); continue
        raise RuntimeError(f"HTTP {r.status_code}: {body}")
    d = r.json()
    msg = ((d.get("choices") or [{}])[0].get("message") or {})
    c = msg.get("content")
    if isinstance(c, list): c = "".join(x.get("text", "") for x in c if isinstance(x, dict))
    text = (c or "").strip()
    if not text: raise RuntimeError("Provider returned an empty message: " + json.dumps(d)[:300])
    return text

def _call_anthropic(p, prompt, images, timeout, cancel):
    base = ((p.get("base_url") or "https://api.anthropic.com").strip().rstrip("/"))
    url = base + ("/v1/messages" if not base.endswith("/v1") else "/messages")
    key = _key_of(p)
    content = []
    for im in images:
        du, _ = _data_url(im)
        head, b64 = du.split(",", 1)
        content.append({"type": "image", "source": {"type": "base64", "media_type": head.split(";")[0].split(":")[1], "data": b64}})
    content.append({"type": "text", "text": prompt})
    payload = {"model": (p.get("model") or "claude-sonnet-4-5").strip(), "max_tokens": 6000, "temperature": 0.35,
               "messages": [{"role": "user", "content": content}]}
    headers = {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    r = requests.post(url, headers=headers, json=payload, timeout=(12, timeout))
    if r.status_code >= 400: raise RuntimeError(f"HTTP {r.status_code}: {r.text[:500]}")
    parts = r.json().get("content") or []
    text = "".join(x.get("text", "") for x in parts if isinstance(x, dict) and x.get("type") == "text").strip()
    if not text: raise RuntimeError("Anthropic returned an empty response")
    return text

def _call_gemini(p, prompt, images, timeout, cancel):
    base = ((p.get("base_url") or "https://generativelanguage.googleapis.com").strip().rstrip("/"))
    model = (p.get("model") or "gemini-2.0-flash").strip()
    url = f"{base}/v1beta/models/{model}:generateContent"
    parts = [{"text": prompt}]
    for im in images:
        du, _ = _data_url(im)
        head, b64 = du.split(",", 1)
        parts.append({"inline_data": {"mime_type": head.split(";")[0].split(":")[1], "data": b64}})
    payload = {"contents": [{"role": "user", "parts": parts}], "generationConfig": {"maxOutputTokens": 6000, "temperature": 0.35}}
    r = requests.post(url, params={"key": _key_of(p)}, json=payload, timeout=(12, timeout))
    if r.status_code >= 400: raise RuntimeError(f"HTTP {r.status_code}: {r.text[:500]}")
    cands = r.json().get("candidates") or []
    if not cands: raise RuntimeError("Gemini returned no candidates: " + r.text[:300])
    ps = ((cands[0].get("content") or {}).get("parts") or [])
    text = "".join(x.get("text", "") for x in ps if isinstance(x, dict)).strip()
    if not text: raise RuntimeError("Gemini returned an empty response")
    return text


# --------------------------------------------------------------------------- image generation (AI-drawn figures)
def _image_endpoint(p):
    """Return (url, model) for an OpenAI-style /images/generations call, or (None, None)."""
    base = (p.get("base_url") or "").strip().rstrip("/")
    typ = p.get("type") or ""
    if not base:
        return None, None
    model = (p.get("image_model") or "").strip()
    if typ == "openai" and "api.z.ai" in base:
        return base + "/images/generations", model or "glm-image"
    if typ == "openai" and ("api.openai.com" in base or "openrouter.ai" in base):
        return base + "/images/generations", model or "gpt-image-1"
    if typ == "gemini":
        return None, None
    return None, None


def generate_image(prompt, provider=None, size=None, timeout=180, cancel=None, out_path=None):
    """Generate one illustration with the configured provider's image endpoint.
    Returns a dict {path, prompt, provider, model} or None when the provider cannot draw images."""
    cfg = load_config()
    p = provider
    if p is None:
        # prefer a provider that has an image endpoint and a key
        for cand in cfg.get("providers") or []:
            if not provider_available(cand):
                continue
            url, model = _image_endpoint(cand)
            if url:
                p = cand
                break
    if not p:
        return None
    url, model = _image_endpoint(p)
    if not url:
        return None
    key = _key_of(p)
    payload = {"model": model, "prompt": prompt, "n": 1}
    if size:
        payload["size"] = size
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    t0 = time.time()
    while True:
        if cancel is not None and cancel.is_set():
            raise InterruptedError("cancelled")
        r = requests.post(url, headers=headers, json=payload, timeout=(12, max(30, timeout - (time.time() - t0))))
        if r.status_code < 400:
            break
        body = r.text[:400]
        # some gateways reject size / n → retry with the bare minimum
        if r.status_code == 400 and ("size" in body or "n" in body) and len(payload) > 2:
            payload.pop("size", None); payload.pop("n", None)
            continue
        raise RuntimeError(f"image HTTP {r.status_code}: {body}")
    d = r.json()
    item = ((d.get("data") or [{}])[0] or {})
    b64 = item.get("b64_json")
    iurl = item.get("url")
    if not b64 and not iurl:
        raise RuntimeError("image endpoint returned no image: " + json.dumps(d)[:300])
    if out_path is None:
        return {"b64_json": b64, "url": iurl, "provider": p.get("id"), "model": model, "label": p.get("label") or p.get("id")}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    if b64:
        with open(out_path, "wb") as f:
            f.write(base64.b64decode(b64))
    else:
        with requests.get(iurl, timeout=90) as rr:
            rr.raise_for_status()
            with open(out_path, "wb") as f:
                f.write(rr.content)
    return {"path": out_path, "provider": p.get("id"), "model": model, "label": p.get("label") or p.get("id")}

def call_provider(p, prompt, images=None, workdir=None, timeout=None, cancel=None):
    t0 = time.time()
    timeout = int(timeout or p.get("timeout") or 240)
    images = [im for im in (images or []) if im and os.path.isfile(im)]
    typ = p.get("type")
    if typ == "codex": text = _call_codex(p, prompt, images, workdir, timeout, cancel)
    elif typ == "zaicli": text = _call_zaicli(p, prompt, images, workdir, timeout, cancel)
    elif typ == "opencode": text = _call_opencode(p, prompt, images, workdir, timeout, cancel)
    elif typ == "openai": text = _call_openai_compat(p, prompt, images, timeout, cancel)
    elif typ == "anthropic": text = _call_anthropic(p, prompt, images, timeout, cancel)
    elif typ == "gemini": text = _call_gemini(p, prompt, images, timeout, cancel)
    else: raise RuntimeError(f"Unsupported provider type: {typ}")
    ms = int((time.time() - t0) * 1000)
    model = p.get("model") or ""
    if typ == "codex" and not model: model = codex_status().get("model") or "codex"
    if typ == "zaicli" and not model: model = "glm (z-ai CLI)"
    if typ == "opencode": model = p.get("model") or ""
    return {"text": text, "provider_id": p.get("id"), "label": p.get("label") or p.get("id"), "type": typ,
            "model": model, "duration_ms": ms}

def test_provider(pid=None, inline=None):
    cfg = load_config()
    if inline and inline.get("type"):
        base = next((x for x in cfg["providers"] if x.get("id") == (inline.get("id") or "")), None)
        p = dict(base or {})
        p.update({k: v for k, v in inline.items() if v is not None})
        if not inline.get("api_key"): p["api_key"] = (base or {}).get("api_key", "")
    else:
        p = next((x for x in cfg["providers"] if x.get("id") == pid), None)
    if not p: raise ValueError("provider not found")
    if p.get("type") == "codex" and not codex_status().get("logged_in"):
        raise RuntimeError("ChatGPT/Codex is not logged in yet.")
    if p.get("type") == "zaicli" and not _find_bin("z-ai"):
        raise RuntimeError("The z-ai CLI is not installed.")
    workdir = os.path.join(os.path.dirname(BASE), "StudyHub", "cache", "ai", "_tests")
    r = call_provider(p, "Connectivity test. Reply with exactly one short word: OK. Do not use tools or explain.", timeout=min(120, p.get("timeout") or 120))
    return {"ok": True, "reply": r["text"][:200], "label": r["label"], "model": r["model"], "duration_ms": r["duration_ms"]}

if __name__ == "__main__":
    print(json.dumps(public_config(), indent=2))
