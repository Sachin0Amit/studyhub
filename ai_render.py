#!/usr/bin/env python3
"""Handwritten-notebook HTML → PDF renderer for StudyHub AI Notes.

Two entry points:
  render_note_pdf(note, content, assets, out_dir, theme)  -> writes notebook.pdf + preview.png
  render_merge_pdf(merge, content, out_dir, theme)        -> writes notebook.pdf + preview.png

Content JSON is normalised defensively so unexpected model output never breaks rendering.
HTML/CSS pages are A4, ruled paper + handwriting fonts, paginated in headless Chromium
(Playwright) with a small JS paginator, then printed with page.pdf().
"""
import html, json, math, os, re, shutil, textwrap, time
from html import escape as _esc

BASE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(BASE, "web", "fonts")

# ============================================================================ normalisation helpers
def _s(v, default=""):
    if v is None: return default
    if isinstance(v, str): return v.strip()
    if isinstance(v, (int, float)): return str(v)
    if isinstance(v, list): return ", ".join(_s(x) for x in v if _s(x))
    if isinstance(v, dict): return _s(v.get("text") or v.get("label") or v.get("title") or v.get("name") or "")
    return default

def _lst(v, maxn=40):
    if v is None: return []
    if isinstance(v, str): return [x.strip() for x in re.split(r"[\n;]+", v) if x.strip()][:maxn]
    if isinstance(v, (list, tuple)): return list(v)[:maxn]
    return [v]

def _str_list(v, maxn=40, maxlen=600):
    out = []
    for x in _lst(v, maxn):
        t = _s(x) if not isinstance(x, dict) else _s(x.get("text") or x.get("title") or x.get("label") or x.get("name") or x.get("point"))
        if t: out.append(t[:maxlen])
    return out

def parse_ts(v):
    """Accept 123.4, '123', 'mm:ss', 'hh:mm:ss' → seconds (float) or None."""
    if isinstance(v, (int, float)): return float(v)
    s = _s(v)
    if not s: return None
    if re.fullmatch(r"\d+(\.\d+)?", s): return float(s)
    parts = s.split(":")
    try:
        parts = [float(p) for p in parts]
    except Exception: return None
    if len(parts) == 2: return parts[0] * 60 + parts[1]
    if len(parts) == 3: return parts[0] * 3600 + parts[1] * 60 + parts[2]
    return None

def _normalize_block(b):
    if isinstance(b, str): return {"type": "text", "text": b[:4000]} if b.strip() else None
    if not isinstance(b, dict): return None
    typ = _s(b.get("type") or b.get("kind") or b.get("block")).lower()
    if typ in ("paragraph", "para", "note", "plain", ""): typ = "text" if (_s(b.get("text") or b.get("content"))) else typ
    if typ in ("bullet", "bullets", "list", "points"): typ = "bullets"
    if typ in ("numbered", "numbered_list", "steps_list", "ordered"): typ = "numbered"
    if typ in ("callout", "tip", "warning", "warn", "exam", "remember", "important", "definition"):
        kind = _s(b.get("kind") or b.get("style") or typ).lower()
        kind = {"warning": "warn", "important": "exam", "definition": "remember", "tip": "tip"}.get(kind, kind)
        if kind not in ("tip", "warn", "exam", "remember", "info"): kind = "tip"
        title = _s(b.get("title"))
        text = _s(b.get("text") or b.get("content") or b.get("body"))
        if not title and kind in ("tip", "warn", "exam", "remember"):
            title = {"tip": "Pro tip", "warn": "Watch out!", "exam": "Exam favourite", "remember": "Remember"}.get(kind, "")
        if not text and not title: return None
        return {"type": "callout", "kind": kind, "title": title[:90], "text": text[:1800]}
    if typ == "text":
        t = _s(b.get("text") or b.get("content") or b.get("body"))
        return {"type": "text", "text": t[:5000]} if t else None
    if typ in ("bullets", "numbered"):
        items = _str_list(b.get("items") or b.get("points") or b.get("list") or b.get("bullets"), 14, 400)
        if not items:
            t = _s(b.get("text")); items = [t] if t else []
        return {"type": typ, "items": items} if items else None
    if typ in ("formula", "equation", "formulae"):
        f = _s(b.get("formula") or b.get("text") or b.get("equation") or b.get("content"))
        if not f: return None
        return {"type": "formula", "formula": f[:600], "note": _s(b.get("note") or b.get("explanation") or b.get("meaning"))[:400]}
    if typ in ("code", "snippet", "program"):
        code = b.get("code")
        if isinstance(code, list): code = "\n".join(_s(x) for x in code)
        code = _s(code if code is not None else (b.get("text") or b.get("content")))
        if not code: return None
        lang = _s(b.get("language") or b.get("lang") or "code").lower()[:24]
        return {"type": "code", "language": lang, "code": code[:6000], "caption": _s(b.get("caption"))[:200]}
    if typ in ("table", "comparison_table"):
        headers = _str_list(b.get("headers") or b.get("columns"), 6, 60)
        rows = []
        for r in _lst(b.get("rows"), 14):
            if isinstance(r, dict): r = list(r.values())
            if isinstance(r, list): rows.append([_s(c)[:180] for c in r][:6])
        if not rows and not headers: return None
        if not headers and rows: headers = [""] * len(rows[0])
        cols = max([len(headers)] + [len(r) for r in rows]) if rows else len(headers)
        if cols == 0: return None
        headers = (headers + [""] * cols)[:cols]
        rows = [(r + [""] * cols)[:cols] for r in rows]
        if not any(any(c.strip() for c in r) for r in rows) and not any(headers): return None
        return {"type": "table", "headers": headers, "rows": rows[:14]}
    if typ in ("image", "illustration", "picture"):
        q = _s(b.get("query") or b.get("search") or b.get("image_query") or b.get("prompt") or b.get("caption"))
        if not q: return None
        return {"type": "image", "query": q[:120], "caption": _s(b.get("caption"))[:180]}
    if typ in ("snapshot", "frame", "screenshot", "whiteboard"):
        t = parse_ts(b.get("t") if b.get("t") is not None else (b.get("timestamp") if b.get("timestamp") is not None else b.get("time")))
        cap = _s(b.get("caption") or b.get("description"))[:180] or "Lecture frame"
        return {"type": "snapshot", "t": t, "caption": cap}
    if typ in ("diagram", "flowchart", "chart", "mindmap"):
        dk = _s(b.get("kind") or b.get("diagram_type") or "flow").lower()
        dk = {"flowchart": "flow", "steps": "flow", "timeline": "flow", "mindmap": "tree", "comparison": "compare", "cycle": "cycle", "tree": "tree"}.get(dk, dk if dk in ("flow", "tree", "cycle", "compare") else "flow")
        nodes = []
        for n in _lst(b.get("nodes") or b.get("items") or b.get("elements"), 9):
            if isinstance(n, dict):
                lab = _s(n.get("label") or n.get("title") or n.get("name") or n.get("text"))
                det = _s(n.get("detail") or n.get("description") or n.get("sub"))
                if lab: nodes.append({"label": lab[:70], "detail": det[:110]})
            else:
                s = _s(n)
                if s: nodes.append({"label": s[:70], "detail": ""})
        if len(nodes) < 2: return None
        return {"type": "diagram", "kind": dk, "title": _s(b.get("title") or b.get("caption"))[:100], "nodes": nodes}
    if typ in ("chart", "graph", "plot", "bar_chart", "line_chart", "pie_chart", "donut_chart", "column_chart"):
        ck = _s(b.get("chart_type") or b.get("kind") or b.get("chart") or "").lower()
        if not ck:
            ck = "pie" if "pie" in typ or "donut" in typ else "line" if "line" in typ else "bar"
        ck = {"bar_chart": "bar", "column": "bar", "column_chart": "bar", "line_chart": "line", "graph": "line",
              "plot": "line", "pie_chart": "pie", "donut": "pie", "donut_chart": "pie"}.get(ck, ck if ck in ("bar", "line", "pie") else "bar")
        labels = [str(x) for x in _lst(b.get("labels") or b.get("categories") or b.get("x") or b.get("names"), 12)]
        vals = []
        for v in _lst(b.get("values") or b.get("data") or b.get("y") or b.get("numbers"), 12):
            if isinstance(v, dict):
                v = v.get("value") if v.get("value") is not None else v.get("v")
            vals.append(v)
        if len(labels) < 2 and isinstance(b.get("data"), list):
            # data may be [{label, value}, ...]
            pairs = [d for d in b["data"] if isinstance(d, dict)]
            if len(pairs) >= 2:
                labels = [str(d.get("label") or d.get("name") or d.get("x") or "") for d in pairs]
                vals = [d.get("value") if d.get("value") is not None else d.get("v") for d in pairs]
        if len(labels) < 2 or len(vals) < 2:
            return None
        return {"type": "chart", "kind": ck, "title": _s(b.get("title") or b.get("caption"))[:100],
                "labels": labels[:12], "values": vals[:12], "unit": _s(b.get("unit") or b.get("suffix"))[:12]}
    if typ in ("quote", "keypoint"):
        t = _s(b.get("text") or b.get("content"))
        return {"type": "callout", "kind": "remember", "title": _s(b.get("title")) or "Key idea", "text": t[:900]} if t else None
    # fall back to text if there is one
    t = _s(b.get("text") or b.get("content"))
    return {"type": "text", "text": t[:4000]} if t else None

def _blocks(raw_blocks, maxn=40):
    out = []
    for b in _lst(raw_blocks, maxn):
        nb = _normalize_block(b)
        if nb: out.append(nb)
    return out

def _terms(v):
    out = []
    for x in _lst(v, 14):
        if isinstance(x, dict):
            term = _s(x.get("term") or x.get("name") or x.get("word") or x.get("key"))
            dfn = _s(x.get("definition") or x.get("meaning") or x.get("text") or x.get("explanation"))
            if term and dfn: out.append({"term": term[:90], "definition": dfn[:420]})
        elif isinstance(x, str) and x.strip():
            if ":" in x or "—" in x or " - " in x:
                parts = re.split(r"\s*[:—]\s*|\s+-\s+", x, 1)
                if len(parts) == 2: out.append({"term": parts[0][:90], "definition": parts[1][:420]})
    return out

def _formulas(v):
    out = []
    for x in _lst(v, 16):
        if isinstance(x, dict):
            f = _s(x.get("formula") or x.get("equation") or x.get("text"))
            if f: out.append({"name": _s(x.get("name") or x.get("title"))[:90], "formula": f[:500], "note": _s(x.get("note") or x.get("description"))[:320]})
        elif isinstance(x, str) and x.strip():
            out.append({"name": "", "formula": x.strip()[:500], "note": ""})
    return out

