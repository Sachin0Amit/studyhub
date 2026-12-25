#!/usr/bin/env python3
"""Build a small DEMO library.sqlite for StudyHub — for trying the app UI
without the real PW/Unacademy Excel sources (or before the big build finishes).

The demo lectures use public, always-available sources and cover EVERY lecture
type the app supports end-to-end (play + download + online AI notes):
  - HLS     → Mux public test HLS stream (plays in-browser via HLS.js)
  - WebM    → Google sample videos (native <video> playback)
  - MP4     → direct .mp4 files (native playback, with/without CORS)
  - YouTube → famous public educational videos (embedded player)
  - Audio   → NASA podcast + spoken-word audio files (audio-only player stage)
  - PDF     → arXiv paper pack (in-app PDF reader, AI notes from the text layer)
  - Text    → classic books from GITenberg (in-app reading room)
Real course/teacher names follow the same shape as the real library.

Usage:  python3 demo_data.py [path/to/library.sqlite]
"""
import os
import sqlite3
import sys
import time

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "library.sqlite")

SCHEMA = """
CREATE TABLE lectures(
  id INTEGER PRIMARY KEY,
  platform TEXT NOT NULL,
  goal TEXT, teacher TEXT, subject TEXT,
  course TEXT, course_uid TEXT,
  title TEXT, date TEXT, duration_sec REAL,
  link_type TEXT,
  play_url TEXT,
  extra_url TEXT,
  media_id TEXT,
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

W1 = "https://interactive-examples.mdn.mozilla.net/media/cc0-videos/friday.mp4"  # CORS-enabled direct file
W2 = "https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4"
W3 = "https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.webm"
SINTEL = "https://media.w3.org/2010/05/sintel/trailer.mp4"      # direct MP4 (no CORS — native playback still works)
# Real public NASA podcast episodes ("Houston We Have a Podcast") — English speech,
# range-request friendly, served directly by images-assets.nasa.gov.
REAL_AUDIO = [
    (2852, "Artemis II — The Orion Spacecraft (NASA Podcast)", "https://images-assets.nasa.gov/audio/Ep398_Artemis_II_The_Orion_Spacecraft/Ep398_Artemis_II_The_Orion_Spacecraft~128k.mp3"),
    (1638, "Beyond The Spark — The Oxygen Team (NASA Podcast)", "https://images-assets.nasa.gov/audio/Ep447_Beyond_The_Spark/Ep447_Beyond_The_Spark~128k.mp3"),
    (3936, "Ascension — Looking Back at Space Shuttle", "https://images-assets.nasa.gov/audio/Ep418_Ascension_Looking_Back_at_Space_Shuttle/Ep418_Ascension_Looking_Back_at_Space_Shuttle~128k.mp3"),
    (3212, "Cosmic Perspectives — Astronauts on View", "https://images-assets.nasa.gov/audio/Ep437_Cosmic_Perspectives/Ep437_Cosmic_Perspectives~128k.mp3"),
    (2929, "ISS Results — Materials Science in Orbit", "https://images-assets.nasa.gov/audio/Ep430_ISS_Results_Materials_Science/Ep430_ISS_Results_Materials_Science~128k.mp3"),
    (3291, "Commercial Lunar Spacesuits — Returning to the Moon", "https://images-assets.nasa.gov/audio/Ep379_Commercial_Lunar_Spacesuits/Ep379_Commercial_Lunar_Spacesuits~128k.mp3"),
]
ARXIV = "https://arxiv.org/pdf/"
GT = "https://raw.githubusercontent.com/GITenberg/"

# REAL Apna College lectures (public Wistia HLS — speech, playable, CORS-friendly),
# from the same public catalogue build_db.py uses: apnacollege.pages.dev (batch cpp-dsa).
REAL_APNA = [
    (755, "Data Types in C++", "https://embed-ssl.wistia.com/deliveries/46e9063d295b0d89f614b8bcc06cd81d42618b34.m3u8"),
    (1039, "for Loop (in Detail)", "https://embed-ssl.wistia.com/deliveries/1a5bad4d3116b6c06c498d825452ed301be273af.m3u8"),
    (239, "while Loop", "https://embed-ssl.wistia.com/deliveries/770fcd0e3cd0070c58f4f04597166138a4c229e8.m3u8"),
    (256, "do while Loop", "https://embed-ssl.wistia.com/deliveries/8a4498b08adb3175d95f06f4659c1f2ada8dd145.m3u8"),
    (777, "Nested Loops", "https://embed-ssl.wistia.com/deliveries/5f517e42ade95304dc577b19e8eb98283d84c14c.m3u8"),
    (638, "Nested Loops (Dry Run)", "https://embed-ssl.wistia.com/deliveries/188838172f7b48c710b0b8bce09be5eb28823259.m3u8"),
    (543, "What are Functions?", "https://embed-ssl.wistia.com/deliveries/9afb28e4d5375c765d9f0c5b947b631f75986a35.m3u8"),
    (534, "What are Pointers?", "https://embed-ssl.wistia.com/deliveries/976d12f6f22697ae09e6d3f1bbd18d0f12c59a1f.m3u8"),
    (184, "Null Pointers", "https://embed-ssl.wistia.com/deliveries/0acb82e8905929fb3bdec71774c38c38e5ca1616.m3u8"),
    (768, "Arrays are passed by Reference", "https://embed-ssl.wistia.com/deliveries/5c0088be8caab449ce5abcd0c52cfb423ab91e94.m3u8"),
    (610, "Introduction to 2D Arrays", "https://embed-ssl.wistia.com/deliveries/ce42ed0267f6e13f4eb58be619c1e23958d5f2c2.m3u8"),
    (224, "2D Arrays in Memory", "https://embed-ssl.wistia.com/deliveries/81d5f3e9de4a6399642c76c8700f2289d763cb9d.m3u8"),
    (394, "C++ Strings", "https://embed-ssl.wistia.com/deliveries/c40f14c8e0edfcd9ae178e578557a4bf86deff01.m3u8"),
    (424, "String Member Functions", "https://embed-ssl.wistia.com/deliveries/82a1409b0f07828aadca70b35edbcfaa063fb93c.m3u8"),
    (817, "Classes & Objects", "https://embed-ssl.wistia.com/deliveries/9cb5c513fdc510ca78251b17d2c25d9e853b4315.m3u8"),
    (404, "What is Recursion?", "https://embed-ssl.wistia.com/deliveries/8c591aecfee92d276bf7c9d7a3f8aad6f626670e.m3u8"),
]
REAL_PW = [
    (194, "for each Loop", "https://embed-ssl.wistia.com/deliveries/6f2f75e2e930b9bf88bb8c9dada4f4f1946e3b9c.m3u8"),
    (394, "Matrix Pointers", "https://embed-ssl.wistia.com/deliveries/60121e75c5443a22f4be3b4d49f6a25235316a5c.m3u8"),
    (598, "Matrix Pointers in Functions", "https://embed-ssl.wistia.com/deliveries/48d4429a8d48ccf407593e295fe29f411088a4e4.m3u8"),
    (388, "cstring Functions", "https://embed-ssl.wistia.com/deliveries/376bf4a92bfd65f0eacb9994be9455ebaba33e7c.m3u8"),
    (399, "OOPs Intro (for Strings)", "https://embed-ssl.wistia.com/deliveries/50d68a2104c43d997e928b86b50ab7f9526d20fd.m3u8"),
    (291, "Virtual Functions", "https://embed-ssl.wistia.com/deliveries/0f70eaeacbee21fc9cc7ca9f591bce43b6cbd39e.m3u8"),
    (295, "Friend Functions & Class", "https://embed-ssl.wistia.com/deliveries/fd4c30a07306dede4afa957deee6dcdef006ad95.m3u8"),
    (921, "Dive Deep into Recursion", "https://embed-ssl.wistia.com/deliveries/ae45c024f2304660252d5068655e47effade4507.m3u8"),
    (405, "Recursion in Memory", "https://embed-ssl.wistia.com/deliveries/d5ecde73b5259f1e977a30f6f63b9f08a0302c58.m3u8"),
    (708, "Binary Search", "https://embed-ssl.wistia.com/deliveries/e35f2e7d15e6b3819d28e31c551bfc7a20fa55a3.m3u8"),
    (189, "Binary Search Code", "https://embed-ssl.wistia.com/deliveries/f41809619f4f6240f319f2eb6bf97ba6969a619a.m3u8"),
    (481, "Binary Search (Time Complexity)", "https://embed-ssl.wistia.com/deliveries/6c34ed9e0957df9b672905488b49a4fac24e336e.m3u8"),
    (866, "Print Subarrays", "https://embed-ssl.wistia.com/deliveries/53344cfbc8bb1514594b0f5092bf2a30c3fbb948.m3u8"),
    (849, "2D Dynamic Arrays", "https://embed-ssl.wistia.com/deliveries/49240d973433f948fa1b0b551450b4d16063d853.m3u8"),
]

COURSES = [
    # (platform, goal, teacher, subject, course, uid, link_type, url_fn, extra_url, n_lecs, base_date, titles)
    # NOTE: both HLS courses use REAL Apna College public Wistia lectures (real speech,
    # real durations) so streaming playback AND online AI notes work out of the box.
    ("pw", "PW Skills — Coding", "Arjun Goyal", "Computer Science",
     "Lakshya DSA 2025 — C++ Foundations", "lakshya-dsa-2025-cpp", "HLS",
     lambda i: REAL_PW[i][2], None, len(REAL_PW), "2025-03-18",
     [t for _, t, _ in REAL_PW], [d for d, _, _ in REAL_PW]),
    ("pw", "JEE Main + Advanced", "Amit Mahajan", "Chemistry",
     " Lakshya JEE 2024 — Physical Chemistry", "lakshya-jee-2024-chem", "YouTube",
     lambda i: "aircAruvnKk", None, 8, "2024-04-05",
     ["Mole Concept & Stoichiometry", "Atomic Structure — Bohr Model & Orbitals",
      "Gaseous State: Ideal Gas Equation", "Thermodynamics — First Law", "Chemical & Ionic Equilibrium",
      "Electrochemistry — Nernst Equation", "Chemical Kinetics — Rate Laws", "Solutions & Colligative Properties"]),
    ("pw", "Class 10 — Foundation", "Shivani Sharma", "Mathematics",
     "Prahaar 2025 — Class 10 Maths", "prahaar-2025-maths", "YouTube",
     lambda i: ["WUvTyaaNkzM", "fNk_zzaMoSs", "HEfHFsfGXjs", "kYB8IZa5AuE", "spUNpyF58BY", "HEfHFsfGXjs", "WUvTyaaNkzM", "fNk_zzaMoSs"][i], None, 8, "2025-01-10",
     ["Real Numbers — Euclid's Lemma", "Polynomials: Zeroes & Coefficients", "Pair of Linear Equations",
      "Quadratic Equations & Discriminant", "Arithmetic Progressions", "Triangles — Similarity",
      "Trigonometry: Ratios & Identities", "Coordinate Geometry — Distance & Section"]),
    ("una", "UPSC CSE — GS", "Dr. Ravi Puri", "Polity & Governance",
     "Indian Polity — Complete GS Paper II", "upsc-polity-gs2", "WebM", W1, "https://www.orimi.com/pdf-test.pdf", 12, "2024-06-01",
     ["Constitution: Historical Background", "Making of the Constitution & Preamble", "Union & Its Territory — Article 1-4",
      "Fundamental Rights — Part III", "DPSP & Fundamental Duties", "Parliament: Structure & Functions",
      "The Judiciary & Judicial Review", "Federalism & Centre-State Relations", "Emergency Provisions",
      "Local Governance — 73rd & 74th Amendments", "Election Commission & RPA", "Constitutional & Statutory Bodies"]),
    ("una", "NEET", "Seep Pahuja", "Biology",
     "NEET 2025 — Human Physiology", "neet-2025-physiology", "WebM", W2, None, 10, "2024-07-15",
     ["Digestion & Absorption — Alimentary Canal", "Breathing & Exchange of Gases", "Body Fluids & Circulation",
      "Excretory Products & Elimination", "Locomotion & Movement — Muscles", "Neural Control — Nervous System",
      "Chemical Coordination — Endocrine Glands", "Human Reproduction — Gametogenesis",
      "Reproductive Health & Diseases", "Principles of Inheritance"]),
    ("apna", "DSA", "Shradha Khapra", "C++",
     "Alpha Plus — DSA in C++", "alpha-plus-5-cpp", "HLS",
     lambda i: REAL_APNA[i][2], None, len(REAL_APNA), "2024-01-05",
     [t for _, t, _ in REAL_APNA], [d for d, _, _ in REAL_APNA]),
    ("apna", "Web Development", "Shradha Khapra", "Web Development",
     "Delta 4.0 — Full Stack Web Dev", "delta-4", "WebM", W1, None, 10, "2024-02-12",
     ["HTML — Structure of the Web", "HTML — Forms, Tables & Semantics", "CSS — Selectors & The Cascade",
      "CSS — Flexbox in Depth", "CSS — Grid & Responsive Design", "JavaScript — Let, Const & Functions",
      "JavaScript — DOM Manipulation", "Async JS — Callbacks, Promises, Await", "Node.js & Express Basics",
      "Databases & MongoDB CRUD"]),
    ("apna", "AI / Machine Learning", "Aman Dhattarwal", "AI / Machine Learning",
     "Prime AI — Machine Learning", "prime-ai", "WebM", W3, None, 8, "2024-08-01",
     ["Python for AI — Crash Start", "NumPy — Arrays & Vectorised Ops", "Pandas — DataFrames in Practice",
      "Data Visualisation — Matplotlib", "Linear Regression from Scratch", "Logistic Regression & Classification",
      "Decision Trees & Random Forests", "Intro to Neural Networks"]),
    ("una", "Class 11 — JEE Foundation", "Vipin Sharma", "Physics",
     "Class 11 Physics — Kinematics & Laws", "una-c11-kinematics", "WebM", W2, None, 6, "2024-05-20",
     ["Physical World & Units", "Motion in a Plane — Vectors", "Projectile Motion", "Laws of Motion — Inertia & Momentum",
      "Work Energy Theorem", "Circular Dynamics Problems"]),
    # ---- every lecture type: MP4, Audio, PDF, Text (besides HLS/WebM/YouTube above) ----
    ("pw", "Class 9 — Foundation", "Ravi Menon", "Science",
     "Physics First — MP4 Masterclass", "class9-physics-mp4", "MP4",
     lambda i: [W1, W2, SINTEL][i % 3], None, 8, "2025-02-03",
     ["Units, Measurement & Errors in Practice", "Describing Motion — Speed vs Velocity",
      "Graphs of Motion & Their Slopes", "Force, Net Force & Equilibrium",
      "Newton's Laws in Everyday Life", "Pressure, Thrust & Buoyancy",
      "Work, Energy & Simple Machines", "Sound — How It Travels"],
     [1440, 1620, 1860, 1980, 2160, 2340, 2520, 2760]),
    ("una", "GK & Current Affairs — Space", "Anita Rao", "Current Affairs",
     "Cosmos Briefings — Audio Edition", "cosmos-briefings-audio", "Audio",
     lambda i: REAL_AUDIO[i][2], None, len(REAL_AUDIO), "2025-01-20",
     [t for _, t, _ in REAL_AUDIO], [d for d, _, _ in REAL_AUDIO]),
    ("apna", "AI / Machine Learning", "Rahul Verma", "AI / Machine Learning",
     "Paper Reading Pack — ML Classics", "ml-paper-pack", "PDF",
     lambda i: [ARXIV + "1301.3781", ARXIV + "1512.03385", ARXIV + "1706.03762",
               ARXIV + "1810.04805", ARXIV + "1506.02640"][i], None, 5, "2024-11-02",
     ["word2vec — Vector Representations of Words", "ResNet — Deep Residual Learning for Image Recognition",
      "Attention Is All You Need — The Transformer", "BERT — Pre-training of Deep Bidirectional Transformers",
      "You Only Look Once — Real-Time Object Detection"],
     [720, 720, 900, 960, 600]),
    ("una", "Reading Room — Classics", "Dr. Kavita Iyer", "Literature & Philosophy",
     "Great Books Reading Room", "great-books-reading", "Text",
     lambda i: [GT + "The-Art-of-War_132/master/132.txt", GT + "Meditations_2680/master/2680.txt",
               GT + "Frankenstein_84/master/84.txt", GT + "Pride-and-Prejudice_1342/master/1342.txt",
               GT + "A-Tale-of-Two-Cities_98/master/98.txt"][i], None, 5, "2024-09-14",
     ["The Art of War — Sun Tzu (Complete)", "Meditations — Marcus Aurelius",
      "Frankenstein — Mary Shelley", "Pride and Prejudice — Jane Austen",
      "A Tale of Two Cities — Charles Dickens"],
     [15600, 20460, 21240, 33960, 37860]),
]


def build():
    if os.path.exists(OUT):
        os.remove(OUT)
    con = sqlite3.connect(OUT)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    cur = con.cursor()
    n = 0
    for (plat, goal, teacher, subj, course, uid, lt, urlfn, extra, count, base_date, titles, *rest) in COURSES:
        durs = rest[0] if rest else None
        t0 = time.strptime(base_date, "%Y-%m-%d")
        for i, title in enumerate(titles):
            d = time.strftime("%Y-%m-%d", time.localtime(time.mktime(t0) + i * 86400 * 2))
            url = urlfn(i) if callable(urlfn) else urlfn
            media_id = url if lt == "YouTube" else f"demo-{uid}-{i}"
            dur = int(durs[i]) if durs else [1860, 2400, 3120, 2760, 3600, 2100, 3300, 2940][(i * 3) % 8]
            cur.execute(
                "INSERT INTO lectures(platform,goal,teacher,subject,course,course_uid,title,date,duration_sec,link_type,play_url,extra_url,media_id,size_mb)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (plat, goal, teacher, subj, course, uid, f"Lecture {i + 1} — {title}", d, dur, lt,
                 url, extra if i % 3 == 0 else None,
                 media_id, round(dur * 0.0062, 1)))
            n += 1
    con.commit()
    con.execute("CREATE VIRTUAL TABLE fts USING fts5(title, course, teacher, subject, goal)")
    con.execute("INSERT INTO fts(rowid,title,course,teacher,subject,goal) SELECT id,title,course,teacher,subject,goal FROM lectures")
    con.execute("INSERT INTO fts(fts) VALUES('optimize')")
    con.commit()
    for row in con.execute("SELECT platform,COUNT(*),ROUND(SUM(duration_sec)/3600,1) FROM lectures GROUP BY platform"):
        print("  demo:", row)
    con.close()
    print(f"Demo library written: {OUT} ({n} lectures, {os.path.getsize(OUT) / 1024:.0f} KB)")
    print("Run:  python3 server.py   →  http://localhost:8899/")


if __name__ == "__main__":
    build()
