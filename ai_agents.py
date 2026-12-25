#!/usr/bin/env python3
"""Multi-AI panel orchestration + prompt templates for StudyHub AI Notes.

Roles (each can be a different provider/model, see ai_providers.resolve_panel):
  ANALYST  — studies transcript, frame OCR, contact sheets & student notes -> analysis memo
  WRITER   — drafts detailed handwritten-style notes JSON
  REVIEWER — fact-checks the draft against the evidence, finds gaps, gives fixes
  EDITOR   — applies the review and returns the final polished notes JSON
The merge pipeline runs the same four roles to combine several lectures into one notebook.
"""
import json, os, re, shutil, time

import ai_providers as ap
import ai_render as ar
import ai_evidence as ev

ROLE_LABELS = {"analyst": "Analyst", "writer": "Writer", "reviewer": "Reviewer", "editor": "Editor"}

SCHEMA_NOTES = """{
  "title": "string",
  "one_liner": "string (<= 20 words)",
  "learning_objectives": ["3-5 strings"],
  "sections": [
    {"title": "Section title", "blocks": [
      {"type": "text", "text": "paragraph, **bold** and `code` allowed"},
      {"type": "bullets", "items": ["point", "..."]},
      {"type": "numbered", "items": ["step", "..."]},
      {"type": "formula", "formula": "exact formula / rule", "note": "when to use it"},
      {"type": "code", "language": "java", "caption": "what it does", "code": "source code"},
      {"type": "callout", "kind": "tip|warn|exam|remember|info", "title": "short title", "text": "message"},
      {"type": "table", "headers": ["A", "B"], "rows": [["a1", "b1"], ["a2", "b2"]]},
      {"type": "diagram", "kind": "flow|cycle|tree|compare", "title": "diagram title", "nodes": [{"label": "short label", "detail": "optional detail"}]},
      {"type": "chart", "kind": "bar|line|pie", "title": "chart title", "labels": ["A", "B", "C"], "values": [10, 25, 15], "unit": "%"},
      {"type": "image", "query": "2-5 plain English words for the illustration", "caption": "what the picture shows"}
    ]}
  ],
  "key_terms": [{"term": "term", "definition": "simple definition"}],
  "formula_sheet": [{"name": "name", "formula": "formula", "note": "optional"}],
  "revision_checklist": ["specific action to practise/revise"],
  "exam_questions": [{"q": "question", "a": "model answer", "marks": "2"}],
  "summary": "3-5 sentence recap"
}"""

SCHEMA_MERGE = """{
  "title": "Notebook title",
  "subtitle": "one line describing the combined notebook",
  "intro": "2-4 sentence introduction: what the lectures cover and how to use the notebook",
  "learning_objectives": ["3-5 strings"],
  "chapters": [
    {"title": "Chapter title", "lecture_titles": ["Lecture title(s) merged here"], "blocks": [
      {"type": "text", "text": "..."}, {"type": "bullets", "items": ["..."]}, {"type": "numbered", "items": ["..."]},
      {"type": "formula", "formula": "...", "note": "..."}, {"type": "code", "language": "java", "caption": "...", "code": "..."},
      {"type": "callout", "kind": "tip|warn|exam|remember|info", "title": "...", "text": "..."},
      {"type": "table", "headers": ["..."], "rows": [["..."]]},
      {"type": "diagram", "kind": "flow|cycle|tree|compare", "title": "...", "nodes": [{"label": "...", "detail": "..."}]},
      {"type": "chart", "kind": "bar|line|pie", "title": "...", "labels": ["..."], "values": [1, 2], "unit": ""},
      {"type": "image", "query": "2-5 plain English words", "caption": "..."}
    ]}
  ],
  "connections": ["cross-lecture links: how idea X in lecture 1 powers idea Y in lecture 3"],
  "formula_sheet": [{"name": "...", "formula": "...", "note": "..."}],
  "revision_checklist": ["specific action"],
  "exam_questions": [{"q": "...", "a": "...", "marks": "3"}],
  "summary": "3-5 sentence recap of the whole notebook"
}"""

SCHEMA_REVIEW = """{
  "verdict": "approve|revise",
  "score": 1,
  "issues": [{"where": "section/block", "severity": "high|medium|low", "problem": "what is wrong or missing", "fix": "concrete instruction"}],
  "missing": ["important evidence points the draft missed"],
  "strengths": ["what works well"]
}"""


# --------------------------------------------------------------------------- JSON helpers
def extract_json(text):
    """Parse the largest valid JSON object from a model response (tolerates fences / prose)."""
    if not text or not str(text).strip():
        raise ValueError("AI returned an empty response")
    s = str(text).strip()
    s = re.sub(r"^```[a-zA-Z0-9_-]*\s*\n?", "", s)
    s = re.sub(r"\n?```\s*$", "", s).strip()
    try:
        obj = json.loads(s)
        if isinstance(obj, (dict, list)):
            return obj
    except Exception:
        pass
    dec = json.JSONDecoder()
    best, best_end = None, -1
    for m in re.finditer(r"[\[{]", s):
        try:
            obj, end = dec.raw_decode(s[m.start():])
        except Exception:
            continue
        if end > best_end and isinstance(obj, (dict, list)):
            best, best_end = obj, end
    if best is not None:
        return best
    a, b = s.find("{"), s.rfind("}")
    t = s[a:b + 1] if a >= 0 and b > a else s
    t = re.sub(r",\s*([}\]])", r"\1", t)
    t = t.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    try:
        return json.loads(t)
    except Exception as e:
        raise ValueError("AI response was not valid JSON (" + str(e)[:100] + "): " + re.sub(r"\s+", " ", s[:160]))


def compact_json(obj, max_chars=None):
    s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    if max_chars and len(s) > max_chars:
        return s[:max_chars] + ' …(truncated)"}'
    return s


