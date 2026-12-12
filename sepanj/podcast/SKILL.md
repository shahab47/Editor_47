---
name: sepanj-podcast-editor
description: >-
  Fast, zero-drift, 100% non-destructive multitrack podcast editing workflow for Sepanj episodes in SoundCraft.
  Use whenever editing Sepanj projects (sepanj 5, sepanj 6, sepanj 7, etc.) to enforce 5-track+Master
  layout, 5-track sync lock, waveform sync & 1ms phase checking, instant timecode mapping, non-destructive
  guest & music editing, automated podcast loudness leveling, 6-profile filler/stutter removal, and 2-tier
  waveform de-bleeding.
---

# اسکیل ادیت فوق‌سریع، غیرمخرب و پورتابل پادکست سپنج — نسخه v3.0 (تک‌مرجعی / آماده برای گیت‌هاب)

> **قانون ۰ — تک‌مرجعی، حفظ تجربیات در گیت و تفکیک مطلق از فایل‌های خام (`Editor_47/sepanj/podcast/`):**
> این مجموعه (**مخزن گیت‌هاب `https://github.com/shahab47/Editor_47.git` -> مسیر `sepanj/podcast/`** و کپی فعال اسکیل محلی `sepanj-podcast-editor`) **تنها مرجع معتبر** قوانین، معماری و اسکریپت‌ها برای تمام اپیزودهای پادکست سپنج (سپنج ۵، ۶، ۷ به بعد) و تمام کامپیوترها/هوش‌های مصنوعی است:
> - راهنمای نصب و اتصال روی سیستم جدید: [README.md](README.md)
> - قوانین عملیاتی و دستورالعمل اجرایی: `SKILL.md` *(همین فایل)*
> - دسته‌بندی کامل کدگذاری‌شده (`A..F`) و نقشهٔ راه اپلیکیشن: [docs/ROADMAP_TAXONOMY.md](docs/ROADMAP_TAXONOMY.md)
> - **لاگ اجرایی و تجربیات هر اپیزود (`docs/logs/sepanj_XX_log.md`):** همیشه داخل پوشهٔ **گیت‌ردیابی‌شدهٔ `docs/logs/`** ذخیره شود (هرگز داخل `episodes/` یا `*_local/` ننویس تا تجربیات روی سیستم بعدی از بین نروند!).
> - **پوشهٔ فایل‌های خام اپیزودها (`episodes/<episode>/` یا `*_local/`):** در `.gitignore` کاملاً مسدود شده است (`**/episodes/`, `**/*_local/`, `**/*.local/`) تا هیچ فایل خام صوتی یا `.scraft` هرگز روی گیت‌هاب آپلود نشود.
> - **فایل‌های ثابت و کوچک دائمی (`assets/`):** فایل‌های تکرارشونده زیر `15 MB` (مثل جینگل/اینترو ثابت) داخل [assets/](assets/) قرار می‌گیرند و از `.gitignore` مستثنا هستند تا همیشه روی گیت‌هاب همراه پروژه باشند.
> - **ممنوعیت نوشتن مستندات در پوشهٔ خام:** هرگز راهنما، قانون، اسکریپت، پروفایل یا `PROCESS_LOG` را داخل `episodes/` یا `*_local/` نگذار! و هر زمان قانونی یا پروفایلی تغییر کرد، `SKILL.md` و `docs/ROADMAP_TAXONOMY.md` (و در صورت لزوم `README.md`) همزمان آپدیت شوند.

---

## راه‌اندازی پورتابل (صفر مسیر ثابت!)
تمام اسکریپت‌های پوشهٔ `scripts/` از [scripts/env_config.py](scripts/env_config.py) برای کشف خودکار `soundcraft-cli` و `ffmpeg` استفاده می‌کنند (از متغیرهای `SOUNDCRAFT_CLI` / `FFMPEG_BIN` -> `PATH` -> مسیرهای استاندارد OS). روی هر سیستم جدید پیش از شروع اجرا کن:
```powershell
python scripts/env_config.py
```

---

## مجموعهٔ کامل ابزارهای `scripts/` (بنچمارک‌شده روی اپیزود ۱۲۲ دقیقه‌ای)

