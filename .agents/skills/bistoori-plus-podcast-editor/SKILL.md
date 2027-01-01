---
name: bistoori-plus-podcast-editor
description: >-
  Non-destructive assembly/editing workflow for "Bistoori Plus" (بیستوری پلاس) solo-guest podcast episodes:
  fixed 9-slot order (titraj, greeting, empty Bistoori music, intro, opening music, guest/song pairs, variable
  and fixed outro with music bed), per-guest filler/stutter cleanup, music cadence trimming, loudness leveling,
  and durable project-state memory. Use whenever the user mentions بیستوری پلاس / Bistoori Plus.
---

# Bistoori Plus Podcast Editor — entrypoint

> **این فایل فقط دروازه است.** قوانین کامل و Playbook در `bistoori plus/SKILL.md` (router) و جزئیات در `bistoori plus/references/` قرار دارند.
> مرجع تک‌خطی: [bistoori plus/SKILL.md](../../../bistoori%20plus/SKILL.md) · [bistoori plus/README.md](../../../bistoori%20plus/README.md) · پروتکل state: [shared/docs/project_state_protocol.md](../../../shared/docs/project_state_protocol.md)

## قوانین هستهٔ غیرقابل‌مذاکره (۳ خط)

1. **فایل خام هرگز:** `Podcast/<episode>/`، ویس‌ها، آهنگ‌ها و `assets/` حذف/جابه‌جا/بازنویسی نمی‌شوند؛ پاک‌سازی فقط داخل `<episode>/scratch/` با `raw_guard.safe_remove`.
2. **۱۰۰٪ غیرمخرب + ترتیب ثابت ۹ slot:** هرگز `_trimmed`/`_norm`/`_clean` نساز؛ ترتیب titraj ← greeting ← music_khali ← intro ← opening_music ← guest_i/song_i ← outro_variable ← outro_fixed (+ outro_music) حفظ می‌شود.
3. **State-first + سیاست سراسری ASR:** پیش از هر تحلیل ساختاری `project_state.py --check` بزن؛ اگر `fresh` بود ساختار را از `docs/state/<episode>/state.json` بخوان و **دوباره کشف نکن**. برای ترنسکرایب فایل‌های گفتاری همیشه ترتیب **`1. TinyASR → 2. Active AI Model → 3. Whisper`** ([`shared/docs/asr_policy.md`](../../../shared/docs/asr_policy.md) · `shared/scripts/asr_transcribe.py`) اجرا می‌شود.

## جدول مسیریابی — فقط فایل لازم همان کار

| نوع کار | reference مجاز |
|---|---|
| ترتیب ۹ slot، `episode.json`، `build_plan.py`، نام‌گذاری فایل‌ها | [bistoori plus/references/assembly.md](../../../bistoori%20plus/references/assembly.md) |
| آهنگ مهمان، کادانس، فید `exponential`، اوترو و ducking | [bistoori plus/references/music.md](../../../bistoori%20plus/references/music.md) |
| فیلر/تپق/نفس مهمان، `pad`، تراز `-16.0 LUFS` | [bistoori plus/references/guests.md](../../../bistoori%20plus/references/guests.md) |
| شروع چت روی اپیزود موجود / ادیت دستی انسان / state | [bistoori plus/references/state.md](../../../bistoori%20plus/references/state.md) |
| خطای SoundCraft CLI یا رفتار نامشخص ابزار | [bistoori plus/references/troubleshooting.md](../../../bistoori%20plus/references/troubleshooting.md) |

> برای یک کار معمولی **حداکثر یک reference** بخوان؛ فقط اگر کار واقعاً چند دسته را درگیر کرد دو فایل، نه بیشتر.

## Quick start

```powershell
# ۰) سلامت سیستم (فقط روی سیستم جدید)
python "bistoori plus/scripts/env_config.py"

# ۱) وضعیت پروژه — آیا ساختار ثبت‌شده معتبر است؟
python shared/scripts/project_state.py --check --module "bistoori plus" --episode "<episode>" --project "<episode>.scraft"

# ۲) تایم‌لاین ۹-slotی + لیست فوری کسری‌ها
python "bistoori plus/scripts/build_plan.py" --episode "bistoori plus/Podcast/<Episode Name>"
```

> این ماژول **سینک/دریفت/فاز، Strip-Bleed، `ep_init` و verify سه‌میکروفونی ندارد** (تک‌منبع سولو). اگر کاربر این موارد را خواست، احتمالاً پروژهٔ سپنج است.
