---
name: bistoori-plus-podcast-editor
description: >-
  Non-destructive assembly/editing workflow for "Bistoori Plus" (بیستوری پلاس) solo-guest podcast episodes:
  fixed 9-slot running order (titraj, greeting, empty Bistoori music, intro, opening music, guest/song pairs,
  variable+fixed outro with music bed), per-guest filler/stutter cleanup, music-cadence trimming, loudness
  leveling and zero-raw-modification guarantees. Use whenever the user mentions بیستوری پلاس / Bistoori Plus.
---

# اسکیل پادکست «بیستوری پلاس» — v1.1 (Router)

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
3. **مهمان = گوینده:** `scan_fillers.py --guest-file` (پروفایل‌های `P1..P6`) + تایید شنیداری، سپس `guest_cuts`؛ تکرار تأکیدی واقعی («خیلی خیلی») و «آره/بله/خنده» حذف نمی‌شود.
4. **ترتیب ثابت ۹ slot:** titraj ← greeting ← music_khali ← intro ← opening_music ← guest_i/song_i ← outro_variable ← outro_fixed (+ outro_music). `song_N` می‌تواند `null` باشد.
5. **State-first:** پیش از هر تحلیل ساختاری `project_state.py --check` بزن؛ اگر `fresh` بود ساختار را از `docs/state/<episode>/state.json` بخوان و دوباره کشف نکن.
6. **ادیت دستی انسان:** بعد از هر دست‌کاری در `.scraft` فقط `project_diff.py diff` (۰ توکن) بزن؛ هرگز از صفر شروع نکن و کار دستی را بازنویسی نکن. هر تغییر قانون ⇒ `SKILL.md` + `README.md` + لاگ هم‌زمان.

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

- مهمان/دکتر `-16.0 LUFS` · موزیک `-17.5 LUFS` · سقف پیک `-1.0 dBFS` · لیمیتر `Master` روی `-1.5 dB`.
- آهنگ `60..90s` از ورود خواننده · فید ورود `0.35–0.40s` · فید خروج `3.5s` (`4.5s` برای اوترو) · اورلپ `2.0s`.
- `pad` گفتار↔موزیک `0.35–0.40s` · میکروفید `10–15ms` · سکوت مرده `≤ 0.6s`.