def _questions(v):
    out = []
    for x in _lst(v, 12):
        if isinstance(x, dict):
            q = _s(x.get("q") or x.get("question") or x.get("prompt"))
            a = _s(x.get("a") or x.get("answer") or x.get("solution"))
            marks = _s(x.get("marks") or x.get("mark"))
            if q: out.append({"q": q[:600], "a": a[:1400], "marks": marks[:16]})
        elif isinstance(x, str) and x.strip():
            out.append({"q": x.strip()[:600], "a": "", "marks": ""})
    return out

def _snapshots(v):
    out = []
    for x in _lst(v, 10):
        if isinstance(x, dict):
            t = parse_ts(x.get("t") if x.get("t") is not None else (x.get("timestamp") if x.get("timestamp") is not None else x.get("time")))
            if t is None: continue
            out.append({"t": t, "caption": _s(x.get("caption") or x.get("description") or x.get("label"))[:180] or "Lecture frame"})
        elif isinstance(x, (int, float)):
            out.append({"t": float(x), "caption": "Lecture frame"})
    return out

def normalize_content(raw, meta=None):
    meta = meta or {}
    raw = raw if isinstance(raw, dict) else {}
    title = _s(raw.get("title")) or _s(meta.get("lecture_title")) or "Lecture Notes"
    one_liner = _s(raw.get("one_liner") or raw.get("subtitle") or raw.get("tagline"))
    sections = []
    for sec in _lst(raw.get("sections") or raw.get("topics") or raw.get("chapters"), 12):
        if not isinstance(sec, dict): continue
        st = _s(sec.get("title") or sec.get("heading") or sec.get("name"))
        blocks = _blocks(sec.get("blocks") or sec.get("content") or sec.get("items"))
        if not blocks: continue
        sections.append({"title": (st or "Notes")[:100], "blocks": blocks})
    out = {
        "title": title[:140],
        "one_liner": one_liner[:360],
        "learning_objectives": _str_list(raw.get("learning_objectives") or raw.get("objectives") or raw.get("goals"), 8, 240),
        "sections": sections,
        "key_terms": _terms(raw.get("key_terms") or raw.get("glossary") or raw.get("definitions")),
        "formula_sheet": _formulas(raw.get("formula_sheet") or raw.get("formulas")),
        "revision_checklist": _str_list(raw.get("revision_checklist") or raw.get("checklist"), 14, 240),
        "exam_questions": _questions(raw.get("exam_questions") or raw.get("practice_questions") or raw.get("questions")),
        "summary": _s(raw.get("summary") or raw.get("recap") or raw.get("takeaway"))[:1600],
        "image_queries": _str_list(raw.get("image_queries") or raw.get("image_search_queries"), 8, 120),
        "snapshots": _snapshots(raw.get("snapshots")),
    }
    if not out["sections"]:
        # emergency fallback if a model returned an unusable structure: use summary / text fields
        txt = _s(raw.get("content") or raw.get("text") or raw.get("notes"))
        if txt: out["sections"].append({"title": "Lecture Notes", "blocks": [{"type": "text", "text": txt[:5000]}]})
    return out

def normalize_merge(raw, notes, meta=None):
    meta = meta or {}
    raw = raw if isinstance(raw, dict) else {}
    chapters = []
    for i, ch in enumerate(_lst(raw.get("chapters"), 16)):
        if not isinstance(ch, dict): continue
        ct = _s(ch.get("title") or ch.get("heading") or ch.get("name")) or f"Chapter {i + 1}"
        blocks = _blocks(ch.get("blocks") or ch.get("sections") or ch.get("content"), 36)
        if not blocks: continue
        chapters.append({"title": ct[:110], "blocks": blocks,
                         "lecture_titles": _str_list(ch.get("lecture_titles") or ch.get("lectures"), 8, 160)})
    out = {
        "title": _s(raw.get("title") or raw.get("notebook_title")) or meta.get("title") or "Combined Notes",
        "subtitle": _s(raw.get("subtitle") or raw.get("one_liner"))[:300],
        "intro": _s(raw.get("intro") or raw.get("introduction"))[:2200],
        "chapters": chapters,
        "connections": _str_list(raw.get("connections") or raw.get("cross_lecture_connections") or raw.get("links"), 12, 500),
        "formula_sheet": _formulas(raw.get("formula_sheet") or raw.get("formulas")),
        "revision_checklist": _str_list(raw.get("revision_checklist") or raw.get("checklist"), 18, 240),
        "exam_questions": _questions(raw.get("exam_questions") or raw.get("practice_questions")),
        "summary": _s(raw.get("summary") or raw.get("recap"))[:1800],
        "learning_objectives": _str_list(raw.get("learning_objectives"), 8, 240),
    }
    return out

def fallback_merge(notes, meta=None):
    """Deterministic merge when the AI merger fails or returns unusable JSON."""
    meta = meta or {}
    chs = []
    formulas, terms, checklist, questions = [], [], [], []
    for i, n in enumerate(notes):
        c = n.get("content") or {}
        blocks = []
        for sec in c.get("sections") or []:
            blocks += sec.get("blocks") or []
        if c.get("summary"):
            blocks.insert(0, {"type": "callout", "kind": "remember", "title": "In one line", "text": c["summary"]})
        chs.append({"title": f"{i + 1}. {c.get('title') or n.get('title') or 'Lecture'}", "blocks": blocks,
                    "lecture_titles": [n.get("title") or ""]})
        formulas += c.get("formula_sheet") or []
        terms += c.get("key_terms") or []
        checklist += c.get("revision_checklist") or []
        questions += (c.get("exam_questions") or [])[:3]
    intro = f"This notebook merges {len(notes)} lectures from " + _s(meta.get("course")) + ". " + "Each chapter condenses one lecture while keeping its formulas, examples and revision points."
    return normalize_merge({
        "title": meta.get("title") or "Combined Notes",
        "subtitle": _s(meta.get("subtitle")) or f"{len(notes)} lectures combined into one handwritten notebook",
        "intro": intro, "chapters": chs, "connections": [],
        "formula_sheet": formulas[:20], "revision_checklist": checklist[:20], "exam_questions": questions[:12],
    }, notes, meta)

# ============================================================================ html fragments
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

def md(s):
    s = _esc(str(s or ""))
    s = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*\n]+)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<i>\1</i>", s)
    s = re.sub(r"==([^=\n]+)==", r"<mark>\1</mark>", s)
    s = re.sub(r"~~([^~\n]+)~~", r"<s>\1</s>", s)
    return s

def _chunks(text, limit=320):
    """Split a paragraph into page-friendly chunks at sentence boundaries."""
    text = re.sub(r"[ \t]+", " ", str(text or "").replace("\r", "")).strip()
    if not text: return []
    paragraphs = [p.strip() for p in re.split(r"\n{2,}|\n", text) if p.strip()]
    out = []
    for p in paragraphs:
        if len(p) <= limit: out.append(p); continue
        sents = re.split(r"(?<=[.!?।])\s+", p)
        cur = ""
        for s in sents:
            if not s: continue
            if len(cur) + len(s) + 1 <= limit: cur = (cur + " " + s).strip()
            else:
                if cur: out.append(cur)
                while len(s) > limit + 80:
                    cut = s.rfind(" ", 0, limit)
                    if cut < limit // 2: cut = limit
                    out.append(s[:cut].strip()); s = s[cut:].strip()
                cur = s
        if cur: out.append(cur)
    return out

def _text_blocks(text):
    return "".join(f'<p class="hp">{md(c)}</p>' for c in _chunks(text, 330))

def _wrap_label(text, width=26, max_lines=3):
    lines = textwrap.wrap(str(text or ""), width=width) or [""]
    if len(lines) > max_lines:
        lines = lines[:max_lines]; lines[-1] = lines[-1][:max(0, width - 1)] + "…"
    return lines

def _svg_text_lines(lines, x, y, lh, anchor="start", size=17, weight="400", fill="currentColor", cls=""):
    out = f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="{fill}" class="{cls}">'
    for i, ln in enumerate(lines): out += f'<tspan x="{x}" dy="{0 if i == 0 else lh}">{_esc(ln)}</tspan>'
    return out + "</text>"

ARROW_DEF = ('<defs><marker id="ah" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
             '<path d="M0 0 L10 5 L0 10 z" fill="currentColor"/></marker>'
             '<filter id="rough" x="-6%" y="-6%" width="112%" height="112%">'
             '<feTurbulence type="fractalNoise" baseFrequency="0.022" numOctaves="2" seed="7" result="n"/>'
             '<feDisplacementMap in="SourceGraphic" in2="n" scale="2.2" xChannelSelector="R" yChannelSelector="G"/>'
             '</filter></defs>')

