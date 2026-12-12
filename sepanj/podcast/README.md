# Sepanj Podcast Editor (`Editor_47 / sepanj / podcast`)

> **ریپازیتوری مادر:** [`https://github.com/shahab47/Editor_47.git`](https://github.com/shahab47/Editor_47.git) — مسیر این ماژول: `sepanj/podcast/` (بخش صوتی/پادکست پروژهٔ سپنج؛ برای آشنایی با فولدربندی کل مخزن به [README ریشه](../../README.md) مراجعه کنید).

یک پکیج کامل، پورتابل و آماده برای گیت‌هاب (قابل استفاده توسط **هر هوش مصنوعی** مثل Antigravity، Claude Code، Codex، Cursor یا Gemini CLI روی **هر کامپیوتر جدید**) جهت ادیت فوق‌سریع، استاندارد، غیرمخرب و بدون دریفتِ پادکست‌های چندلاینهٔ **سپنج** در نرم‌افزار **SoundCraft**.

---

## ۱. نقشهٔ تک‌مرجعی فایل‌ها (Single Source of Truth — بدون کانفلیکت)

تمام دانش، قوانین، پروفایل‌ها و اسکریپت‌ها فقط در همین مخزن نگهداری می‌شوند:

| فایل / پوشه | نقش دقیق |
|---|---|
| `README.md` *(همین فایل)* | راهنمای راه‌اندازی روی سیستم جدید برای هر هوش مصنوعی (نصب/اتصال به SoundCraft، FFmpeg، Python و تست سلامت) |
| `SKILL.md` | **مرجع واحد عملیاتی (Golden Rules + دستورالعمل فاز ۱ تا ۷)** — جایگزین تمام فایل‌های پراکندهٔ `RULES.md`! |
| `docs/ROADMAP_TAXONOMY.md` | **سند معماری ۶ دامنه (`A..F`)**، ریزدسته‌بندی تپق‌ها/فیلرها/مکث‌ها/نفس‌ها/نشتی و نقشهٔ راه اپلیکیشن آینده |
| `scripts/env_config.py` | کشف خودکار مسیر `soundcraft-cli` و `ffmpeg` در هر سیستم‌عامل (صفر مسیر ثابت!) |
| `scripts/filler_profiles.json` | پروفایل‌های ماژولار و قابل تنظیم `P1..P6` (فیلرها، نفس‌ها و تپق‌ها — آمادهٔ اتصال مستقیم به UI اپلیکیشن) |
| `scripts/*.py` | ۸ ابزار مستقل پایتون خالص (بدون نیاز به `numpy` یا `pip install`!) |
| `<EpisodeFolder>/PROCESS_LOG.md` | **فقط لاگ اجرایی همان اپیزود** (مثلاً `sepanj7/PROCESS_LOG.md`) — قوانین در آن کپی نمی‌شوند! |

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
2. در صورت وجود پلاگین ترنسکرایب **Scriptivox** (MCP) از آن برای ۹۰ دقیقهٔ اول (`seg_00..02.mp3`) و از خواندن مستقیم صوتی برای بخش انتهایی (`tail_*.mp3`) با تگ `[تپق: ...]` استفاده کنید.
3. مراحل ۷گانهٔ `SKILL.md` را به ترتیب اجرا کنید (`ep_init.py` -> ترنسکرایب -> `scan_fillers.py` برای گویندگان و مهمان‌ها -> `apply_edits.py` غیرمخرب -> `strip_bleed.py` شکل‌موجی -> `level_project.py` -> `verify_episode.py --phase-audit` + `sync_timecodes.py`).