def provider_vision(p):
    t = p.get("type") or ""
    m = (p.get("model") or "").lower()
    if t in ("gemini", "anthropic", "codex"):
        return True
    keys = ("gemini", "claude", "gpt-4o", "gpt-4.1", "gpt-4.5", "gpt-5", "vision", "grok-2-vision",
            "grok-3", "grok-4", "qwen2.5-vl", "qwen3-vl", "qwen-vl", "llava", "pixtral", "glm-4v", "internvl",
            "kimi-k2", "gemma3", "minicpm-v", "mistral-small3", "glm-5", "glm-4.6v", "glm-4.5v")
    if t == "opencode":
        return any(k in m for k in keys)
    if t == "openai":
        return any(k in m for k in keys + ("o1", "o3", "o4"))
    return False


def language_instruction(settings):
    lang = (settings or {}).get("language") or "English"
    if lang == "Hinglish":
        return ("Hinglish (natural Hindi-English mix used by Indian teachers, written ONLY in Roman/Latin script — "
                "never Devanagari — e.g. 'Loop ka matlab hai code repeat karna')")
    if lang == "Hindi":
        return ("simple Hindi in Devanagari script, keeping technical terms in English (e.g. 'Array ek linear data structure hai')")
    return "clear, simple English (you may keep standard technical terms as-is)"


def fmt_ts(t):
    try:
        return ev.fmt_clock(float(t))
    except Exception:
        return "0:00"


# --------------------------------------------------------------------------- evidence digest
def _sample_lines(lines, budget):
    """Pick lines spread across the whole list to stay within a character budget."""
    if not lines:
        return []
    total = sum(len(x) + 1 for x in lines)
    if total <= budget:
        return lines
    n = len(lines)
    keep = {0, n - 1}
    idx = list(range(1, n - 1))
    target = budget - len(lines[0]) - len(lines[-1]) - 4
    if target <= 0:
        return [lines[0], lines[-1]]
    step_guess = max(2, int(round(total / max(1, target))))
    pos = 0
    while pos < len(idx):
        i = idx[pos]
        if len(lines[i]) + 1 <= target:
            keep.add(i)
            target -= len(lines[i]) + 1
            step_guess = max(2, int(round(total / max(1, target + 50))))
        pos += step_guess if target > 200 else 1
        if target <= 0:
            break
    return [lines[i] for i in sorted(keep)]


def transcript_lines(evidence, budget=15000):
    segs = (evidence.get("transcript") or {}).get("segments") or []
    lines = [f"[{fmt_ts(s['start'])}] {s['text']}" for s in segs if s.get("text")]
    return _sample_lines(lines, budget)


def ocr_lines(evidence, budget=3200):
    out, last = [], None
    for f in evidence.get("frames") or []:
        txt = re.sub(r"\s+", " ", f.get("ocr") or "").strip()
        if not txt or txt == last:
            continue
        last = txt
        out.append(f"[{fmt_ts(f['t'])}] {txt[:420]}")
    return _sample_lines(out, budget)


def user_notes_lines(user_notes, budget=3500):
    out = []
    for n in user_notes or []:
        if not isinstance(n, dict):
            continue
        txt = re.sub(r"\s+", " ", str(n.get("text") or "")).strip()
        if not txt:
            continue
        kind = "bookmark" if n.get("kind") == "bookmark" else "note"
        t = n.get("t") if n.get("t") is not None else n.get("timestamp")
        try:
            ts = fmt_ts(float(t))
        except Exception:
            ts = fmt_ts(0)
        out.append(f"[{ts}] ({kind}) {txt[:400]}")
    return _sample_lines(out, budget)


def meta_block(meta):
    """Only the lesson itself — no batch, course, teacher, platform or exam-track names."""
    lines = [f"- Lecture title: {meta.get('lecture_title') or meta.get('title') or 'Untitled'}"]
    if meta.get("duration_label"): lines.append(f"- Duration: {meta['duration_label']}")
    return "\n".join(lines)


def attached_images(role_provider, evidence, settings):
    """Contact sheets (and optionally key frames) to attach for vision-capable providers."""
    if not (settings or {}).get("include_frames", True):
        return []
    if not provider_vision(role_provider):
        return []
    return [p for p in (evidence.get("sheets") or []) if p and os.path.isfile(p)][:2]


def valid_ts_text(evidence, limit=36):
    frames = [f for f in (evidence.get("frames") or []) if not f.get("blank")]
    if not frames:
        return "(no frames available — do not use snapshot blocks)"
    return ", ".join(str(round(float(f["t"]), 1)) for f in frames[:limit])


def evidence_sections(evidence, meta, settings, transcript_budget=15000, ocr_budget=3200, notes_budget=3500):
    parts = ["<<<LECTURE>>>\n" + meta_block(meta)]
    parts.append("<<<TRANSCRIPT (timestamped)>>>\n" + ("\n".join(transcript_lines(evidence, transcript_budget)) or "(no transcript)"))
    parts.append("<<<ON-SCREEN TEXT FROM FRAMES / BOARD (OCR)>>>\n" + ("\n".join(ocr_lines(evidence, ocr_budget)) or "(no readable on-screen text)"))
    un = user_notes_lines(evidence.get("user_notes"), notes_budget)
    parts.append("<<<STUDENT'S OWN NOTES & BOOKMARKS (must all be reflected and highlighted)>>>\n" + ("\n".join(un) or "(none)"))
    parts.append("<<<NOTE>>>\nThe frames above were read as evidence so you know exactly what was shown on screen. "
                 "Do NOT put screenshots or frame images in the notes — write everything out in words, diagrams and tables instead.")
    return "\n\n".join(parts)