def _diagram_svg(block):
    kind = block.get("kind") or "flow"; nodes = block.get("nodes") or []
    W = 660
    if kind == "compare" and len(nodes) >= 2:
        half = math.ceil(len(nodes) / 2)
        groups = [nodes[:half], nodes[half:]]
        heights = []
        for g in groups:
            y = 20; items = []
            for n in g:
                lab_lines = _wrap_label(n.get("label", ""), 24, 2)
                det_lines = _wrap_label(n.get("detail", ""), 30, 3) if n.get("detail") else []
                h = 18 + len(lab_lines) * 21 + (len(det_lines) * 18 + 6 if det_lines else 0)
                items.append((n, lab_lines, det_lines, h)); y += h + 12
            heights.append((items, y))
        H = max(heights[0][1], heights[1][1]) + 6
        svg = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" style="color:#24305e">{ARROW_DEF}<g filter="url(#rough)">']
        for gi, (items, _) in enumerate(heights):
            x = 18 if gi == 0 else 346; w = 296
            svg.append(f'<rect x="{x}" y="8" width="{w}" height="{H - 16}" rx="14" fill="{"#fff8dc" if gi == 0 else "#e7f4ff"}" stroke="currentColor" stroke-width="2" stroke-dasharray="1 0"/>')
            y = 34
            for n, ll, dl, h in items:
                svg.append(_svg_text_lines(ll, x + 14, y + 14, 21, size=18, weight="700"))
                yy = y + 14 + len(ll) * 21
                if dl:
                    svg.append(_svg_text_lines(dl, x + 14, yy + 4, 18, size=15, fill="#3b4668"))
                    yy += len(dl) * 18
                svg.append(f'<line x1="{x + 14}" y1="{y + h + 2}" x2="{x + w - 14}" y2="{y + h + 2}" stroke="currentColor" stroke-width="1" stroke-dasharray="4 5" opacity=".35"/>')
                y += h + 12
        svg.append("</g></svg>"); return "".join(svg)
    if kind == "cycle" and 2 <= len(nodes) <= 7:
        n = len(nodes); cx, cy = W / 2, 185; rx, ry = 236, 132
        H = 380
        svg = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" style="color:#24305e">', ARROW_DEF, '<g filter="url(#rough)">']
        svg.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx - 52}" ry="{ry - 38}" fill="none" stroke="currentColor" stroke-width="2" stroke-dasharray="7 7" opacity=".4"/>')
        pos = []
        for i in range(n):
            a = -math.pi / 2 + i * 2 * math.pi / n
            pos.append((cx + rx * math.cos(a) * .78, cy + ry * math.sin(a) * .80))
        for i, (x, y) in enumerate(pos):
            nx, ny = pos[(i + 1) % n]
            # short arrow from node edge towards next node
            dx, dy = nx - x, ny - y; dist = math.hypot(dx, dy) or 1
            sx, sy = x + dx / dist * 58, y + dy / dist * 34
            ex, ey = nx - dx / dist * 64, ny - dy / dist * 40
            svg.append(f'<line x1="{sx:.1f}" y1="{sy:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="currentColor" stroke-width="2" marker-end="url(#ah)" opacity=".65"/>')
        for i, (x, y) in enumerate(pos):
            n0 = nodes[i]; ll = _wrap_label(n0.get("label", ""), 15, 2); w, h = 166, max(42, 20 + len(ll) * 19)
            fill = ["#fff3bf", "#dcfce7", "#dbeafe", "#fce7f3", "#ede9fe", "#ffedd5", "#e0f2fe"][i % 7]
            svg.append(f'<rect x="{x - w / 2:.1f}" y="{y - h / 2:.1f}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="currentColor" stroke-width="2"/>')
            svg.append(f'<circle cx="{x - w / 2 + 17:.1f}" cy="{y:.1f}" r="11" fill="currentColor"/><text x="{x - w / 2 + 17:.1f}" y="{y + 5:.1f}" text-anchor="middle" font-size="14" font-weight="700" fill="#fff">{i + 1}</text>')
            ty = y - (len(ll) - 1) * 19 / 2 + 6
            svg.append(_svg_text_lines(ll, x - w / 2 + 34, ty, 19, size=15, weight="700"))
        svg.append("</g></svg>"); return "".join(svg)
    if kind == "tree" and len(nodes) >= 2:
        root = nodes[0]; kids = nodes[1:9]; k = len(kids)
        perrow = 4; rows = math.ceil(k / perrow); row_h = 86
        H = 120 + rows * row_h + 16
        svg = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" style="color:#24305e">{ARROW_DEF}<g filter="url(#rough)">']
        rl = _wrap_label(root.get("label", ""), 28, 2); rw, rh = 260, max(46, 22 + len(rl) * 21)
        rx = (W - rw) / 2
        svg.append(f'<rect x="{rx}" y="12" width="{rw}" height="{rh}" rx="14" fill="#fff3bf" stroke="currentColor" stroke-width="2.2"/>')
        svg.append(_svg_text_lines(rl, W / 2, 12 + 27, 21, anchor="middle", size=18, weight="700"))
        for row in range(rows):
            rowkids = kids[row * perrow:(row + 1) * perrow]; m = len(rowkids)
            cellw = 150; total = m * cellw + (m - 1) * 12; x0 = (W - total) / 2; y = 92 + row * row_h
            for j, kn in enumerate(rowkids):
                kx = x0 + j * (cellw + 12) + cellw / 2
                svg.append(f'<path d="M {W / 2} {12 + rh} C {W / 2} {y - 26}, {kx} {y - 48}, {kx} {y}" fill="none" stroke="currentColor" stroke-width="1.8" opacity=".6"/>')
                ll = _wrap_label(kn.get("label", ""), 17, 3); bh = max(42, 18 + len(ll) * 19)
                fill = ["#dcfce7", "#dbeafe", "#ede9fe", "#ffedd5"][j % 4]
                svg.append(f'<rect x="{kx - 72:.1f}" y="{y}" width="144" height="{bh}" rx="11" fill="{fill}" stroke="currentColor" stroke-width="1.8"/>')
                ty = y + bh / 2 - (len(ll) - 1) * 19 / 2 + 5
                svg.append(_svg_text_lines(ll, kx, ty, 19, anchor="middle", size=15, weight="700"))
        svg.append("</g></svg>"); return "".join(svg)
    # flow (vertical chain, numbered)
    items = nodes[:9]; y = 12; parts = []; H = 12
    for i, n in enumerate(items):
        ll = _wrap_label(n.get("label", ""), 34, 2)
        dl = _wrap_label(n.get("detail", ""), 56, 2) if n.get("detail") else []
        h = max(44, 20 + len(ll) * 22 + (len(dl) * 19 + 8 if dl else 0))
        fill = ["#fff3bf", "#dcfce7", "#dbeafe", "#ede9fe", "#ffedd5", "#fce7f3"][i % 6]
        parts.append(f'<rect x="40" y="{y}" width="580" height="{h}" rx="14" fill="{fill}" stroke="currentColor" stroke-width="2"/>')
        parts.append(f'<circle cx="70" cy="{y + h / 2}" r="14" fill="currentColor"/><text x="70" y="{y + h / 2 + 5.5}" text-anchor="middle" font-size="16" font-weight="700" fill="#fff">{i + 1}</text>')
        ty = y + 30 if dl else y + h / 2 - (len(ll) - 1) * 11 + 6
        parts.append(_svg_text_lines(ll, 96, ty, 22, size=18, weight="700"))
        if dl: parts.append(_svg_text_lines(dl, 96, ty + len(ll) * 22 + 2, 19, size=15, fill="#3b4668"))
        if i < len(items) - 1:
            parts.append(f'<line x1="330" y1="{y + h + 2}" x2="330" y2="{y + h + 20}" stroke="currentColor" stroke-width="2.2" marker-end="url(#ah)" opacity=".7"/>')
        y += h + 24
    H = y + 4
    return f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" style="color:#24305e">{ARROW_DEF}<g filter="url(#rough)">{"".join(parts)}</g></svg>'


# --------------------------------------------------------------------------- hand-drawn SVG charts
CHART_COLORS = ["#1f4fd0", "#c9202f", "#1d7a4f", "#b45309", "#6d28d9", "#0d9488", "#be185d", "#0369a1"]

def _chart_svg(block):
    """Hand-drawn SVG charts (bar / line / pie) — no external image, drawn in the notebook's pen style."""
    kind = (block.get("kind") or "bar").lower()
    kind = {"bar_chart": "bar", "column": "bar", "columns": "bar", "line_chart": "line", "graph": "line",
            "line_graph": "line", "pie_chart": "pie", "donut": "pie", "donut_chart": "pie",
            "area": "line", "scatter": "line"}.get(kind, kind if kind in ("bar", "line", "pie") else "bar")
    labels = [str(x) for x in (block.get("labels") or [])][:12]
    vals = []
    for v in (block.get("values") or [])[:12]:
        try:
            vals.append(float(str(v).replace("%", "").replace(",", "").strip()))
        except Exception:
            vals.append(0.0)
    n = min(len(labels), len(vals))
    labels, vals = labels[:n], vals[:n]
    if n < 2:
        return ""
    unit = _s(block.get("unit") or "")
    W = 660
    rough = ('<defs><filter id="rough" x="-6%" y="-6%" width="112%" height="112%">'
             '<feTurbulence type="fractalNoise" baseFrequency="0.022" numOctaves="2" seed="7" result="n"/>'
             '<feDisplacementMap in="SourceGraphic" in2="n" scale="2.4" xChannelSelector="R" yChannelSelector="G"/>'
             '</filter></defs>')
    if kind == "pie":
        H = 300
        cx, cy, r = 190, 150, 108
        total = sum(v for v in vals if v > 0) or 1.0
        parts = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" style="color:#24305e">{rough}<g filter="url(#rough)">']
        ang = -math.pi / 2
        for i, v in enumerate(vals):
            if v <= 0:
                continue
            frac = v / total
            a2 = ang + frac * 2 * math.pi
            x1, y1 = cx + r * math.cos(ang), cy + r * math.sin(ang)
            x2, y2 = cx + r * math.cos(a2), cy + r * math.sin(a2)
            large = 1 if frac > 0.5 else 0
            col = CHART_COLORS[i % len(CHART_COLORS)]
            parts.append(f'<path d="M {cx} {cy} L {x1:.1f} {y1:.1f} A {r} {r} 0 {large} 1 {x2:.1f} {y2:.1f} Z" fill="{col}" fill-opacity=".22" stroke="{col}" stroke-width="2.4" stroke-linejoin="round"/>')
            mid = (ang + a2) / 2
            lx, ly = cx + r * 0.66 * math.cos(mid), cy + r * 0.66 * math.sin(mid)
            pct = round(frac * 100)
            if pct >= 6:
                parts.append(f'<text x="{lx:.1f}" y="{ly + 5:.1f}" text-anchor="middle" font-size="15" font-weight="700" fill="{col}">{pct}%</text>')
            ang = a2
        parts.append("</g></svg>")
        # legend
        leg = []
        for i, (lb, v) in enumerate(zip(labels, vals)):
            col = CHART_COLORS[i % len(CHART_COLORS)]
            leg.append(f'<span class="ch-leg"><i style="background:{col}"></i>{_esc(lb)} <b>{_esc(_fmt_num(v))}{_esc(unit)}</b></span>')
        return "".join(parts) + '<div class="ch-legend">' + "".join(leg) + "</div>"

    # bar / line share the same axes
    H = 320
    left, right, top, bottom = 58, 26, 30, 66
    pw, ph = W - left - right, H - top - bottom
    maxv = max(vals) or 1.0
    if maxv < 0:
        maxv = 1.0
    step = 1.0
    raw = maxv / 4
    if raw > 0:
        mag = 10 ** math.floor(math.log10(raw))
        for m in (1, 2, 2.5, 5, 10):
            if raw <= m * mag:
                step = m * mag
                break
    topv = step * math.ceil(maxv / step)
    parts = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" style="color:#24305e">{rough}<g filter="url(#rough)">']
    # gridlines + y labels
    for g in range(5):
        yv = topv * g / 4
        yy = top + ph - ph * g / 4
        parts.append(f'<line x1="{left}" y1="{yy:.1f}" x2="{W - right}" y2="{yy:.1f}" stroke="#9fb3d9" stroke-width="1" stroke-dasharray="3 5" opacity=".7"/>')
        parts.append(f'<text x="{left - 8}" y="{yy + 4:.1f}" text-anchor="end" font-size="13" fill="#5b6b8a">{_esc(_fmt_num(yv))}</text>')
    parts.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + ph}" stroke="#24305e" stroke-width="2.2" stroke-linecap="round"/>')
    parts.append(f'<line x1="{left}" y1="{top + ph}" x2="{W - right}" y2="{top + ph}" stroke="#24305e" stroke-width="2.2" stroke-linecap="round"/>')
    if kind == "bar":
        slot = pw / n
        bw = min(64, slot * 0.6)
        for i, (lb, v) in enumerate(zip(labels, vals)):
            bh = ph * (v / topv) if topv else 0
            x = left + slot * i + (slot - bw) / 2
            y = top + ph - bh
            col = CHART_COLORS[i % len(CHART_COLORS)]
            parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{max(bh, 1):.1f}" rx="5" fill="{col}" fill-opacity=".25" stroke="{col}" stroke-width="2.2"/>')
            parts.append(f'<text x="{x + bw / 2:.1f}" y="{y - 6:.1f}" text-anchor="middle" font-size="13" font-weight="700" fill="{col}">{_esc(_fmt_num(v))}{_esc(unit)}</text>')
            for j, ln in enumerate(_wrap_label(lb, 14, 2)):
                parts.append(f'<text x="{x + bw / 2:.1f}" y="{top + ph + 18 + j * 15:.1f}" text-anchor="middle" font-size="13" fill="#24305e">{_esc(ln)}</text>')
    else:
        pts = []
        for i, v in enumerate(vals):
            x = left + pw * (i + 0.5) / n
            y = top + ph - ph * (v / topv) if topv else top + ph
            pts.append((x, y))
        d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        parts.append(f'<path d="{d}" fill="none" stroke="#1f4fd0" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>')
        for i, (x, y) in enumerate(pts):
            col = CHART_COLORS[i % len(CHART_COLORS)]
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5.5" fill="#fff" stroke="{col}" stroke-width="2.6"/>')
            parts.append(f'<text x="{x:.1f}" y="{y - 12:.1f}" text-anchor="middle" font-size="13" font-weight="700" fill="{col}">{_esc(_fmt_num(vals[i]))}{_esc(unit)}</text>')
            for j, ln in enumerate(_wrap_label(labels[i], 14, 2)):
                parts.append(f'<text x="{x:.1f}" y="{top + ph + 18 + j * 15:.1f}" text-anchor="middle" font-size="13" fill="#24305e">{_esc(ln)}</text>')
    parts.append("</g></svg>")
    return "".join(parts)


