# پیاده‌سازی «حافظهٔ پروژه + مسیریابی اسکیل» (Podcast Modules) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ساخت حافظهٔ ساختاری پایدار و ماشین‌خوان برای پروژه‌های پادکست (سپنج صوتی، بیستوری پلاس، سپنج تصویری) به‌همراه مسیریابی اسکیل‌ها، تا دستیار پیش از هر تحلیل، وضعیت را بخواند و فقط دانش لازم را load کند.

**Architecture:** سه لایهٔ مستقل: (۱) هر `SKILL.md` به یک «هسته + router» تبدیل می‌شود و جزئیات به `references/` منتقل می‌شود تا فقط بخش لازم خوانده شود؛ (۲) یک موتور مشترک `shared/scripts/project_state.py` فایل `docs/state/<episode>/state.json` را می‌سازد/می‌خواند و با `sha256` فایل پروژه تازگی را تشخیص می‌دهد؛ (۳) `project_diff.py` دو نسخهٔ سپنج/بیستوری با diff سطح-کلیپ `Music`/`Guests` و تشخیص شیفت سراسری تقویت می‌شود و state را به‌روزرسانی می‌کند.

**Tech Stack:** Python 3 stdlib فقط (بدون numpy/pytest)، JSON، PowerShell، SoundCraft `.scraft` (JSON).

**Spec:** `docs/superpowers/specs/2026-12-16-project-memory-and-skill-routing-design.md`

## Global Constraints

- فقط کتابخانهٔ استاندارد پایتون؛ هیچ وابستگی جدید (`requirements.txt` تغییر نمی‌کند).
- هیچ فایل خامی حذف/جابه‌جا/بازنویسی نمی‌شود؛ پاک‌سازی فقط داخل `<episode>/scratch/` با `raw_guard.safe_remove`.
- `state.json` و `STATE.md` فقط متادیتا هستند: بدون نمونهٔ صوتی، بدون متن کامل ترنسکریپت.
- نام پوشه‌ها/ماژول‌ها با حروف کوچک انگلیسی و بدون فاصله (`sepanj/podcast/`, `bistoori plus/`, `shared/`).
- هر فایل باید با `python -X utf8` اجرا شود و خروجی UTF-8 بدهد (`sys.stdout.reconfigure(encoding="utf-8")`).
- همهٔ مسیرهای مطلق/نسبی دارای فاصله باید quote شوند (`sepanj 6.scraft`).
- هیچ تغییری در هستهٔ OpenCode؛ هیچ commit روی `episodes/`، `*_local/`، `Backups/`، `scratch/`.

## Review Focus

1. `state.json` خراب/ناقص/با `schema_version` قدیمی → **نباید** باعث crash یا اعتماد کورکورانه شود؛ خروجی `missing`/`changed`.
2. `.scraft` نامعتبر یا اشتباهاً یک فایل `.json` دیگر داده شود → `project_diff.py` باید خطای خوانا بدهد، نه traceback.
3. اختلاف هم‌زمان «شیفت سراسری» + «ادیت تک‌کلیپ» → باید هر دو گزارش شوند و شیفت سراسری به‌عنوان هزاران micro-nudge تفسیر نشود.
4. حذف کامل لاین `Music` یا `Guests` توسط انسان → diff نباید `KeyError` بدهد.
5. اجرای مستقل یک ماژول بدون `shared/` در مسیر (کپی تنها `sepanj/podcast/`) → state غیرفعال شود ولی pipeline اصلی سالم بماند.

---

## Task 1: قانون مسیریابی سراسری در `AGENTS.md`

**Files:**
- Modify: `AGENTS.md`
- Modify: `README.md` (فقط یک خط ارجاع در بخش راهنما)

**Interfaces:**
- Consumes: —
- Produces: قاعدهٔ «مسیریابی اسکیل» و «state-first» که Task 8/9/10/11 به آن ارجاع می‌دهند.

- [ ] **Step 1: افزودن بخش «مسیریابی اسکیل» به `AGENTS.md`**

پس از بخش «۲. ماژول‌های فعال»، یک بخش جدید با این محتوا اضافه کن (تیتر `## ۳. مسیریابی اسکیل و حافظهٔ پروژه`؛ بخش‌های بعدی با شمارهٔ جدید):

```markdown
## ۳. مسیریابی اسکیل و حافظهٔ پروژه (State-First)
1. **قبل از هر کار، دسته‌بندی کن:** فقط entrypoint همان دسته در `.agents/skills/` را load کن؛ هرگز همهٔ اسکیل‌ها را یک‌جا نخوان.
2. **فقط بخش لازم:** entrypoint یک جدول «نوع کار → کدام فایل `references/`» دارد؛ حداکثر یک reference بخوان، مگر کار صریحاً چند دسته را درگیر کند.
3. **اول state، بعد تحلیل:** پیش از هر تحلیل ساختاری، `project_state.py check` را اجرا کن.
   - `fresh` → ساختار را از `state.json` بخوان و **هیچ ساختاری را از نو کشف/تحلیل نکن**.
   - `changed` → فقط `project_diff.py diff` بزن، تغییر انسان را ثبت کن، بعد ادامه بده.
   - `missing` → یک‌بار snapshot کامل مجاز است.
4. **حداکثر یک تحلیل کامل در هر تغییر:** تحلیل‌های سنگین (مثل `music_analyzer.py`) با هش فایل کش می‌شوند؛ اجرای دوباره فقط با `--force`.
5. **توقف پس از دو خطا:** دو خطای پیاپی در یک ابزار/CLI ⇒ توقف، گزارش و پرسش از کاربر؛ آزمون‌وخطای طولانی و مهندسی معکوس باینری ممنوع.
```

- [ ] **Step 2: ارجاع در `README.md`**

در بخش فهرست ماژول‌ها، یک خط اضافه کن که به `docs/superpowers/specs/2026-12-16-project-memory-and-skill-routing-design.md` و `shared/docs/project_state_protocol.md` ارجاع دهد.

- [ ] **Step 3: بررسی صحت لینک‌ها**

Run:
```powershell
python -X utf8 -c "import os,re,sys; b=r'D:\Editor_47-main'; s=open(os.path.join(b,'AGENTS.md'),encoding='utf-8').read(); bad=[m for m in re.findall(r'\]\(([^)]+)\)',s) if not os.path.exists(os.path.join(b,m)) and not m.startswith('http')]; print('BAD',bad); sys.exit(1 if bad else 0)"
```
Expected: `BAD []` و exit code `0`.

- [ ] **Step 4: Commit**

```bash
git add AGENTS.md README.md
git commit -m "docs: add skill routing and state-first rules to AGENTS.md"
```

---

## Task 2: موتور مشترک `shared/scripts/project_state.py`

**Files:**
- Create: `shared/scripts/project_state.py`

