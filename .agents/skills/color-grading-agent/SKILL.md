---
name: color-grading-agent
description: >-
  Universal opt-in color grading orchestrator router for ALL Editor_47 video projects (bistoori/video,
  sepanj/video, reels, atiye/reels Phase 2, and any future video edit). Enforces the mandatory 1-time
  user Opt-In Gate ("می‌خوای کالر گریدینگ هم انجام بشه یا نه؟" via shared/scripts/color_grading_gate.py),
  eliminates redundant work (reuses raw_guard manifests, proxies, ffprobe cache, and skips inapplicable
  stages), and lazy-loads only the needed modular specs from packages/color-grading/ (DaVinci Resolve
  Studio, Premiere Pro, After Effects, ACES/OCIO, multicam matching, motion-aware grading, independent QC).
---

# Color Grading Agent — Skill Router (`@editor47/color-grading`)

> **مرجع تک‌مرجعی (Single Source of Truth):** تمام دستورالعمل‌ها، قراردادها و مراجع ماژولار در پکیج عمومی [`packages/color-grading/`](../../../packages/color-grading/README.md) نگهداری می‌شوند تا در مکالمات غیرتصویری هیچ سربار توکنی ایجاد نشود.

## پیش‌شرط اجباری (همیشه اول همین ۲ خط!)
1. **چک دروازهٔ Opt-In (۰ توکن):**
   ```powershell
   python shared/scripts/color_grading_gate.py status --episode-dir "<EPISODE_DIR>"
   ```
   - اگر `DECLINED` ← توقف تمیز و رد کردن کالرگریدینگ (هرگز دوباره نپرس).
   - اگر `PENDING` ← **فقط یک‌بار** از کاربر بپرس که آیا می‌خواهد کالرگریدینگ انجام شود یا نه (`خیر` / `فنی و تطبیق دوربین` / `فنی + Look خلاقانه`) و پاسخ را بلافاصله با `color_grading_gate.py decide ...` ثبت کن.
   - اگر `ACCEPTED` ← `color_grading_gate.py plan --episode-dir "<EPISODE_DIR>" ...` را اجرا کن و فقط فایل‌های مرجعِ `REQUIRED` را بخوان.
2. **خواندن ارکستراتور اصلی:** [`packages/color-grading/SKILL.md`](../../../packages/color-grading/SKILL.md)

## جدول مسیریابی تنبل (`Lazy-Load Routing` — در هر مرحله حداکثر ۱ فایل بخوان!)

| نیاز / مرحلهٔ فعال در `plan` | فایل مرجع برای خواندن |
|---|---|
| سیاست سراسری Opt-In و ماتریس پروژه‌ها | [`shared/docs/color_grading_policy.md`](../../../shared/docs/color_grading_policy.md) |
| ارکستراتور، State Machine و دروازه‌ها | [`packages/color-grading/SKILL.md`](../../../packages/color-grading/SKILL.md) |
| فاز ۰ و ۲: `ffprobe`، Conform، VFR/HDR/Log | [`packages/color-grading/references/project-intake-conform.md`](../../../packages/color-grading/references/project-intake-conform.md) |
| فاز ۱: تحلیل صحنه، نور و Camera Map | [`packages/color-grading/references/scene-camera-analysis.md`](../../../packages/color-grading/references/scene-camera-analysis.md) |
| فاز ۲ و ۳: Color Science، ACES/OCIO و Look | [`packages/color-grading/references/color-science-policy.md`](../../../packages/color-grading/references/color-science-policy.md) |
| فاز ۴: تطبیق چنددوربینه *(فقط `≥ 2` دوربین/ستاپ)* | [`packages/color-grading/references/shot-camera-matching.md`](../../../packages/color-grading/references/shot-camera-matching.md) |
| فاز ۴: دوربین متحرک/نور متغیر *(در ثابت رد شود)* | [`packages/color-grading/references/motion-aware-grading.md`](../../../packages/color-grading/references/motion-aware-grading.md) |
| فاز ۵: اجرای **DaVinci Resolve Studio** *(اولویت ۱)* | [`packages/color-grading/references/davinci-resolve-color-workflow.md`](../../../packages/color-grading/references/davinci-resolve-color-workflow.md) |
| فاز ۵: اجرای **Adobe Premiere Pro** | [`packages/color-grading/references/premiere-color-workflow.md`](../../../packages/color-grading/references/premiere-color-workflow.md) |
| فاز ۵: شات‌های VFX/تیتراژ **After Effects** *(فقط در نیاز)* | [`packages/color-grading/references/after-effects-color-workflow.md`](../../../packages/color-grading/references/after-effects-color-workflow.md) |
| فاز ۶: کنترل کیفیت مستقل (`QC` و Rollback) | [`packages/color-grading/references/quality-control.md`](../../../packages/color-grading/references/quality-control.md) |
| فاز ۷: تحویل نهایی و آرشیو | [`packages/color-grading/references/delivery-archive.md`](../../../packages/color-grading/references/delivery-archive.md) |
| قراردادها (Roadmap / Decision Policy / Test Matrix / Schema) | [`packages/color-grading/shared/`](../../../packages/color-grading/shared/ROADMAP.md) |

- **خط قرمز:** هیچ فایل خامی overwrite نشود (`raw_guard.py`)؛ اسلات‌های برند و گرافیک (`Intro/Titraj/Outro/V2/V3`) هرگز وارد Color Group دوربین نشوند؛ دو شکست پیاپی QC یا ابزار ⇒ توقف فوری و گزارش به کاربر.