def _fmt_num(v):
    try:
        f = float(v)
        if abs(f - round(f)) < 1e-9:
            return str(int(round(f)))
        return ("%.2f" % f).rstrip("0").rstrip(".")
    except Exception:
        return str(v)

def _figure_html(asset, caption, kind="image"):
    """asset: {path, credit, title, landing, t}."""
    path = asset.get("path")
    if not path or not os.path.isfile(path): return ""
    uri = "file://" + os.path.abspath(path).replace(" ", "%20")
    rot = asset.get("rot", -0.6 if kind == "snapshot" else 0.7)
    badge = f'<span class="snap-badge">▶ {_esc(asset.get("ts_label", ""))}</span>' if kind == "snapshot" and asset.get("ts_label") else ""
    cap = _esc(caption or asset.get("caption") or "")
    credit = ""
    if asset.get("credit"):
        credit = f'<div class="fig-credit">{_esc(asset["credit"])}</div>'
    return (f'<div class="figure {kind}" style="--rot:{rot}deg"><div class="tape"></div>'
            f'<div class="fig-imgwrap"><img src="{uri}" alt="{cap}">{badge}</div>'
            f'{f"<div class=figcap>{cap}</div>" if cap else ""}{credit}</div>')

def _render_block(block, assets=None):
    typ = block.get("type"); assets = assets or {}
    if typ == "text":
        return _text_blocks(block.get("text", ""))
    if typ in ("bullets", "numbered"):
        tag = "ol" if typ == "numbered" else "ul"
        lis = "".join(f"<li>{md(x)}</li>" for x in block.get("items") or [])
        if not lis: return ""
        return f'<{tag} class="hb {typ}">{lis}</{tag}>'
    if typ == "formula":
        note = f'<div class="fnote">{md(block.get("note"))}</div>' if block.get("note") else ""
        return f'<div class="formula-card"><div class="fml">{md(block.get("formula"))}</div>{note}</div>'
    if typ == "code":
        cap = f'<span class="code-cap">{_esc(block.get("language") or "code")}</span>'
        if block.get("caption"): cap += f'<span class="code-title">{_esc(block["caption"])}</span>'
        return f'<div class="code-box">{cap}<pre>{_esc(block.get("code", ""))}</pre></div>'
    if typ == "callout":
        kind = block.get("kind") or "tip"
        icon = {"tip": "✦", "warn": "⚠", "exam": "★", "remember": "❖", "info": "ℹ"}.get(kind, "✦")
        title = f'<div class="co-title">{icon} {_esc(block.get("title") or "")}</div>' if block.get("title") else ""
        return f'<div class="callout {kind}">{title}<div class="co-text">{md(block.get("text"))}</div></div>'
    if typ == "table":
        head = "".join(f"<th>{md(h)}</th>" for h in block.get("headers") or [])
        rows = "".join("<tr>" + "".join(f"<td>{md(c)}</td>" for c in r) + "</tr>" for r in block.get("rows") or [])
        return f'<div class="table-wrap"><table class="htable"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
    if typ == "diagram":
        title = f'<div class="dg-title">{_esc(block.get("title"))}</div>' if block.get("title") else ""
        return f'<div class="diagram">{title}{_diagram_svg(block)}</div>'
    if typ == "chart":
        title = f'<div class="dg-title">{_esc(block.get("title"))}</div>' if block.get("title") else ""
        svg = _chart_svg(block)
        return f'<div class="diagram chart">{title}{svg}</div>' if svg else ""
    if typ == "image":
        key = "img:" + (block.get("query") or "")
        asset = assets.get(key)
        return _figure_html(asset, block.get("caption") or asset.get("caption") if asset else block.get("caption"), "image") if asset else ""
    if typ == "snapshot":
        t = block.get("t"); key = "snap:" + (str(round(float(t), 1)) if t is not None else "")
        asset = assets.get(key)
        return _figure_html(asset, block.get("caption") or (asset or {}).get("caption"), "snapshot") if asset else ""
    if typ == "section":
        return f'<div class="sec-head"><span class="sec-num">✦</span><h2 class="sec-title">{_esc(block.get("title") or "")}</h2></div>'
    return ""

def _sec_head(i, title, chapter=None):
    ch = f' data-chapter="{_esc(chapter)}"' if chapter else ""
    return (f'<div class="sec-head"{ch}><span class="sec-num">{i}</span><h2 class="sec-title">{_esc(title)}</h2>'
            f'<svg class="sec-squiggle" viewBox="0 0 120 14" preserveAspectRatio="none" aria-hidden="true"><path d="M2 9 C 16 1, 26 13, 40 7 S 62 2, 74 8 S 100 12, 118 5" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg></div>')

def _doodle_star(cls="doodle-star"):
    return (f'<svg class="{cls}" viewBox="0 0 64 64" aria-hidden="true"><path d="M32 5l7 16 17 2-13 12 4 18-15-9-16 9 4-18L7 23l18-2z" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linejoin="round"/>'
            f'<path d="M25 30q5 4 10 0" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>')

# ============================================================================ styles
def _fonts_css():
    def ff(fam, files):
        out = ""
        for w, fn in files:
            p = os.path.join(FONT_DIR, fn)
            if os.path.isfile(p):
                out += f"@font-face{{font-family:'{fam}';src:url('file://{p}') format('woff2');font-weight:{w};font-style:normal;font-display:block}}\n"
        return out
    css = ""
    css += ff("Caveat", [(500, "Caveat-500.woff2"), (600, "Caveat-600.woff2"), (700, "Caveat-700.woff2")])
    css += ff("Kalam", [(300, "Kalam-300.woff2"), (400, "Kalam-400.woff2"), (700, "Kalam-700.woff2")])
    css += ff("Patrick Hand", [(400, "PatrickHand-400.woff2")])
    css += ff("Shadows Into Light", [(400, "ShadowsIntoLight-400.woff2")])
    css += ff("Gochi Hand", [(400, "GochiHand-400.woff2")])
    css += ff("Architects Daughter", [(400, "ArchitectsDaughter-400.woff2")])
    css += ff("Gloria Hallelujah", [(400, "GloriaHallelujah-400.woff2")])
    return css

# Three pens on white grid paper: black (body), blue (structure/headings), red (emphasis/warnings).
THEMES = {
    "blue":  {"ink": "#1b1b1f", "ink2": "#2b2b31", "accent": "#1f4fd0", "soft": "#eaf1ff", "marker": "rgba(255,214,84,.72)", "rule": "rgba(120,150,200,.30)", "red": "#c9202f"},
    "black": {"ink": "#1b1b1f", "ink2": "#2b2b31", "accent": "#1f4fd0", "soft": "#eaf1ff", "marker": "rgba(255,214,84,.68)", "rule": "rgba(120,150,200,.30)", "red": "#c9202f"},
    "green": {"ink": "#1b1b1f", "ink2": "#2b2b31", "accent": "#1f4fd0", "soft": "#eaf1ff", "marker": "rgba(255,214,84,.70)", "rule": "rgba(120,150,200,.30)", "red": "#c9202f"},
    "violet": {"ink": "#1b1b1f", "ink2": "#2b2b31", "accent": "#1f4fd0", "soft": "#eaf1ff", "marker": "rgba(255,214,84,.65)", "rule": "rgba(120,150,200,.30)", "red": "#c9202f"},
}

