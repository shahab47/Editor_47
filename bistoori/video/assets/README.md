# دارایی‌های ثابت برندینگ «بیستوری تصویری» (`bistoori/video/assets/`)

این پوشه منحصراً دارایی‌های ثابت و سبک (`< 15 MB`، ردیابی‌شده در گیت، با نام‌گذاری `lowercase` بدون فاصله طبق `AGENTS.md`) ویژهٔ **نسخهٔ تصویری پادکست بیستوری** را نگهداری می‌کند. دارایی‌های صوتی نسخهٔ پادکست صوتی در `bistoori/assets/` جدا می‌مانند.

## ۱. دارایی‌های گیت‌ردیابی‌شده (`bistoori/video/assets/` — مجموع `~6.9 MB`)

| مسیر | اسلات / نقش | مشخصات |
|---|---|---|
| `intro/logo_intro_dandane.mp4` | **Slot 1 پیش‌فرض** | اینترو دندانه (`9.87s` / `296f @ 30fps`, `1080p H.264`, استریو `48kHz` `-17.4 LUFS`، بدون فریم اضافهٔ انتها — تنها با اسپانسر جایگزین می‌شود؛ بدون لوگوی گوشه) |
| `outro/logo_outro_bistoori.mp4` | **Slot 5 پیش‌فرض** | اوترو بیستوری (`4.83s` / `145f @ 30fps`, `1080p H.264`, استریو `48kHz` `-17.5 LUFS`، بدون صفحهٔ سیاه و لوگوی قدیمی ابتدا؛ بدون لوگوی گوشه) |
| `logo/logo_bistoori.psd` | مرجع PSD لوگوی گوشه | فایل لایه‌باز اصلی (`Logo Psd Bistoori.psd`) |
| `logo/bistoori_watermark_1080p.png` | **آرم گوشهٔ آماده (`V2`)** | **`128×128 px`** (`6.67%` عرض، `+1/3` بزرگ‌تر از نسخهٔ اولیه)، شفافیت `84%` با سایهٔ نرم، پایین-راست داخل `90% Title Safe` (`X: 1696..1824, Y: 898..1026`) — **فقط روی اسلات ۲ (تیزر) و اسلات ۴ (مصاحبه)** |
| `logo/bistoori_logo.png` | لوگوی دایره‌ای PNG | نسخهٔ خروجی باکیفیت لوگو (`840×835`) |
| `logo/bistoori_typo.psd` | **تایتل گرافیکی گلیچ افقی روی تیزر (`V3`)** | فایل لایه‌باز رسمی بیستوری با ۳ لایهٔ متنی (**شماره اپیزود زرد** با قالب `اپیزود <عدد>` + نام مهمان سفید بولد + عنوان/سمت پزشکی سفید) — **الزاماً در ابتدا، وسط و انتهای اسلات ۲ (تیزر)** به‌صورت ویدیوی شفاف گلیچ افقی `ProRes 4444` با اسکریپت `scripts/build_teaser_title.py --out-glitch-mov` قرار می‌گیرد |
| `luts/Bistoori_Teaser_Mafia_Noir.cube` | **گرید مافیایی/نئونوآر تیزر (Clip Node 1)** | LUT سه‌بعدی `33³` با دستورالعمل *Bleach Bypass* و حفظ رنگ انتخابی صورت و دست‌ها روی پس‌زمینهٔ مونوکروم پرکنتراست (`scripts/build_teaser_noir_lut.py`) |
| `sfx/sfx_title_glitch_in.wav` & `sfx_title_glitch_out.wav` | **افکت صوتی گلیچ تایتل تیزر (`A6`)** | افکت صوتی استریوی `48kHz/24-bit` هم‌فاز با ورود و خروج گلیچ افقی تایتل (`scripts/build_teaser_glitch_sfx.py`) |
| `titraj/aep_keyframes.json` | کی‌فریم‌های استخراج‌شده از `.aep` | مورداستفادهٔ `scripts/build_episode_titraj.py` هنگام نبود After Effects |

## ۲. قالب‌های سنگین و کتابخانهٔ موسیقی تیزر (`bistoori/video/assets_local/` — ایگنور خودکار در گیت با `**/*_local/`)

> فایل‌های سنگین‌تر از `15 MB` و آرشیو موسیقی تیزر هرگز در `assets/` گیت قرار نمی‌گیرند و کنار همین پوشه در **`bistoori/video/assets_local/`** نگهداری می‌شوند:

- `bistoori/video/assets_local/music/` (`~34.3 MB` — **کتابخانهٔ رسمی موسیقی تیزر بیستوری تصویری**): مجموعهٔ آهنگ‌های منتخب بدون کلام ویژهٔ زیر صدای **اسلات ۲ (تیزر)** (مانند `Elevated Horizons - usesuno.com.mp3`، `XWorld-S4.mp3`، `Cody Kurtz Martin - Mountain Climbing`، `Beth - VYEN.mp3` و…)؛ پردازش و داکینگ استریو با `scripts/build_teaser_music.py`.
- `bistoori/video/assets_local/titraj/Titrajh Eslah Shode .Finalaep folder/` (`~348 MB`): پروژهٔ کامل After Effects تیتراژ **Slot 3** همراه با `(Footage)` و ۶۹ فریم PSD (دارای یک Missing File تعمدی `C0353.MP4` برای جایگذاری با تصویر متحرک مهمان هر اپیزود).
- `bistoori/video/assets_local/archives/Titrajh Eslah Shode .Finalaep folder.rar` (`~200 MB`): بکاپ فشردهٔ اصلی پروژهٔ تیتراژ.
- `bistoori/video/assets_local/misc/`: فایل‌های جانبی متفرقه (حفظ‌شده بدون حذف).
