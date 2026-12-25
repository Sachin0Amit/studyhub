# 🎓 StudyHub — PW + Unacademy + Apna College Lecture Library

One website for three platforms, course-wise, with an advanced player and
**online AI notes for every lecture type — no video is ever downloaded.**

| Source | Lectures | Courses | Hours |
|---|---|---|---|
| `PW-Latest-Completed-Lectures.xlsx` | 2,116,567 playable | 6,895 batches w/ playable lectures (6,940 catalogued) | ~2.76M |
| `Unacademy-Latest-Completed-Lectures.xlsx` | 146,862 playable | 10,507 courses w/ playable lectures (17,349 catalogued) | ~198k |
| Apna College (extracted from AkkiStudyX's public Apna source) | 26,229 playable | 44 batches | ~5.5k |

Total **2,289,658 lectures** unified into one searchable library
(Goal → Teacher → Subject → Course → Lecture; Apna College groups batches
under **DSA**, **Web Development** and **AI / Machine Learning** tracks).

## 📼 Every lecture type works — end to end

| Type | Plays as | Download | AI Notes (online evidence) |
|---|---|---|---|
| **HLS** (`.m3u8` — PW via local helper, Apna/Wistia direct) | HLS.js with quality selector | ffmpeg remux → `.mp4` | audio-only stream capture + frames grabbed straight from the stream |
| **MP4** (direct file) | native player | direct copy | same online path as HLS (audio-only + URL frames) |
| **WebM** (direct file) | native player (+ synced whiteboard on Unacademy) | direct copy | same online path as HLS |
| **YouTube** | embedded player bridged into the custom transport | yt-dlp → `.mp4` ≤1080p | yt-dlp **bestaudio only** (no video) |
| **Audio** (`.mp3`/`.m4a`/`.ogg`/`.wav`) | audio stage with animated equaliser + full transport | original file | the audio file IS the evidence — nothing else is fetched |
| **PDF** (document lecture) | in-app PDF reader (proxied + cached) | the PDF itself | text layer (pdftotext) + rendered pages (pdftoppm) — no video, no OCR needed |
| **Text** (`.txt`/`.md`/html article) | in-app reading room with reading progress | the file itself | the text is the evidence — chunked into a page-timed transcript |

Document lectures (PDF/Text) track reading progress like watch progress,
support notes without timestamps, and a **Mark completed** button feeds the
same auto-notes flow as finishing a video.

## ▶ Run it

```bash
cd ~/StudyHub
./start.sh          # foreground (Ctrl+C stops) — auto-starts the PW helper on :8765
# or: ./start.sh --bg   (background + opens browser)
```

Then open **http://localhost:8899/**

No Excel sources yet? Try the app with a demo library (116 lectures covering
**every type** — real Apna College HLS lectures, direct MP4/WebM files, YouTube,
real NASA podcast audio, arXiv paper PDFs and classic-book text lectures — all
public and playable):

```bash
python3 demo_data.py     # builds library.sqlite with demo content (all 7 lecture types)
python3 server.py
```

`start.sh` also starts your existing `~/Downloads/PW-Player/server.py` on
`:8765` if it isn't running — that's what serves the PW CloudFront HLS streams
(guest-token minting + playlist rewrite). Unacademy `.webm` and PW YouTube
lectures don't need it, but PW HLS playback/downloads do.

Rebuilding the library (after replacing either Excel / PW build DB):

```bash
cd ~/StudyHub && python3 build_db.py    # PW from ~/.cache/pw_excel/build.sqlite
                                        # (source of the PW Excel; counts verified),
                                        # Unacademy parsed directly from the .xlsx,
                                        # Apna College refreshed live from AkkiStudyX's source
```

### Apna College extraction

AkkiStudyX's Apna College section (`https://skillhub.akkistudyx.in/app`) reads a
public, CORS-enabled JSON catalogue:

- `https://apnacollege.pages.dev/data/batches.json` — all **44 batches**
- `https://apnacollege.pages.dev/data/batch/<batch-id>.json` — lectures + extras
- `https://fast.wistia.com/embed/medias/<sourceId>.json` — durations / sizes

`fetch_apna.py` downloads and caches all of it under `~/.cache/apna/`
(`batches.json`, `batch/<id>.json`, `meta.json`), and falls back to that cache
when offline. Every Apna lecture is a public Wistia HLS stream
(`https://embed-ssl.wistia.com/deliveries/<hash>.m3u8`) — no login, no local
helper, and CORS-friendly so HLS.js plays it straight in the browser.
Refresh standalone with `python3 fetch_apna.py`; `build_db.py` calls it
automatically. (Upstream Apna notes are token-locked LearnWorlds files, so they
are not included.)

## 🧠 Study Suite v2.2 — turn notes into recall

Every AI notebook now feeds a spaced-repetition study system — **offline-first,
zero AI keys required**:

- **Flashcard decks** — one click builds cards from each notebook's key terms,
  formulas, exam questions and section summaries. 3D flip cards, Again / Hard /
  Good / Easy grading with an SM-2-lite schedule (ease, interval, lapses),
  keyboard-first (space = flip, 1–4 = grade, s = skip). Decks, due counts and a
  day streak live on `#/study`.
- **Practice quizzes** — MCQs with smart distractors sampled from the same
  notebook, instant right/wrong feedback with the notebook line that explains
  it, score history, plus written self-check questions with model answers.
- **Ask the notebook** — a tutor panel per note: passages are retrieved from the
  notebook (TF·IDF-style scoring) and cited; if an AI provider is connected it
  phrases the final answer, otherwise the local retrieval answer is shown.
  Every Q&A is kept as history.
- **Notes editor** — fix titles, one-liners and section text with revision
  history and one-click restore. Edits flow into the structured view,
  flashcards and the tutor (the handwritten PDF keeps its original render).
- **Anki export** — every card downloadable as a deck-scoped CSV from
  `#/study` → *Export Anki CSV*.

The suite ships its own tables in `ai_notes.sqlite` (`study_cards`,
`study_reviews`, `study_quiz`, `study_qa`, `note_revisions`) and works with no
provider configured at all.

## ✨ Features

- **Dark Studio UI + Light theme** — glass sidebar + topbar, generative course posters, responsive player controls, modals and toasts. Press `?` for shortcuts, `/` to jump to global search, `Ctrl+K` for the command palette.
- **Command palette** (`Ctrl+K`) — jump anywhere, live lecture search as you type, quick actions, recent searches
- **Light / dark theme** — one-click toggle (topbar button or `Ctrl+J`), system-preference aware, no flash on load
- **PWA** — installable app; service worker caches the shell for offline use (API stays live)
- **Study insights** — study streak, minutes this week, lectures completed and a 7-day activity chart on Home (tracked locally while you watch)
- **Home** — live stats, PW / Unacademy / Apna College cards, goal grids (platform tabs + show-all), Continue Watching, Favourites
- **Browse Courses** — cascading filters: platform → goal → teacher → subject, text search, sort, pagination (17,446 courses/batches with playable lectures)
- **Course page** — numbered lecture list in course order, search within course, sort by date/title/duration, Load-more
- **Full-text search** — FTS5 over title/course/teacher/subject/goal across all 2.29M lectures (prefix matching)
- **Server** — gzip for JSON/text assets (~80% smaller), ETag/304 revalidation, security headers, versioned asset URLs
- **Advanced player**
  - PW HLS via HLS.js: adaptive quality selector (Auto/240p–720p), buffered bar, hover time tooltip
  - Apna College HLS via HLS.js: Wistia streams play directly (no helper), same transport, resume, notes, A–B loop and speed controls
  - Unacademy `.webm`: native seekable playback **+ synced whiteboard replay** — slides, pen/highlighter strokes, shapes, eraser, laser pointer and live polls replay in sync with the video, with the teacher cam as a draggable PiP (`Slides`), side column (`Split`) or full video (`Cam`). Pick a slide from the **Slides** tab timeline or with `PageUp`/`PageDown`; lectures without whiteboard data fall back to video + Slides PDF (proxied/cached — upstream resets full GETs)
  - PW YouTube: embedded player bridged into the same custom transport (play, seek, speed, volume)
  - Custom controls: ±10s double-click zones, seek slider, volume, speed 0.25×–3×, **A–B loop**, screenshot, PiP, theatre, fullscreen, **autoplay-next**, resume-position everywhere
  - Full keyboard map — press `?` in the player
- **Notes & bookmarks** — timestamped, jump-to-time, export to Markdown (`N` key)
- **Favourites** — lectures ☆ and whole courses ★ (persisted locally)
- **Continue Watching / History** — per-lecture progress bars, completed ticks, resume
- **Downloads** — server-side jobs (max 2 concurrent) with live progress/cancel:
  HLS → `.mp4` (ffmpeg remux), YouTube → `.mp4` ≤1080p (yt-dlp), MP4/WebM →
  direct copy, audio lectures → the original file, PDF & text lectures → the
  document itself; saved to `~/StudyHub/downloads/`, downloadable from the Downloads page

- **AI Notes** (`#/notes`) — **created fully ONLINE: the lecture video is never downloaded.**
  Works for **every lecture type**: video (HLS/MP4/WebM/YouTube), audio-only
  lectures, PDF documents and text lectures. In the default *online streaming*
  evidence mode, ffmpeg reads the lecture stream and captures **only the voice
  track** (opus, ~10 MB per hour — a 1-hour lecture's evidence is ~2 MB instead
  of hundreds of MB), and sample frames are grabbed **one-by-one straight from
  the stream** (only the segments around each timestamp are fetched). Audio
  lectures are already audio — only the file itself is read. PDF lectures give
  the AI the extracted text layer plus rendered pages; text lectures give the
  text. If a stream can't be read incrementally, the pipeline falls back to a
  full download automatically. Prefer the old behaviour? AI Settings →
  Evidence source → *Full download*. Every completed lecture still becomes a
  handwritten notebook on **white grid paper, written in black, blue and red pen**
  (black = body, blue = headings/structure, red = emphasis, marks, checkboxes).
  Headings are plain blue pen — no highlighter bar, no underline, no divider rule.
  The only label on the page is a small `Lecture N` in the top-right corner — no
  batch name, course name, teacher name, channel name or AI name anywhere in the
  notebook. Notebooks generated online carry a “created online — no video
  download” chip in the viewer.
  - **Charts & diagrams** — the AI can emit `chart` blocks (bar / line / pie, with labels, values and a unit) and `diagram` blocks (flow / cycle / tree / compare). Both are drawn as hand-drawn SVG in the notebook's pen colours — no external image needed.
  - **Illustrations** — `image` blocks are allowed again (max 3). Each one is drawn by AI first when a connected provider has an image endpoint (Z.AI `glm-image`, OpenAI `gpt-image-1`); otherwise it falls back to a web image that passes a watermark check (stock-site names in the metadata, OCR of the pixels, and a flat watermark-bar heuristic are all rejected).
  - **The panel** — four AI roles (Analyst → Writer → Reviewer → Editor) run on your configured providers; with two providers connected they cross-check each other. Configure in **AI Settings** (`#/ai-settings`): pick a provider per role, connect Codex/OpenCode or paste an API key, set language, **evidence source (online streaming / full download)**, Whisper model, frame/illustration caps. Providers include OpenAI, Anthropic, Google Gemini, **Z.AI (GLM)** (paste a z.ai API key, base URL `https://api.z.ai/api/paas/v4`, model `glm-5.4`; GLM Coding Plan keys use `https://api.z.ai/api/coding/paas/v4`), OpenRouter, DeepSeek, Groq, Mistral, xAI, Ollama, any custom OpenAI-compatible endpoint — plus two CLI providers that need **no API key**: ChatGPT **Codex CLI** and the **Z.AI CLI** (`z-ai` on your PATH — chat + vision).
  - **What it reads** — the lecture audio (Whisper transcript — streamed from the network, never a video file), sampled video frames (grabbed straight from the stream + OCR + vision), the PDF text layer / rendered pages for document lectures, and your own timestamped notes from the player. Frames are **evidence only**: the AI studies them so the notes know what was taught, but no screenshot/frame is ever printed in the notebook — that content is written out as text, tables and diagrams instead. If frames can't be streamed for a lecture, notes continue from audio and say so in the job steps. Whisper is hardened too: if the local PyAV build is incompatible it decodes with plain ffmpeg, and sparse speech (quiet voices over music) triggers a second pass without the voice filter.
  - **Depth** — prompts ask for 6–12 sections, 3–6 blocks each, 8–14 key terms, 6–10 checklist items and 4–6 exam questions; the reviewer rejects drafts that skim the topic
  - **The notebook** — a real handwritten-style PDF (ruled paper, ink, diagrams, callouts, tables, key terms, revision checklist, exam questions) rendered in headless Chromium, plus a preview image. Download or open the PDF from the viewer
  - **Library** — filter by platform / goal / teacher / subject / course, group by any of those, search, and **merge** two or more notebooks into one continuous revision notebook with chapters in lecture order
  - **In the player** — an **AI Notes** tab shows this lecture's notebook (or a Generate button), and finishing a lecture auto-generates notes when `auto_generate` is on. A floating pill tracks running jobs from anywhere in the app
  - **Honest panel reporting** — if a role's provider fails (e.g. free tier exhausted), the notebook is still produced and the viewer says which role did not run and why
  - Backend: `ai_pipeline.py` (jobs, notes, merges), `ai_evidence.py` (stream → audio-only transcript + frames → OCR → illustrations — no video download by default), `ai_agents.py` (role prompts), `ai_render.py` (PDF), `ai_providers.py` (provider config), `ai_notes.sqlite` (jobs/notes/completions)

## 🗂 Layout

```
~/StudyHub/
  start.sh          launcher (PW helper :8765 + StudyHub :8899)
  server.py         stdlib backend: API + FTS search + download manager + slides + whiteboard proxy
                    + gzip / ETag caching + security headers
  demo_data.py      tiny demo library builder (92 lectures, public test streams) for trying the app
  build_db.py       Excel/build-DB + AkkiStudyX Apna source → library.sqlite importer
  fetch_apna.py     AkkiStudyX / Apna College live catalogue fetcher + cache (~/.cache/apna)
  library.sqlite    2.29M lectures + FTS5 index (~1.75 GB) — or the small demo build
  web/              SPA (index.html, app.css, app.js, ai.js, sw.js, manifest + icons) — no build step
  ai_*.py           AI Notes backend (pipeline, streaming evidence, agents, render, providers)
  ai_notes.sqlite   AI Notes jobs, notes, merges, completions
  ai_notes/         rendered notebooks (notebook.pdf, preview.png, assets)
  vendor/hls.min.js HLS.js (copied from PW-Player, works offline)
  downloads/        downloaded lectures
  cache/slides/     cached Unacademy slide PDFs
  cache/whiteboard/ cached Unacademy whiteboard replays (data.json compacted → gzip)
  cache/ai/         cached transcripts + streamed frames + OCR + illustrations
```

## 🔧 Troubleshooting

- **PW lecture won't play / red “PW player down” dot** — the `:8765` helper is
  down. Run `./start.sh` here (auto-starts it) or `~/Downloads/PW-Player/start.sh`.
- **Download fails for PW HLS** — same fix; ffmpeg needs the helper's playlist.
  Apna College HLS downloads don't use the helper — ffmpeg reads the Wistia stream directly.
- **Apna College catalogue changed upstream** — run `python3 fetch_apna.py` (or
  `python3 build_db.py` to rebuild) with internet access; cached data stays in
  `~/.cache/apna/` for offline rebuilds.
- **Port busy** — `python3 server.py --port 8900` (PW helper stays on 8765).
- **“library.sqlite missing”** — run `python3 build_db.py` first.
- Data is read-only from your sheets/DBs; favourites, notes, progress live in
  the browser's localStorage; downloads live in `~/StudyHub/downloads/`.
