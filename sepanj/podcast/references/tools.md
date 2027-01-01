# ابزارهای سپنج — راه‌اندازی پورتابل و مجموعهٔ `scripts/`

> **چه زمانی بخوان:** راه‌اندازی روی سیستم جدید، یا وقتی باید بدانی کدام اسکریپت چه کاری می‌کند و با چه دستوری اجرا می‌شود.
> **چه زمانی نخوان:** برای ادیت موزیک، مهمان/فیلر، سینک یا state؛ همان reference مربوطه کافی است.

---

## راه‌اندازی پورتابل (صفر مسیر ثابت!)

تمام اسکریپت‌های پوشهٔ `scripts/` از [env_config.py](../scripts/env_config.py) برای کشف خودکار `soundcraft-cli` و `ffmpeg` استفاده می‌کنند (از متغیرهای `SOUNDCRAFT_CLI` / `FFMPEG_BIN` -> `PATH` -> مسیرهای استاندارد OS). روی هر سیستم جدید پیش از شروع اجرا کن:

```powershell
python scripts/env_config.py
```

---

## مجموعهٔ کامل ابزارهای `scripts/` (بنچمارک‌شده روی اپیزود ۱۲۲ دقیقه‌ای)

| ابزار | دامنه | وظیفه و زمان واقعی |
|---|---|---|
| `env_config.py` | `A1` | کشف خودکار و تست سلامت `python`، `soundcraft-cli` و `ffmpeg` روی هر سیستم (`<1s`) |
| `raw_guard.py` | `A1, A4` | **حفاظت ۴-دروازه‌ای از فایل‌های خام:** قفل Read-Only سیستم‌عامل + شناسنامهٔ `SHA-256` + `safe_remove` (فقط داخل `scratch/`) + `assert_not_raw_output` + `selftest` (۷ تست تهاجمی بدون باگ) |
| `project_diff.py` | `A4.2` | **موتور همگام‌سازی انسان-ماشین (Human-in-the-Loop، `0` توکن / `~0.15s`):** مقایسهٔ `.scraft` پس از ادیت دستی با `ai_baseline.json` (یا هر بکاپ `.scraft`) -> تولید خودکار `human_state.json` شامل برش‌های دستی (`human_global_cuts_raw`)، بخش‌های بازگردانده‌شده (`human_restored_raw`)، قفل‌های جابه‌جایی عمدی (`human_shift_locks`)، **شیفت سراسری تایم‌لاین (`human_global_shift`)**، **تغییرات سطح-کلیپ `Music`/`Guests` (`human_insert_changes`)** در برابر هشدار جابه‌جایی‌های ریز تصادفی (`suspicious_micro_nudges`) و قفل میکسر/پلاگین‌های VST3 (`human_mixer_locks`) — و به‌روزرسانی `docs/state/<episode>/state.json` |
| `sync_dsp.py` | `B1, B2, B3, B4` | موتور DSP پایتون خالص (بدون `numpy`): `Welch Band-Limited GCC-PHAT` (دقت زیرمیلی‌ثانیه `~0.03ms` + `PSR` حذف Double-Talk + تشخیص قطبیت `180°` XLR) + حلگر گراف وزنی ۳-میکروفونی (`Weighted Least-Squares` + `Triangle Closure`) + رگرسیون دریفت کلاک (`ppm`) |
| `ep_init.py` | `A2, A3, B1, B2, B3, C3.1` | **نسخهٔ v3.1:** تبدیل موازی `8kHz`، کشف `dead-zero` روی **همهٔ لاین‌ها (شامل مرجع)**، اسکن تمام جفت‌های ۳-میکروفونی با `GCC-PHAT` متقارن (`>= 3ms`، مقاوم به اکوی دیوار و Double-Talk) + `Triangle Closure` + دریفت کلاک (`ppm`) + فاز `180°` + رفینمنت دقیق `44.1kHz` چندلنگره + میکس چندجزیره‌ای + ذخیرهٔ خودکار `ai_baseline.json` |
| `scan_fillers.py` + `filler_profiles.json` | `C1, C2, C4` | **نسخهٔ v2.4:** اسکن ۶ پروفایله (`P1..P5` آکوستیک + `P6` تپق هجایی/کلمه‌ای `--raw-tx` در `0.02s`) برای **گویندگان** و حالت **`--guest-file`** برای **مهمان‌ها** + **ردکردن خودکار بازه‌های بریده‌شدهٔ انسانی (`human_state.json`)** + بهینه‌سازی حافظه `array('h')` (`18×` رم کمتر) -> **`~18s` سرد / `1.2s` کش** |
| `apply_edits.py` | `A1, C, D2, E1, F` | **نسخهٔ v3.4 (۱۰۰٪ غیرمخرب + مونو میکس اصولی مهمان + آگاه به ادیت دستی):** ساخت لاین `Guests` به‌صورت **مونو**، اجرای `speech_mono_audit.py` روی هر ویس مهمان (ایزوله‌سازی بومی `.R`/`.L` با `track.split_into_mono` برای استریوی نامتوازن/دوال‌مونو یا `mono_sum` برای استریوی هم‌فاز متعادل)، ایمپورت مستقیم فایل‌های اصلی موزیک و مهمان (`WAV/MP3/M4A`)، تریم و `clip.gain` غیرمخرب، اجرای `guest_cuts`/`guest_splices` داخل تایم‌لاین `Guests` + **ردکردن خودکار برش‌ها و ایمپورت‌های ازپیش‌انجام‌شدهٔ انسانی** + ذخیرهٔ خودکار `ai_baseline.json` |
| `strip_bleed.py` | `D1, D2` | **نسخهٔ v4.3 (دولایهٔ شکل‌موجی + پدینگ تطبیقی لبه + آگاه به ادیت دستی):** جبران خودکار گین پری‌امپ + تاییدگر `16-tap Toeplitz Causal FIR R²` + پدینگ تطبیقی لبه (`0.06s/0.08s` در مجاورت گویندهٔ فعال) + **حفاظت خودکار از بازه‌های بازگردانده‌شده یا دست‌زدهٔ انسان** + ذخیرهٔ خودکار `ai_baseline.json` -> **`~9s` آنالیز** |
| `level_project.py` | `E2, E3` | **نسخهٔ v2.3 (آگاه به میکسر انسانی):** Solo Active RMS از کش (`0.84s`) + کمپرسور/لیمیتر غیرمخرب گویندگان/مهمان‌ها/موزیک/مستر + **احترام خودکار به قفل میکسر و پلاگین‌های VST3 انسانی (اسلات ۲+)** + ذخیرهٔ خودکار `ai_baseline.json` |
| `verify_episode.py` | `B2, B3, B4` | **نسخهٔ v3.3:** چک ۰ سمپل `canon_delta` با تفکیک **`human_locked_shifts`** از دریفت/لغزش تصادفی + چک شکل موج زندهٔ `GCC-PHAT` روی **تمامی جفت‌های ۳ لاین** (`tol <= 4.0ms`) + **`--phase-audit`** منطقه‌ای ۴-ناحیه‌ای + `Triangle Closure` + دریفت کلاک (`ppm`) + فاز `180°` XLR + **گیت ۴ (`speech_mono_audit.py`):** بررسی مونوبودن لاین‌های گفتار (`Hosts` و `Guests`) و نبود فایل استریوی نامتوازن در `.scraft` |
| `sync_timecodes.py` | `A4` | مپ لحظه‌ای `raw <-> live` (`0.10s`) روی اجتماع ۳ لاین + `--query` و `--reverse 38:45:155` |
| `prepare_asset.py` | `A1` | ابزار پشتیبان تبدیل/نرمالایز صرفاً برای فرمت‌های خاصِ ناسازگار یا جایگزینی درجا |
| `music_analyzer.py` | `F3` | ورود خواننده (`trim_start_s`) + رتبه‌بندی کادانس پایان روی ۴ معیار MIR + پیش‌نمایش گوشی — جزئیات در [music.md](music.md) |

> **ابزار برنامه‌ریزی‌شدهٔ آینده (فقط طرح و قانون ثبت‌شده — پیاده‌سازی‌نشده):** `shared/scripts/edit_learning.py` برای «چرخهٔ یادگیری از اختلاف ادیت انسان و ماشین» (`A4.3`)؛ جزئیات در [shared/docs/edit_learning_loop.md](../../../shared/docs/edit_learning_loop.md).

---

## ماشین‌های مشترک خارج از ماژول

- [shared/scripts/speech_mono_audit.py](../../../shared/scripts/speech_mono_audit.py) — بازرسی اصولی کانال، توازن چپ/راست و همبستگی فاز فایل‌های گفتار (گوینده/مهمان)، `.scraft` و میکس نهایی.
- [shared/docs/project_state_protocol.md](../../../shared/docs/project_state_protocol.md) — پروتکل حافظهٔ پروژه (`docs/state/<episode>/state.json`).
- [shared/docs/soundcraft_cli_notes.md](../../../shared/docs/soundcraft_cli_notes.md) — رفتارهای تأییدشده و خطاهای تکرارشوندهٔ SoundCraft CLI.