| ابزار | دامنه | وظیفه و زمان واقعی |
|---|---|---|
| `env_config.py` | `A1` | کشف خودکار و تست سلامت `python`، `soundcraft-cli` و `ffmpeg` روی هر سیستم (`<1s`) |
| `raw_guard.py` | `A1, A4` | **حفاظت ۴-دروازه‌ای از فایل‌های خام:** قفل Read-Only سیستم‌عامل + شناسنامهٔ `SHA-256` + `safe_remove` (فقط داخل `scratch/`) + `assert_not_raw_output` + `selftest` (۷ تست تهاجمی بدون باگ) |
| `ep_init.py` | `A2, A3, B1, C3.1` | تبدیل موازی `8kHz`، کشف دریفت خام `dead-zero` + جستجوی دودویی (`--apply-raw-drift`)، اسکن سکوت مشترک (`>=1.10s`)، ساخت موازی ۶ تردی پارت‌های `16kbps` اسکریپتیوکس (`~3.4 MB`) -> **`18.80s`** |
| `scan_fillers.py` + `filler_profiles.json` | `C1, C2, C4` | **نسخهٔ v2.3:** اسکن ۶ پروفایله (`P1..P5` آکوستیک + `P6` تپق هجایی/کلمه‌ای `--raw-tx` در `0.02s`) برای **گویندگان** و حالت **`--guest-file`** برای اسکن سکوت/فیلر/تپق **مهمان‌ها**! کش `features_8k_f20.json` + MP3های شماره‌دار SAPI -> **`~20s` سرد / `1.6s` کش** |
| `apply_edits.py` | `A1, C, D2, E1, F` | **نسخهٔ v3.0 (۱۰۰٪ غیرمخرب):** وارد کردن مستقیم فایل‌های اصلی موزیک و مهمان (`WAV/MP3/M4A` بدون ساخت `_norm`/`_trimmed`/`_clean`!)، تریم غیرمخرب با `edit.trim_clip`، گین غیرمخرب هر کلیپ با `clip.gain`، اجرای برش‌ها و دوخت‌های مهمان (`guest_cuts`/`guest_splices`) داخل تایم‌لاین `Guests` + قفل سینک ۵ لاین و فید `10ms` |
| `strip_bleed.py` | `D1, D2` | **نسخهٔ v4.1 (دولایهٔ شکل‌موجی مستقل از گین):** جبران خودکار گین پری‌امپ + کش ۲۰ms + تاییدگر شکل موج `16-tap Toeplitz Causal FIR R²` و `hf10` (تست‌شده تحت اختلاف ۱۸ دسی‌بل گین با خطای `<1.7%`!) + `edit.clear` بدون شیفت و فید `50ms` -> **`12.1s` آنالیز** |
| `level_project.py` | `E2, E3` | **نسخهٔ v2.2:** Solo Active RMS از کش (`0.43s`) + کمپرسور/لیمیتر غیرمخرب گویندگان + کمپرسور/لیمیتر محافظ روی `Guests` (`sc_hpf 85Hz`) و `Music` + لیمیتر `Master` (`-1.5 dB`) + کالیبراسیون بانس ۳۵ ثانیه‌ای -> **`~18s`** |
| `verify_episode.py` | `B2, B3, B4` | چک ۰ سمپل `canon_delta` (`0.002s`) + چک عدم تداخل `Music`/`Guests` + همبستگی شکل موج پیوسته (`>=3.5s`, `0.53s`) + **`--phase-audit`** (`1ms` حذف فاصلهٔ میکروفون `(lag_A+lag_B)/2` برای دریفت زیر ۲۰ms) |
| `sync_timecodes.py` | `A4` | مپ لحظه‌ای `raw <-> live` (`0.10s`) روی اجتماع ۳ لاین + `--query` و `--reverse 38:45:155` |
| `prepare_asset.py` | `A1` | ابزار پشتیبان تبدیل/نرمالایز صرفاً برای فرمت‌های خاصِ ناسازگار یا جایگزینی درجا |

---

## قوانین طلایی (همیشه الزامی)

0. **🛑 خط قرمز مطلق — حفاظت ۴-دروازه‌ای از فایل‌های خام (`raw_guard.py`):**
   - هیچ هوش مصنوعی و هیچ اسکریپتی **هرگز** حق حذف، جابه‌جایی، تغییر نام یا بازنویسی فایل‌های خام (گویندگان، مهمان‌ها، آهنگ‌ها، `assets/`) را ندارد!
   - `ep_init.py` در همان آغاز کار، تمام فایل‌های خام را با `raw_guard.lock_and_record()` روی سیستم‌عامل **Read-Only** قفل و اثرانگشت `SHA-256` ثبت می‌کند؛ `verify_episode.py` در هر مرحله سلامت آن‌ها را تایید می‌کند (`RAW INTEGRITY: OK`).
   - پاکسازی فایل‌های موقت **فقط** داخل `<episode>/scratch/` و از طریق `raw_guard.safe_remove` مجاز است؛ اجرای `Remove-Item -Force` یا `rm -f` یا `attrib -R` روی هر مسیر خارج از `scratch/` مطلقاً ممنوع است.

