---
name: bistoori-plus-podcast-editor
description: >-
  Non-destructive assembly/editing workflow for "Bistoori Plus" (بیستوری پلاس) solo-guest podcast episodes:
  fixed 9-slot running order (titraj, greeting, empty Bistoori music, intro, opening music, guest/song pairs,
  variable+fixed outro with music bed), per-guest filler/stutter cleanup, music-cadence trimming, loudness
  leveling and zero-raw-modification guarantees. Use whenever the user mentions بیستوری پلاس / Bistoori Plus.
---

# اسکیل پادکست «بیستوری پلاس» — v1.2 (Router)

> **این فایل router است، نه دایرةالمعارف.** فقط قوانین غیرقابل‌مذاکره و نقشهٔ مسیر اینجاست؛ جزئیات در `references/` است و **فقط فایل لازم همان کار** خوانده می‌شود.
> مرجع نصب: [README.md](README.md) · قانون تک‌مرجعی: راهنما/لاگ/اسکریپت هرگز داخل `Podcast/` نوشته نمی‌شود؛ لاگ‌ها در `docs/logs/bistoori_plus_XX_log.md` (گیت‌ردیابی‌شده).

## تفاوت با سپنج

| | سپنج | بیستوری پلاس |
|---|---|---|
| گویندگان | ۳ میکروفون هم‌زمان، یک ضبط طولانی | **سولو:** هر قطعه یک فایل جدا (دکتر سیامک شایان‌امین + هر مهمان) |
| ساختار | ادیت درون یک ضبط + درج موزیک/مهمان | **مونتاژ ترتیبی** قطعات (بدون ضبط پایه) |
| سینک/دریفت/فاز، Strip-Bleed، `ep_init`، `verify` سه‌میکروفونی | الزامی | **حذف شد** (معنی ندارد؛ تک‌منبع) |
| فیلر/تپق، موزیک (کادانس)، لول، حفاظت خام، لاگ، ۰ فایل ساخته‌شده | دارد | **عیناً حفظ شد** |

## ۶ قانون هستهٔ غیرقابل‌مذاکره

1. **🛑 فایل خام:** `Podcast/<episode>/`، ویس‌ها، آهنگ‌ها و `assets/` هرگز حذف/جابه‌جا/تغییر نام/بازنویسی نمی‌شوند؛ پاک‌سازی فقط داخل `<episode>/scratch/` با `raw_guard.safe_remove`.
2. **۱۰۰٪ غیرمخرب:** هرگز `_trimmed`/`_norm`/`_clean` نساز؛ تریم، فید و `clip.gain` فقط داخل `.scraft` روی فایل اصلی.
3. **مهمان = گوینده + تفکیک قطعی مونو گفتار / استریو موسیقی:** `scan_fillers.py --guest-file` (پروفایل‌های `P1..P6`) + تایید شنیداری، سپس `guest_cuts`؛ تکرار تأکیدی واقعی («خیلی خیلی») و «آره/بله/خنده» حذف نمی‌شود. تمام لاین‌های گفتار (`Host`/`Guests`/`Titraj Voices`) **مونو** هستند (`|L-R| ≤ 0.5 dB`) و در مقابل **تمام لاین‌های موسیقی (`Music`/`Titraj Music`/`Outro Music`) باید همیشه استریوی ۲کانالهٔ واقعی (`Stereo`, `pan=[-1.0, 1.0]`)** باقی بمانند تا استریو ایمیجینگ و فضاسازی موسیقی از دست نرود (هرگز مونو یا به `.L`/`.R` تقسیم نشوند). هر دو با `shared/scripts/speech_mono_audit.py --scraft` کنترل می‌شوند؛ استاندارد کامل و تراز صفر-توکن زیرصدا در [`shared/docs/audio_standards.md`](../shared/docs/audio_standards.md) و `shared/scripts/music_bed_level.py`.
4. **ترتیب ثابت ۹ slot:** titraj (قبل از greeting؛ **شنیدن کامل همهٔ مهمان‌ها پیش از گزینش**، **هارمونی روایی چندپرده‌ای** [نه صرفاً ترتیب خام مهمان‌ها]، **ممنوعیت مطلق ضمایر گنگ** مثل «این خاطره/اون روز/این ترانه» و معرفی‌های رزومه‌ای، **تلرانس انعطاف‌پذیر در طول کلیپ‌ها** برای بهترین روایت، **هر نقل‌قول یک کلیپ مستقل و غیرمخرب از فایل اصلی با جملهٔ ۱۰۰٪ کامل** — ممنوعیت ادغام در یک فایل WAV — فاصلهٔ `~0.85s`، موسیقی آرام ایرانی + **`FabFilter Pro-MB` سایدچین با باس `Titraj_SC`**) ← greeting ← music_khali (**شروع فوری:** تریم سکوت ابتدا + فاصلهٔ `≤ 0.12s`) ← intro ← **opening_music (الزامی: همیشه بین مقدمهٔ دکتر شایان‌امین و مهمان اول باید یک آهنگ قرار بگیرد)** ← guest_i/song_i (**چیدمان یکی‌درمیان خانم/آقا در صورت امکان**) ← outro_variable ← outro_fixed (+ outro_music؛ قابل حذف در اپیزود ویژه با دستور کاربر). `song_N` می‌تواند `null` باشد و فهرست مهمان‌های بدون آهنگ باید گزارش شود.
5. **State-first + سیاست سراسری ۳-سطحی ASR + دوقلوی JSON (هر فایل فقط یک‌بار گوش داده شود):** پیش از هر تحلیل یا گوش‌دادن به فایل خام، `project_state.py --check`، `scraft_twin.py sync` و `media_twin.py status` بزن؛ اگر فایل `SKIP_LISTEN` بود دیگر به صوت خام گوش نده و اطلاعات را از JSON بخوان. برای تبدیل گفتار به متن فایل‌های گفتاری (مهمان‌ها/مقدمه) مطابق [`shared/docs/asr_policy.md`](../shared/docs/asr_policy.md) همیشه با ترتیب **`1. TinyASR` ← `2. مدل هوش مصنوعی فعال` ← `3. Whisper`** (`shared/scripts/asr_transcribe.py --episode "<ep>"`) عمل کن. برای کات‌ها از `snap_cut.py`، برای بازبینی تغییرات از `smart_bounce.py --from-last-diff`، برای اسکن یک‌جای مهمان‌ها از `scan_fillers.py --batch-dir` و برای جابه‌جایی/ویرایش بدون آسیب به ادیت دستی از `scraft_ops.py` استفاده کن (مرجع: [shared/docs/json_twin_protocol.md](../shared/docs/json_twin_protocol.md)).
6. **ادیت دستی انسان و هم‌زمانی ایمن (Concurrent Co-Editing Safety):** بعد از هر دست‌کاری کاربر در `.scraft`، بلافاصله `scraft_twin.py sync` (و `project_diff.py diff`) بزن تا تغییرات دستی او با `actor="human"` و نقشهٔ `raw ↔ live` ثبت شود؛ هرگز از صفر شروع نکن و کار دستی را بازنویسی نکن. **هر زمان کاربر هم‌زمان روی پروژهٔ `.scraft` کار می‌کند، ایجنت حق تغییر/بازنویسی `.scraft`، `episode.json`، `edit_plan.json` یا `state.json` را ندارد** — تمام پیش‌نمایش‌ها و نقشه‌های تغییر را فقط در `scratch/` آماده کند و تنها پس از ذخیره و بستن فایل توسط کاربر با `scraft_ops.py` اعمال نماید. هر تغییر قانون ⇒ `SKILL.md` + `README.md` + لاگ هم‌زمان.