**Interfaces:**
- Consumes: —
- Produces:
  - `SCHEMA_VERSION: int = 1`
  - `file_sha256(path: str) -> str`
  - `repo_root() -> str`
  - `state_dir(module_dir: str, episode: str) -> str` → `<module_dir>/docs/state/<episode>`
  - `load_state(path: str) -> dict | None` (None برای فایل ناموجود/خراب/`schema_version` ناشناخته)
  - `save_state(path: str, data: dict) -> None` (atomic، UTF-8، `indent=2`)
  - `new_state(skill: str, episode: str) -> dict`
  - `check_state(state_path: str, project_path: str) -> dict` → `{"status": "missing"|"fresh"|"changed", "expected_sha256": str|None, "current_sha256": str|None}`
  - `render_markdown(state: dict) -> str`
  - `record_ai_change(state: dict, *, stage: str, tool: str, summary: str, sha256: str) -> dict`
  - `record_human_change(state: dict, diff: dict) -> dict`

- [ ] **Step 1: نوشتن selftest (قبل از پیاده‌سازی)**

در انتهای فایل جدید، تابع `_selftest() -> int` را با این assertها بنویس و `if "--selftest" in sys.argv: sys.exit(_selftest())` را در `main` بگذار:

```python
def _selftest() -> int:
    import tempfile, shutil
    tmp = tempfile.mkdtemp(prefix="pstate_selftest_")
    try:
        proj = os.path.join(tmp, "sepanj 6.scraft")
        with open(proj, "w", encoding="utf-8") as f:
            f.write('{"tracks": [], "sources": []}')
        st_dir = state_dir(tmp, "sepanj6")
        st_path = os.path.join(st_dir, "state.json")
        assert check_state(st_path, proj)["status"] == "missing"

        st = new_state("sepanj-podcast", "sepanj6")
        st["project"] = {"path": os.path.abspath(proj), "sha256": file_sha256(proj)}
        save_state(st_path, st)
        assert check_state(st_path, proj)["status"] == "fresh"

        with open(proj, "a", encoding="utf-8") as f:
            f.write(" ")
        assert check_state(st_path, proj)["status"] == "changed"

        st2 = record_ai_change(st, stage="s1", tool="apply_edits.py", summary="demo", sha256=file_sha256(proj))
        assert st2["last_ai_change"]["stage"] == "s1"
        st3 = record_human_change(st2, {"summary": {"global_human_cuts_count": 0},
                                       "human_global_shift": {"shift_s": -77.307}})
        assert st3["last_human_change"]["summary"]["shift_s"] == -77.307
        assert "sepanj6" in render_markdown(st3)

        with open(st_path, "w", encoding="utf-8") as f:
            f.write("{not json")
        assert load_state(st_path) is None
        assert check_state(st_path, proj)["status"] == "missing"

        save_state(st_path.replace("state.json", "old.json"),
                   {"schema_version": 99, "episode": "x"})
        assert load_state(st_path.replace("state.json", "old.json")) is None
        print("PROJECT_STATE SELFTEST: OK (9 checks)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
```

- [ ] **Step 2: اجرا و تایید شکست**

Run: `python -X utf8 shared/scripts/project_state.py --selftest`
Expected: FAIL با `NameError: name 'state_dir' is not defined` (یا `SyntaxError` تا وقتی توابع وجود ندارند).

- [ ] **Step 3: پیاده‌سازی توابع**

نکات الزامی پیاده‌سازی:
- `file_sha256`: خواندن chunkwise با `1 << 20`، بازگشت hex.
- `save_state`: نوشتن در `<path>.tmp` سپس `os.replace`؛ `os.makedirs(dirname, exist_ok=True)`.
- `load_state`: `try/except (OSError, json.JSONDecodeError, UnicodeDecodeError)` → `None`؛ و اگر `data.get("schema_version") != SCHEMA_VERSION` → `None`.
- `check_state`: اگر state `None` → `missing`؛ اگر `project` فایل وجود ندارد → `changed` با `current_sha256 = None`؛ مقایسهٔ `sha256` → `fresh`/`changed`.
- `new_state` skeleton مطابق schema بخش ۳.۶ طرح (کلیدها: `schema_version`, `skill`, `episode`, `generated_at`, `project`, `structure`, `last_ai_change`, `last_human_change`, `pending_review`, `analysis_cache`, `notes`).
- `render_markdown`: خروجی با تیتر `# وضعیت پروژه — <episode>`، خط `skill`، `project.sha256[:12]`، لیست `structure.tracks` (`name`, `clip_count`)، خلاصهٔ `last_ai_change`/`last_human_change`، و `pending_review`.
- CLI: `--check --module <dir> --episode <name> --project <path>` (چاپ `STATUS: <status>` در خط اول، exit code `0`)، `--markdown --module ... --episode ...` (نوشتن `STATE.md`)، `--selftest`.

- [ ] **Step 4: اجرا و تایید قبولی**

Run: `python -X utf8 shared/scripts/project_state.py --selftest`
Expected: `PROJECT_STATE SELFTEST: OK (9 checks)`

- [ ] **Step 5: Commit**

```bash
git add shared/scripts/project_state.py
git commit -m "feat(shared): add durable project state engine with freshness check"
```

---

## Task 3: سند پروتکل مشترک state

**Files:**
- Create: `shared/docs/project_state_protocol.md`
- Modify: `shared/README.md` (افزودن به جدول ابزارها + بخش طرح‌ها)

**Interfaces:**
- Consumes: API Task 2
- Produces: مرجع رسمی schema و رویهٔ `fresh/changed/missing` که همهٔ `references/state.md`ها به آن لینک می‌دهند.

- [ ] **Step 1: نوشتن سند**

بخش‌های اجباری:
1. محل فایل: `<module>/docs/state/<episode>/{state.json,STATE.md,analysis/}` + دلیل گیت‌ردیابی.
2. Schema کامل با یک نمونهٔ JSON (همان کلیدهای `new_state`).
3. رویهٔ سه‌حالته (`missing`/`fresh`/`changed`) و دقیقاً دستوری که در هر حالت اجرا می‌شود.
4. «چه چیزی در state می‌رود و چه چیزی نمی‌رود» (بدون صدا، بدون host clip کامل، `Music`/`Guests` سطح-کلیپ).
5. سیاست کهنگی: هرگز state کهنه بدون `diff` استفاده نشود؛ `schema_version` نامطابق = `missing`.
6. جدول مالکیت: کدام اسکریپت state را می‌نویسد (`project_diff.py snapshot/diff`, `build_plan.py`, `prepare_sepanj.py`, `render_sepanj.py`).

- [ ] **Step 2: به‌روزرسانی `shared/README.md`**

یک ردیف در جدول `shared/scripts/` برای `project_state.py` و یک ردیف در بخش «طرح‌های ثبت‌شده» که این سند را «پیاده‌سازی‌شده» اعلام کند (طرح `edit_learning_loop.md` دست‌نخورده بماند).

- [ ] **Step 3: بررسی لینک‌ها**

