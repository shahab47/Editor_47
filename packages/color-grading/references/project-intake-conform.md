# Project Intake & Conform (`packages/color-grading/references/project-intake-conform.md`)

> **نقش:** فاز ۰ و ۲ (برگرفته از `project-intake-conform` + پل بازاستفادهٔ `Editor_47`)  
> **ابزار صفر-توکن:** `python shared/scripts/color_grading_gate.py intake --episode-dir "<EPISODE_DIR>" --media-dir "<MEDIA_DIR>"`

## هدف
هیچ فایل ویدیویی نباید صرفاً بر اساس پسوند یا نام فایل تفسیر شود. ابتدا باید مشخصات واقعی stream و container خوانده شود — اما بدون تکرار کارهایی که `raw_guard.py` یا `build_proxies.py` قبلاً انجام داده‌اند.

## بازاستفاده پیش از اجرا (ضد دوباره‌کاری)
1. **چک‌سام خام (`raw_guard.py`):** اگر `<episode>/scratch/_raw_manifest.json` موجود است، `color_grading_gate.py intake` به‌طور خودکار چک‌سام‌های ثبت‌شده را می‌خواند و فایل‌های چندده‌گیگابایتی را دوباره هش نمی‌کند.
2. **کش `ffprobe`:** فرادادهٔ هر فایل بر اساس `(path, size_bytes, mtime_epoch)` در `color_state.json` کش می‌شود؛ فایل بدون تغییر دوباره probe نمی‌شود.
3. **پروکسی‌های موجود:** اگر `03_project/proxies/` از قبل با `build_proxies.py` ساخته و لینک شده، دوباره پروکسی نساز؛ فقط مسیر آن را در `reused_from.proxies_dir` ثبت کن.

## مراحل
1. فایل‌ها را recursive فهرست کن؛ مسیر، حجم، تاریخ، نام، checksum و duplicateها را ثبت کن (فایل خام همیشه Read-Only طبق `shared/scripts/raw_guard.py`).
2. با `color_grading_gate.py intake` (`ffprobe` / در صورت نیاز MediaInfo) برای هر stream این موارد را استخراج کن:
   - container، codec، profile/level
   - width/height، pixel aspect ratio، rotation
   - frame rate nominal (`r_frame_rate`) و average (`avg_frame_rate`)، و تشخیص `VFR`
   - scan/interlace (`field_order`)، bit depth، chroma subsampling (`pix_fmt`)
   - `color_primaries`، `transfer_characteristics` (`color_transfer`)، `matrix_coefficients` (`color_space`)، `color_range`
   - camera make/model، lens، ISO، WB، exposure، timecode، reel، creation time در صورت وجود
   - audio codec، sample rate، channel layout، duration
3. metadata متناقض یا خالی را با فریم نمونه و مشخصات دوربین بررسی کن؛ **از نام دوربین به‌تنهایی Log profile را حدس نزن.**
4. فایل‌های دارای codec/profile یا color space متفاوت را در گروه‌های جدا دسته‌بندی کن.
5. تصمیم conform را ثبت کن:
   - **Native edit:** اگر نرم‌افزار و codec پایدار است.
   - **Proxy:** برای تدوین روان (`480p H.264 8-bit` با حفظ `Start TC` در Editor_47)، با حفظ source link.
   - **Transcode mezzanine:** فقط وقتی لازم است (مثلاً VFR خراب یا کدک ناپایدار)، با codec و bit depth مناسب.
   - **Interpret/override:** فقط وقتی color metadata اشتباه/ناقص است و evidence کافی داریم (و با تأیید انسانی در صورت `LOW confidence`).
6. برای VFR، interlace، rotation، audio drift یا mismatch نرخ فریم، مشکل و راه‌حل را جدا ثبت کن.
7. قبل از transcode یک نمونهٔ کوتاه بساز و با source مقایسه کن.

## قواعد فنی
- تغییر frame rate نباید به‌صورت پنهانی انجام شود؛ مشخص کن conform با frame duplication، frame blending یا optical flow انجام شده است.
- تبدیل `8-bit 4:2:0` به `10-bit` جزئیات از دست‌رفته را بازنمی‌گرداند؛ فقط ممکن است فضای پردازش مناسب‌تری برای grading ایجاد کند.
- proxy هرگز نباید منبع نهایی render شود مگر کاربر صریحاً خواسته باشد و کیفیت کافی باشد.
- فایل‌های RAW و Log با مسیر صحیح camera-specific decode/input transform تفسیر شوند.
- اگر `source_color_space` ناشناخته (`unknown`) است، وضعیت را `needs_review` قرار بده و LUT تصادفی اعمال نکن.
- **Preserve original:** هر فایل مشتق‌شده در پوشهٔ جدا (`scratch/` یا `02_assets/`) و با نام‌گذاری نسخه‌دار ذخیره شود.

## معیار پایان (Gate 0 & Gate 2)
تمام رسانه‌های مورد استفاده در timeline باید شناسهٔ یکتا (`asset_id`)، فرادادهٔ واقعی، `source_color_space` روشن و وضعیت conform مشخص داشته باشند و تمام فایل‌های خام Read-Only قفل شده باشند.