1. **ساختار ثابت ۵ لاین + `Master` (`A1`):**
   - ۳ لاین مونو گویندگان + **فقط ۱ لاین استریو `Music`** + **فقط ۱ لاین استریو `Guests`** + **۱ لاین `Master`** (با لیمیتر `-1.5 dB`).
   - همیشه با `new_tracks: false` روی `Music` / `Guests` وارد کن؛ هیچ کد ثابتی برای نام لاین یا شماره اپیزود ننویس!

2. **ادیت ۱۰۰٪ غیرمخرب برای مهمان‌ها و موزیک‌ها (`F3, F4, E1`) — ممنوعیت ساخت فایل جدید!**
   - **موزیک‌ها (`F3`):** هرگز فایل آهنگ کوتاه‌شده (`_trimmed.wav`) یا نرمالایزشده (`_norm.wav`) نساز! اصل فایل آهنگ را مستقیم با `file.import_audio` وارد لاین `Music` کن (SoundCraft بومی `WAV/MP3/M4A` را می‌خواند) و شروع از خواندن خواننده، پایان `60..90s` سر ضرب، فید نرم (`edit.fades_create`) و لودنس (`clip.gain -> -17.5 LUFS`) را **غیرمخرب داخل خود SoundCraft** اعمال کن تا دستگیره‌های فایل اصلی همیشه قابل تنظیم باشند.
   - **مهمان‌ها (`F4`):** مهمان‌ها باید **دقیقاً مثل گویندگان استودیو** از نظر شفافیت، سکوت‌های بلند، فیلرها (`P1..P5`) و تپق‌ها (`P6`) ادیت شوند! ابتدا با `scan_fillers.py --guest-file` اسکن کن و سپس با `apply_edits.py` اصل فایل مهمان (و در صورت وجود فایل اصلاحی مثل شعر جایگزین، اصل فایل دوم) را روی لاین `Guests` وارد و تمام برش‌ها (`guest_cuts`)، دوخت‌ها (`guest_splices`)، فیدها و گین (`clip.gain -> -16.0 LUFS`) را **مستقیماً و غیرمخرب روی تایم‌لاین** اعمال کن (صفر فایل دوخته‌شدهٔ یکسره!).

3. **قفل سینک ۰ سمپل + تست فاز (`B1..B4`):**
   - هر برش یا درج ریپل باید همزمان روی تمام ۵ لاین اعمال شود. پس از هر تغییر `.scraft` اجرای `verify_episode.py` الزامی است (`CLIP SYNC: OK` با `drift_errs=0` و `insert_overlaps=0` + `WAVE SYNC: OK <= 15ms` + یک بار `--phase-audit`).

4. **پروفایل‌های روانی گفتار (`C1..C4` در `filler_profiles.json`):**
   - ۶ پروفایل قابل تنظیم (`P1..P5` آکوستیک با سقف سهمیه + `P6_stutter_and_word_restart` برای تپق‌های هجایی/کلمه‌ای روی `--raw-tx`).
   - تایید شنیداری فایل‌های MP3 شماره‌گذاری‌شده با SAPI پیش از برش الزامی است (هرگز «آره/بله/خنده» یا تکرار تأکیدی واقعی حذف نشود).

5. **جایگاه دقیق Strip-Bleed شکل‌موجی (`D1` — `strip_bleed.py v4.1`):**
   - حتماً **بعد از اتمام برش‌های ریپل (`apply_edits.py`)** و **بلافاصله قبل از `level_project.py`** اجرا شود تا بدون شیفت، مستقل از گین میکروفون‌ها (تست‌شده تا `18 dB` اختلاف گین) نشتی و Comb-Filtering را کاملاً حذف کند.

6. **ترنسکرایب عینی و لیست فوری کسری‌ها (`A3, F2`):**
   - پارت‌های `16kbps` (`~3.4 MB`) به Scriptivox بروند (سقف رایگان ۳ فایل = ۹۰ دقیقه) و بخش انتهایی (`tail_*.mp3`) مستقیم با `read_file` ترنسکرایب شود **با ثبت عینی هر تپق با تگ `[تپق: ...]`** (هزینهٔ زمانی `0.0s`).
   - بلافاصله لیست آهنگ‌ها و ویس‌های کسری به کاربر اعلام شود (بدون جستجوی لینک دانلود).