Run:
```powershell
python -X utf8 -c "import os,re,sys; p=r'D:\Editor_47-main\shared\docs\project_state_protocol.md'; b=r'D:\Editor_47-main'; s=open(p,encoding='utf-8').read(); bad=[m for m in re.findall(r'\]\(([^)]+)\)',s) if not m.startswith('http') and not os.path.exists(os.path.normpath(os.path.join(os.path.dirname(p),m)))]; print('BAD',bad); sys.exit(1 if bad else 0)"
```
Expected: `BAD []`

- [ ] **Step 4: Commit**

```bash
git add shared/docs/project_state_protocol.md shared/README.md
git commit -m "docs(shared): document project state protocol"
```

---

## Task 4: تقویت `project_diff.py` سپنج (diff سطح-کلیپ + شیفت سراسری + نوشتن state)

**Files:**
- Modify: `sepanj/podcast/scripts/project_diff.py`

**Interfaces:**
- Consumes: `project_state.py` از Task 2 (`check_state`, `load_state`, `save_state`, `state_dir`, `record_ai_change`, `record_human_change`, `render_markdown`)
- Produces:
  - `diff_insert_tracks(base_snap: dict, curr_snap: dict, min_move_s: float = 0.05) -> dict` → `{"Music": {"added": [...], "removed": [...], "changed": [...]}, "Guests": {...}}`
  - `detect_global_shift(base_snap: dict, curr_snap: dict, min_coverage: float = 0.5, min_shift_s: float = 0.5) -> dict | None` → `{"shift_samples": int, "shift_s": float, "matched_clips": int, "coverage": float}`
  - کلیدهای جدید در خروجی `compute_human_state`: `human_insert_changes`, `human_global_shift`, `human_source_changes`
  - `save_baseline(...)` حالا `docs/state/<episode>/state.json` و `STATE.md` را هم می‌نویسد
  - `--selftest` جدید در CLI

- [ ] **Step 1: تست شکست‌خورده (`--selftest`)**

تابع `_selftest() -> int` را اضافه کن که در `tempfile.mkdtemp()` یک session مصنوعی بسازد و assert کند:

```python
def _selftest() -> int:
    import tempfile, shutil
    tmp = tempfile.mkdtemp(prefix="pdiff_selftest_")
    def mk_session(shift=0, music_gain=-6.0, add_guest=False):
        t = lambda name, mono: {"id": len(name), "name": name, "kind": "audio",
                                "format": "mono" if mono else "stereo",
                                "active_playlist": 0, "mixer": {"volume_db": 0.0, "pan": 0.0, "muted": False, "slots": {}},
                                "playlists": [{"clips": []}]}
        sess = {"sources": [{"id": 1, "path": "Audio Files/song.wav"},
                            {"id": 2, "path": "Audio Files/guest.wav"},
                            {"id": 3, "path": "Audio Files/host.wav"}],
                "tracks": [t("host_a", True), t("Music", False), t("Guests", False)]}
        music = sess["tracks"][1]["playlists"][0]["clips"]
        music.append({"id": 10, "name": "song", "start": 1000 + shift, "length": 2000,
                      "content": {"Audio": {"source": 1, "offset": 0}},
                      "gain_db": music_gain, "fade_in": {"len": 100}, "fade_out": {"len": 200}})
        guests = sess["tracks"][2]["playlists"][0]["clips"]
        guests.append({"id": 20, "name": "g", "start": 5000 + shift, "length": 1000,
                       "content": {"Audio": {"source": 2, "offset": 0}}, "gain_db": 0.0})
        if add_guest:
            guests.append({"id": 21, "name": "g2", "start": 9000 + shift, "length": 500,
                           "content": {"Audio": {"source": 2, "offset": 1000}}, "gain_db": 0.0})
        hosts = sess["tracks"][0]["playlists"][0]["clips"]
        hosts.append({"id": 30, "name": "h", "start": 0, "length": 9000,
                      "content": {"Audio": {"source": 3, "offset": 0}}, "gain_db": 0.0})
        return sess
    try:
        base = extract_session_snapshot(mk_session(), ["host_a"], [])
        shifted = extract_session_snapshot(mk_session(shift=-4410, music_gain=-9.5, add_guest=True), ["host_a"], [])
        gs = detect_global_shift(base, shifted)
        assert gs and abs(gs["shift_s"] + 0.1) < 0.01, gs
        ch = diff_insert_tracks(base, shifted)
        assert ch["Music"]["changed"] and ch["Music"]["changed"][0]["fields"]["gain_db"] == [-6.0, -9.5]
        assert ch["Guests"]["added"]
        hs = compute_human_state(base, shifted)
        assert hs["human_global_shift"]["shift_s"] == -0.1
        assert "human_insert_changes" in hs and "human_source_changes" in hs
        broken = {"schema_version": 1, "tracks": {"Music": {"clip_count": 0, "clips": [], "mixer": {"slots": {}}}}}
        hs2 = compute_human_state(base, broken)
        assert hs2["human_insert_changes"]["Music"]["added"] == []
        print("PROJECT_DIFF SELFTEST: OK (7 checks)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
```

- [ ] **Step 2: اجرا و تایید شکست**

Run: `python -X utf8 sepanj/podcast/scripts/project_diff.py --selftest`
Expected: FAIL با `NameError: name 'diff_insert_tracks' is not defined`

- [ ] **Step 3: پیاده‌سازی `diff_insert_tracks`**

الگوریتم: برای هر لاین `Music`/`Guests`، کلیپ‌های `curr` را با `id` تطبیق بده؛
- `id` در curr و نه base → `added` (با `start_s`, `length_s`, `source_base`, `gain_db`)
- `id` در base و نه curr → `removed`
- در هر دو → اگر هر یک از `start`, `length`, `offset`, `gain_db`, `fi`, `fo`, `muted` با تلورانس `min_move_s * SR` (برای زمان) و `0.01` (برای گین) فرق داشت → `changed` با `fields: {field: [before, after]}`
- مرتب‌سازی `changed` بر اساس `start_s`؛ برگرداندن دیکشنری با کلیدهای `Music`/`Guests` (اگر لاین نبود، `{"added": [], "removed": [], "changed": []}`).

- [ ] **Step 4: پیاده‌سازی `detect_global_shift`**

```python
def detect_global_shift(base_snap, curr_snap, min_coverage=0.5, min_shift_s=0.5):
    """Detect a whole-timeline ripple shift by matching clips on (source_id, offset, length)."""
```
- کلید تطبیق: `(source_id, offset, length)` برای همهٔ کلیپ‌های هر لاین.
- برای هر جفت منطبق: `delta = curr["start"] - base["start"]`؛ شمارش `Counter(delta)`.
- `dominant = delta` با بیشترین تعداد؛ اگر `dominant / matched >= min_coverage` و `abs(dominant) >= min_shift_s*SR` → برگرداندن دیکشنری؛ وگرنه `None`.
- `coverage = dominant_count / max(1, matched)`.

