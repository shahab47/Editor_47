---
name: sepanj-video-editor
description: >-
  Standardized production workflow for Sepanj YouTube / Visual ("سپنج تصویری" / "سپنج یوتیوبی") podcast episodes in Editor_47/sepanj/video.
  Use whenever the user provides a layered Photoshop (.psd) file and mastered podcast audio (.mp3/.wav) to produce the 1080p 1Mbps animated Remotion video with stationary studio/speakers, rotating dashed ellipse underneath the red circular logo, 20-band FFT table visualizer, 3x HH:MM:SS clock, bottom progress bar, 5-minute spring banners, and resilient 25,000-frame chunked rendering.
---

# اسکیل تولید استاندارد «سپنج تصویری / سپنج یوتیوبی» (`Editor_47/sepanj/video`)

> **قانون ۰ — تک‌مرجعی، حفظ تمپلیت واحد روی گیت‌هاب و جداسازی کامل از فایل‌های خام:**
> تمام ابزارها، کدهای تمپلیت Remotion (`studio/`) و دارایی‌های عمومی ثابت (`assets/`) فقط داخل **`sepanj/video/`** نگهداری می‌شوند تا در تمام کامپیوترها خروجی **۱۰۰٪ یک‌دست و بدون تفاوت ظاهری** تولید شود:
> - راهنمای راه‌اندازی روی سیستم جدید: [README.md](README.md)
> - معماری و مشخصات ثابت بصری: [docs/WORKFLOW_ARCHITECTURE.md](docs/WORKFLOW_ARCHITECTURE.md)
> - لاگ تجربیات اپیزودها: `docs/logs/<episode>_log.md` *(همیشه داخل گیت — نه inside `episodes/`!)*
> - فایل‌های ثابت و عمومی تمپلیت: [assets/](assets/) *(همیشه روی گیت‌هاب همگام‌سازی می‌شوند!)*
> - پوشهٔ فایل‌های خام و کاری اپیزودها (`episodes/<episode>/` یا هر مسیر `*_local/`): در `.gitignore` کاملاً ایگنور است؛ تمام فایل‌های میانی باید **فقط داخل `<episode>/scratch/`** ساخته شوند.

---

## مجموعهٔ ابزارهای `scripts/`

| ابزار | وظیفه دقیق |
|---|---|
| `env_config.py` | کشف خودکار `python`، `ffmpeg`، `ffprobe`، `node`، `npm`، Remotion `node_modules`، مرورگر Chromium و پلاگین Remotion (`--bootstrap` برای نصب خودکار روی سیستم جدید) |
| `raw_guard.py` | **حفاظت ۴-دروازه‌ای فایل خام:** ثبت شناسنامهٔ `SHA-256` برای `.psd` و صدا + قفل Read-Only فایل صوتی + مسدودسازی بازنویسی/حذف بیرون از `scratch/` (`7/7 selftest`) |
| `prepare_sepanj.py` | اجرای `raw_guard`، استخراج هوشمند لایه‌های PSD بر اساس هندسه و ناحیه (مستقل از شماره لایه!)، استخراج طیف FFT بیست‌بانده کل صدا، تولید `sepanj_config.json` و آماده‌سازی `studio/` |
| `render_sepanj.py` | رندر فریم تست (`--preview-only`) یا رندر چانکی ۲۵,۰۰۰ فریمی با `--video-bitrate=1M`، تایید فریم هر چانک با `ffprobe`، ادغام بدون افت با صدای مستر (`aac 128k`)، استخراج فریم‌های کنترل کیفیت و پاکسازی ایمن فقط داخل `scratch/` |

---

## قوانین طلایی (همیشه الزامی)

0. **🛑 حفاظت از فایل‌های خام (`raw_guard.py`):**
   - هرگز فایل `.psd` یا فایل صوتی مستر کاربر را جابه‌جا، حذف یا بازنویسی نکن. تمام خروجی‌های میانی (`extracted_assets/`، `visualizer_data.json`، `chunks/`) فقط داخل `<episode>/scratch/` ذخیره می‌شوند. پاکسازی موقت فقط با `raw_guard` و فقط داخل `scratch/` مجاز است.
   - اگر کاربر عمداً فایل `.psd` یا صوتی را ویرایش/جایگزین کرد، برای به‌روزرسانی امن شناسنامهٔ خام از پرچم `--refresh-raw` استفاده کن (و اگر فقط `.psd` عوض شده و صدا ثابت مانده، `--skip-fft` را نیز اضافه کن).

1. **مشخصات قطعی خروجی ویدیو:**
   - رزولوشن و جهت: **`1920 × 1080`** (Full HD Landscape)، نرخ فریم **`30 fps`**.
   - بیت‌ریت ویدیو: **اکیداً `1 Mbps` (`--video-bitrate=1M`)** با کدک `H.264` و صدای استریو `AAC 128k`.
   - محل ذخیرهٔ فایل نهایی: داخل پوشهٔ خود اپیزود با نام استاندارد **`podcast_ep<N>_full_1080p_1mbps.mp4`**.

