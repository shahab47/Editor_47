# Delivery & Archive (`packages/color-grading/references/delivery-archive.md`)

> **نقش:** فاز ۷ — تحویل استاندارد و آرشیو قابل‌بازگشت (برگرفته از `delivery-archive` + انطباق با قوانین گیت/خام Editor_47).

## پیش‌شرط الزامی
فقط زمانی اجرا شو که QC در `color_state.json` وضعیت **`PASS`** (یا **`CONDITIONAL`** با پذیرش صریح کاربر) داشته باشد.

## تحویل (`Deliverables`)
- تولید خروجی دقیقاً مطابق مشخصات `deliverable`: resolution، frame rate، codec، bit depth، chroma subsampling، audio layout و target color space.
- نام‌گذاری استاندارد و نسخه‌دار (هرگز فایل خروجی قبلی تأییدشده یا فایل خام را overwrite نکن).
- تفکیک فایل `master` از نسخه‌های مخصوص پلتفرم‌ها (مثلاً یوتیوب `16:9` vs ریلز `9:16` یا نسخهٔ `1 Mbps` سپنج).
- **خروجی همیشه از روی timeline/source اصلی گرفته شود، هرگز از پروکسی!**
- بلافاصله پس از render، با `ffprobe` مشخصات `color_primaries`، `color_transfer`، `color_space`، `color_range`، نرخ فریم، رزولوشن، مدت و صدا را بررسی کن.

## آرشیو (`Archive` — منطبق با مرز گیت/محلی Editor_47)
- **در پوشهٔ محلی اپیزود (`03_project/` و `05_exports/` و `scratch/color_grading/` — ایگنور در گیت):**
  - فایل پروژهٔ نهایی و نسخهٔ checkpoint قبلی (`.drp` / `.prproj` / `.aep` / `.fcproj`)
  - مانفیست خام و checksumها (`scratch/_raw_manifest.json`)
  - مانفیست پروکسی/ترنسکود
  - LUTهای `.cube` / CDL / OCIO config و hash آن‌ها (`03_project/davinci/luts/` یا معادل)
  - `color_state.json` کامل (شامل `cameras`, `scenes`, `shots`, `changes`, `qc`, `checkpoints`)
  - شیت‌های شواهد بصری و اسکوپ (`before_after_scopes_proof.jpg`, `contact_sheet.jpg`) و checksum فایل‌های خروجی
- **در مسیر گیت‌ردیابی‌شده (`<module>/docs/logs/` و در صورت وجود `<module>/docs/state/<episode>/`):**
  - خلاصهٔ تصمیمات فنی/هنری و درس‌آموخته‌های رنگی در لاگ اپیزود (`<module>/docs/logs/<episode>_log.md`)
  - فایل سبک تصمیم (`color_grading_decision.json` — زیر ۱ کیلوبایت، بدون مسیرهای مطلق یا فایل سنگین!) تا در چت‌ها و سیستم‌های بعدی وضعیت تصمیم و QC محفوظ بماند.
  - اگر LUT دائمی برند (زیر `15 MB` و مشترک همهٔ اپیزودها، مثل `Bistoori_Teaser_Mafia_Noir.cube`) ساخته شد، فقط آن در `<module>/assets/luts/` ذخیره می‌شود.

## بازگشت‌پذیری (`Rollback & Relinkability`)
- هیچ source خامی حذف یا overwrite نشود (`raw_guard.py`).
- checkpointهای کلیدی (`pre_grade`, `post_match`, `final_qc_pass`) حفظ شوند.
- فهرست وابستگی‌ها (`LUT`، فونت، OCIO config و مجوز استفاده) ثبت شود تا پروژه روی سیستم دیگر ۱۰۰٪ قابل relink باشد.
- در صورت فعال‌کردن MCP در این نشست (مثلاً `davinci-resolve`)، در پایان کار آن را غیرفعال کن (`agy mcp disable "davinci-resolve"`).

## خروجی نهایی به کاربر
- مسیر فایل(های) تحویلی + تأیید `ffprobe` (رنگ، رزولوشن، فریم‌ریت، صدا)
- مسیر آرشیو LUT/پروژه و آخرین Rollback Checkpoint
- خلاصهٔ گزارش QC و موارد پذیرش مشروط (در صورت وجود)