- [ ] **Step 5: اتصال به `compute_human_state`**

- در ابتدای تابع، `base_snap`/`curr_snap` را طوری نرمال کن که لاین غایب `KeyError` ندهد (استفاده از `.get` + دیکشنری خالی).
- `human_insert_changes = diff_insert_tracks(base_snap, curr_snap)`
- `human_global_shift = detect_global_shift(base_snap, curr_snap)`
- `human_source_changes = {"added": [...], "removed": [...]}` بر اساس `sources` موجود در snapshot (اگر snapshot کلید `sources` نداشت، `[]`).
- هر سه را به دیکشنری خروجی اضافه کن؛ و در `summary` یک کلید `global_shift_s` (یا `None`) و `insert_changes_counts` بگذار.

- [ ] **Step 6: نوشتن state در `save_baseline`**

پس از نوشتن `ai_baseline.json`:
- `module_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))`
- `episode = os.path.basename(os.path.dirname(os.path.abspath(scraft_path)))`
- import تنبل: `shared/scripts/project_state.py` را با جست‌وجوی رو به بالا تا ۵ سطح پیدا کن؛ اگر نبود فقط یک `print("[state] shared/scripts/project_state.py not found; skipping durable state")` و ادامه.
- state موجود را load کن یا `new_state("sepanj-podcast", episode)` بساز؛ `project`، `structure` (فقط `tracks` با `name`/`clip_count`/`kind`، `music_slots` از کلیپ‌های `Music` با `clip_id`/`name`/`start_s`/`end_s`/`source_base`/`gain_db`/`fade_in_s`/`fade_out_s`، `timeline_duration_s`)، و `last_ai_change` را پر کن؛ `save_state` + `render_markdown` → `STATE.md`.

- [ ] **Step 7: اجرا و تایید قبولی**

Run: `python -X utf8 sepanj/podcast/scripts/project_diff.py --selftest`
Expected: `PROJECT_DIFF SELFTEST: OK (7 checks)`

- [ ] **Step 8: اجرای واقعی روی کپی پروژه (بدون دست‌زدن به اصل)**

Run:
```powershell
$SCR="D:\Editor_47-main\sepanj\podcast\episodes\sepanj6\scratch\state_smoke"
New-Item -ItemType Directory -Force -Path $SCR | Out-Null
python -X utf8 sepanj/podcast/scripts/project_diff.py snapshot --scraft "D:\Editor_47-main\sepanj\podcast\episodes\sepanj6\sepanj 6.scraft" --scratch $SCR --stage smoke
python -X utf8 sepanj/podcast/scripts/project_diff.py diff --scraft "D:\Editor_47-main\sepanj\podcast\episodes\sepanj6\sepanj 6.scraft" --scratch $SCR --baseline "$SCR\ai_baseline.json"
```
Expected: هر دو exit code `0`؛ `human_state.json` شامل `human_global_shift` و `human_insert_changes`؛ `..\sepanj\podcast\docs\state\sepanj6\state.json` و `STATE.md` ساخته شوند. سپس `state_smoke` با `raw_guard.safe_remove` پاک شود.

- [ ] **Step 9: Commit**

```bash
git add sepanj/podcast/scripts/project_diff.py "sepanj/podcast/docs/state"
git commit -m "feat(sepanj): clip-level Music/Guests diff, global shift detection, durable state"
```

---

## Task 5: هم‌ترازی `project_diff.py` بیستوری پلاس

**Files:**
- Modify: `bistoori plus/scripts/project_diff.py`

**Interfaces:**
- Consumes: نسخهٔ Task 4
- Produces: همان API و همان `--selftest` در ماژول بیستوری؛ `skill` در state = `"bistoori-plus-podcast"`.

- [ ] **Step 1: انتقال پچ**

توابع `diff_insert_tracks`، `detect_global_shift`، `_selftest` و تغییرات `compute_human_state`/`save_baseline` را عیناً منتقل کن (فقط `"sepanj-podcast"` → `"bistoori-plus-podcast"`).

- [ ] **Step 2: تست قبولی**

Run: `python -X utf8 "bistoori plus/scripts/project_diff.py" --selftest`
Expected: `PROJECT_DIFF SELFTEST: OK (7 checks)`

- [ ] **Step 3: بررسی parity**

Run:
```powershell
python -X utf8 -c "import re;a=open(r'D:\Editor_47-main\sepanj\podcast\scripts\project_diff.py',encoding='utf-8').read();b=open(r'D:\Editor_47-main\bistoori plus\scripts\project_diff.py',encoding='utf-8').read();na=re.sub(r'sepanj-podcast','X',a);nb=re.sub(r'bistoori-plus-podcast','X',b);print('PARITY_DIFF_LINES',sum(1 for x,y in zip(na.splitlines(),nb.splitlines()) if x!=y))"
```
Expected: `PARITY_DIFF_LINES 0` (یا فقط تفاوت‌های ازپیش‌موجود در docstring؛ اگر بیش از ۵ خط بود، تفاوت را توضیح بده).

- [ ] **Step 4: Commit**

```bash
git add "bistoori plus/scripts/project_diff.py"
git commit -m "feat(bistoori): sync clip-level diff and durable state with sepanj"
```

---

## Task 6: شکستن `sepanj/podcast/SKILL.md` به هسته + `references/`

**Files:**
- Create: `sepanj/podcast/references/tools.md`
- Create: `sepanj/podcast/references/workflow.md`
- Create: `sepanj/podcast/references/music.md`
- Create: `sepanj/podcast/references/guests-fillers.md`
- Create: `sepanj/podcast/references/sync-verify.md`
- Create: `sepanj/podcast/references/state.md`
- Modify: `sepanj/podcast/SKILL.md`
- Modify: `sepanj/podcast/README.md`

**Interfaces:**
- Consumes: Task 2/3 API و دستورهای موجود `scripts/`
- Produces: `SKILL.md` < 120 خط که فقط شامل frontmatter، قانون ۰، ۶ قانون غیرقابل‌مذاکرهٔ کوتاه، جدول مسیریابی و ۵ دستور پرکاربرد است.

- [ ] **Step 1: انتقال محتوا (بدون تغییر متن)**

با نگاشت دقیق خطوط فعلی:
| مبدأ (خطوط فعلی `SKILL.md`) | مقصد |
|---|---|
| ۲۵–۳۱ (راه‌اندازی پورتابل) + ۳۳–۵۰ (جدول ابزارها) | `references/tools.md` |
| ۱۰۴–۱۵۸ (فاز ۰..۸) | `references/workflow.md` |
| ۶۶–۷۱ (قوانین ۵گانهٔ موزیک) | `references/music.md` |
| ۷۲ (مهمان) + ۷۷–۷۹ (پروفایل‌ها) + ۱۲۳–۱۳۰ (فاز ۳) | `references/guests-fillers.md` |
| ۷۴–۷۵ (قفل سینک) + ۸۱–۸۲ (strip-bleed) + ۱۴۸–۱۵۲ (فاز ۷) | `references/sync-verify.md` |
| ۹۰–۹۲ (A4.2) + ۹۴–۱۰۰ (A4.3) + رویهٔ state | `references/state.md` |