## جدول مسیریابی — فقط همین یک فایل را بخوان

| نوع کار | reference مجاز |
|---|---|
| ترتیب ۹ slot، `episode.json`، `build_plan.py`، نام‌گذاری فایل‌ها | [references/assembly.md](references/assembly.md) |
| آهنگ مهمان، کادانس، فید `exponential`، اوترو و ducking | [references/music.md](references/music.md) |
| فیلر/تپق/نفس مهمان، `pad`، تراز `-16.0 LUFS` | [references/guests.md](references/guests.md) |
| شروع چت روی اپیزود موجود / ادیت دستی / `state` | [references/state.md](references/state.md) |
| خطای SoundCraft CLI یا رفتار نامشخص ابزار | [references/troubleshooting.md](references/troubleshooting.md) |

> برای یک کار معمولی **حداکثر یک reference** بخوان. اگر کار دو دسته را درگیر کرد، دو فایل، نه بیشتر.

## Quick start

```powershell
# ۰) سلامت سیستم (فقط سیستم جدید)
python "bistoori plus/scripts/env_config.py"

# ۱) وضعیت پروژه — آیا ساختار ثبت‌شده معتبر است؟
python shared/scripts/project_state.py --check --module "bistoori plus" --episode "<episode>" --project "<episode>.scraft"

# ۲) تایم‌لاین ۹-slotی + لیست کسری‌ها
python "bistoori plus/scripts/build_plan.py" --episode "bistoori plus/Podcast/<Episode Name>"
```

## اعداد ثابت (خلاصه)

- مهمان/دکتر `-16.0 LUFS` (مونو) · موزیک مستقل `-17.5 LUFS` (استریو) · **زیرصدای گفتار** (`music_bed_level.py`): خلوت `-30..-34 LUFS` (`-32..-36 dBFS RMS`) / اوترو استاندارد `-34..-36 LUFS` (`-36..-38 dBFS RMS`) / شلوغ `-36..-38 LUFS` · سقف پیک `-1.0 dBFS` · لیمیتر `Master` روی `-1.5 dB`.
- آهنگ `60..90s` از ورود خواننده · فید ورود `0.35–0.40s` · فید خروج `3.5s` (`4.5s` برای اوترو) · اورلپ `2.0s`.
- `pad` گفتار↔موزیک `0.35–0.40s` · میکروفید `10–15ms` · سکوت مرده `≤ 0.6s`.