2. **مشخصات قطعی بصری و لایه‌بندی (ثابت برای همهٔ اپیزودها در `studio/src/compositions/SepanjVideo.tsx`):**
   - **ثبات استودیو و افراد:** تصویر پس‌زمینه استودیو و گویندگان **۱۰۰٪ ثابت** و بدون حرکت است.
   - **چرخش خط‌چین زرد:** **فقط** لایهٔ استروک خط‌چین زرد (`assets/dashed_stroke_only.png`) با سرعت ثابت `12 deg/s` حول مرکز بیضی می‌چرخد.
   - **ترتیب لایه‌ها (Z-Order):** خط‌چین‌های زرد حتماً از **زیر** لایهٔ لوگوی دایره قرمز بالا-راست (`zIndex: 10`) رد می‌شوند.
   - **اکولایزر صدا:** روی میز استودیو در موقعیت ثابت `left: 310px, top: 718px, width: 440px, height: 145px` با **۲۰ باند فرکانسی** FFT و گرادیان لیمویی/فیروزه‌ای/آبی.
   - **شمارندهٔ زمان (Time Badge):** گوشهٔ بالا-چپ (`36px, 24px`)، اندازه ۳ برابر (`fontSize: 34`)، با نقطهٔ قرمز چشمک‌زن و فرمت `HH:MM:SS / HH:MM:SS`.
   - **نوار پیشرفت:** نوار باریک `10px` در لبهٔ پایین تصویر با سرنشانگر درخشان.
   - **بنرهای اطلاعاتی:** ورود و خروج نرم (`spring`) هر **۵ دقیقه** یک‌بار به مدت **۳۰ ثانیه** نمایش.

3. **قوانین کدنویسی Remotion:**
   - هرگز از `Math.random()`، `Date.now()` یا CSS `@keyframes` استفاده نکن؛ تمام انیمیشن‌ها فقط با `useCurrentFrame()`، `interpolate()` و `spring()`.
   - در گزارش پایانی، فایل‌های خروجی، مشخصات دقیق `ffprobe` (ابعاد، نرخ فریم، بیت‌ریت، مدت زمان و تعداد فریم) و اسکرین‌شات‌های استخراج‌شده بررسی و به کاربر ارائه شوند.

---

## دستورالعمل اجرایی گام‌به‌گام (Turnkey Playbook)

فرض کن `$PY = "python"`، `$SC = "sepanj/video/scripts"` و `$EP_DIR = "<مسیر_پوشه_اپیزود>"`:

### فاز ۰: چک سلامت و نصب خودکار ابزارها (فقط بار اول روی سیستم جدید)
```powershell
& $PY "$SC\env_config.py"
# در صورت نبود هر ابزار یا پلاگین:
& $PY "$SC\env_config.py" --bootstrap
```

### فاز ۱: قفل حفاظتی + استخراج هوشمند PSD و طیف صوتی (`~40s`)
```powershell
& $PY "$SC\prepare_sepanj.py" --dir "$EP_DIR"
```
- مقدار `Mean RGB reconstruction diff vs Photoshop composite` باید بسیار کوچک (`< 2.0` و معمولاً `~0.25`) باشد.

### فاز ۲: رندر فریم تست پیش‌نمایش و کنترل بصری (`~15s`)
```powershell
& $PY "$SC\render_sepanj.py" --preview-only
```
- فایل `$EP_DIR\frame_test_150.png` را با `read_file` بررسی کن: چیدمان استودیو و افراد ثابت، چرخش خط‌چین زیر لوگوی قرمز، تایمر بالا-چپ بدون هم‌پوشانی با بنر اول، اکولایزر روی میز و هر ۴ بنر متنی بدون بریدگی.
- اگر کاربر «اول یک تست نشان بده» را خواسته، همینجا فریم تست را برای تایید کاربر نشان بده و منتظر تایید بمان.

### فاز ۳: رندر چانکی کامل و مونتاژ نهایی
```powershell
& $PY "$SC\render_sepanj.py"
```
- ویدیو در چانک‌های `25,000` فریمی داخل `$EP_DIR\scratch\chunks\` رندر، تک‌تک با `ffprobe` تایید و سپس با صدای مستر ادغام می‌شوند (در ویندوز + Node 24 وجود پیام خروجی `Assertion failed: UV_HANDLE_CLOSING` پس از اتمام رندر طبیعی است و `render_sepanj.py` به‌طور خودکار سلامت فایل را با `ffprobe` اعتبارسنجی می‌کند).

### فاز ۴: راستی‌آزمایی نهایی و ثبت لاگ تجربه در گیت
1. با `ffprobe` مشخصات فایل نهایی (`podcast_ep<N>_full_1080p_1mbps.mp4`) را تایید کن.
2. فریم‌های استخراج‌شده (`verify_5s_banner.jpg`، `verify_5m15s_banner.jpg`، `verify_mid.jpg`، `verify_near_end.jpg`) را با `read_file` بررسی بصری کن.
3. لاگ اجرایی و هر تجربهٔ جدید را در `sepanj/video/docs/logs/ep<N>_log.md` ثبت کن.

---

## خطا و رفتار نامشخص

اگر اسکریپتی خطا داد یا پیام خروجی مشکوک بود (مثل `Assertion failed: UV_HANDLE_CLOSING` که طبیعی است) به [references/troubleshooting.md](references/troubleshooting.md) مراجعه کن؛ دو خطای پیاپی ⇒ توقف و گزارش به کاربر.