هر reference در خط اول یک بلوک «چه زمانی خوانده شود / چه زمانی خوانده نشود» بگیرد.

- [ ] **Step 2: بازنویسی `SKILL.md`**

ساختار جدید (حدود ۸۰–۱۱۰ خط):
1. frontmatter (بدون تغییر `description`).
2. تیتر + یک پاراگراف «این فایل router است؛ جزئیات در `references/`».
3. **قانون ۰** (فایل خام) به‌صورت خلاصهٔ ۳ خطی + ارجاع به `references/tools.md`.
4. **۶ قانون غیرقابل‌مذاکره** هر کدام ۱–۲ خط: ساختار ۵ لاین+Master، غیرمخرب، قفل سینک، state-first، لاگ در `docs/logs/`، ممنوعیت نوشتن در `episodes/`.
5. **جدول مسیریابی:** نوع کار → reference(های) مجاز.
6. **۵ دستور پرکاربرد** (env_config، state check، snapshot، diff، verify).
7. لینک به `references/troubleshooting.md` (Task 12).

- [ ] **Step 3: بررسی پوشش محتوا**

Run:
```powershell
python -X utf8 -c "import os,re;s=r'D:\Editor_47-main\sepanj\podcast';files=[os.path.join(s,'SKILL.md')]+[os.path.join(s,'references',f) for f in os.listdir(os.path.join(s,'references'))];txt='\n'.join(open(f,encoding='utf-8').read() for f in files);need=['ep_init.py','scan_fillers.py','apply_edits.py','strip_bleed.py','level_project.py','verify_episode.py','sync_timecodes.py','music_analyzer.py','project_diff.py','raw_guard.py','filler_profiles.json','Exponential','2.0s','60..90s','-17.5 LUFS','-1.5 dB','-16.0 LUFS','A4.2','A4.3','GCC-PHAT','8kHz','16kbps'];miss=[k for k in need if k not in txt];print('MISSING',miss)"
```
Expected: `MISSING []`

- [ ] **Step 4: تایید حجم router**

Run: `python -X utf8 -c "p=r'D:\Editor_47-main\sepanj\podcast\SKILL.md';n=len(open(p,encoding='utf-8').read().splitlines());print('LINES',n)"`
Expected: `LINES` کمتر از `120`.

- [ ] **Step 5: به‌روزرسانی `sepanj/podcast/README.md`**

جدول فایل‌ها: اضافه‌کردن `references/` و توضیح یک‌خطی هر reference + `docs/state/`.

- [ ] **Step 6: Commit**

```bash
git add sepanj/podcast/SKILL.md sepanj/podcast/references sepanj/podcast/README.md
git commit -m "docs(sepanj): split SKILL.md into router plus on-demand references"
```

---

## Task 7: entrypointهای گم‌شدهٔ پادکست در `.agents/skills/`

**Files:**
- Create: `.agents/skills/sepanj-podcast-editor/SKILL.md`
- Create: `.agents/skills/bistoori-plus-podcast-editor/SKILL.md`

**Interfaces:**
- Consumes: Task 6 (`sepanj/podcast/references/*`), Task 8 (`bistoori plus/references/*`)
- Produces: دو skill با نام‌های `sepanj-podcast-editor` و `bistoori-plus-podcast-editor` که `skill` tool آن‌ها را می‌بیند.

- [ ] **Step 1: نوشتن `sepanj-podcast-editor/SKILL.md` (≈۶۰ خط)**

اجزای اجباری:
- frontmatter با `name: sepanj-podcast-editor` و `description` یک‌خطی (شامل واژه‌های کلیدی: sepanj, سپنج, podcast, SoundCraft, subtitle? no) — الگوی `.agents/skills/sepanj-video-editor/SKILL.md`.
- بخش «قوانین هستهٔ غیرقابل‌مذاکره» (۳ خط: فایل خام، ۵ لاین، state-first).
- جدول مسیریابی: ادیت موزیک → `references/music.md`؛ فیلر/مهمان → `references/guests-fillers.md`؛ سینک/verify → `references/sync-verify.md`؛ ادیت دستی انسان/state → `references/state.md`؛ راه‌اندازی/ابزارها → `references/tools.md`؛ اجرای کامل فازها → `references/workflow.md`؛ خطا/CLI → `references/troubleshooting.md`.
- «Quick start» سه دستور: `env_config.py`، `project_state.py --check`، `project_diff.py diff`.
- خط «هرگز بیش از یک reference نخوان مگر کار چند دسته را درگیر کند».

- [ ] **Step 2: نوشتن `bistoori-plus-podcast-editor/SKILL.md`**

همان الگو با مسیر `bistoori plus/references/*` و دستور `build_plan.py --episode ...`.

- [ ] **Step 3: بررسی اینکه هر لینک reference موجود است**

Run:
```powershell
python -X utf8 -c "import os,re,sys;b=r'D:\Editor_47-main';bad=[];[bad.extend([f'{f}:{m}' for m in re.findall(r'\]\(([^)]+)\)',open(os.path.join(b,f),encoding='utf-8').read()) if not m.startswith('http') and not os.path.exists(os.path.normpath(os.path.join(os.path.dirname(os.path.join(b,f)),m)))]) for f in [r'.agents\skills\sepanj-podcast-editor\SKILL.md',r'.agents\skills\bistoori-plus-podcast-editor\SKILL.md']];print('BAD',bad);sys.exit(1 if bad else 0)"
```
Expected: `BAD []`

- [ ] **Step 4: Commit**

```bash
git add ".agents/skills/sepanj-podcast-editor" ".agents/skills/bistoori-plus-podcast-editor"
git commit -m "feat(skills): register sepanj and bistoori podcast router entrypoints"
```

---

## Task 8: شکستن `bistoori plus/SKILL.md` به هسته + `references/`

**Files:**
- Create: `bistoori plus/references/assembly.md`
- Create: `bistoori plus/references/music.md`
- Create: `bistoori plus/references/guests.md`
- Create: `bistoori plus/references/state.md`
- Create: `bistoori plus/references/troubleshooting.md`
- Modify: `bistoori plus/SKILL.md`
- Modify: `bistoori plus/README.md`

**Interfaces:**
- Consumes: Task 3 API، `build_plan.py`/`project_diff.py` بیستوری
- Produces: `SKILL.md` < 70 خط (router) که Task 7 به آن لینک می‌دهد.

- [ ] **Step 1: انتقال محتوا**

