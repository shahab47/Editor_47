---
name: sepanj-podcast-editor
description: >-
  Fast, zero-drift, 100% non-destructive multitrack podcast editing workflow for Sepanj episodes in SoundCraft.
  Use whenever editing Sepanj projects (sepanj 5, sepanj 6, sepanj 7, etc.) to enforce 5-track+Master
  layout, 5-track sync lock, waveform sync & 1ms phase checking, instant timecode mapping, non-destructive
  guest & music editing, automated podcast loudness leveling, 6-profile filler/stutter removal, and 2-tier
  waveform de-bleeding.
---

# اسکیل ادیت فوق‌سریع، غیرمخرب و پورتابل پادکست سپنج — v4.0 (Router)

> **این فایل یک router است، نه دایرةالمعارف.** فقط قوانین غیرقابل‌مذاکره و نقشهٔ مسیر اینجاست؛ جزئیات در `references/` است و **فقط فایل لازم همان کار** خوانده می‌شود.
> مرجع تک‌خطی همیشگی: [README.md](README.md) · دسته‌بندی `A..F` و نقشهٔ راه: [docs/ROADMAP_TAXONOMY.md](docs/ROADMAP_TAXONOMY.md) · پروتکل حافظه: [shared/docs/project_state_protocol.md](../../shared/docs/project_state_protocol.md)

---

## جدول مسیریابی — فقط همین یک فایل را بخوان

| نوع کار | reference مجاز |
|---|---|
| اجرای کامل اپیزود جدید (فاز ۰..۸) | [references/workflow.md](references/workflow.md) |
| راه‌اندازی سیستم جدید / نقشهٔ ابزارها | [references/tools.md](references/tools.md) |
| درج / جابه‌جایی / حذف / تریم / فید موسیقی | [references/music.md](references/music.md) |
| فیلر، تپق، نفس، سکوت، ویس مهمان | [references/guests-fillers.md](references/guests-fillers.md) |
| سینک ۵ لاین، strip-bleed، verify، فاز | [references/sync-verify.md](references/sync-verify.md) |
| شروع چت روی اپیزود موجود / ادیت دستی انسان / state | [references/state.md](references/state.md) |
| خطای SoundCraft CLI یا رفتار نامشخص ابزار | [references/troubleshooting.md](references/troubleshooting.md) |

> برای یک کار معمولی **حداکثر یک reference** بخوان. اگر کار دو دسته را درگیر کرد (مثلاً جابه‌جایی موزیک + verify)، دو فایل، نه بیشتر.

---

## ۶ قانون غیرقابل مذاکره

1. **🛑 فایل خام هرگز:** هیچ هوش مصنوعی و هیچ اسکریپتی حق حذف، جابه‌جایی، تغییر نام یا بازنویسی فایل‌های خام (گویندگان، مهمان‌ها، آهنگ‌ها، `assets/`) را ندارد. پاک‌سازی فقط داخل `<episode>/scratch/` و با `raw_guard.safe_remove`. جزئیات: [references/tools.md](references/tools.md)
2. **ساختار ثابت ۵ لاین + `Master`:** ۳ لاین مونو گویندگان + یک `Music` استریو + یک `Guests` استریو + `Master` (لیمیتر `-1.5 dB`). همیشه `new_tracks: false`؛ هیچ نام لاین یا شماره اپیزود hard-code نشود.
3. **صفر فایل ساخته‌شده:** هرگز `_trimmed` / `_norm` / `_clean` نساز. تریم، فید و `clip.gain` فقط داخل SoundCraft روی فایل اصلی.
4. **قفل سینک ۰ سمپل:** هر برش/درج باید روی تمام ۵ لاین هم‌زمان اعمال شود و بعد از هر تغییر `.scraft`، `verify_episode.py` اجرا شود. جزئیات: [references/sync-verify.md](references/sync-verify.md)
5. **State-first:** پیش از هر تحلیل ساختاری، `project_state.py --check` بزن. اگر `fresh` بود، ساختار را از `docs/state/<episode>/state.json` بخوان و دوباره کشف نکن. جزئیات: [references/state.md](references/state.md)
6. **تایید شنیداری + لاگ:** هر برش فیلر/تپق/هیئت مهمان فقط بعد از شنیدن پیش‌نمایش؛ و همهٔ مراحل، زمان‌ها و گلوگاه‌ها در `docs/logs/sepanj_XX_log.md` (گیت‌ردیابی‌شده، **نه** داخل `episodes/`) ثبت شود.

---

## Quick start (پنج دستور پرکاربرد)

```powershell
# ۰) سلامت سیستم (فقط سیستم جدید)
python sepanj/podcast/scripts/env_config.py

# ۱) وضعیت پروژه — آیا ساختار قبلاً ثبت‌شده معتبر است؟
python shared/scripts/project_state.py --check --module "sepanj/podcast" --episode "<episode>" --project "<prj.scraft>"

# ۲) همگام‌سازی پس از ادیت دستی انسان (۰ توکن، ~0.15s)
python sepanj/podcast/scripts/project_diff.py diff --scraft "<prj.scraft>" --init-report "<scratch>/init_report.json" --scratch "<scratch>"

# ۳) ثبت snapshot بعد از هر پاس ماشین
python sepanj/podcast/scripts/project_diff.py snapshot --scraft "<prj.scraft>" --scratch "<scratch>" --stage "<stage>"

# ۴) راستی‌آزمایی پس از هر تغییر
python sepanj/podcast/scripts/verify_episode.py --scraft "<prj.scraft>" --init-report "<scratch>/init_report.json"
```

---

## مرز دانش (کجا نوشته می‌شود)

- قوانین این ماژول: همین پوشه (`SKILL.md` + `references/` + `README.md` + `docs/`).
- ابزارها و پروتکل مشترک همهٔ ماژول‌ها: `shared/`.
- فایل‌های خام اپیزود: `episodes/<episode>/` (ایگنور) — **هرگز** راهنما/لاگ/اسکریپت آنجا نوشته نشود.
- فایل‌های ثابت کوچک تکرارشونده (`< 15 MB`): `assets/`.