# --------------------------------------------------------------------------- prompts
ANALYST_PROMPT = """You are the ANALYST on an AI panel that produces handwritten-style lecture notes for StudyHub.

Study the lecture evidence below (transcript, on-screen OCR, lecture frames, and the student's own timestamped notes/bookmarks). Produce a compact but thorough analysis memo that a WRITER can turn into complete revision notes.

Write these numbered sections:
1. LECTURE MAP — every topic in order with timestamps (`[m:ss]`), each with 1-2 lines of what was taught.
2. KEY DEFINITIONS — every technical term with a one-line simple meaning.
3. FORMULAS, CODE & NUMBERS — exact formulas, syntax, code snippets, worked numbers or examples as spoken/shown. Do not invent any.
4. BOARD / SLIDES — everything the frames show (diagrams, tables, code, headings, examples), written out as content the writer can reproduce in words — not as "a screenshot exists".
5. EXAM POINTS & COMMON MISTAKES — what is likely asked, traps, rules of thumb.
6. STUDENT'S OWN NOTES — list every note/bookmark and how the writer should highlight it.
7. GAPS / UNCERTAINTY — anything partial or unclear.

Rules: be specific and factual — ground every point in the evidence; no filler; keep it under 1100 words. Do not mention batch, course, teacher, platform or AI names.
{vision_note}

{evidence}
"""

WRITER_PROMPT = """You are the WRITER on an AI panel producing handwritten-style lecture notes for StudyHub. Write complete, accurate, exam-ready notes from the lecture evidence.

{evidence}

<<<ANALYST MEMO (use it, but the raw evidence above is the source of truth)>>>
{analysis}
<<<END MEMO>>>

TASK & STYLE
- Language: {lang_instr}.
- Write like a great teacher's handwritten notebook: simple definitions, intuition, small examples, arrows (→), exam angles. Short sentences.
- BE VERY DETAILED. This is a full revision notebook, not a summary. Cover EVERY idea, term, formula, example, number, code snippet and step that appears in the evidence — nothing important may be left out. A student who missed the lecture must be able to learn the whole topic from these notes alone.
- 6-12 sections in lecture order for a normal lecture (4-6 for a very short clip); each section has 3-6 blocks, and most sections should have at least one substantial text or bullet block that actually explains the idea (not one-liners).
- Use a mix of blocks: bullets for lists, text for explanations, callout for tips / warnings / exam favourites / key things to remember, formula for formulas or rules, code for code, table for comparisons, diagram (flow/cycle/tree/compare, 2-9 nodes) for processes/structures/comparisons, chart (bar/line/pie with labels + numeric values) whenever the lecture gives numbers, comparisons, shares, growth or trends.
- Image blocks (max 3 total): use them for a concrete visual concept that genuinely needs a picture — a labelled diagram, an apparatus, a structure, an anatomy part, a real-world object. Query = 2-5 plain English words (e.g. "binary search tree", "human heart anatomy", "stack of plates"). The illustration is drawn fresh for the notes, so describe the concept, not a website. Do NOT request images for abstract maths, pure code or anything a table/diagram already covers better.
- If the student wrote notes or bookmarks, reflect EVERY one of them and highlight the important ones with a "remember" or "tip" callout that references what they flagged.
- The lecture frames were read as evidence (OCR + vision) so you know what was shown on screen. Write that content out — as text, a table or a diagram. NEVER add screenshot/frame blocks, and never mention "the frame", "the screenshot" or a timestamp as the source.
- Do NOT mention the batch name, course name, teacher/educator name, platform/channel name, exam track, or any AI/model/tool name anywhere in the notes (not in the title, not in a callout, not in the summary). The notes are about the subject only.
- Syntax in text: **bold** key terms, `backticks` for inline code/formulas. No markdown headings, no bullet dashes inside text blocks.
- Fill every top-level field: learning_objectives (4-6), key_terms (8-14), formula_sheet (or []), revision_checklist (6-10 concrete actions), exam_questions (4-6 with model answers + marks), summary (3-5 sentences).

{vision_note}
OUTPUT: reply with ONE valid JSON object only — no markdown fences, no commentary before or after. It must follow this schema exactly:
{schema}
"""

REVIEWER_PROMPT = """You are the REVIEWER on an AI panel. You did NOT write the draft. Critically check the DRAFT {kind} against the EVIDENCE and the source material. Be independent, strict and fair.

Check for: factual errors or claims not supported by the evidence; important topics/examples/formulas/code from the evidence that are missing; shallow or confusing explanations; wrong formulas/code; student's own notes not reflected; broken schema or empty required fields; and (for merged notebooks) missing cross-lecture connections or duplicated chapters.
Also reject the draft if: it is too thin (fewer than 6 sections for a normal lecture, or sections that only skim the topic); it contains any snapshot/screenshot block (a lecture frame); it mentions a batch name, course name, teacher name, platform/channel name or any AI/model/tool name; or it refers to "the frame"/"the screenshot" instead of writing the content out. Do NOT reject image or chart blocks — those are wanted.

DRAFT (JSON):
{draft}

EVIDENCE / SOURCE MATERIAL:
{evidence}

Reply with ONE valid JSON object only (no fences, no commentary), following exactly:
{schema}
Limit to the 8 most important issues. If the draft is genuinely strong, verdict "approve". Set score 1-10.
{vision_note}"""