CSS_TEMPLATE = r"""
__FONTS__
:root{--ink:__INK__;--ink2:__INK2__;--accent:__ACCENT__;--soft:__SOFT__;--marker:__MARKER__;--rule:__RULE__;--red:__RED__;--mono:"JetBrains Mono",ui-monospace,"DejaVu Sans Mono",monospace;--lh:7.3mm}
@page{size:A4;margin:0}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{font-family:'Kalam','Comic Sans MS',cursive;color:var(--ink);font-size:4.25mm;line-height:var(--lh);-webkit-print-color-adjust:exact;print-color-adjust:exact;font-weight:400}
.page{width:210mm;height:296.8mm;position:relative;overflow:hidden;page-break-after:always;break-after:page;background-color:#ffffff;
  background-image:linear-gradient(to right,var(--rule) 0,var(--rule) .22mm,transparent .22mm),
                   linear-gradient(to bottom,var(--rule) 0,var(--rule) .22mm,transparent .22mm);
  background-size:5mm 5mm;background-position:0 0;background-repeat:repeat}
.page:last-child{page-break-after:auto;break-after:auto}
.pbody{position:absolute;left:14mm;right:12mm;top:14mm;bottom:13mm;overflow:hidden;z-index:1}
#source{position:absolute;left:-420mm;top:0;width:181mm;z-index:-1;opacity:0;pointer-events:none}
.pfoot{position:absolute;left:14mm;right:12mm;bottom:5.2mm;display:flex;justify-content:center;align-items:center;font-family:'Patrick Hand',cursive;font-size:3.3mm;line-height:1;color:rgba(40,52,90,.5);z-index:2}
.plect{position:absolute;right:12mm;top:6.4mm;font-family:'Patrick Hand',cursive;font-size:3.1mm;line-height:1;color:rgba(40,52,90,.5);letter-spacing:.03em;z-index:2}
.pnum{font-family:'Caveat',cursive;font-size:4.4mm;font-weight:700;color:var(--accent);letter-spacing:.04em}
svg{overflow:visible}
mark{background:linear-gradient(transparent 52%,var(--marker) 52%,var(--marker) 94%,transparent 94%);color:inherit;padding:0 .4mm}
code{font-family:var(--mono);font-size:3.55mm;background:rgba(60,80,140,.10);padding:0 1mm;border-radius:1mm;color:#202a44}
b{font-weight:700}
/* ---------- title block */
.title-block{position:relative;margin:0 0 5mm;padding-bottom:1mm}
.tb-kicker{display:inline-flex;align-items:center;gap:2mm;font-family:'Patrick Hand',cursive;font-size:3.7mm;line-height:1;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);margin-bottom:1.6mm}
.tb-kicker i{width:2.2mm;height:2.2mm;border-radius:50%;background:var(--accent);display:inline-block}
.tb-title{font-family:'Caveat',cursive;font-weight:700;font-size:13.2mm;line-height:1.02;margin:0 0 1.6mm;letter-spacing:-.01em;color:var(--accent);background:none;padding:0}
.tb-one{font-family:'Kalam',cursive;font-weight:400;font-size:4.6mm;line-height:7.1mm;margin:0 0 2.6mm;color:var(--ink);max-width:168mm}
.tb-meta{display:flex;flex-wrap:wrap;gap:1.4mm 2mm;margin:0 0 2.4mm;font-family:'Patrick Hand',cursive;font-size:3.5mm;line-height:1}
.tb-chip{display:inline-flex;align-items:center;gap:1.2mm;border:.3mm solid rgba(40,52,90,.35);border-radius:99px;padding:1.3mm 2.8mm;background:rgba(255,255,255,.45);color:var(--ink2)}
.tb-chip b{font-weight:400;opacity:.62}
.tb-panel{display:flex;flex-wrap:wrap;align-items:center;gap:1.2mm 1.6mm;font-family:'Patrick Hand',cursive;font-size:3.4mm;line-height:1;color:rgba(40,52,90,.72)}
.tb-panel .ai-lbl{letter-spacing:.08em;text-transform:uppercase;font-size:3mm;opacity:.75}
.ai-chip{display:inline-flex;align-items:center;gap:1.2mm;background:var(--soft);border-radius:99px;padding:1.1mm 2.6mm 1.1mm 1.4mm;color:var(--ink2)}
.ai-chip .av{width:4.4mm;height:4.4mm;border-radius:50%;background:var(--accent);color:#fff;display:inline-flex;align-items:center;justify-content:center;font-family:'Caveat',cursive;font-weight:700;font-size:3.3mm;line-height:1}
.ai-chip small{opacity:.65;font-size:2.9mm}
.ai-arrow{opacity:.45}
.tb-star{position:absolute;right:0;top:-1mm;width:14mm;height:14mm;color:var(--accent);opacity:.75;transform:rotate(12deg)}
.tb-rule{height:3mm;margin-top:1.4mm;color:var(--accent);opacity:.65}
.tb-rule svg{height:3mm;width:100%}
/* ---------- objectives */
.obj-box{background:rgba(255,255,255,.86);border:.3mm solid rgba(40,52,90,.28);border-radius:2mm 6mm 2.5mm 5mm;padding:2.8mm 4mm 2mm 4.4mm;margin:0 0 4mm;box-shadow:1mm 1.2mm 0 rgba(40,52,90,.08);position:relative}
.obj-box h3{font-family:'Caveat',cursive;font-weight:700;font-size:6mm;line-height:1.1;margin:0 0 1mm;display:inline-block;color:var(--accent);background:none;padding:0}
.obj-box ul{margin:0;padding-left:6mm;list-style:none}
.obj-box li{position:relative;line-height:6.7mm;margin:.3mm 0}
.obj-box li::before{content:"✓";position:absolute;left:-6mm;font-weight:700;color:var(--red);font-family:'Kalam',cursive}
/* ---------- headings */
.sec-head{display:flex;align-items:center;gap:2.6mm;margin:4.2mm 0 2mm;padding-top:.6mm;color:var(--ink)}
.sec-head:first-child{margin-top:0}
.sec-num{flex:none;min-width:8.2mm;height:8.2mm;padding:0 1.3mm;border-radius:48% 52% 55% 45%/50% 46% 54% 50%;border:.42mm solid var(--accent);display:inline-flex;align-items:center;justify-content:center;font-family:'Caveat',cursive;font-weight:700;font-size:5.2mm;line-height:1;background:var(--soft);color:var(--accent);transform:rotate(-3deg)}
.sec-title{font-family:'Caveat',cursive;font-weight:700;font-size:8.4mm;line-height:1.08;margin:0;letter-spacing:-.005em;color:var(--accent);background:none;padding:0}
.sec-squiggle{display:none}
/* ---------- text & lists */
.hp{margin:0 0 2.1mm;line-height:7.3mm;text-align:left}
.hp:last-child{margin-bottom:1mm}
.hb{margin:.8mm 0 2.4mm;padding-left:7.2mm}
.hb li{margin:0 0 1mm;line-height:6.9mm;padding-left:.8mm}
.hb li::marker{color:var(--accent);font-weight:700}
.hb.numbered li::marker{font-family:'Caveat',cursive;font-weight:700;font-size:5.2mm}
.hb li::first-line{}
/* ---------- formula */
.formula-card{margin:1.6mm 0 3.2mm;padding:2.4mm 4mm 2.4mm 4.6mm;background:rgba(255,255,255,.78);border-left:1.3mm solid var(--accent);border-radius:1.5mm 4.5mm 2mm 4mm;box-shadow:1.1mm 1.3mm 0 rgba(40,52,90,.09);transform:rotate(-.12deg)}
.fml{font-family:'Kalam',cursive;font-weight:700;font-size:4.9mm;line-height:6.6mm;color:var(--ink)}
.fnote{font-size:3.8mm;line-height:5.7mm;opacity:.82;margin-top:.6mm}
/* ---------- code */
.code-box{margin:2mm 0 3.4mm;background:#ffffff;border:.34mm solid rgba(40,52,90,.32);border-radius:2.2mm;box-shadow:1.3mm 1.4mm 0 rgba(40,52,90,.10);overflow:hidden}
.code-cap{display:inline-block;font-family:'Patrick Hand',cursive;font-size:3.2mm;line-height:1;letter-spacing:.08em;text-transform:uppercase;padding:1.4mm 3mm;background:var(--soft);border-bottom:.28mm solid rgba(40,52,90,.22);border-right:.28mm solid rgba(40,52,90,.22);border-radius:0 0 2mm 0;color:var(--ink2)}
.code-title{font-family:'Patrick Hand',cursive;font-size:3.5mm;padding-left:2.4mm;color:rgba(40,52,90,.72)}
.code-box pre{margin:0;padding:2.4mm 3.6mm 2.8mm;font-family:var(--mono);font-size:3.3mm;line-height:5.45mm;white-space:pre-wrap;word-break:break-word;color:#1e293b;background:transparent;font-weight:500}
/* ---------- callouts */
.callout{position:relative;margin:2.4mm 0 3.6mm;padding:2.8mm 4.2mm 2.4mm 4.8mm;border-radius:1.8mm 5mm 2.2mm 4.4mm;box-shadow:1.3mm 1.5mm 0 rgba(40,52,90,.10);transform:rotate(-.22deg);background:#fff3b0;border:.25mm solid rgba(40,52,90,.14)}
.callout:nth-of-type(even){transform:rotate(.18deg)}
.callout::before{content:"";position:absolute;top:-2.2mm;left:9mm;width:20mm;height:4.6mm;background:rgba(255,255,255,.48);border-left:.25mm dashed rgba(40,52,90,.16);border-right:.25mm dashed rgba(40,52,90,.16);transform:rotate(-2deg);box-shadow:0 .2mm .5mm rgba(0,0,0,.06)}
.callout.tip{background:#d9f5df}.callout.warn{background:#ffe1d2;border-color:rgba(201,32,47,.35)}.callout.exam{background:#e9e0ff;border-color:rgba(31,79,208,.3)}.callout.remember{background:#fff3b0}.callout.info{background:#dcefff}
.co-title{font-family:'Patrick Hand',cursive;font-size:3.85mm;line-height:1.1;letter-spacing:.06em;text-transform:uppercase;margin-bottom:1mm;color:var(--accent);display:flex;align-items:center;gap:1.4mm}
.callout.warn .co-title{color:var(--red)}
.co-text{line-height:6.8mm;font-size:4.1mm}
/* ---------- tables */
.table-wrap{margin:2mm 0 3.4mm;border:.32mm solid rgba(40,52,90,.34);border-radius:2mm;background:rgba(255,255,255,.9);overflow:hidden}
.htable{width:100%;border-collapse:collapse;font-size:3.85mm;line-height:5.7mm;table-layout:fixed}
.htable th{background:rgba(255,209,102,.42);font-family:'Patrick Hand',cursive;font-weight:400;letter-spacing:.04em;text-align:left;font-size:3.7mm;padding:1.7mm 2.4mm;border-bottom:.34mm solid rgba(40,52,90,.34);color:var(--ink2)}
.htable td{padding:1.6mm 2.4mm;border-bottom:.24mm dashed rgba(40,52,90,.25);vertical-align:top;word-break:break-word}
.htable tbody tr:last-child td{border-bottom:none}
.htable tr:nth-child(even) td{background:rgba(255,255,255,.28)}

/* ---------- charts (hand-drawn SVG) */
.diagram.chart{background:rgba(255,255,255,.92);border-style:solid;border-color:rgba(40,52,90,.28)}
.ch-legend{display:flex;flex-wrap:wrap;gap:1.4mm 4mm;justify-content:center;margin-top:1.6mm;font-family:'Kalam',cursive;font-size:3.6mm;line-height:1.3;color:var(--ink2)}
.ch-leg{display:inline-flex;align-items:center;gap:1.4mm}
.ch-leg i{width:3.4mm;height:3.4mm;border-radius:.8mm;display:inline-block;flex:none}
.ch-leg b{font-weight:700;color:var(--ink)}
/* ---------- figures */
.figure{margin:3.2mm auto 4.2mm;width:max-content;max-width:96%;background:#fff;padding:2.3mm 2.3mm 1.8mm;box-shadow:1.6mm 2.1mm 0 rgba(40,52,90,.14);border-radius:.8mm;transform:rotate(var(--rot,-.6deg));position:relative;page-break-inside:avoid}
.figure.image{--rot:.6deg}
.figure .tape{position:absolute;top:-2.8mm;left:50%;width:25mm;height:5.6mm;background:rgba(255,214,102,.62);transform:translateX(-50%) rotate(-2.2deg);box-shadow:0 .3mm .6mm rgba(0,0,0,.08);z-index:2}
.figure.snapshot .tape{background:rgba(154,214,255,.62)}
.fig-imgwrap{position:relative;display:block;line-height:0}
.figure img{display:block;max-width:100%;max-height:88mm;width:auto;height:auto;border-radius:.6mm;margin:0 auto}
.snap-badge{position:absolute;left:2mm;bottom:2mm;background:rgba(20,26,46,.82);color:#fff;font-family:'Patrick Hand',cursive;font-size:3.2mm;line-height:1;padding:1.3mm 2.4mm;border-radius:99px;letter-spacing:.03em}
.figcap{font-family:'Patrick Hand',cursive;font-size:3.55mm;line-height:5.1mm;text-align:center;padding:1.6mm 1.4mm .3mm;color:var(--ink2)}
.fig-credit{font-family:'Patrick Hand',cursive;font-size:2.85mm;line-height:4mm;text-align:center;color:rgba(40,52,90,.55);padding:0 1mm .2mm}
/* ---------- diagrams */
.diagram{margin:2.6mm 0 3.8mm;background:rgba(255,255,255,.86);border:.32mm dashed rgba(40,52,90,.36);border-radius:3mm;padding:2.4mm 2.8mm 2mm;text-align:center}
.dg-title{font-family:'Caveat',cursive;font-weight:700;font-size:5.8mm;line-height:1.1;margin-bottom:1mm;color:var(--ink)}
.diagram svg{width:100%;height:auto;max-height:118mm;font-family:'Kalam',cursive}
/* ---------- glossary, formulas, checklist, questions, recap */
.term{margin:0 0 2.2mm;line-height:6.6mm;font-size:4.05mm}
.term b{font-family:'Caveat',cursive;font-weight:700;font-size:5.5mm;line-height:1;color:var(--accent);background:none;padding:0;margin-right:1mm}
.checklist{list-style:none;padding:0;margin:1mm 0 2.6mm}
.checklist li{position:relative;padding-left:7.2mm;margin:0 0 1.4mm;line-height:6.6mm;font-size:4.05mm}
.checklist li::before{content:"";position:absolute;left:0;top:1.3mm;width:3.7mm;height:3.7mm;border:.42mm solid var(--red);border-radius:.7mm;background:rgba(255,255,255,.75);transform:rotate(-2deg)}
.qa{margin:0 0 3.2mm;padding-bottom:1.4mm;border-bottom:.25mm dashed rgba(40,52,90,.22)}
.qa .q{font-weight:700;line-height:6.7mm;font-size:4.1mm}
.qa .q .qn{font-family:'Caveat',cursive;font-size:5.6mm;font-weight:700;color:var(--red);margin-right:1.6mm}
.qa .marks{font-family:'Patrick Hand',cursive;font-size:3.2mm;border:.28mm solid rgba(201,32,47,.5);border-radius:99px;padding:.5mm 2mm;margin-left:1.6mm;vertical-align:middle;color:var(--red);white-space:nowrap;display:inline-block}
.qa .ans{margin:1mm 0 0 5.4mm;padding-left:3mm;border-left:.6mm solid var(--accent);line-height:6.6mm;font-size:4mm;color:var(--ink2)}
.qa .ans::before{content:"Ans. ";font-family:'Caveat',cursive;font-weight:700;font-size:4.8mm;color:var(--accent)}
.recap{margin:2mm 0 3.4mm;position:relative;background:rgba(234,241,255,.9);border:.32mm solid rgba(40,52,90,.28);border-radius:2mm 6mm 2mm 5mm;padding:3mm 4.4mm 2.6mm;box-shadow:1.2mm 1.4mm 0 rgba(40,52,90,.09);line-height:6.9mm;font-size:4.15mm}
.recap::before{content:"★";position:absolute;right:3mm;top:1.4mm;font-size:5mm;color:var(--accent);opacity:.55}
.endnote{font-family:'Patrick Hand',cursive;font-size:3.5mm;text-align:center;color:rgba(40,52,90,.55);margin:3mm 0 0;letter-spacing:.05em}
/* ---------- cover (merged notebook) */
.page.cover{background-color:#ffffff;background-image:linear-gradient(to right,var(--rule) 0,var(--rule) .22mm,transparent .22mm),linear-gradient(to bottom,var(--rule) 0,var(--rule) .22mm,transparent .22mm);background-size:5mm 5mm}
.cover-inner{position:absolute;left:19mm;right:14mm;top:22mm;bottom:16mm;z-index:1;display:flex;flex-direction:column}
.cover-kicker{font-family:'Patrick Hand',cursive;letter-spacing:.16em;text-transform:uppercase;font-size:4mm;color:var(--accent);display:flex;align-items:center;gap:2mm}
.cover-kicker i{display:inline-block;width:6mm;height:.5mm;background:var(--accent)}
.cover-title{font-family:'Caveat',cursive;font-weight:700;font-size:20mm;line-height:.98;color:var(--accent);margin:5mm 0 3mm;background:none;padding:0;align-self:flex-start;max-width:168mm}
.cover-sub{font-family:'Kalam',cursive;font-size:5mm;line-height:7.8mm;max-width:150mm;color:var(--ink2);margin:0 0 7mm}
.cover-card{background:rgba(255,255,255,.72);border:.35mm solid rgba(40,52,90,.3);border-radius:3mm 8mm 3mm 6mm;padding:4.4mm 5.4mm 3.6mm;box-shadow:2mm 2.4mm 0 rgba(40,52,90,.10);transform:rotate(-.35deg);max-width:158mm}
.cover-card h3{font-family:'Caveat',cursive;font-weight:700;font-size:7mm;line-height:1.1;margin:0 0 1.6mm;display:inline-block;color:var(--accent);background:none;padding:0}
.cover-card ol{margin:0;padding-left:6.4mm}
.cover-card li{line-height:6.2mm;font-size:3.95mm;margin-bottom:.9mm}
.cover-card li small{font-family:'Patrick Hand',cursive;font-size:3.2mm;opacity:.65;margin-left:1.4mm}
.cover-stats{display:flex;flex-wrap:wrap;gap:2.2mm;margin:5mm 0 0}
.cover-stat{background:rgba(255,255,255,.62);border:.3mm dashed rgba(40,52,90,.35);border-radius:99px;padding:1.5mm 3.4mm;font-family:'Patrick Hand',cursive;font-size:3.6mm;line-height:1;color:var(--ink2)}
.cover-stat b{font-family:'Caveat',cursive;font-size:5mm;font-weight:700;margin-right:1mm}
.cover-panel{margin-top:4.6mm;display:flex;flex-wrap:wrap;gap:1.4mm 1.8mm;align-items:center}
.cover-foot{margin-top:auto;display:flex;justify-content:space-between;align-items:flex-end;font-family:'Patrick Hand',cursive;font-size:3.7mm;color:rgba(40,52,90,.62);line-height:1.35}
.cover-sticker{background:#ffe98a;border-radius:2mm 5mm 2.5mm 4mm;padding:2.6mm 4.2mm;transform:rotate(2.4deg);box-shadow:1.4mm 1.6mm 0 rgba(40,52,90,.13);font-family:'Caveat',cursive;font-weight:700;font-size:5.2mm;line-height:1.15;color:var(--ink);max-width:62mm;text-align:center}
.cover-doodle{position:absolute;right:10mm;top:14mm;width:34mm;height:34mm;color:var(--accent);opacity:.5;transform:rotate(10deg)}
.cover-doodle2{position:absolute;right:22mm;bottom:52mm;width:22mm;height:22mm;color:#e2600f;opacity:.4;transform:rotate(-8deg)}
/* ---------- toc page */
.page.toc .toc-inner{position:absolute;left:19mm;right:14mm;top:17mm;bottom:15mm;z-index:1;display:flex;flex-direction:column}
.toc-head{display:flex;align-items:flex-end;justify-content:space-between;margin-bottom:3mm}
.toc-title{font-family:'Caveat',cursive;font-weight:700;font-size:13mm;line-height:1;margin:0;color:var(--accent);background:none;padding:0}
.toc-sub{font-family:'Patrick Hand',cursive;font-size:3.6mm;color:rgba(40,52,90,.62);letter-spacing:.06em;text-transform:uppercase}
.toc-list{margin:2mm 0 0;padding:0;list-style:none}
.toc-item{display:flex;align-items:baseline;gap:2mm;font-family:'Kalam',cursive;font-size:4.5mm;line-height:6.5mm;padding:1.6mm 0;border-bottom:.25mm dashed rgba(40,52,90,.22)}
.toc-item .n{font-family:'Caveat',cursive;font-weight:700;font-size:5.8mm;color:var(--accent);min-width:8mm;display:inline-block}
.toc-item .t{font-weight:700}
.toc-item .dots{flex:1;border-bottom:.4mm dotted rgba(40,52,90,.35);transform:translateY(-1mm);min-width:8mm}
.toc-item .pg{font-family:'Patrick Hand',cursive;font-size:4.2mm;min-width:8mm;text-align:right;color:var(--ink2)}
.toc-note{margin-top:4mm;background:rgba(255,255,255,.55);border:.3mm dashed rgba(40,52,90,.34);border-radius:2.4mm;padding:3mm 4mm;font-family:'Patrick Hand',cursive;font-size:3.65mm;line-height:5.6mm;color:var(--ink2)}
.toc-note b{font-family:'Caveat',cursive;font-weight:700;font-size:5mm;display:block;margin-bottom:.6mm}
.toc-stamp{margin-top:auto;align-self:flex-end;border:.6mm solid var(--accent);color:var(--accent);border-radius:2mm;padding:1.8mm 3.6mm;font-family:'Patrick Hand',cursive;font-size:3.5mm;letter-spacing:.1em;text-transform:uppercase;transform:rotate(-3deg);opacity:.75}
"""

