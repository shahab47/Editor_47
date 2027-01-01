# Color Science & Policy (`packages/color-grading/references/color-science-policy.md`)

> **نقش:** فاز ۲ و ۳ (برگرفته از `color-science-policy` + سازگاری با DaVinci Resolve / Premiere / AE / Remotion در Editor_47)

## مأموریت
یک مسیر رنگی (`input → working → output`) قابل‌ردیابی برای کل پروژه تعریف کن. **هیچ LUT یا transform بدون شناخت فضای ورودی و خروجی اعمال نشود.**

## تصمیم‌های لازم پیش از گرید
- **هدف خروجی (`deliverable`):** SDR/HDR، Rec.709 (گاما 2.4 یا Scene/Rec.709-A)، Rec.2020/HLG/PQ، P3 یا مقصد دیگر.
- **فضای کاری (`working_space`) و bit depth پردازش.**
- **ورودی هر دوربین/asset:** camera Log (S-Log3, C-Log3, V-Log, Apple Log)، RAW، Rec.709، HLG، PQ یا `unknown`.
- **مسیر تبدیل:** `input → working → output`.
- **محل اعمال `creative look` (لایه/نود جدا)** و محل اعمال `output transform`.
- **مدیریت غیرتصویری‌ها و برندینگ:** stills، گرافیک‌ها (`.psd`, `.png`)، کانال `alpha`، data passes، و **اسلات‌های برند از پیش‌مسترشده** (اینترو، تیتراژ، اوترو، واترمارک `V2`، تایتل `V3` در Editor_47) — **این موارد هرگز نباید وارد Color Group دوربین یا Input Transform دوربین شوند!**

## اصول غیرقابل‌مذاکره
- `Scene-referred` و `display-referred` را مخلوط نکن.
- `Input transform`، `look transform` و `output transform` سه نقش کاملاً متفاوت دارند و باید مستقل از هم خاموش/روشن شوند.
- از ACES/OCIO یا color management بومی نرم‌افزار (مانند DaVinci YRGB Color Managed / Wide Gamut یا Premiere native) استفاده کن؛ انتخاب را با قابلیت‌های واقعی نرم‌افزار و نوع پروژه تطبیق بده.
- برای ACES نسخهٔ config و transform ID را ثبت کن؛ برای OCIO مسیر config file و hash آن را ثبت کن (`color_pipeline.ocio_config_hash`).
- **گیت ضد Double-Transform:** از تبدیل دوبارهٔ footageای که قبلاً به Rec.709 تبدیل شده (یا دوربین موبایل Rec.709 است) اکیداً جلوگیری کن و نتیجه را در `color_pipeline.double_transform_check` ثبت کن.
- **LUT فنی دوربین را با creative LUT اشتباه نگیر** (مثلاً در `bistoori/video` کالیبراسیون فنی دوربین در `Group Pre-Clip` می‌نشیند و `Bistoori_Teaser_Mafia_Noir.cube` به‌عنوان creative look جداگانه روی `Clip Node` تیزر).
- برای camera RAW اجازه بده decode controls پیش از grading انجام شود.
- white balance correction و exposure normalization در مسیر فنی (`technical baseline`) قرار بگیرد؛ look در لایه/نود جدا.

## راهنمای انتخاب Pipeline بر اساس NLE و نوع پروژه
بهترین گزینهٔ مطلق وجود ندارد؛ بر اساس پروژه انتخاب کن:
- **پروژه‌های DaVinci Resolve Studio (پادکست‌های ویدیویی `bistoori/video` و `sepanj/video`):**
  - اگر تمام دوربین‌ها `Rec.709` هستند: `DaVinci YRGB (Timeline Rec.709 Gamma 2.4)` + کالیبراسیون فیزیکی/اسکوپی در `Group Pre-Clip` + creative look در `Clip Node` (ساده، سریع، بدون ریسک double-transform روی گرافیک‌های برند).
  - اگر دوربین‌های Log/RAW یا ترکیب HDR/SDR داریم: `DaVinci YRGB Color Managed (DaVinci Wide Gamut / Intermediate)` یا `CST Node` (Input CST ← Grading ← Output CST) با ثبت دقیق IDT/ODT هر دوربین.
- **پروژه‌های چندنرم‌افزاری / VFX / نیازمند interchange (Resolve/Premiere ↔ AE):** `ACES` / `OCIO` مزیت استانداردسازی دارد (یک منبع حقیقت، بدون تبدیل تکراری در هر دو برنامه).
- **پروژهٔ کاملاً Premiere با فرمت‌های پشتیبانی‌شده:** Color Management بومی Premiere اغلب ساده‌تر و مطمئن‌تر است.
- **پروژهٔ گرافیکی/پوستری (`sepanj/video` PSD یا `reels/voice_type_1` Remotion):** صرفاً `display-referred sRGB/Rec.709` — هیچ تبدیل Log/ACES بی‌مورد اجرا نکن!
- اگر پروژه از قبل pipeline تثبیت‌شده دارد، بدون دلیل فنی قانع‌کننده مهاجرت نکن.

## Look Design
Look را از mood، ژانر، منابع نور، زمان، پوست، wardrobe، production design و مرجع هنری کاربر استنتاج کن. نورهای رنگی عمدی (مانند نور پس‌زمینهٔ آبی/کهربایی استودیو) را خنثی نکن. پوست افراد مختلف را به یک hue ثابت تحمیل نکن.

## خروجی (ثبت در `color_state.json`)
- `color_pipeline` (`working_space`, `input_transform_policy`, `output_transform`, `look_id`, `double_transform_check`)
- جدول per-camera input transform
- فهرست LUT / CDL / OCIO و مجوز/مسیر آن‌ها
- تفکیک روشن `baseline correction policy` از `creative look policy` (Gate 3)