EDITOR_PROMPT = """You are the EDITOR on an AI panel. The WRITER produced the DRAFT below, the REVIEWER listed issues, and you must now return the FINAL polished {kind}.

Edit like a meticulous chief editor:
- Apply every valid reviewer fix and add every missing point that is supported by the evidence.
- Keep everything good in the draft: never shorten or delete sections, examples, formulas, tables or diagrams to save space; the final notes must be at least as complete as the draft.
- Fix any factual error, unclear explanation, weak example or schema issue.
- Make the notes deeper where the reviewer said they were thin — add the missing details, examples and explanations.
- Remove any snapshot/screenshot block (a lecture frame) — but keep image and chart blocks. Remove any mention of a batch name, course name, teacher name, platform/channel name or AI/model/tool name. Never refer to "the frame" or "the screenshot".
- Keep the required writing style and language ({lang_instr}).
- Ensure all required top-level fields are present and non-empty (lists where required; empty list only when truly none exists).

DRAFT (JSON):
{draft}

REVIEWER FEEDBACK (JSON):
{review}

EVIDENCE DIGEST (source of truth for fixes):
{evidence}

{vision_note}
OUTPUT: reply with ONE valid JSON object only — no markdown fences, no commentary — using the same schema as the draft:
{schema}
"""


# --------------------------------------------------------------------------- provider call wrapper
def _role_call(role, panel, prompt, images, ctx, workdir, panel_out, override_timeout=None):
    prov = panel[role]
    t0 = time.time()
    if ctx is not None:
        ctx.role_start(role, prov)
    rec = {"role": role, "provider_id": prov.get("id"), "label": prov.get("label") or prov.get("id"),
           "model": prov.get("model") or "", "type": prov.get("type"), "ok": False, "duration_ms": 0,
           "images": len(images or [])}
    try:
        res = ap.call_provider(prov, prompt, images=images, workdir=workdir,
                               timeout=override_timeout or prov.get("timeout") or 300,
                               cancel=ctx.cancel if ctx is not None else None)
        rec.update(ok=True, duration_ms=res.get("duration_ms", int((time.time() - t0) * 1000)),
                   model=res.get("model") or rec["model"], chars=len(res.get("text") or ""))
        panel_out[role] = rec
        if ctx is not None:
            ctx.role_done(role, rec)
        return res["text"]
    except Exception as e:
        if ctx is not None and ctx.cancel.is_set():
            raise InterruptedError("cancelled")
        rec.update(ok=False, duration_ms=int((time.time() - t0) * 1000), error=str(e)[:400])
        panel_out[role] = rec
        if ctx is not None:
            ctx.role_done(role, rec, error=str(e)[:200])
        raise