| مبدأ | مقصد |
|---|---|
| ۲۳–۳۲ (ترتیب ۹ slot) + ۶۹–۸۲ (Playbook + نام‌گذاری فایل‌ها) | `references/assembly.md` |
| ۳۸ (قانون ۳ موزیک) + ۳۹ (اوترو) | `references/music.md` |
| ۳۷ (مهمان) + ۴۱ (pad) | `references/guests.md` |
| ۴۴ (ادیت دستی) + ۴۶–۵۲ (A4.3) + رویهٔ state | `references/state.md` |
| بخش جدید CLI/خطا | `references/troubleshooting.md` (محتوا از Task 12) |

- [ ] **Step 2: بازنویسی `SKILL.md`**

frontmatter + «این فایل router است» + جدول تفاوت با سپنج (۱ جدول کوتاه) + ۶ قانون هستهٔ ۱–۲ خطی + جدول مسیریابی + ۳ دستور quick start.

- [ ] **Step 3: بررسی پوشش و حجم**

Run:
```powershell
python -X utf8 -c "import os;s=r'D:\Editor_47-main\bistoori plus';files=[os.path.join(s,'SKILL.md')]+[os.path.join(s,'references',f) for f in os.listdir(os.path.join(s,'references'))];txt='\n'.join(open(f,encoding='utf-8').read() for f in files);need=['titraj','MusicKhali Bistoori.mp3','outro_variable','outro_fixed','episode.json','build_plan.py','-16.0 LUFS','-17.5 LUFS','-1.5 dB','4.5s','A4.3','raw_guard'];print('MISSING',[k for k in need if k not in txt]);print('SKILL_LINES',len(open(os.path.join(s,'SKILL.md'),encoding='utf-8').read().splitlines()))"
```
Expected: `MISSING []` و `SKILL_LINES` کمتر از `70`.

- [ ] **Step 4: Commit**

```bash
git add "bistoori plus/SKILL.md" "bistoori plus/references" "bistoori plus/README.md"
git commit -m "docs(bistoori): split SKILL.md into router plus references"
```

---

## Task 9: state برای بیستوری پلاس (`build_plan.py`)

**Files:**
- Modify: `bistoori plus/scripts/build_plan.py`

**Interfaces:**
- Consumes: Task 2 API
- Produces: پس از هر اجرا، `<module>/docs/state/<episode>/state.json` با `structure.timeline` (لیست slotها، `start_s`/`dur_s`/`source`) و `project` = هش `timeline.json` + `episode.json`.

- [ ] **Step 1: افزودن توابع state**

```python
def _find_shared_state_module():
    """Walk up to 5 parents looking for shared/scripts/project_state.py; import lazily."""

def write_durable_state(episode_dir: str, timeline: dict, episode_json: dict) -> str | None:
    """Create/update docs/state/<episode>/state.json + STATE.md; return state path or None."""
```
- `episode = os.path.basename(os.path.abspath(episode_dir))`
- `project` = `{"path": timeline_path, "sha256": file_sha256(timeline_path)}` (به‌علاوهٔ `episode_json_sha256`)
- `structure.timeline` = `[{"slot": s.get("slot"), "start_s": s.get("start_s"), "dur_s": s.get("dur_s"), "source": os.path.basename(s.get("path",""))}]`
- `skill = "bistoori-plus-podcast"`

- [ ] **Step 2: فراخوانی پس از نوشتن `timeline.json`**

در `main`، بعد از ذخیرهٔ `scratch/timeline.json`، `write_durable_state(...)` را صدا بزن؛ در صورت نبود `shared/` فقط یک warning چاپ شود.

- [ ] **Step 3: تست**

Run (با یک اپیزود موجود؛ اگر نبود، با ساخت پوشهٔ موقت در `scratch`):
```powershell
python -X utf8 "bistoori plus/scripts/build_plan.py" --episode "bistoori plus/Podcast/<episode>"
```
Expected: exit `0` و ساخته‌شدن `bistoori plus/docs/state/<episode>/state.json`، و چاپ `[state] <path>`.

- [ ] **Step 4: Commit**

```bash
git add "bistoori plus/scripts/build_plan.py"
git commit -m "feat(bistoori): write durable project state from build_plan"
```

---

## Task 10: state برای سپنج تصویری

**Files:**
- Modify: `sepanj/video/scripts/prepare_sepanj.py`
- Modify: `sepanj/video/scripts/render_sepanj.py`

**Interfaces:**
- Consumes: Task 2 API
- Produces: `sepanj/video/docs/state/<episode>/state.json` با `structure.inputs` (`psd`/`audio`/`config` هش‌ها) و `structure.output` (`path`, `sha256`, `size`, `duration_s`).

- [ ] **Step 1: نوشتن state در `prepare_sepanj.py`**

پس از تولید `visualizer_data.json`/assets: `new_state("sepanj-video", episode)`، `structure.inputs = [{"role": "psd", "path": ..., "sha256": ...}, {"role": "audio", ...}]`، `structure.visualizer_frames`، `record_ai_change(stage="prepare", tool="prepare_sepanj.py", ...)`.

- [ ] **Step 2: نوشتن/به‌روزرسانی در `render_sepanj.py`**

پس از رندر موفق: `structure.output` را پر کن و `last_ai_change.stage = "render"`.
قبل از رندر: اگر `check_state` = `fresh` **و** فایل خروجی با هش ثبت‌شده موجود بود، چاپ کن `STATE: output already fresh; use --force to re-render` و فقط با `--force` ادامه بده (پیش‌فرض: پیام + خروج `0`).

- [ ] **Step 3: تست**

Run: `python -X utf8 sepanj/video/scripts/prepare_sepanj.py --help`
Expected: exit `0` و نمایش help (بدون خطای import).

Run: `python -X utf8 -c "import ast;ast.parse(open(r'D:\Editor_47-main\sepanj\video\scripts\render_sepanj.py',encoding='utf-8').read());print('AST OK')"`
Expected: `AST OK`

- [ ] **Step 4: Commit**

```bash
git add sepanj/video/scripts/prepare_sepanj.py sepanj/video/scripts/render_sepanj.py
git commit -m "feat(video): durable state for prepare and render"
```

---

## Task 11: کش `music_analyzer.py`

**Files:**
- Modify: `sepanj/podcast/scripts/music_analyzer.py`
- Modify: `bistoori plus/scripts/music_analyzer.py`

**Interfaces:**
- Consumes: —
- Produces: `--cache-dir`, `--force`; تابع `cache_key(path: str, vocal_start_s: float | None, min_dur_s: float, max_dur_s: float) -> str`؛ خروجی هر آیتم شامل `"cached": bool`.

- [ ] **Step 1: تست شکست‌خورده**

