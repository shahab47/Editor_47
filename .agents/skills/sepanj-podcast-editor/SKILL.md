---
name: sepanj-podcast-editor
description: >-
  Fast, zero-drift, 100% non-destructive multitrack podcast editing for Sepanj (سپنج) episodes in SoundCraft:
  5-track+Master layout, 5-track sync lock, waveform sync and phase audit, filler/stutter cleanup with audible
  approval, music placement on vocal entry + cadence ending, loudness leveling, waveform de-bleeding, and
  durable project-state memory. Use whenever the user mentions سپنج / Sepanj podcast episode 5, 6, 7, or an
  existing sepanj .scraft project.
---

# Sepanj Podcast Editor — entrypoint

> **این فایل فقط دروازه است.** قوانین کامل و دستورها در `sepanj/podcast/SKILL.md` (router) و جزئیات در `sepanj/podcast/references/` قرار دارند.
> مرجع تک‌خطی: [sepanj/podcast/SKILL.md](../../../sepanj/podcast/SKILL.md) · [sepanj/podcast/README.md](../../../sepanj/podcast/README.md) · پروتکل state: [shared/docs/project_state_protocol.md](../../../shared/docs/project_state_protocol.md)

## قوانین هستهٔ غیرقابل‌مذاکره (۳ خط)

1. **فایل خام هرگز:** هیچ فایل ورودی (صدا، `assets/`) حذف/جابه‌جا/بازنویسی نمی‌شود؛ پاک‌سازی فقط داخل `<episode>/scratch/` با `raw_guard.safe_remove`.
2. **ساختار ثابت:** ۳ لاین مونو گویندگان + `Music` + `Guests` + `Master`؛ همیشه `new_tracks: false`، صفر فایل ساخته‌شده (`_trimmed`/`_norm` ممنوع).
3. **State-first + سیاست سراسری ASR:** پیش از هر تحلیل ساختاری `project_state.py --check` بزن؛ اگر `fresh` بود ساختار را از `docs/state/<episode>/state.json` بخوان و **دوباره کشف نکن**. برای ترنسکرایب همیشه ترتیب **`1. TinyASR → 2. Active AI Model → 3. Whisper`** ([`shared/docs/asr_policy.md`](../../../shared/docs/asr_policy.md) · `shared/scripts/asr_transcribe.py`) اجرا می‌شود.

## جدول مسیریابی — فقط فایل لازم همان کار

| نوع کار | reference مجاز |
|---|---|
| درج / جابه‌جایی / حذف / تریم / فید موسیقی | [sepanj/podcast/references/music.md](../../../sepanj/podcast/references/music.md) |
| فیلر، تپق، نفس، سکوت، ویس مهمان | [sepanj/podcast/references/guests-fillers.md](../../../sepanj/podcast/references/guests-fillers.md) |
| سینک ۵ لاین، strip-bleed، verify، فاز | [sepanj/podcast/references/sync-verify.md](../../../sepanj/podcast/references/sync-verify.md) |
| شروع چت روی اپیزود موجود / ادیت دستی انسان / state | [sepanj/podcast/references/state.md](../../../sepanj/podcast/references/state.md) |
| راه‌اندازی سیستم جدید / نقشهٔ ابزارها | [sepanj/podcast/references/tools.md](../../../sepanj/podcast/references/tools.md) |
| اجرای کامل اپیزود جدید (فاز ۰..۸) | [sepanj/podcast/references/workflow.md](../../../sepanj/podcast/references/workflow.md) |
| خطای SoundCraft CLI یا رفتار نامشخص ابزار | [sepanj/podcast/references/troubleshooting.md](../../../sepanj/podcast/references/troubleshooting.md) |

> برای یک کار معمولی **حداکثر یک reference** بخوان؛ فقط اگر کار واقعاً چند دسته را درگیر کرد دو فایل، نه بیشتر.

## Quick start

```powershell
# ۰) سلامت سیستم (فقط روی سیستم جدید)
python sepanj/podcast/scripts/env_config.py

# ۱) وضعیت پروژه — آیا ساختار ثبت‌شده معتبر است؟
python shared/scripts/project_state.py --check --module "sepanj/podcast" --episode "<episode>" --project "<prj.scraft>"

# ۲) همگام‌سازی پس از ادیت دستی انسان (۰ توکن، ~0.15s)
python sepanj/podcast/scripts/project_diff.py diff --scraft "<prj.scraft>" --init-report "<scratch>/init_report.json" --scratch "<scratch>"
```

## وضعیت فعلی اپیزودها

`sepanj/podcast/docs/state/sepanj6/STATE.md` نمای انسانی وضعیت آخرین اپیزود است (لاین‌ها، قطعات موسیقی، آخرین تغییر ماشین/انسان). قبل از هر تحلیل، همین را بخوان.