PAGINATOR_JS = (r"""
(function(){
  function fit(body){ return body.scrollHeight <= body.clientHeight + 1.5; }
  function has(body){ return body.children.length > 0; }
  function newBody(){
    const pg = document.createElement('div'); pg.className = 'page flow-page';
    const b = document.createElement('div'); b.className = 'pbody'; pg.appendChild(b);
    document.getElementById('pages').appendChild(pg); return b;
  }
  function newTableWrap(node){
    const w = node.cloneNode(false);
    const table = document.createElement('table'); table.className = 'htable';
    const thead = node.querySelector('thead'); if(thead) table.appendChild(thead.cloneNode(true));
    table.appendChild(document.createElement('tbody')); w.appendChild(table); return w;
  }
  function newCodeBox(node){
    const w = node.cloneNode(false); const cap = node.querySelector('.code-cap'); if(cap) w.appendChild(cap.cloneNode(true));
    const pre = document.createElement('pre'); w.appendChild(pre); return {w, pre};
  }
  function place(body, node, state){
    const atomic = node.cloneNode(true); body.appendChild(atomic);
    if(fit(body)) return body;
    body.removeChild(atomic);
    const tag = node.tagName;
    const isList = tag === 'UL' || tag === 'OL';
    const isTable = node.classList.contains('table-wrap');
    const isCode = node.classList.contains('code-box');
    if(!isList && !isTable && !isCode){
      if(has(body)){ body = newBody(); return place(body, node, state); }
      body.appendChild(node.cloneNode(true)); return body;
    }
    if(has(body)) body = newBody();
    if(isList){
      let cur = node.cloneNode(false); body.appendChild(cur);
      const items = Array.from(node.children);
      for(const li of items){
        const c = li.cloneNode(true); cur.appendChild(c);
        if(!fit(body)){
          if(cur.children.length === 1){ /* single oversized item: keep it on its own page */ }
          else {
            cur.removeChild(c);
            if(has(body) && body.querySelectorAll(':scope > *').length === 1 && cur.children.length === 0) body.removeChild(cur);
            body = newBody(); state.sectionLabel(body, node); cur = node.cloneNode(false); body.appendChild(cur); cur.appendChild(c);
          }
        }
      }
    } else if(isTable){
      let w = newTableWrap(node); body.appendChild(w);
      const rows = Array.from(node.querySelectorAll('tbody tr'));
      for(const r of rows){
        const tb = w.querySelector('tbody'); const c = r.cloneNode(true); tb.appendChild(c);
        if(!fit(body)){
          if(tb.children.length === 1){ /* keep oversized row */ }
          else {
            tb.removeChild(c);
            body = newBody(); state.sectionLabel(body, node); w = newTableWrap(node); body.appendChild(w); w.querySelector('tbody').appendChild(c);
          }
        }
      }
    } else if(isCode){
      const pre0 = node.querySelector('pre'); const lines = (pre0 ? pre0.textContent : '').split('\n');
      let cc = newCodeBox(node); body.appendChild(cc.w);
      for(const ln of lines){
        cc.pre.appendChild(document.createTextNode((cc.pre.childNodes.length ? '\n' : '') + ln));
        if(!fit(body) && cc.pre.textContent.split('\n').length > 1){
          // remove the line that overflowed and continue in a fresh box on the next page
          cc.pre.textContent = cc.pre.textContent.split('\n').slice(0, -1).join('\n');
          body = newBody(); state.sectionLabel(body, node);
          const capped = node.querySelector('.code-cap'); 
          cc = newCodeBox(node);
          const cap = cc.w.querySelector('.code-cap'); if(cap) cap.textContent = (cap.textContent || 'code') + ' (cont.)';
          body.appendChild(cc.w); cc.pre.textContent = ln;
        }
      }
    }
    return body;
  }
  async function paginate(){
    const src = document.getElementById('source');
    await document.fonts.ready;
    const imgs = Array.from(document.images);
    await Promise.all(imgs.map(im => (im.complete ? Promise.resolve() : new Promise(r => { im.onload = im.onerror = r; }))));
    try { await Promise.all(imgs.map(im => im.decode ? im.decode().catch(()=>{}) : null)); } catch(e){}
    const pagesEl = document.getElementById('pages');
    const prePages = Array.from(pagesEl.querySelectorAll('.page'));
    const state = { sectionLabel(body, node){ /* optional continuation label; kept clean */ } };
    let body = newBody();
    const kids = Array.from(src.children);
    for(let i = 0; i < kids.length; i++){
      const node = kids[i];
      if(node.classList.contains('pgbreak')){ if(has(body)) body = newBody(); continue; }
      if(node.classList.contains('sec-head') && i + 1 < kids.length){
        // keep section/chapter headings with their first real content (skip small credit lines)
        let j = i + 1;
        while(j < kids.length && kids[j].classList.contains('fig-credit')) j++;
        const look = [node, ...kids.slice(i + 1, Math.min(j + 1, kids.length))].map(k => k.cloneNode(true));
        look.forEach(c => body.appendChild(c));
        const both = fit(body);
        body.removeChild(look[0]);
        look.slice(1).forEach(c => body.removeChild(c));
        if(!both && has(body)) body = newBody();
        body = place(body, node, state);
        continue;
      }
      body = place(body, node, state);
    }
    if(!has(body) && pagesEl.querySelectorAll('.page.flow-page').length > 1){
      const last = pagesEl.querySelector('.page.flow-page:last-child'); if(last) last.remove();
    }
    // remove accidental empty flow pages (keep at least one)
    const flow = Array.from(pagesEl.querySelectorAll('.page.flow-page'));
    flow.forEach((pg, idx) => { const b = pg.querySelector('.pbody'); if(b && !b.children.length && flow.length > 1) pg.remove(); });
    // page numbers, footers, TOC
    const allPages = Array.from(pagesEl.querySelectorAll('.page'));
    const footerTitle = document.body.dataset.footer || '';
    const lecLabel = document.body.dataset.lecture || '';
    allPages.forEach((pg, idx) => {
      const n = idx + 1;
      if(pg.classList.contains('cover')) return;
      if(lecLabel){
        const lc = document.createElement('div'); lc.className = 'plect'; lc.textContent = lecLabel; pg.appendChild(lc);
      }
      const f = document.createElement('div'); f.className = 'pfoot';
      const l = document.createElement('span'); l.textContent = footerTitle;
      const r = document.createElement('span'); r.className = 'pnum'; r.textContent = '— ' + n + ' —';
      f.appendChild(l); f.appendChild(r); pg.appendChild(f);
    });
    document.querySelectorAll('.toc-pg').forEach(el => {
      const key = el.dataset.ch; let pgNo = '—';
      for(let i = 0; i < allPages.length; i++){
        const heading = allPages[i].querySelector('[data-chapter="' + key + '"]');
        if(heading){ pgNo = String(i + 1); break; }
      }
      el.textContent = pgNo;
    });
    // remove source from flow to avoid extra print page
    src.style.display = 'none';
    window.__pages = allPages.length;
    window.__paginated = true;
  }
  window.addEventListener('load', () => { paginate().catch(err => { window.__paginateError = String(err); window.__paginated = true; }); });
})();
""")

