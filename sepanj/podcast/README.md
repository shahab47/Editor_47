# Sepanj Podcast Editor (`Editor_47 / sepanj / podcast`)

> **ریپازیتوری مادر:** [`https://github.com/shahab47/Editor_47.git`](https://github.com/shahab47/Editor_47.git) — مسیر این ماژول: `sepanj/podcast/` (بخش صوتی/پادکست پروژهٔ سپنج؛ برای آشنایی با فولدربندی کل مخزن به [README ریشه](../../README.md) مراجعه کنید).

یک پکیج کامل، پورتابل و آماده برای گیت‌هاب (قابل استفاده توسط **هر هوش مصنوعی** مثل Antigravity، Claude Code، Codex، Cursor یا Gemini CLI روی **هر کامپیوتر جدید**) جهت ادیت فوق‌سریع، استاندارد، غیرمخرب و بدون دریفتِ پادکست‌های چندلاینهٔ **سپنج** در نرم‌افزار **SoundCraft**.

---

## ۱. نقشهٔ تک‌مرجعی فایل‌ها (Single Source of Truth — بدون کانفلیکت)

تمام دانش، قوانین، پروفایل‌ها و اسکریپت‌ها فقط در همین مخزن نگهداری می‌شوند:

| فایل / پوشه | نقش دقیق |
|---|---|
| `README.md` *(همین فایل)* | راهنمای راه‌اندازی روی سیستم جدید برای هر هوش مصنوعی (نصب/اتصال به SoundCraft، FFmpeg، Python و تست سلامت) |
| `SKILL.md` | **Router و مرجع واحد قوانین غیرقابل‌مذاکره** (۶ قانون طلایی + جدول مسیریابی + ۵ دستور پرکاربرد) — حدود ۷۰ خط؛ جزئیات در `references/` |
| `references/` | **دانش تدریجی (Progressive Disclosure):** `workflow.md` (فاز ۰..۸)، `music.md` (F3)، `guests-fillers.md` (C/F4)، `sync-verify.md` (B/D)، `state.md` (A4.2/A4.3 + حافظه)، `tools.md` (ابزارها)، `troubleshooting.md` (خطاهای CLI). برای هر کار فقط یک فایل خوانده می‌شود |
| `docs/state/<episode>/` | **حافظهٔ پایدار پروژه (گیت‌ردیابی‌شده):** `state.json` (هش `.scraft` + خلاصهٔ لاین‌ها و قطعات موسیقی + تاریخ تغییر ماشین/انسان)، `STATE.md` (نمای انسانی) و `analysis/` (کش تحلیل) — پروتکل: [shared/docs/project_state_protocol.md](../../shared/docs/project_state_protocol.md) |
| `docs/ROADMAP_TAXONOMY.md` | **سند معماری ۶ دامنه (`A..F`)**، ریزدسته‌بندی تپق‌ها/فیلرها/مکث‌ها/نفس‌ها/نشتی و نقشهٔ راه اپلیکیشن آینده |
| `docs/logs/` | **لاگ اجرایی و تجربیات متنی هر اپیزود** (`sepanj_06_log.md`، `sepanj_07_log.md`...) — در گیت ذخیره می‌شود تا هیچ تجربه‌ای گم نشود! |
| `docs/learning/` *(طرح آینده)* | دفتر ثبت ساختاری «چرخهٔ یادگیری از اختلاف ادیت انسان و ماشین» (`events.jsonl`، `snapshots/`، `diffs/`، `reviews/`، `proposals/`، `labels.jsonl`) — فقط متادیتا/برچسب، بدون فایل صوتی؛ فعلاً فقط طرح ثبت شده و پوشه ساخته نشده است |
| [shared/docs/edit_learning_loop.md](../../shared/docs/edit_learning_loop.md) | طرح و قانون ثبت‌شدهٔ «چرخهٔ یادگیری از اختلاف ادیت انسان و ماشین» (`A4.3`)؛ موتور مشترک آیندهٔ `shared/scripts/edit_learning.py` (پیاده‌سازی‌نشده) |
| `assets/` | **فایل‌های صوتی کوچک و دائمی (`< 15 MB`)** که در تمام اپیزودها تکرار می‌شوند (مستثنا از `.gitignore` -> روی گیت‌هاب ذخیره می‌شود) |
| `episodes/` *(ایگنور در گیت ❌)* | **محل فایل‌های خام و پروژهٔ هر اپیزود** (مثلاً `episodes/sepanj 7/` یا هر پوشه‌ای با پسوند `_local/`) — هرگز در گیت‌هاب آپلود نمی‌شود و هیچ راهنما/لاگی نباید اینجا ذخیره شود! |
| `scripts/env_config.py` | کشف خودکار مسیر `soundcraft-cli` و `ffmpeg` در هر سیستم‌عامل (صفر مسیر ثابت!) |
| `scripts/raw_guard.py` | **حفاظت ۴-دروازه‌ای از فایل‌های خام** (قفل Read-Only سیستم‌عامل، هش `SHA-256`، `safe_remove` و ۷ تست تهاجمی `selftest`) |
| `scripts/filler_profiles.json` | پروفایل‌های ماژولار و قابل تنظیم `P1..P6` (فیلرها، نفس‌ها و تپق‌ها — آمادهٔ اتصال مستقیم به UI اپلیکیشن) |
| `scripts/*.py` | ۱۳ ابزار مستقل پایتون خالص شامل موتور همگام‌سازی `sync_dsp.py`، موتور دیف انسانی `project_diff.py` و تحلیل‌گر کادانس موزیک `music_analyzer.py` (بدون نیاز به `numpy` یا `pip install`!) |

> **قانون همگام‌سازی اجباری:** هر زمان قانون، پروفایل، اسکریپت یا زیرکدی تغییر کرد، باید همزمان `SKILL.md` و `docs/ROADMAP_TAXONOMY.md` (و در صورت تغییر پیش‌نیازها `README.md`) با هم آپدیت شوند تا هیچ‌گاه تعارض (Conflict) به وجود نیاید.

---

## ۲. راهنمای راه‌اندازی روی کامپیوتر جدید (برای هر هوش مصنوعی)

اگر این مخزن را روی یک سیستم تازه کلون کرده‌اید، دقیقاً همین ۴ گام را اجرا کنید:

### گام ۱ — پیش‌نیازها
1. **SoundCraft DAW (`v0.21+`)**: نصب نسخهٔ دسکتاپ SoundCraft (شامل باینری `soundcraft-cli` در کنار برنامه، مثلاً در ویندوز: `%LOCALAPPDATA%\Programs\ArtCraft\SoundCraft\soundcraft-cli.exe` یا در macOS داخل `/Applications/SoundCraft.app/Contents/MacOS/soundcraft-cli`).
2. **FFmpeg**: در ویندوز از طریق `winget install Gyan.FFmpeg` (یا مسیر موجود در سیستم)، در macOS با `brew install ffmpeg` و در لینوکس با `apt install ffmpeg`.
3. **Python 3.9+** *(صفر کتابخانهٔ خارجی! تمام اسکریپت‌ها با کتابخانهٔ استاندارد پایتون کار می‌کنند؛ حتی نیازی به `numpy` یا `pip install` نیست!)*.

### گام ۲ — تست خودکار محیط (۱ ثانیه)
```powershell
python scripts/env_config.py
```
- اگر مسیرهای غیرمعمول دارید، فقط متغیرهای محیطی زیر را ست کنید:
  - `SOUNDCRAFT_CLI=/path/to/soundcraft-cli`
  - `FFMPEG_BIN=/path/to/ffmpeg`
- خروجی `EXIT=0` و `"ok": true` برای هر ۳ ابزار یعنی محیط ۱۰۰٪ آماده است!

### گام ۳ — نحوهٔ اتصال هوش مصنوعی به SoundCraft
`soundcraft-cli` دو روش رسمی برای اتصال و کنترل کامل SoundCraft ارائه می‌دهد:
1. **حالت اسکریپت بچ (توصیه‌شده برای ادیت سریع و ۰ سمپل خطا):**
   اجرای اسکریپت‌های `scripts/*.py` که دستورات را در فایل `.txt` (هر خط یک `command.id {json}`) به `soundcraft-cli script <file> --in <prj> --save <prj> --in-place` می‌دهند.
2. **حالت سرور MCP بومی (`soundcraft-cli mcp`):**
   برای کلاینت‌هایی که MCP پشتیبانی می‌کنند، می‌توانید `soundcraft-cli mcp` را مستقیماً به‌عنوان سرور MCP روی `stdio` رجیستر کنید تا هوش مصنوعی مستقیماً ابزارهای SoundCraft را فراخوانی کند.

### گام ۴ — شروع ادیت اپیزود جدید (مثلاً سپنج ۷)
1. فایل `SKILL.md` را کامل بخوانید و برای درک جزئیات کدهای معماری (`A..F`) نگاهی به `docs/ROADMAP_TAXONOMY.md` بیندازید.
2. **تبدیل گفتار به متن (سیاست سراسری ۳-سطحی [`shared/docs/asr_policy.md`](../../shared/docs/asr_policy.md)):** به‌طور پیش‌فرض با `python shared/scripts/asr_transcribe.py transcribe "<seg_or_mix>" --lang fa` اجرا کنید: **۱) `TinyASR`** (اولویت اول، آفلاین و فوق‌سریع) ← در صورت ناتوانی **۲) مدل هوش مصنوعی فعال** (مثلاً Antigravity با `read_file` و ثبت `[تپق: ...]`) ← در صورت ناتوانی **۳) `Whisper`** محلی.
3. مراحل ۷گانهٔ `SKILL.md` را به ترتیب اجرا کنید (`ep_init.py` -> ترنسکرایب -> `scan_fillers.py` برای گویندگان و مهمان‌ها -> `apply_edits.py` غیرمخرب -> `strip_bleed.py` شکل‌موجی -> `level_project.py` -> `verify_episode.py --phase-audit` + `sync_timecodes.py`).