`--selftest` اضافه کن: یک WAV دوثانیه‌ای با ماژول `wave` در temp بساز (`44100 Hz`, mono, سینوس 440Hz)، سپس:
```python
r1 = analyze_song(wav, cache_dir=cd)
r2 = analyze_song(wav, cache_dir=cd)
assert r1.get("cached") is False and r2.get("cached") is True
assert r2["recommended_end_s"] == r1["recommended_end_s"]
r3 = analyze_song(wav, cache_dir=cd, force=True)
assert r3.get("cached") is False
print("MUSIC_ANALYZER SELFTEST: OK (3 checks)")
```

- [ ] **Step 2: اجرا و تایید شکست**

Run: `python -X utf8 sepanj/podcast/scripts/music_analyzer.py --selftest`
Expected: FAIL با `TypeError: analyze_song() got an unexpected keyword argument 'cache_dir'`

- [ ] **Step 3: پیاده‌سازی کش**

- `cache_key = sha256(file_bytes)[:16] + "_" + sha256(f"{vocal_start_s}|{min_dur_s}|{max_dur_s}")[:8]`
- فایل کش: `<cache_dir>/<cache_key>.json` شامل کل خروجی منهای `previews` و با `"cached": true`, `"elapsed_s": 0.0`.
- در `analyze_song`: اگر کش موجود و `force=False` → خواندن و بازگشت (با `previews` خالی).
- در `main`: `--cache-dir` (پیش‌فرض `None` = بدون کش)، `--force`، و چاپ یک خط `CACHE HIT: <file>` در حالت hit.
- پس از محاسبهٔ کامل، اگر `cache_dir` داده شده → `save` (با `os.makedirs`).

- [ ] **Step 4: قبولی در هر دو نسخه**

Run:
```powershell
python -X utf8 sepanj/podcast/scripts/music_analyzer.py --selftest
python -X utf8 "bistoori plus/scripts/music_analyzer.py" --selftest
```
Expected: هر دو `MUSIC_ANALYZER SELFTEST: OK (3 checks)`

- [ ] **Step 5: Commit**

```bash
git add sepanj/podcast/scripts/music_analyzer.py "bistoori plus/scripts/music_analyzer.py"
git commit -m "feat(music): hash-based analysis cache with --force"
```

---

## Task 12: playbook خطاهای SoundCraft CLI

**Files:**
- Create: `shared/docs/soundcraft_cli_notes.md`
- Create: `sepanj/podcast/references/troubleshooting.md`
- Create: `bistoori plus/references/troubleshooting.md`
- Create: `sepanj/video/references/troubleshooting.md`
- Modify: `sepanj/video/SKILL.md` (ارجاع به reference)

**Interfaces:**
- Consumes: —
- Produces: سند مرجع مشترک + سه reference کوتاه که فقط به آن ارجاع می‌دهند.

- [ ] **Step 1: نوشتن `shared/docs/soundcraft_cli_notes.md`**

موارد اجباری (همه با فرمت «نشانه → علت تأییدشده → اقدام»):
1. `audio too large: cannot allocate decoded audio` روی `file.import_audio` برای MP3های 48kHz/بلند → `soundcraft-cli convert --bit-depth 32f --rate 44100 --no-dither` و import خروجی WAV؛ JSON injection فقط آخرین راه.
2. `edit.insert_silence` برای ریپل مناسب نیست (محتوا را overwrite می‌کند) → برای درج/جابه‌جایی از split + `edit.move_clips` استفاده شود.
3. قبل از هر command ناشناخته: `soundcraft-cli commands` و `soundcraft-cli describe <command>`.
4. `edit.mode slip` پیش از جابه‌جایی؛ فید `exponential` → `Exponential`.
5. قاعدهٔ توقف: دو خطای پیاپی ⇒ توقف و پرسش؛ حداکثر یک کپی `scratch` و یک تست برای هر command ناشناخته؛ جست‌وجوی باینری ممنوع.
6. جدول «حداکثر زمان مجاز» برای عملیات‌های کوچک (مثلاً جابه‌جایی یک کلیپ: ۱۰ دقیقه؛ فراتر ⇒ گزارش به کاربر).

- [ ] **Step 2: نوشتن referenceهای ماژول**

هر فایل ۱۵–۲۵ خط: سه خطای شایع ماژول + لینک به `shared/docs/soundcraft_cli_notes.md` + قاعدهٔ توقف.

- [ ] **Step 3: بررسی لینک‌ها**

Run:
```powershell
python -X utf8 -c "import os,re,sys;b=r'D:\Editor_47-main';bad=[];[bad.extend([f'{f}:{m}' for m in re.findall(r'\]\(([^)]+)\)',open(os.path.join(b,f),encoding='utf-8').read()) if not m.startswith('http') and not os.path.exists(os.path.normpath(os.path.join(os.path.dirname(os.path.join(b,f)),m)))]) for f in ['shared/docs/soundcraft_cli_notes.md',r'sepanj\podcast\references\troubleshooting.md',r'bistoori plus\references\troubleshooting.md',r'sepanj\video\references\troubleshooting.md']];print('BAD',bad);sys.exit(1 if bad else 0)"
```
Expected: `BAD []`

- [ ] **Step 4: Commit**

```bash
git add shared/docs/soundcraft_cli_notes.md sepanj/podcast/references/troubleshooting.md "bistoori plus/references/troubleshooting.md" sepanj/video/references/troubleshooting.md sepanj/video/SKILL.md
git commit -m "docs: add SoundCraft CLI error playbook and stop rules"
```

---

## Task 13: بازبینی و هم‌ترازی اسکیل‌های ریلز

**Files:**
- Modify: `.agents/skills/atiye-reels/SKILL.md`
- Modify: `.agents/skills/voice-reels-type-1/SKILL.md`
- Modify: `.agents/skills/sepanj-video-editor/SKILL.md`
- Modify: `sepanj/video/SKILL.md`
- Modify: `reels/voice_type_1/SKILL.md` (در صورت وجود ارجاع شکسته)

**Interfaces:**
- Consumes: Task 1 قاعده، Task 3 سند
- Produces: هر سه entrypoint یک بخش «مسیریابی و state» یکسان دارند.

- [ ] **Step 1: افزودن بخش مسیریابی به سه entrypoint**

در هر فایل یک بخش `## Routing & State` با:
- جدول دو-ردیفی «چه کاری → چه چیزی بخوان».
- خط: «اگر `docs/state/<episode>/state.json` موجود و `fresh` است، ورودی‌ها را دوباره تحلیل نکن».
- لینک به `shared/docs/project_state_protocol.md` و `shared/docs/soundcraft_cli_notes.md`.

- [ ] **Step 2: بررسی نبود خواندن اجباری چند سند**

Run:
```powershell
python -X utf8 -c "import os;b=r'D:\Editor_47-main';[print(f, len(open(os.path.join(b,f),encoding='utf-8').read().splitlines())) for f in [r'.agents\skills\atiye-reels\SKILL.md',r'.agents\skills\voice-reels-type-1\SKILL.md',r'.agents\skills\sepanj-video-editor\SKILL.md']]"
```
Expected: هر سه کمتر از `80` خط.

- [ ] **Step 3: Commit**