def _theme_css(theme):
    t = THEMES.get(theme or "blue", THEMES["blue"])
    css = CSS_TEMPLATE.replace("__INK__", t["ink"]).replace("__INK2__", t["ink2"]).replace("__ACCENT__", t["accent"]) \
        .replace("__SOFT__", t["soft"]).replace("__MARKER__", t["marker"]).replace("__RULE__", t["rule"]) \
        .replace("__RED__", t.get("red") or "#c9202f")
    return css.replace("__FONTS__", _fonts_css())

def _doc(title, body_attrs, pages_html, source_html):
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'><title>" + _esc(title) + "</title><style>" + _theme_css(body_attrs.get("theme", "blue")) +
            "</style></head><body data-footer=\"" + _esc(body_attrs.get("footer", "")) + "\" data-lecture=\"" + _esc(body_attrs.get("lecture", "")) + "\">" +
            "<div id='pages'>" + pages_html + "</div><div id='source'>" + source_html + "</div>" +
            "<script>" + PAGINATOR_JS + "</script></body></html>")

def _meta_chips(meta, content):
    chips = []
    if meta.get("platform_label"): chips.append(("Platform", meta["platform_label"]))
    if meta.get("course"): chips.append(("Course", meta["course"]))
    if meta.get("teacher"): chips.append(("Teacher", meta["teacher"]))
    if meta.get("subject"): chips.append(("Subject", meta["subject"]))
    if meta.get("lecture_date"): chips.append(("Date", meta["lecture_date"]))
    if meta.get("duration_label"): chips.append(("Duration", meta["duration_label"]))
    return "".join(f'<span class="tb-chip"><b>{_esc(k)}</b>{_esc(v)}</span>' for k, v in chips)

def _panel_chips(panel):
    if not panel: return ""
    order = [("analyst", "Analyst"), ("writer", "Writer"), ("reviewer", "Reviewer"), ("editor", "Editor")]
    parts = ['<span class="ai-lbl">AI Panel</span>']
    seen = []
    for i, (role, lbl) in enumerate(order):
        p = panel.get(role) or {}
        label = p.get("label") or p.get("id") or "AI"
        # compact label
        short = re.sub(r"\s*·\s*OpenCode$", "", label)
        short = re.sub(r"^ChatGPT\s*·\s*", "", short)
        av = (label[:1] or "A").upper()
        if role != "analyst": parts.append('<span class="ai-arrow">→</span>')
        parts.append(f'<span class="ai-chip" title="{_esc(lbl)}: {_esc(label)}"><span class="av">{_esc(av)}</span>{_esc(short)}</span>')
    return '<div class="tb-panel">' + "".join(parts) + "</div>"


# --------------------------------------------------------------------------- branding guard
_RENDER_BRAND = ("studyhub", "ai notes", "ai-generated", "ai generated", "chatgpt", "openai", "deepseek",
                 "gemini", "claude", "anthropic", "opencode", "z.ai", "physics wallah", "unacademy",
                 "apna college", "youtube")

def _strip_brand(text, meta=None):
    """Render-time guard: no batch/course/teacher/platform/AI name reaches the page."""
    if not isinstance(text, str) or not text:
        return text
    out = text
    meta = meta or {}
    for k in ("course", "teacher", "platform_label", "goal", "subject"):
        v = str(meta.get(k) or "").strip()
        if v and len(v) >= 3 and v.lower() not in ("(unspecified teacher)", "notices"):
            out = re.sub(re.escape(v), "", out, flags=re.I)
    for w in _RENDER_BRAND:
        out = re.sub(r"\b" + re.escape(w) + r"\b", "", out, flags=re.I)
    out = re.sub(r"\s{2,}", " ", out)
    out = re.sub(r"\s+([,.;:])", r"\1", out)
    return out.strip(" ,;:-—·/")

def _title_block(content, meta, panel):
    """Title only — no batch/course/teacher/platform/AI branding anywhere in the notebook."""
    rule = ('<div class="tb-rule"><svg viewBox="0 0 600 12" preserveAspectRatio="none"><path d="M2 7 C 60 1, 110 11, 170 6 S 280 2, 340 7 S 460 11, 520 5 S 575 4, 598 7" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg></div>')
    return (f'<div class="title-block">'
            f'<div><h1 class="tb-title">{_esc(_strip_brand(content.get("title") or meta.get("lecture_title") or "Lecture Notes", meta))}</h1></div>'
            + (f'<p class="tb-one">{md(_strip_brand(content.get("one_liner") or "", meta))}</p>' if content.get("one_liner") else "")
            + '</div>')

def _objectives_html(items):
    if not items: return ""
    lis = "".join(f"<li>{md(x)}</li>" for x in items)
    return f'<div class="obj-box"><h3>What you\'ll learn</h3><ul>{lis}</ul></div>'

def _sections_html(sections, assets, start=1):
    out = []
    n = start
    for sec in sections:
        out.append(_sec_head(n, sec.get("title") or "Notes"))
        n += 1
        for b in sec.get("blocks") or []:
            out.append(_render_block(b, assets))
    return "".join(out)