7. **لاگ شفاف هر اپیزود در گیت (`A4`):** تمام مراحل، بازه‌های بررسی‌شده، گلوگاه‌ها و زمان‌های اجرا در **`docs/logs/sepanj_XX_log.md`** (داخل پوشهٔ ردیابی‌شدهٔ گیت — **نه** داخل پوشهٔ خام `episodes/`) ثبت شوند تا تجربیات هر اپیزود دائماً روی گیت‌هاب حفظ شود.

---

## دستورالعمل یک‌خطی اجرای سپنج ۷ به بعد (Turnkey Playbook)

فرض کن `$PY = "python"`، `$SC = "sepanj/podcast/scripts"`، `$PRJ = "sepanj/podcast/episodes/sepanj 7/sepanj 7.scraft"` (پوشهٔ ایگنور در گیت!) و `$SCR = "sepanj/podcast/episodes/sepanj 7/scratch"`:

### فاز ۰: تست سلامت سیستم (فقط بار اول روی سیستم جدید)
```powershell
& $PY "$SC\env_config.py"
```

### فاز ۱: راه‌اندازی کامل اپیزود + رفع دریفت خام + پارت‌های `16kbps` (`~19s`)
```powershell
& $PY "$SC\ep_init.py" --scraft "$PRJ" --scratch "$SCR" --apply-raw-drift
```
- `$SCR\greeting_000_090.mp3` را با `read_file` بشنو و سلام را تمیز + اینترو را غیرمخرب روی `Music` قرار بده.

### فاز ۲: ترنسکرایب (با `[تپق]` در بخش انتهایی) + لیست فوری کسری‌ها
- `seg_00..02.mp3` -> Scriptivox؛ `tail_*.mp3` -> `read_file` مستقیم با ثبت `[تپق: ...]` -> ذخیره در `transcripts\*_transcript.json`.
- لیست کسری‌های آهنگ/مهمان را فوری به کاربر بده.

### فاز ۳: اسکن فیلرها (`P1..P5`) + تپق‌ها (`P6`) برای گویندگان و مهمان‌ها
```powershell
# گویندگان استودیو:
& $PY "$SC\scan_fillers.py" --init-report "$SCR\init_report.json" --scratch "$SCR" --raw-tx "<raw_tx.json>" --top-n 100
# هر ویس مهمان (دقیقاً مثل گویندگان!):
& $PY "$SC\scan_fillers.py" --guest-file "<guest.m4a>" --scratch "$SCR"
```
- فایل‌های `filler_v2_batch_*.mp3`، `stutter_p6_batch_*.mp3` و `guest_*_batch_*.mp3` را با `read_file` تایید کن و کل برش‌ها، `guest_cuts`، `guest_splices` و درج‌های موزیک/مهمان را در یک `plan.json` واحد جمع کن.

### فاز ۴: اعمال یکجای غیرمخرب کل برش‌ها، مهمان‌ها و موزیک‌ها (قفل ۵ لاین)
```powershell
& $PY "$SC\apply_edits.py" --scraft "$PRJ" --plan "$SCR\plan.json" --scratch "$SCR" --init-report "$SCR\init_report.json"
& $PY "$SC\verify_episode.py" --scraft "$PRJ" --init-report "$SCR\init_report.json"
```

### فاز ۵: حذف نشتی شکل‌موجی بدون شیفت (`~12s` آنالیز + اعمال)
```powershell
& $PY "$SC\strip_bleed.py" --scraft "$PRJ" --init-report "$SCR\init_report.json" --scratch "$SCR" --apply
```

### فاز ۶: ترازسازی غیرمخرب گویندگان + محافظت `Guests`/`Music`/`Master` (`~18s`)
```powershell
& $PY "$SC\level_project.py" --scraft "$PRJ" --init-report "$SCR\init_report.json" --scratch "$SCR"
```

### فاز ۷: راستی‌آزمایی نهایی (۰ سمپل + شکل موج + فاز ۱ms) + آپدیت تایم‌کد (`0.10s`)
```powershell
& $PY "$SC\verify_episode.py" --scraft "$PRJ" --init-report "$SCR\init_report.json" --phase-audit
& $PY "$SC\sync_timecodes.py" --scraft "$PRJ" --init-report "$SCR\init_report.json" --raw-tx "<raw_tx.json>" --out-json "<live.json>" --out-srt "<live.srt>"
```
