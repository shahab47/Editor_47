# Motion-Aware Grading (`packages/color-grading/references/motion-aware-grading.md`)

> **نقش:** فاز ۴ (برگرفته از `motion-aware-grading`)  
> **شرط اجرا:** فقط وقتی دوربین حرکت دارد (pan/tilt/handheld/gimbal/dolly/drone/zoom) یا تغییر نور/فلیکر در طول شات وجود دارد. برای دوربین‌های کاملاً ثابت (`locked/tripod`) با نور پایدار، فقط چک ثبات ۵-فریمی انجام و این مرحله توسط `plan` سبک/رد می‌شود.

## طبقه‌بندی حرکت
- `locked` / tripod
- `pan` / `tilt`
- `handheld`
- `gimbal` / Steadicam
- `dolly` / tracking
- `drone`
- `zoom` یا حرکت ترکیبی (`mixed`)
- `subject_motion` مستقل از حرکت دوربین

## دوربین ثابت (`Locked / Tripod`)
- ثبات نور و رنگ را در طول شات اندازه بگیر (۵ فریم نمونه از `color_grading_gate.py sample-frames`).
- اگر نور ثابت است، `global correction` و ماسک‌های ثابت ترجیح دارند (سبک‌تر، صفر flicker).
- تغییر نور واقعی (مثلاً ابر، چراغ، dimmer، بازشدن پنجره) را به‌عنوان خطا به‌طور کورکورانه حذف نکن.
- **فلیکر (`flicker`)** ناشی از فرکانس LED/shutter را از تغییر نور صحنه تشخیص بده و جدا گزارش کن.

## دوربین متحرک (`Pan / Handheld / Gimbal / Dolly / Drone`)
- تغییر perspective و پس‌زمینه را با حرکت دوربین تفکیک کن (ورود پنجره یا منبع نور جدید به کادر الزاماً خطای WB نیست).
- برای correction موضعی (Power Window / Qualifier / Mask) از tracking معتبر و در صورت نیاز optical flow استفاده کن.
- `occlusion` (عبور دست/شیء از جلوی سوژه)، `motion blur`، `rolling shutter` و تغییر میدان دید را بررسی کن.
- ماسک متحرک باید در فریم‌های کلیدی و نقاط occlusion کنترل شود.
- در صورت `mask drift`، correction موضعی را ساده‌تر کن (مثلاً feather بیشتر یا تبدیل به اصلاح سراسری ملایم) یا به روش دستی ارجاع بده.
- از keyframeهای کم و smoothing کنترل‌شده برای جلوگیری از `temporal pumping` استفاده کن.

## Temporal Test
- فریم‌های ابتدا (`2%`)، `25%`، میانه (`50%`)، `75%`، انتها (`98%`) و فریم‌های `motion_event` را بررسی کن.
- اختلاف ناخواستهٔ frame-to-frame در exposure، WB، saturation و لبهٔ ماسک را پیدا کن.
- فقط به میانگین کل کلیپ اکتفا نکن؛ flicker کوتاه ممکن است در میانگین پنهان شود.
- تغییرات ناشی از Auto-Exposure / Auto-WB دوربین (شایع در موبایل‌ها) را گزارش کن؛ به‌طور خودکار خنثی نکن مگر intent روشن باشد.

## خروجی
- `motion_class` و `motion_confidence` در `shots[]`
- `tracking/mask plan`
- فهرست ریسک‌های زمانی (`temporal_risks`)
- فریم‌های حساس برای QC
- پیشنهاد `global` در برابر `tracked/local correction`