def _extras_html(content, assets):
    out = []
    if content.get("summary"):
        out.append(_sec_head("★", "One-minute recap"))
        out.append(f'<div class="recap">{_text_blocks(content["summary"])}</div>')
    if content.get("key_terms"):
        out.append(_sec_head("✎", "Key terms"))
        out.append("".join(f'<div class="term"><b>{_esc(t["term"])}</b> — {md(t["definition"])}</div>' for t in content["key_terms"]))
    if content.get("formula_sheet"):
        out.append(_sec_head("ƒ", "Formula sheet"))
        for f in content["formula_sheet"]:
            name = f'<div class="co-title">{_esc(f["name"])}</div>' if f.get("name") else ""
            note = f'<div class="fnote">{md(f["note"])}</div>' if f.get("note") else ""
            out.append(f'<div class="formula-card">{name}<div class="fml">{md(f["formula"])}</div>{note}</div>')
    if content.get("revision_checklist"):
        out.append(_sec_head("✓", "Revision checklist"))
        out.append('<ul class="checklist">' + "".join(f'<li>{md(x)}</li>' for x in content["revision_checklist"]) + "</ul>")
    if content.get("exam_questions"):
        out.append(_sec_head("?", "Exam-style practice"))
        for i, q in enumerate(content["exam_questions"], 1):
            marks = f'<span class="marks">{_esc(q["marks"])} marks</span>' if q.get("marks") else ""
            ans = f'<div class="ans">{md(q["a"])}</div>' if q.get("a") else ""
            out.append(f'<div class="qa"><div class="q"><span class="qn">Q{i}.</span>{md(q["q"])}{marks}</div>{ans}</div>')
    return "".join(out)

# ============================================================================ public builders
def build_note_html(content, meta, assets=None, panel=None, theme="blue"):
    """Returns complete HTML for a single lecture notebook."""
    assets = assets or {}
    source = _title_block(content, meta, panel)
    source += _objectives_html(content.get("learning_objectives"))
    source += _sections_html(content.get("sections") or [], assets, 1)
    extras = _extras_html(content, assets)
    source += extras
    source += '<div class="endnote">— revise once before the exam —</div>'
    doc_title = _strip_brand(content.get("title") or "Lecture Notes", meta) or "Lecture Notes"
    return _doc(doc_title,
                {"theme": theme, "footer": "", "lecture": meta.get("lecture_label") or ""}, "", source)

def build_merge_html(content, meta, assets=None, panel=None, theme="blue"):
    assets = assets or {}
    notes = meta.get("notes") or []
    title = _strip_brand(content.get("title") or meta.get("title") or "Combined Notes", meta)
    # ----- cover
    lecture_items = []
    for i, n in enumerate(notes[:24], 1):
        lt = n.get("title") or "Lecture"
        small = n.get("course") or ""
        lecture_items.append(f"<li>{_esc(lt)}<small>{_esc(small)}</small></li>")
    if len(notes) > 24: lecture_items.append(f"<li>… and {len(notes) - 24} more lectures</li>")
    ch_count = len(content.get("chapters") or [])
    cover = (
        '<div class="page cover">'
        f'{_doodle_star("cover-doodle")}{_doodle_star("cover-doodle2")}'
        '<div class="cover-inner">'
        '<div class="cover-kicker"><i></i> Combined notebook</div>'
        f'<div class="cover-title">{_esc(title)}</div>'
        f'<div class="cover-sub">{md(content.get("subtitle") or meta.get("subtitle") or "A combined handwritten notebook")}</div>'
        f'<div class="cover-card"><h3>Lectures inside</h3><ol>{"".join(lecture_items) or "<li>—</li>"}</ol></div>'
        f'<div class="cover-stats"><span class="cover-stat"><b>{len(notes)}</b>lectures</span><span class="cover-stat"><b>{ch_count}</b>chapters</span>'
        f'<span class="cover-stat"><b>{_esc(meta.get("course") or "Mixed")}</b>course</span><span class="cover-stat"><b>{_esc(meta.get("date_label") or "")}</b>compiled</span></div>'
        f'<div class="cover-panel">{_panel_chips(panel)}</div>'
        '<div class="cover-foot"><div>Handwritten-style combined notes<br>condensed from your own lecture notes, frames &amp; transcripts.</div>'
        '<div class="cover-sticker">Revise smart,<br>not hard! ✦</div></div>'
        '</div></div>'
    )
    # ----- toc
    toc_items = []
    if content.get("intro"):
        toc_items.append(("intro", "0", "Introduction"))
    for i, ch in enumerate(content.get("chapters") or [], 1):
        toc_items.append((f"ch{i}", str(i), ch.get("title") or f"Chapter {i}"))
    ch_n = len(content.get("chapters") or [])
    if content.get("connections"): toc_items.append(("connections", "+", "Cross-lecture connections"))
    if content.get("formula_sheet"): toc_items.append(("formulas", "ƒ", "Combined formula sheet"))
    if content.get("revision_checklist"): toc_items.append(("checklist", "✓", "Master revision checklist"))
    if content.get("exam_questions"): toc_items.append(("exam", "?", "Exam-style practice"))
    toc_lis = "".join(
        f'<li class="toc-item"><span class="n">{_esc(n)}</span><span class="t">{_esc(t)}</span><span class="dots"></span><span class="pg toc-pg" data-ch="{_esc(k)}">—</span></li>'
        for k, n, t in toc_items)
    toc = (
        '<div class="page toc"><div class="toc-inner">'
        '<div class="toc-head"><div><div class="toc-sub">Merged notebook</div><h1 class="toc-title">Contents</h1></div>'
        f'<div class="toc-sub">{len(notes)} lectures · {ch_count} chapters</div></div>'
        f'<ul class="toc-list">{toc_lis}</ul>'
        '<div class="toc-note"><b>How this notebook was built</b>Each lecture was watched/listened to and its frames + your own notes were studied by an AI panel. '
        'A writer merged the chapters, a reviewer checked for gaps and a final editor smoothed the flow — so ideas that repeat across lectures are linked instead of duplicated.</div>'
        '<div class="toc-stamp">Combined notebook</div>'
        '</div></div>'
    )
    # ----- source
    src = []
    if content.get("intro"):
        src.append(_sec_head("0", "Introduction", "intro"))
        src.append(_text_blocks(content["intro"]))
        if content.get("learning_objectives"):
            src.append(_objectives_html(content["learning_objectives"]))
    for i, ch in enumerate(content.get("chapters") or [], 1):
        src.append(_sec_head(i, ch.get("title") or f"Chapter {i}", f"ch{i}"))
        if ch.get("lecture_titles"):
            src.append('<div class="fig-credit" style="text-align:left;padding-bottom:1mm">Covers: ' + _esc(" · ".join(ch["lecture_titles"])) + "</div>")
        for b in ch.get("blocks") or []:
            src.append(_render_block(b, assets))
    if content.get("connections"):
        src.append(_sec_head("↔", "Cross-lecture connections", "connections"))
        src.append('<ul class="hb">' + "".join(f"<li>{md(x)}</li>" for x in content["connections"]) + "</ul>")
    if content.get("formula_sheet"):
        src.append(_sec_head("ƒ", "Combined formula sheet", "formulas"))
        for f in content["formula_sheet"]:
            nm = f'<div class="co-title">{_esc(f["name"])}</div>' if f.get("name") else ""
            nt = f'<div class="fnote">{md(f["note"])}</div>' if f.get("note") else ""
            src.append(f'<div class="formula-card">{nm}<div class="fml">{md(f["formula"])}</div>{nt}</div>')
    if content.get("revision_checklist"):
        src.append(_sec_head("✓", "Master revision checklist", "checklist"))
        src.append('<ul class="checklist">' + "".join(f"<li>{md(x)}</li>" for x in content["revision_checklist"]) + "</ul>")
    if content.get("exam_questions"):
        src.append(_sec_head("?", "Exam-style practice", "exam"))
        for i, q in enumerate(content["exam_questions"], 1):
            marks = f'<span class="marks">{_esc(q["marks"])} marks</span>' if q.get("marks") else ""
            ans = f'<div class="ans">{md(q["a"])}</div>' if q.get("a") else ""
            src.append(f'<div class="qa"><div class="q"><span class="qn">Q{i}.</span>{md(q["q"])}{marks}</div>{ans}</div>')
    if content.get("summary"):
        src.append(_sec_head("★", "Final recap"))
        src.append(f'<div class="recap">{_text_blocks(content["summary"])}</div>')
    src.append('<div class="endnote">— happy revising —</div>')
    return _doc(title, {"theme": theme, "footer": "", "lecture": ""}, cover + toc, "".join(src))

# ============================================================================ PDF via playwright
def html_to_pdf(html_path, pdf_path, timeout_ms=90000):
    from playwright.sync_api import sync_playwright
    uri = "file://" + os.path.abspath(html_path)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--allow-file-access-from-files", "--font-render-hinting=none"])
        try:
            page = browser.new_page(viewport={"width": 1100, "height": 1500})
            page.goto(uri, wait_until="load", timeout=60000)
            page.wait_for_function("window.__paginated === true", timeout=timeout_ms)
            perr = page.evaluate("window.__paginateError || ''")
            if perr: raise RuntimeError("paginator failed: " + str(perr))
            page.pdf(path=pdf_path, format="A4", print_background=True, prefer_css_page_size=True,
                     margin={"top": "0", "bottom": "0", "left": "0", "right": "0"})
        finally:
            browser.close()

def make_preview(pdf_path, preview_path, page=0, dpi=96):
    import fitz
    doc = fitz.open(pdf_path)
    n = len(doc)
    if n == 0: raise RuntimeError("PDF has no pages")
    idx = max(0, min(n - 1, page))
    pix = doc[idx].get_pixmap(dpi=dpi)
    pix.save(preview_path)
    doc.close()
    return n

def render_note_pdf(content, meta, assets, panel, out_dir, theme="blue"):
    os.makedirs(out_dir, exist_ok=True)
    html_path = os.path.join(out_dir, "notebook.html")
    pdf_path = os.path.join(out_dir, "notebook.pdf")
    prev_path = os.path.join(out_dir, "preview.png")
    html_text = build_note_html(content, meta, assets, panel, theme)
    with open(html_path, "w", encoding="utf-8") as f: f.write(html_text)
    html_to_pdf(html_path, pdf_path)
    pages = make_preview(pdf_path, prev_path)
    return {"pdf": pdf_path, "preview": prev_path, "html": html_path, "pages": pages}

def render_merge_pdf(content, meta, assets, panel, out_dir, theme="blue"):
    os.makedirs(out_dir, exist_ok=True)
    html_path = os.path.join(out_dir, "notebook.html")
    pdf_path = os.path.join(out_dir, "notebook.pdf")
    prev_path = os.path.join(out_dir, "preview.png")
    html_text = build_merge_html(content, meta, assets, panel, theme)
    with open(html_path, "w", encoding="utf-8") as f: f.write(html_text)
    html_to_pdf(html_path, pdf_path)
    pages = make_preview(pdf_path, prev_path)
    return {"pdf": pdf_path, "preview": prev_path, "html": html_path, "pages": pages}
