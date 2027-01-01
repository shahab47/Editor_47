# Shot & Camera Matching (`packages/color-grading/references/shot-camera-matching.md`)

> **نقش:** فاز ۴ (برگرفته از `shot-camera-matching` + تجربهٔ واقعی گروه‌بندی مکانی Editor_47)  
> **شرط اجرا:** فقط وقتی پروژه `≥ 2` دوربین، چند پارت نوری متفاوت، یا چند صحنهٔ نیازمند continuity دارد (در تک‌دوربینهٔ یکنواخت توسط `color_grading_gate.py plan` خودکار رد می‌شود).

## هدف
matching باید **ادراکی و وابسته به شرایط تصویربرداری** باشد، نه برابر کردن کورکورانهٔ اعداد RGB یا تحمیل یک اسکوپ یکسان روی نماهای ناهمگون.

## مراحل
1. از `scene-camera-analysis`، جدول `continuity_group`، `location_group` و `camera_map` را دریافت کن.
2. **گروه‌بندی مکانی (درس‌آموختهٔ کلیدی Editor_47):**
   - **دوربین‌های هم‌مکان (`Location A`، مثلاً `Cam1 + Cam2` در اتاق مشترک):** باید وایت‌بالانس، تنالیتهٔ دیوار/چوب/لباس، کف سیاهی، نوردهی و رنگ پوست کاملاً یکسان شوند تا کات میان دو زاویهٔ یک اتاق صفر پرش رنگی (مثل قالب سبز یا نارنجی) داشته باشد. اگر Auto-WB/Auto-Exposure بین پارت‌های ضبط تغییر کرده، هر پارت گروه رنگی مستقل می‌گیرد (`LocA_Cam1_P1`, `LocA_Cam1_P2`, ...).
   - **دوربین لوکیشن مجزا (`Location B`، مثلاً استودیوی مجری در تماس آنلاین):** پس از خنثی‌سازی وایت‌بالانس محیط خودش، نوردهی پوست (`IRE`)، عمق سایه (`Black Floor`)، اشباع و خانوادهٔ رنگی با دوربین مرجع هم‌تراز می‌شود تا کات `Host ↔ Guest` کاملاً یکپارچه باشد.
3. `reference_shot` (دوربین مرجع / Hero Camera) را انتخاب یا برای تأیید به کاربر پیشنهاد کن.
4. جفت‌فریم‌های هم‌زمان یا نزدیک به هم‌زمان بساز و در یک کانتکت‌شیت (`contact_sheet.py`) مقایسه کن.
5. تفاوت‌های زیر را جدا تحلیل کن:
   - exposure و midtone placement
   - white balance / tint
   - contrast و highlight roll-off
   - saturation و hue distribution
   - skin rendering
   - background و practical lights
   - lens contrast، flare، filtration و تفاوت sensor response
6. **ترتیب اجباری:** اول `technical correction`، سپس `camera/shot matching`، و در انتها `creative look`.
7. تفاوت زاویه و میزان نور دریافتی (مثلاً نسبت Key-to-Fill روی زاویهٔ سه‌رخ vs روبه‌رو) را از خطای رنگی تفکیک کن.
8. هر دوربین را ابتدا در سطح گروه/دوربین normalize کن (در Resolve: `Group Pre-Clip`) و سپس در صورت نیاز `shot-level fine tune` انجام بده.

## قواعد
- **مرجع را به بدترین دوربین تنزل نده** (مثلاً سونی 4K تمیز را خراب نکن تا شبیه وب‌کم شود).
- اختلاف exposure ناشی از aperture/ND/ISO را با نوردهی کورکورانه جبران نکن اگر highlight کلیپ می‌شود یا noise به شکل آزارنده بالا می‌رود.
- رنگ پوست را با vectorscope به یک زاویهٔ اجباری تحمیل نکن؛ خط `123° I-Line` در Rec.709 راهنمای تشخیص بسیار خوبی است (به‌ویژه در پادکست‌های برادکست)، اما قومیت، فرد، نور محیط و قصد هنری مقدم‌اند.
- برای نماهای زاویه‌دار، تغییر نسبت نور کلیدی و fill طبیعی است؛ matching باید continuity را حفظ کند، نه اینکه همهٔ نماها تخت و یکسان شوند.
- `ΔE` فقط با chart/reference معتبر و شرایط کنترل‌شده معنی‌دار است.
- یک LUT واحد را به همهٔ دوربین‌ها تحمیل نکن مگر input transformها قبلاً درست و شرایط سازگار باشند.

## خروجی (Gate 4)
- `reference_map` و `location_group` هر دوربین
- دستورالعمل اصلاح سطح دوربین (`per-camera recipe`) و سطح شات (`per-shot fine tune`)
- `matching_confidence`
- شیت مقایسه‌ای قبل/بعد (`before_after_scopes_proof.jpg` یا `contact_sheet.jpg`)
- گزارش پیوستگی کات‌به‌کات (`cut continuity report`)
