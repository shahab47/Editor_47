# After Effects Color Workflow (`packages/color-grading/references/after-effects-color-workflow.md`)

> **نقش:** فاز ۵ (اختیاری) — **فقط** زمانی خوانده و اجرا شود که پروژه شامل شات‌های VFX، کامپوزیت، موشن‌گرافیک یا تیتراژ AE (مانند تیتراژ `bistoori/video` در `build_episode_titraj.py`) باشد.

## نقش After Effects
After Effects محل اصلی مدیریت timeline تدوین بلند نیست؛ آن را صرفاً برای compositing، VFX، screen replacement، cleanup، موشن‌گرافیک، تیتراژ و اصلاح اختصاصی شات‌ها به کار ببر. گرید نهایی کل فیلم باید با pipeline مشترک NLE اصلی (Resolve یا Premiere) هماهنگ بماند.

## قبل از کار
1. نسخهٔ دقیق AE و قابلیت‌های Color Management / OCIO / UXP را بررسی کن.
2. Project Settings را بخوان: color engine، OCIO config، working color space، display color space، bit depth (ترجیحاً 16-bit یا 32-bit float برای عملیات نوری).
3. footage interpretation و input color space هر لایه را بررسی کن.
4. از mismatch بین NLE اصلی (Resolve/Premiere) و AE و تبدیل دوباره (`double transform`) جلوگیری کن.
5. برای compositing، عملیات نوری (blur، glow، light wrap، motion blur) را در فضای مناسب (اغلب linear / scene-referred) انجام بده.

## OCIO / ACES
- اگر پروژه OCIO/ACES است، دقیقاً همان config و نسخهٔ مورد توافق پروژه را بارگذاری کن و hash آن را در `color_state.json` ثبت کن.
- `working space`، `display view` و `output transform` را مستقل ثبت کن.
- از انتخاب ACES config متفاوت در AE نسبت به پروژهٔ اصلی خودداری کن.
- پشتیبانی نسخه‌های AE از OCIO/ACES متفاوت است؛ مستندات نسخهٔ نصب‌شده ملاک است.
- لایه‌های **graphics، mattes، depth، alpha و data pass** را به‌عنوان تصویر رنگی معمولی تفسیر نکن (`Preserve RGB` / `Data`).

## عملیات
- اصلاح رنگ اختصاصی شات را از compositing operation جدا نگه دار.
- هر correction برای matching باید با `reference_shot` و scene context انجام شود.
- در صورت استفاده از Dynamic Link یا intermediate render (مانند ProRes 4444 / EXR)، color transform و bit depth را در round-trip تست کن.
- برای `alpha premultiplication`، linearization و blend modes تست‌های جدا اجرا کن.
- در Editor_47 (مثلاً تیتراژ سیاه‌وسفید مهمان در `bistoori/video`): کل کامپوزیت تیتراژ خروجی از پیش‌مسترشده (Slot 3) محسوب می‌شود و در NLE نهایی نباید دوباره تحت Color Group دوربین قرار گیرد.

## اتوماسیون
- از AE UXP API یا ExtendScript (`.jsx` / `aerender.exe`) فقط برای قابلیت‌های مستند نسخه استفاده کن.
- propertyها و تنظیمات color management را قبل و بعد بخوان و log کن.
- اگر پارامتر effect در API در دسترس نیست، ادعای کنترل مستقیم نکن.
- render queue یا خروجی batch باید در مقصد موقت (`scratch/` یا `02_assets/`) با نام نسخه‌دار انجام و پس از QC تأیید شود.

## QC اختصاصی AE
- مقایسهٔ comp در برابر plate
- edge / matte contamination و halo روی لبه‌های alpha
- highlight clipping و gamut
- banding و bit depth
- color consistency با NLE اصلی (Resolve/Premiere)
- frame-by-frame temporal check در بخش‌های متحرک

## ممنوع
- تغییر working space پروژه بدون بررسی تمام footage و comps
- اعمال display LUT داخل comp و دوباره اعمال output transform در خروجی
- flatten کردن فایل اصلی یا حذف لایه‌های قابل‌ویرایش (`.aep` اصلی هرگز overwrite نشود)