# --------------------------------------------------------------------------- note panel
def _new_panel_out(panel, override=None):
    return {
        "order": list(ap.ROLES), "roles": {}, "override": bool(override),
        "distinct_providers": len({p.get("id") for p in panel.values()}),
        "panel": ap.panel_summary(panel),
        "cross_review": any(panel[r]["id"] != panel["writer"]["id"] for r in ("reviewer", "editor")),
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def _vision_note(images, who="AI"):
    if images:
        return f"({len(images)} contact sheet image(s) of sampled lecture frames are attached — inspect them for diagrams, tables, code, slides and board work that OCR missed.)"
    return "(No images are attached for you; rely on the transcript and OCR text.)"


def _blocks_count(content):
    try:
        return sum(len(s.get("blocks") or []) for s in (content.get("sections") or []))
    except Exception:
        return 0


def _call_json(role, panel, prompt, images, ctx, workdir, roles, retry_note="", validate=None):
    """Call a role, parse JSON; on parse failure retry once with a nudge. Returns (obj, text)."""
    text = _role_call(role, panel, prompt, images, ctx, workdir, roles)
    err = None
    for attempt in range(2):
        try:
            obj = extract_json(text)
            if not isinstance(obj, dict):
                raise ValueError("expected a JSON object")
            if validate:
                validate(obj)
            return obj, text
        except Exception as e:
            err = e
            if attempt == 0:
                if ctx is not None:
                    ctx.set_stage(role, ctx.stage_pct, f"{ROLE_LABELS[role]} output was not valid JSON — asking it to repair…")
                nudge = (retry_note or "IMPORTANT: Your previous reply could not be parsed. Reply again with ONLY one valid JSON object — no markdown fences, no commentary, no trailing text.") + f"\n(Previous parse error: {str(e)[:160]})"
                text = _role_call(role, panel, prompt + "\n\n" + nudge, images, ctx, workdir, roles)
    raise RuntimeError(f"{ROLE_LABELS[role]} did not return valid JSON: {err}")


def _validate_notes(obj):
    if "error" in obj and len(obj) <= 2:
        raise ValueError("model returned an error object")
    secs = obj.get("sections")
    if not isinstance(secs, list) or not secs:
        raise ValueError("missing non-empty 'sections' list")


def run_note_panel(meta, evidence, settings, ctx, workdir, override_panel=None):
    """Runs Analyst -> Writer -> Reviewer -> Editor. Returns (final_raw_dict, panel_out)."""
    cfg = ap.load_config()
    panel = ap.resolve_panel(cfg, override_panel)
    roles = {}
    out = _new_panel_out(panel, override_panel)
    lang_instr = language_instruction(settings)

    # 1) ANALYST
    ev_full = evidence_sections(evidence, meta, settings)
    an_imgs = attached_images(panel["analyst"], evidence, settings)
    an_prompt = ANALYST_PROMPT.format(vision_note=_vision_note(an_imgs), evidence=ev_full)
    analysis = ""
    try:
        analysis = _role_call("analyst", panel, an_prompt, an_imgs, ctx, workdir, roles)
        roles["analyst"]["output"] = analysis[:6000]
    except InterruptedError:
        raise
    except Exception as e:
        analysis = ""
        roles["analyst"]["output"] = ""
        roles["analyst"]["error"] = str(e)[:300]
    out["roles"] = roles

    # 2) WRITER
    w_imgs = attached_images(panel["writer"], evidence, settings)
    w_prompt = WRITER_PROMPT.format(
        evidence=ev_full, analysis=analysis or "(analyst memo unavailable — work directly from the evidence above)",
        lang_instr=lang_instr, vision_note=_vision_note(w_imgs), schema=SCHEMA_NOTES)
    writer_obj, w_text = _call_json("writer", panel, w_prompt, w_imgs, ctx, workdir, roles, validate=_validate_notes)
    roles["writer"]["output_summary"] = {"title": writer_obj.get("title"), "sections": len(writer_obj.get("sections") or [])}
    out["roles"] = roles

    # 3) REVIEWER (independent provider when available)
    r_imgs = attached_images(panel["reviewer"], evidence, settings)
    r_prompt = REVIEWER_PROMPT.format(
        kind="handwritten lecture notes (JSON)", draft=compact_json(writer_obj, 28000),
        evidence=evidence_sections(evidence, meta, settings, transcript_budget=7000, ocr_budget=1800, notes_budget=2000),
        schema=SCHEMA_REVIEW, vision_note=_vision_note(r_imgs))
    review, review_text = None, ""
    try:
        raw_rev = _role_call("reviewer", panel, r_prompt, r_imgs, ctx, workdir, roles)
        review_text = raw_rev
        try:
            review = extract_json(raw_rev)
            if not isinstance(review, dict):
                raise ValueError("review is not an object")
            roles["reviewer"].update(verdict=str(review.get("verdict") or "")[:20], score=review.get("score"),
                                     issues=len(review.get("issues") or []), output=raw_rev[:4000])
        except Exception as pe:
            roles["reviewer"].update(verdict="unparsed", output=raw_rev[:4000], parse_error=str(pe)[:160])
            review = {"verdict": "revise", "issues": [], "missing": [], "raw_feedback": raw_rev[:2500]}
    except InterruptedError:
        raise
    except Exception as e:
        roles["reviewer"]["error"] = str(e)[:300]
        roles["reviewer"]["verdict"] = "unavailable"
    out["roles"] = roles

    # 4) EDITOR (always runs; falls back to the writer's draft if it fails)
    e_imgs = attached_images(panel["editor"], evidence, settings)
    e_prompt = EDITOR_PROMPT.format(
        kind="handwritten lecture notes", lang_instr=lang_instr, draft=compact_json(writer_obj, 28000),
        review=compact_json(review, 5000) if review else "(reviewer unavailable — do a careful self-review and polish)",
        evidence=evidence_sections(evidence, meta, settings, transcript_budget=5500, ocr_budget=1600, notes_budget=1800),
        vision_note=_vision_note(e_imgs), schema=SCHEMA_NOTES)
    final_raw = writer_obj
    try:
        ed_obj, ed_text = _call_json("editor", panel, e_prompt, e_imgs, ctx, workdir, roles, validate=_validate_notes)
        w_norm = ar.normalize_content(writer_obj, meta)
        e_norm = ar.normalize_content(ed_obj, meta)
        wb, eb = _blocks_count(w_norm), _blocks_count(e_norm)
        if w_norm["sections"] and eb < max(2, int(wb * 0.5)) and wb > eb + 1:
            roles["editor"]["fallback"] = "writer (editor output was much shorter)"
            final_raw = writer_obj
        else:
            final_raw = ed_obj
            roles["editor"]["output_summary"] = {"title": ed_obj.get("title"), "sections": len(ed_obj.get("sections") or [])}
    except InterruptedError:
        raise
    except Exception as e:
        roles["editor"]["error"] = str(e)[:300]
        roles["editor"]["fallback"] = "writer"
        final_raw = writer_obj
    out["roles"] = roles
    out["writer_text_chars"] = len(w_text or "")
    return final_raw, out


# --------------------------------------------------------------------------- merge panel
MERGE_PLANNER_PROMPT = """You are the ANALYST / PLANNER on an AI panel merging several lecture notebooks into ONE combined handwritten notebook for StudyHub.

You receive {n} lecture notes in study order. Plan the merged notebook in a plain-text memo (under 450 words):
1. A strong notebook title + one-line subtitle.
2. CHAPTER PLAN — one chapter per lecture (preferred when lectures cover different topics) or thematic chapters grouping closely related lectures. For each chapter: title, which lecture numbers it covers, the key points/examples/formulas to keep, and what is redundant.
3. CROSS-LECTURE CONNECTIONS — specific ways later lectures build on earlier ones.
4. COMBINED FORMULA SHEET / CODE PATTERNS / COMPARISON TABLES worth carrying over.
5. REVISION & EXAM QUESTIONS ideas for the whole notebook.
{extra}
{source}
"""

MERGE_WRITER_PROMPT = """You are the WRITER on an AI panel creating ONE merged handwritten-style notebook from {n} lecture notebooks. Combine them into a coherent, exam-ready revision book.

{source}

<<<PLANNER MEMO>>>
{plan}
<<<END MEMO>>>

REQUIREMENTS
- Language: {lang_instr}. Style: a great teacher's handwritten notebook — simple definitions, intuition, examples, arrows (→), exam angles, short sentences.
- Merge, deduplicate and connect: never repeat the same explanation twice; when a later lecture builds on an earlier idea, say so explicitly ("As you saw in Chapter 2, …").
- Chapters: one chapter per lecture when n <= 6 (title = the lecture's main topic; list the source lecture in lecture_titles); if there are more lectures or heavy overlap, use thematic chapters that group them. Keep study order. Each chapter needs 2-5 blocks with the key ideas, formulas, code, tables, diagrams and examples from the source notes — nothing important may be dropped.
- Blocks allowed: text, bullets, numbered, formula, code, callout (tip/warn/exam/remember/info), table, diagram (flow/cycle/tree/compare, 2-9 nodes), chart (bar/line/pie with labels + numeric values), image (2-5 plain English words; max 3 total). Do NOT use snapshot or screenshot blocks (lecture frames) anywhere in merged notes.
- Include: intro (3-5 sentences), learning_objectives (4-6), connections (4-8 specific cross-lecture links), formula_sheet (may be []), revision_checklist (6-12 concrete actions), exam_questions (4-6 with model answers + marks), summary (3-5 sentences).
- BE VERY DETAILED: merge everything important from the source notes — every definition, formula, example and step. Each chapter should have 4-8 blocks and actually explain its topic.
- Do NOT mention any batch name, course name, teacher name, platform/channel name or AI/model/tool name anywhere.
- Ground everything in the source notes. Use **bold** for key terms and `backticks` for inline code/formulas in text.

{vision_note}
OUTPUT: reply with ONE valid JSON object only — no markdown fences, no commentary before or after. Follow this schema exactly:
{schema}
"""

MERGE_REVIEWER_PROMPT = """You are the REVIEWER on an AI panel merging lecture notes into one combined notebook. You did NOT write the draft. Critically check the DRAFT merged notebook against the SOURCE lecture notes.

Check for: important topics/formulas/code/examples from the source notes that were dropped; factual errors or invented content; duplicated explanations that should have been merged; weak or missing cross-lecture connections; schema problems (empty required fields, chapters missing, snapshot/screenshot blocks wrongly used); clarity for revision; thin or skimmed chapters; and any mention of a batch/course/teacher/platform/AI name.

DRAFT (JSON):
{draft}

SOURCE LECTURE NOTES:
{source}

Reply with ONE valid JSON object only (no fences, no commentary), following exactly:
{schema}
Limit to the 8 most important issues. If the draft is genuinely strong, verdict "approve". Set score 1-10."""

MERGE_EDITOR_PROMPT = """You are the EDITOR on an AI panel. The WRITER merged {n} lecture notebooks into the DRAFT below, the REVIEWER listed issues, and you must return the FINAL merged handwritten notebook JSON.

- Apply every valid reviewer fix; restore any important point from the SOURCE NOTES that the draft dropped; keep everything good (never shorten chapters to save space).
- Do NOT use snapshot or screenshot blocks (lecture frames). Blocks allowed: text, bullets, numbered, formula, code, callout, table, diagram, chart, image.
- Keep the writing style and language ({lang_instr}).
- Ensure all required top-level fields are present: title, subtitle, intro, learning_objectives, chapters, connections, formula_sheet, revision_checklist, exam_questions, summary.
- Remove any mention of a batch name, course name, teacher name, platform/channel name or AI/model/tool name.

DRAFT (JSON):
{draft}

REVIEWER FEEDBACK (JSON):
{review}

SOURCE LECTURE NOTES (for restoring / checking facts):
{source}

OUTPUT: reply with ONE valid JSON object only — no markdown fences, no commentary — using the same schema as the draft:
{schema}
"""


def _trim_block(b):
    if not isinstance(b, dict): return None
    t = b.get("type")
    q = dict(b)
    if t == "text": q["text"] = str(q.get("text") or "")[:520]
    elif t in ("bullets", "numbered"): q["items"] = [str(x)[:170] for x in (q.get("items") or [])[:6]]
    elif t == "formula": q["formula"] = str(q.get("formula") or "")[:240]; q["note"] = str(q.get("note") or "")[:140]
    elif t == "code": q["code"] = str(q.get("code") or "")[:520]; q["caption"] = str(q.get("caption") or "")[:80]
    elif t == "callout": q["text"] = str(q.get("text") or "")[:300]; q["title"] = str(q.get("title") or "")[:60]
    elif t == "table": q["rows"] = [[str(c)[:90] for c in r][:5] for r in (q.get("rows") or [])[:6]]; q["headers"] = [str(h)[:40] for h in (q.get("headers") or [])[:5]]
    elif t == "diagram": q["nodes"] = [{"label": str(n.get("label") or "")[:50], "detail": str(n.get("detail") or "")[:60]} for n in (q.get("nodes") or [])[:7] if isinstance(n, dict)]
    elif t in ("image", "snapshot"): return None
    return q


def trim_content(content, budget):
    """Return a JSON string of a note's content trimmed to roughly <= budget chars (for merge prompts)."""
    c = content or {}
    s = compact_json(c)
    if len(s) <= budget:
        return s
    # 1) strip to essential explanation blocks, shortened
    for keep_ratio in (1.0, 0.75, 0.55, 0.4):
        secs = []
        for sec in (c.get("sections") or []):
            blocks = [x for x in (_trim_block(b) for b in (sec.get("blocks") or [])) if x]
            if not blocks: continue
            secs.append({"title": sec.get("title"), "blocks": blocks})
        slim = {"title": c.get("title"), "one_liner": c.get("one_liner"), "learning_objectives": c.get("learning_objectives"),
                "sections": secs, "key_terms": (c.get("key_terms") or [])[:8],
                "formula_sheet": c.get("formula_sheet"), "revision_checklist": (c.get("revision_checklist") or [])[:10],
                "exam_questions": [{**q, "a": str(q.get("a") or "")[:500]} for q in (c.get("exam_questions") or [])[:5] if isinstance(q, dict)],
                "summary": str(c.get("summary") or "")[:700]}
        s = compact_json(slim)
        if len(s) <= budget:
            return s
        # shrink further: drop diagrams/code bodies, then trailing sections
        for sec in slim["sections"]:
            for b in sec["blocks"]:
                if b.get("type") == "code": b["code"] = b["code"][:220]
                elif b.get("type") == "diagram":
                    b["nodes"] = b["nodes"][:4]
                    for n in b["nodes"]: n["detail"] = ""
                elif b.get("type") == "text": b["text"] = b["text"][:300]
                elif b.get("type") == "bullets": b["items"] = [i[:110] for i in b["items"][:4]]
        slim["sections"] = slim["sections"][:max(2, int(len(slim["sections"]) * keep_ratio))]
        s = compact_json(slim)
        if len(s) <= budget:
            return s
    return s[:max(300, budget - 20)] + ' …(trimmed)"}'


def merge_source_text(notes, total_budget=30000):
    n = max(1, len(notes))
    per = max(2600, min(9000, int(total_budget / n)))
    parts = []
    for i, nt in enumerate(notes, 1):
        c = nt.get("content") or {}
        body = trim_content(c, per)
        parts.append(
            f"<<<LECTURE {i}>>>\nTitle: {c.get('title') or nt.get('title')}\n"
            f"Source lecture: {nt.get('lecture_title') or nt.get('title')}\n"
            f"Course: {nt.get('course') or ''} · Subject: {nt.get('subject') or ''} · Teacher: {nt.get('teacher') or ''}\n"
            f"Notes JSON:\n{body}\n<<<END LECTURE {i}>>>")
    return "\n\n".join(parts)


def _validate_merge(obj):
    if "error" in obj and len(obj) <= 2: raise ValueError("model returned an error object")
    ch = obj.get("chapters")
    if not isinstance(ch, list) or not ch: raise ValueError("missing non-empty 'chapters' list")


def run_merge_panel(notes, meta, settings, ctx, workdir, override_panel=None):
    """notes: ordered list of full note dicts. Returns (final_raw_or_None, panel_out, fallback_used)."""
    cfg = ap.load_config()
    panel = ap.resolve_panel(cfg, override_panel)
    roles, out = {}, _new_panel_out(panel, override_panel)
    lang_instr = language_instruction(settings)
    source = merge_source_text(notes)
    extra = f"\nExtra instructions from the student: {meta['instructions']}" if meta.get("instructions") else ""
    slices = [{"title": n.get("title") or n.get("lecture_title"), "course": n.get("course")} for n in notes]

    # planner (text)
    plan = ""
    try:
        plan = _role_call("analyst", panel, MERGE_PLANNER_PROMPT.format(n=len(notes), extra=extra, source=source), [], ctx, workdir, roles)
        roles["analyst"]["output"] = plan[:6000]
    except InterruptedError:
        raise
    except Exception as e:
        roles["analyst"]["error"] = str(e)[:300]
    out["roles"] = roles

    # writer
    w_prompt = MERGE_WRITER_PROMPT.format(n=len(notes), source=source, plan=plan or "(no planner memo — plan it yourself)",
                                          lang_instr=lang_instr, vision_note=_vision_note([], "AI"), schema=SCHEMA_MERGE)
    try:
        writer_obj, _ = _call_json("writer", panel, w_prompt, [], ctx, workdir, roles, validate=_validate_merge)
        roles["writer"]["output_summary"] = {"title": writer_obj.get("title"), "chapters": len(writer_obj.get("chapters") or [])}
    except InterruptedError:
        raise
    except Exception as e:
        roles["writer"]["error"] = str(e)[:400]
        out["roles"] = roles
        out["fallback_used"] = True
        return None, out, True
    out["roles"] = roles

    # reviewer
    rev_evidence = source if len(source) <= 22000 else merge_source_text(notes, 18000)
    r_prompt = MERGE_REVIEWER_PROMPT.format(draft=compact_json(writer_obj, 28000), source=rev_evidence, schema=SCHEMA_REVIEW)
    review, review_text = None, ""
    try:
        raw_rev = _role_call("reviewer", panel, r_prompt, [], ctx, workdir, roles)
        review_text = raw_rev
        try:
            review = extract_json(raw_rev)
            if not isinstance(review, dict): raise ValueError("review is not an object")
            roles["reviewer"].update(verdict=str(review.get("verdict") or "")[:20], score=review.get("score"),
                                     issues=len(review.get("issues") or []), output=raw_rev[:4000])
        except Exception as pe:
            roles["reviewer"].update(verdict="unparsed", output=raw_rev[:4000], parse_error=str(pe)[:160])
            review = {"verdict": "revise", "issues": [], "missing": [], "raw_feedback": raw_rev[:2500]}
    except InterruptedError:
        raise
    except Exception as e:
        roles["reviewer"]["error"] = str(e)[:300]
        roles["reviewer"]["verdict"] = "unavailable"
    out["roles"] = roles

    # editor
    e_prompt = MERGE_EDITOR_PROMPT.format(
        n=len(notes), lang_instr=lang_instr, draft=compact_json(writer_obj, 28000),
        review=compact_json(review, 5000) if review else "(reviewer unavailable — do a careful self-review and polish)",
        source=rev_evidence, schema=SCHEMA_MERGE)
    final_raw, fallback = writer_obj, False
    try:
        ed_obj, _ = _call_json("editor", panel, e_prompt, [], ctx, workdir, roles, validate=_validate_merge)
        w_norm = ar.normalize_merge(writer_obj, slices, meta)
        e_norm = ar.normalize_merge(ed_obj, slices, meta)
        wb = sum(len(ch.get("blocks") or []) for ch in w_norm["chapters"])
        eb = sum(len(ch.get("blocks") or []) for ch in e_norm["chapters"])
        if wb > eb + 2 and eb < max(4, int(wb * 0.5)):
            roles["editor"]["fallback"] = "writer (editor output was much shorter)"
            final_raw = writer_obj
        else:
            final_raw = ed_obj
            roles["editor"]["output_summary"] = {"title": ed_obj.get("title"), "chapters": len(ed_obj.get("chapters") or [])}
    except InterruptedError:
        raise
    except Exception as e:
        roles["editor"]["error"] = str(e)[:300]
        roles["editor"]["fallback"] = "writer"
        final_raw = writer_obj
    out["roles"] = roles
    return final_raw, out, fallback


# --------------------------------------------------------------------------- media enrichment (snapshots + internet images)
def _scan_caption(frame, extra=""):
    txt = re.sub(r"\s+", " ", frame.get("ocr") or "").strip()
    if txt:
        # strip common slide chrome repeated across frames
        parts = [p.strip() for p in re.split(r"\s{2,}|\n", txt) if len(p.strip()) > 2]
        snip = (parts[0] if parts else txt)[:92]
        return f"On screen at {fmt_ts(frame['t'])} — {snip}"
    return extra or f"Lecture frame at {fmt_ts(frame['t'])}"


def attach_images(owners, extra_queries, settings, ctx, out_dir, max_images=None):
    """owners: list of dicts each having a 'blocks' list. Resolves image blocks via Openverse, drops failures,
    turns successful extra queries into returned extra blocks. Returns (assets, extra_blocks)."""
    settings = settings or {}
    limit = int(max_images if max_images is not None else settings.get("max_images") or 0)
    if not settings.get("include_images", True):
        limit = 0
    assets, extra_blocks, tried = {}, [], []
    if limit <= 0:
        for o in owners:
            o["blocks"] = [b for b in (o.get("blocks") or []) if b.get("type") != "image"]
        return assets, extra_blocks
    adir = os.path.join(out_dir, "assets")

    def get_image(q, caption):
        q = str(q or "").strip()[:90]
        if not q or len(assets) >= limit:
            return None
        key = "img:" + q
        if key in assets:
            return assets[key]
        lq = q.lower()
        if lq in tried:
            return None
        tried.append(lq)
        if ctx is not None:
            ctx.set_stage(ctx.current_stage or "images", ctx.stage_pct, f"Drawing an illustration for “{q[:40]}”…")
        os.makedirs(adir, exist_ok=True)
        dst = os.path.join(adir, "img_%d.jpg" % (len(assets) + 1))
        # 1) AI-drawn figure (no watermark, matches the topic exactly)
        if settings.get("ai_images", True):
            try:
                prompt = ("Clean, simple educational textbook illustration for a student's handwritten study notes: "
                          + q + ". Plain white background, clear labels, no text watermarks, no logos, no brand names, "
                          "no people's faces, high contrast, diagram-like, easy to understand at a glance.")
                g = ap.generate_image(prompt, size=settings.get("ai_image_size") or None, out_path=dst)
            except InterruptedError:
                raise
            except Exception:
                g = None
            if g and os.path.isfile(dst):
                asset = {"path": dst, "credit": "", "caption": caption or "",
                         "title": q, "landing": "", "query": q, "source": "ai"}
                assets[key] = asset
                return asset
        # 2) fall back to a watermark-checked web image
        try:
            r = ev.search_image(q, ctx=ctx)
        except InterruptedError:
            raise
        except Exception:
            r = None
        if not r or not os.path.isfile(r.get("path") or ""):
            return None
        try:
            shutil.copyfile(r["path"], dst)
        except Exception:
            return None
        asset = {"path": dst, "credit": r.get("credit") or "", "caption": caption or "",
                 "title": r.get("title") or q, "landing": r.get("landing") or "", "query": q,
                 "source": r.get("source") or "web"}
        assets[key] = asset
        return asset

    # 1) inline image blocks
    for o in owners:
        nb = []
        for b in (o.get("blocks") or []):
            if isinstance(b, dict) and b.get("type") == "image":
                if get_image(b.get("query"), b.get("caption")):
                    nb.append(b)
            else:
                nb.append(b)
        o["blocks"] = nb
    # 2) extra image queries (only when budget remains and not already covered by a block)
    for q in (extra_queries or []):
        q = str(q or "").strip()[:90]
        if not q or len(assets) >= limit:
            break
        key = "img:" + q
        if key in assets:
            covered = any(isinstance(b, dict) and b.get("type") == "image" and str(b.get("query") or "").strip().lower() == q.lower()
                          for o in owners for b in (o.get("blocks") or []))
            if covered:
                continue
        a = get_image(q, "")
        if a:
            extra_blocks.append({"type": "image", "query": q, "caption": a.get("title") or q})
    return assets, extra_blocks


def attach_note_media(content, evidence, settings, ctx, note_dir):
    """Resolve illustrations, update `content` in place (normalised dict).

    Frames are EVIDENCE ONLY — they are read by the AI (OCR + vision) so the notes know what was
    taught, but no screenshot/frame is ever placed inside the notebook. Any snapshot blocks the
    model wrote are stripped here.
    Returns (content, assets, stats)."""
    settings = settings or {}
    assets = {}
    frames = [f for f in (evidence.get("frames") or []) if f.get("file")]

    # frames were already read by the AI as evidence; never embed them in the notebook
    for sec in content.get("sections") or []:
        sec["blocks"] = [b for b in (sec.get("blocks") or []) if b.get("type") != "snapshot"]
    content.pop("snapshots", None)
    content.pop("image_queries", None)

    # ---- illustrations (optional, settings.include_images)
    owners = content.get("sections") or []
    img_assets, extra_blocks = attach_images(owners, content.get("image_queries") or [], settings, ctx, note_dir)
    assets.update(img_assets)
    sections = []
    for sec in owners:
        sec["blocks"] = [b for b in (sec.get("blocks") or []) if b.get("type") != "image" or ("img:" + str(b.get("query") or "")) in assets]
        if sec["blocks"]:
            sections.append(sec)
    if extra_blocks:
        sections.append({"title": "Picture this — visual glossary", "blocks": extra_blocks})
    content["sections"] = sections
    stats = {"frames_used": 0, "images_used": len(img_assets),
             "frames_available": len(frames), "images_available": len(img_assets)}
    return content, assets, stats


def attach_merge_media(content, settings, ctx, out_dir):
    owners = content.get("chapters") or []
    assets, extra = attach_images(owners, content.get("image_queries") or [], settings, ctx, out_dir)
    chapters = [ch for ch in owners if ch.get("blocks")]
    if extra:
        chapters.append({"title": "Picture this — visual glossary", "blocks": extra, "lecture_titles": []})
    content["chapters"] = chapters
    return content, assets
