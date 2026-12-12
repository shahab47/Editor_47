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
2. **راهنمای سیستم و ابزارهای مشترک:** [`atiye/reels/README.md`](../../../atiye/reels/README.md) و [`shared/README.md`](../../../shared/README.md)
3. **کنترل خودکار و اجباری پیش از تحویل خروجی `.srt`:**
   ```powershell
   # تعیین مسیر امن در کنار فایل مبدا (جلوگیری از بازنویسی):
   python atiye/reels/scripts/check_reels_srt.py --resolve-output "<source_path>"

   # اعتبارسنجی کامل فایل .srt نهایی:
   python atiye/reels/scripts/check_reels_srt.py --srt "<output.srt>" --media "<source_path>"
   ```
4. **پروتکل ثبت تجربیات:** هر تغییر قانونی یا تجربهٔ جدید را همزمان در [`atiye/reels/SKILL.md`](../../../atiye/reels/SKILL.md) و [`atiye/reels/docs/logs/`](../../../atiye/reels/docs/logs/) ثبت کنید.