```bash
git add .agents/skills/atiye-reels/SKILL.md .agents/skills/voice-reels-type-1/SKILL.md .agents/skills/sepanj-video-editor/SKILL.md sepanj/video/SKILL.md
git commit -m "docs(skills): unify routing and state guidance in reels and video skills"
```

---

## Task 14: لاگ و مستندات نهایی

**Files:**
- Modify: `sepanj/podcast/docs/logs/sepanj_06_log.md` (فاز ۲۰: حافظهٔ پروژه)
- Create: `sepanj/podcast/docs/state/README.md`
- Modify: `sepanj/podcast/README.md`, `bistoori plus/README.md`, `sepanj/video/README.md`
- Modify: `shared/docs/edit_learning_loop.md` (فقط یک خط: `A4.3` مستقل از state جدید است)

**Interfaces:**
- Consumes: همهٔ Taskهای قبل
- Produces: مستندات هم‌زمان و مسیر `docs/state/` مستند.

- [ ] **Step 1: نوشتن لاگ فاز ۲۰**

شامل: مسئله، تصمیم، فایل‌های ایجاد/تغییر، دستورهای تست و نتیجه، و «قانون جدید: state-first + routing».

- [ ] **Step 2: `docs/state/README.md`**

توضیح اینکه `state.json`/`STATE.md`/`analysis/` گیت‌ردیابی می‌شوند، حاوی متادیتا هستند، و state کهنه هرگز بدون `diff` استفاده نمی‌شود.

- [ ] **Step 3: بررسی نهایی لینک‌ها در کل مخزن (اسناد تغییر‌یافته)**

Run:
```powershell
python -X utf8 -c "import os,re,sys;b=r'D:\Editor_47-main';tgt=[r'AGENTS.md',r'README.md',r'shared/README.md',r'shared/docs/project_state_protocol.md',r'shared/docs/soundcraft_cli_notes.md',r'sepanj/podcast/SKILL.md',r'sepanj/podcast/README.md',r'bistoori plus/SKILL.md',r'bistoori plus/README.md',r'sepanj/video/SKILL.md',r'sepanj/video/README.md'];bad=[];[bad.extend([f'{f}:{m}' for m in re.findall(r'\]\(([^)]+)\)',open(os.path.join(b,f),encoding='utf-8').read()) if not m.startswith('http') and not os.path.exists(os.path.normpath(os.path.join(os.path.dirname(os.path.join(b,f)),m)))]) for f in tgt];print('BAD',bad);sys.exit(1 if bad else 0)"
```
Expected: `BAD []`

- [ ] **Step 4: Commit**

```bash
git add sepanj/podcast/docs/logs/sepanj_06_log.md sepanj/podcast/docs/state/README.md sepanj/podcast/README.md "bistoori plus/README.md" sepanj/video/README.md shared/docs/edit_learning_loop.md
git commit -m "docs: log project memory phase and update module guides"
```

---

## Task 15: اجرای پذیرش انتها-به-انتها

**Files:** — (بدون تغییر فایل؛ فقط اجرا و گزارش)

**Interfaces:**
- Consumes: همهٔ Taskها
- Produces: گزارش پذیرش با خروجی واقعی دستورها.

- [ ] **Step 1: اجرای همهٔ selftestها**

Run:
```powershell
python -X utf8 shared/scripts/project_state.py --selftest
python -X utf8 sepanj/podcast/scripts/project_diff.py --selftest
python -X utf8 "bistoori plus/scripts/project_diff.py" --selftest
python -X utf8 sepanj/podcast/scripts/music_analyzer.py --selftest
python -X utf8 "bistoori plus/scripts/music_analyzer.py" --selftest
python -X utf8 sepanj/podcast/scripts/raw_guard.py selftest
```
Expected: هر شش دستور exit `0` و پیام `... OK`.

- [ ] **Step 2: بررسی freshness روی پروژهٔ واقعی**

Run:
```powershell
python -X utf8 shared/scripts/project_state.py --check --module "D:\Editor_47-main\sepanj\podcast" --episode sepanj6 --project "D:\Editor_47-main\sepanj\podcast\episodes\sepanj6\sepanj 6.scraft"
```
Expected: `STATUS: fresh` (پس از Task 4/6 که state را از آخرین مرحله ساخته‌اند).

- [ ] **Step 3: اندازهٔ routerها**

Run:
```powershell
python -X utf8 -c "import os;b=r'D:\Editor_47-main';[print(f, len(open(os.path.join(b,f),encoding='utf-8').read().splitlines())) for f in [r'sepanj\podcast\SKILL.md',r'bistoori plus\SKILL.md',r'.agents\skills\sepanj-podcast-editor\SKILL.md',r'.agents\skills\bistoori-plus-podcast-editor\SKILL.md']]"
```
Expected: هر چهار کمتر از `120` خط.

- [ ] **Step 4: گزارش به کاربر**

گزارش نهایی: چه چیزی ساخته شد، خروجی selftestها، حجم routerها، و «چه وقت دیگر ساختار از نو تحلیل نمی‌شود».

---

## Self-Review

- **Spec coverage:** routing (Task 1، 6، 7، 8، 13)، state engine (2، 3)، diff سطح-کلیپ + شیفت سراسری (4، 5)، سپنج integration (4)، بیستوری (9)، ویدیو (10)، کش تحلیل (11)، playbook CLI + قاعدهٔ توقف (12، 1)، مستندات/لاگ (14)، پذیرش (15). بخش «فاز ۵» طرح (گزارش زمان/مسیر load) در Task 15 پوشش داده شد. مورد «action جدید `music_moves`» در طرح، اختیاری و خارج از این پلن است (در سند طرح به‌عنوان optional ثبت شده) — در Task 12 دست‌کم مسیر صحیح CLI مستند می‌شود.
- **Step scan:** هر step یک اقدام با نتیجهٔ قابل‌بررسی دارد؛ هیچ `TBD` یا «تست بنویس» بدون assertion باقی نمانده.
- **Type consistency:** `check_state` در Task 2/4/10/15 با همان امضا استفاده شده؛ `diff_insert_tracks`/`detect_global_shift` در Task 4 و 5 یکسان‌اند؛ `record_ai_change`/`record_human_change` در Task 2 تعریف و در 4/9/10 مصرف شده‌اند.
- **Review Focus:** خرابی state و schema قدیمی (Task 2 selftest)، `.scraft` نامعتبر (Task 4 Step 2/3 با `json` error handling)، شیفت + ادیت هم‌زمان (Task 4 selftest)، حذف لاین `Music` (Task 4 selftest `broken`)، نبود `shared/` (Task 4 Step 6 warning + Task 9 Step 2).
- **Proportion:** پلن با امضاها و assertionها نوشته شده، نه بدنهٔ کامل؛ متن‌های اسناد با «فهرست بخش‌های اجباری» مشخص شده‌اند نه با کپی کامل.
