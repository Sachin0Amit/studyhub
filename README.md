# 🎓 StudyHub — PW + Unacademy + Apna College Lecture Library

One website for three platforms, course-wise, with an advanced player:

| Source | Lectures | Courses | Hours |
|---|---|---|---|
| `PW-Latest-Completed-Lectures.xlsx` | 2,116,567 playable | 6,895 batches w/ playable lectures (6,940 catalogued) | ~2.76M |
| `Unacademy-Latest-Completed-Lectures.xlsx` | 146,862 playable | 10,507 courses w/ playable lectures (17,349 catalogued) | ~198k |
| Apna College (extracted from AkkiStudyX's public Apna source) | 26,229 playable | 44 batches | ~5.5k |

Total **2,289,658 lectures** unified into one searchable library
(Goal → Teacher → Subject → Course → Lecture; Apna College groups batches
under **DSA**, **Web Development** and **AI / Machine Learning** tracks).

## ▶ Run it

```bash
cd ~/StudyHub
./start.sh          # foreground (Ctrl+C stops) — auto-starts the PW helper on :8765
# or: ./start.sh --bg   (background + opens browser)
```

Then open **http://localhost:8899/**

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

## ✨ Features

- **Dark Studio UI** — glass sidebar + topbar, generative course posters, responsive player controls, modals and toasts. Press `?` for shortcuts, `/` to jump to global search.
- **Home** — live stats, PW / Unacademy / Apna College cards, goal grids (platform tabs + show-all), Continue Watching, Favourites
- **Browse Courses** — cascading filters: platform → goal → teacher → subject, text search, sort, pagination (17,446 courses/batches with playable lectures)
- **Course page** — numbered lecture list in course order, search within course, sort by date/title/duration, Load-more
- **Full-text search** — FTS5 over title/course/teacher/subject/goal across all 2.29M lectures (prefix matching)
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
  PW HLS → `.mp4` (ffmpeg remux), YouTube → `.mp4` ≤1080p (yt-dlp), Unacademy → original `.webm`, Apna College → `.mp4` (ffmpeg reads Wistia HLS directly);
  saved to `~/StudyHub/downloads/`, downloadable from the Downloads page

- **AI Notes** (`#/notes`) — every completed lecture becomes a handwritten notebook on **white grid paper, written in black, blue and red pen** (black = body, blue = headings/structure, red = emphasis, marks, checkboxes). Headings are plain blue pen — no highlighter bar, no underline, no divider rule. The only label on the page is a small `Lecture N` in the top-right corner — no batch name, course name, teacher name, channel name or AI name anywhere in the notebook.
  - **Charts & diagrams** — the AI can emit `chart` blocks (bar / line / pie, with labels, values and a unit) and `diagram` blocks (flow / cycle / tree / compare). Both are drawn as hand-drawn SVG in the notebook's pen colours — no external image needed.
  - **Illustrations** — `image` blocks are allowed again (max 3). Each one is drawn by AI first when a connected provider has an image endpoint (Z.AI `glm-image`, OpenAI `gpt-image-1`); otherwise it falls back to a web image that passes a watermark check (stock-site names in the metadata, OCR of the pixels, and a flat watermark-bar heuristic are all rejected).
  - **The panel** — four AI roles (Analyst → Writer → Reviewer → Editor) run on your configured providers; with two providers connected they cross-check each other. Configure in **AI Settings** (`#/ai-settings`): pick a provider per role, connect Codex/OpenCode or paste an API key, set language, Whisper model, frame/illustration caps. **Z.AI (GLM)** is included as a provider — paste a z.ai API key, base URL `https://api.z.ai/api/paas/v4`, model `glm-5.4` (or `glm-5.3-flash`); GLM Coding Plan keys use `https://api.z.ai/api/coding/paas/v4`
  - **What it reads** — the lecture audio (Whisper transcript), sampled video frames (OCR + vision), the slides, and your own timestamped notes from the player. Frames are **evidence only**: the AI studies them so the notes know what was taught, but no screenshot/frame is ever printed in the notebook — that content is written out as text, tables and diagrams instead
  - **Depth** — prompts ask for 6–12 sections, 3–6 blocks each, 8–14 key terms, 6–10 checklist items and 4–6 exam questions; the reviewer rejects drafts that skim the topic
  - **The notebook** — a real handwritten-style PDF (ruled paper, ink, diagrams, callouts, tables, key terms, revision checklist, exam questions) rendered in headless Chromium, plus a preview image. Download or open the PDF from the viewer
  - **Library** — filter by platform / goal / teacher / subject / course, group by any of those, search, and **merge** two or more notebooks into one continuous revision notebook with chapters in lecture order
  - **In the player** — an **AI Notes** tab shows this lecture's notebook (or a Generate button), and finishing a lecture auto-generates notes when `auto_generate` is on. A floating pill tracks running jobs from anywhere in the app
  - **Honest panel reporting** — if a role's provider fails (e.g. free tier exhausted), the notebook is still produced and the viewer says which role did not run and why
  - Backend: `ai_pipeline.py` (jobs, notes, merges), `ai_evidence.py` (video → transcript → frames → OCR → illustrations), `ai_agents.py` (role prompts), `ai_render.py` (PDF), `ai_providers.py` (provider config), `ai_notes.sqlite` (jobs/notes/completions)

## 🗂 Layout

```
~/StudyHub/
  start.sh          launcher (PW helper :8765 + StudyHub :8899)
  server.py         stdlib backend: API + FTS search + download manager + slides + whiteboard proxy
  build_db.py       Excel/build-DB + AkkiStudyX Apna source → library.sqlite importer
  fetch_apna.py     AkkiStudyX / Apna College live catalogue fetcher + cache (~/.cache/apna)
  library.sqlite    2.29M lectures + FTS5 index (~1.75 GB)
  web/              SPA (index.html, app.css, app.js, ai.js) — no build step
  ai_*.py           AI Notes backend (pipeline, evidence, agents, render, providers)
  ai_notes.sqlite   AI Notes jobs, notes, merges, completions
  ai_notes/         rendered notebooks (notebook.pdf, preview.png, assets)
  vendor/hls.min.js HLS.js (copied from PW-Player, works offline)
  downloads/        downloaded lectures
  cache/slides/     cached Unacademy slide PDFs
  cache/whiteboard/ cached Unacademy whiteboard replays (data.json compacted → gzip)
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
