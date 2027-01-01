---
name: atiye-reels
description: >-
  Instagram Reels Persian subtitle (.srt) production workflow for Atiye Online
  (`atiye/reels/`). Triggers whenever the user asks to subtitle, segment, or
  validate an Instagram Reel audio/video clip for Atiye Online or Reels .srt.
---

# اسکیل `atiye-reels` (مسیر‌یاب تک‌مرجعی)

> **مرجع واحد و کامل قوانین (Single Source of Truth):**
> برای جلوگیری از هرگونه تعارض یا دوگانگی در نسخه‌ها، متن کامل دستورالعمل، قوانین دقیق زمان‌بندی/تک‌خطی و مستندات تکمیلی مستقیماً در ماژول پروژه نگهداری می‌شود:

1. **ابتدا کامل بخوانید:** [`atiye/reels/SKILL.md`](../../../atiye/reels/SKILL.md)
2. **سیاست سراسری ۳-سطحی تبدیل گفتار به متن (ASR):** [`shared/docs/asr_policy.md`](../../../shared/docs/asr_policy.md) (`1. TinyASR → 2. Active AI Model → 3. Whisper` با `shared/scripts/asr_transcribe.py`)
3. **راهنمای سیستم و ابزارهای مشترک:** [`atiye/reels/README.md`](../../../atiye/reels/README.md) و [`shared/README.md`](../../../shared/README.md)
3. **کنترل خودکار و اجباری پیش از تحویل خروجی `.srt`:**
   ```powershell
   # تعیین مسیر امن در کنار فایل مبدا (جلوگیری از بازنویسی):
   python atiye/reels/scripts/check_reels_srt.py --resolve-output "<source_path>"

   # اعتبارسنجی کامل فایل .srt نهایی:
   python atiye/reels/scripts/check_reels_srt.py --srt "<output.srt>" --media "<source_path>"
   ```
4. **پروتکل ثبت تجربیات:** هر تغییر قانونی یا تجربهٔ جدید را همزمان در [`atiye/reels/SKILL.md`](../../../atiye/reels/SKILL.md) و [`atiye/reels/docs/logs/`](../../../atiye/reels/docs/logs/) ثبت کنید.

## Routing & State

| نوع کار | چه چیزی بخوان |
|---|---|
| قوانین زیرنویس، زمان‌بندی، تک‌خطی و شکست جمله | [`atiye/reels/SKILL.md`](../../../atiye/reels/SKILL.md) (فقط همین یک فایل) |
| اعتبارسنجی `.srt`، مسیر خروجی امن، خطای ابزار | [`atiye/reels/README.md`](../../../atiye/reels/README.md) + `python atiye/reels/scripts/check_reels_srt.py --selftest` |
| کالرگریدینگ | در **فاز ۱ (فقط `.srt`) اجرا و پرسیده نمی‌شود**؛ در **فاز ۲ (تدوین/رندر ویدیو)** تابع دروازهٔ Opt-In در [`shared/docs/color_grading_policy.md`](../../../shared/docs/color_grading_policy.md) است |

- اگر برای همین کلیپ `docs/state/<clip>/state.json` موجود و `fresh` است، ورودی‌ها را دوباره تحلیل نکن (این ماژول فعلاً state نمی‌نویسد؛ قاعده برای آینده است).
- پروتکل حافظه: [`shared/docs/project_state_protocol.md`](../../../shared/docs/project_state_protocol.md) · خطاهای تأییدشدهٔ CLI: [`shared/docs/soundcraft_cli_notes.md`](../../../shared/docs/soundcraft_cli_notes.md)
- دو خطای پیاپی در یک دستور ⇒ توقف و گزارش به کاربر.
