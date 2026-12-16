# Editor_47 — قوانین کلان و نقشهٔ کار برای هر هوش مصنوعی

این مخزن به‌صورت ماژولار طراحی شده است تا هر هوش مصنوعی (Antigravity، Claude Code، Codex، Cursor، Gemini CLI و…) روی هر سیستم جدید بتواند بلافاصله طبق استاندارد هر پروژه کار کند.

## ۱. اصل تک‌مرجعی و بخش عمومی مشترک (`shared/`)
- **راهنمای کلان مخزن:** پیش از هر تغییری [README.md](README.md) و بخش مرتبط را بخوانید.
- **بخش عمومی مشترک (`shared/`):** تمام اسکریپت‌ها و ابزارهای مشترک بین پروژه‌ها (مثل `shared/scripts/raw_guard.py`، `shared/scripts/env_config.py`، `shared/scripts/srt_validator.py`) در [`shared/`](shared/README.md) نگهداری می‌شوند تا تمپلیت‌ها از هم متمایز نشوند و منطق تکراری ساخته نشود.
- **قانون نام‌گذاری دائمی مسیرها:** نام تمام پروژه‌ها و مدیوم‌ها باید با **حروف کوچک انگلیسی و بدون فاصله** (`lowercase`) باشد؛ مانند `atiye/reels/`، `sepanj/podcast/`، `sepanj/video/`، `reels/voice_type_1/` و `shared/`.

## ۲. ماژول‌های فعال و مرجع هر پروژه
- **آتیه آنلاین — ریلز اینستاگرام (`atiye/reels/`):** پیش از تولید یا بررسی زیرنویس ریلز، فایل [atiye/reels/SKILL.md](atiye/reels/SKILL.md) و [atiye/reels/README.md](atiye/reels/README.md) را کامل بخوانید. ابزار کنترل: `python atiye/reels/scripts/check_reels_srt.py`.
- **سپنج — پادکست صوتی (`sepanj/podcast/`):** مرجع واحد در [sepanj/podcast/SKILL.md](sepanj/podcast/SKILL.md) و [sepanj/podcast/README.md](sepanj/podcast/README.md).
- **سپنج — ویدیو («سپنج تصویری» / `sepanj/video/`):** تولید خودکار ویدیوی `1080p @ 30fps, 1 Mbps` از روی `.psd` و صدا با Remotion. مرجع واحد در [sepanj/video/SKILL.md](sepanj/video/SKILL.md) و [sepanj/video/README.md](sepanj/video/README.md).
- **ریلزهای صوت‌محور — تیپ ۱ (`reels/voice_type_1/`):** تولید خودکار ریلز عمودی `1080×1920` (پوستر + زوم ۱۰٪ + افکت نور + پلیر اینستاگرام بدون اکولایزر). مرجع واحد در [reels/voice_type_1/SKILL.md](reels/voice_type_1/SKILL.md) و [reels/voice_type_1/README.md](reels/voice_type_1/README.md).
- **بیستوری پلاس — پادکست سولوی مهمان‌محور (`bistoori plus/`):** ترتیب ثابت ۹-slotی (تیتراژ ← سلام ← موزیک خالی ← مقدمه ← موزیک شروع ← مهمان/آهنگ … ← اوترو). مرجع واحد در [bistoori plus/SKILL.md](bistoori%20plus/SKILL.md) و [bistoori plus/README.md](bistoori%20plus/README.md). فایل‌های خام فقط در `bistoori plus/Podcast/<episode>/` (ایگنور).
- **بخش پچ‌های متن‌باز (`development/`):** مرجع در [development/README.md](development/README.md)؛ پروژهٔ فعال: **SoundCraft 47** (`v0.21.0-47.8` — ۱۸ پچ) در [development/soundcraft/README.md](development/soundcraft/README.md) و [development/soundcraft/upstream.json](development/soundcraft/upstream.json). **قانون الزامی آخرین نسخهٔ بیلدشده:** در هر پوشهٔ `development/<app>/` همیشه باید **دقیقاً یک فایل اجرایی (فقط آخرین نسخه)** با نام دقیق نسخه مانند `SoundCraft 47 v0.21.0-47.8.exe` وجود داشته باشد (هرگز `-new.exe`، تایم‌استمپ یا نام‌های عمومی نگذارید). هنگام ساخت نسخهٔ جدیدتر، نسخهٔ قبلی حتماً حذف (`git rm`) و جایگزین شود؛ هنگام `git pull` اگر نسخهٔ گیت‌هاب جدیدتر باشد، نسخهٔ جدید جایگزین قبلی می‌شود (هوک‌های `.githooks/` با `git config core.hooksPath .githooks` این قانون را خودکار اعمال می‌کنند). پوشه‌های `*_local/` و `dist/` هرگز کامیت نشوند.

## ۳. مسیریابی اسکیل و حافظهٔ پروژه (State-First)

1. **اول دسته‌بندی، بعد خواندن:** پیش از هر کار، نوع کار را در یک خط مشخص کن و **فقط entrypoint همان دسته** را از `.agents/skills/` load کن؛ هرگز همهٔ اسکیل‌ها را یک‌جا نخوان. هر entrypoint یک جدول «نوع کار → کدام فایل `references/`» دارد؛ برای یک کار معمولی **حداکثر یک reference** بخوان، مگر آنکه کار صریحاً چند دسته را درگیر کند. خواندن کامل مرجع فقط برای «راه‌اندازی اولیه» یا «بازبینی کامل» مجاز است.
2. **اول state، بعد تحلیل:** پیش از هر تحلیل ساختاری، وضعیت پروژه را بررسی کن: `python shared/scripts/project_state.py --check --module <module_dir> --episode <episode> --project <project_file>`.
   - `fresh` → ساختار را از `state.json` بخوان و **هیچ ساختاری را از نو کشف یا تحلیل نکن**؛ مستقیم سراغ کار درخواستی برو.
   - `changed` → فقط `project_diff.py diff` بزن، تغییر انسان را ثبت کن، سپس ادامه بده.
   - `missing` → یک‌بار snapshot کامل مجاز است.
   - جزئیات پروتکل: [shared/docs/project_state_protocol.md](shared/docs/project_state_protocol.md)
3. **حداکثر یک تحلیل کامل در هر تغییر:** تحلیل‌های سنگین (مثل `music_analyzer.py`) با هش فایل کش می‌شوند؛ اجرای دوباره فقط با `--force` یا تغییر پارامتر.
4. **توقف پس از دو خطا:** دو خطای پیاپی در یک ابزار/CLI ⇒ توقف، گزارش وضعیت و پرسش از کاربر. آزمون‌وخطای طولانی، جست‌وجوی باینری و مهندسی معکوس فایل اجرایی ممنوع است. playbook خطاها: [shared/docs/soundcraft_cli_notes.md](shared/docs/soundcraft_cli_notes.md)
5. **زبان سند، زبان ماشین:** متن قواعد و تصمیم‌ها فارسی می‌ماند؛ نام فایل، کلید JSON، فلگ CLI و کد انگلیسی. واژگان تخصصی (تپق، فیلر، تحریر، کادانس، دریفت، مکث، نیم‌فاصله) هرگز ترجمه نمی‌شوند و معادل انگلیسی‌شان فقط در پرانتز می‌آید.

---

## ۴. خط قرمزهای همگانی
1. **حفاظت از فایل‌های خام:** هرگز فایل‌های خام ورودی (صوت، ویدیو، `.psd` یا `.srt` پیش‌نویس) را حذف، جابه‌جا یا بازنویسی نکنید؛ از `shared/scripts/raw_guard.py` استفاده کنید.
2. **جداسازی فایل‌های سنگین و خام از گیت:** فایل‌های کاری هر اپیزود/کلیپ فقط در `episodes/` یا پوشه‌های `*_local/` قرار گیرند (در `.gitignore` مسدود هستند)؛ تمام تجربیات، لاگ‌ها (`docs/logs/`), قوانین (`SKILL.md`)، اسکریپت‌ها (`scripts/`) و دارایی‌های ایستای کوچک (`< 15 MB` در `assets/`) در مسیرهای گیت‌ردیابی‌شده ذخیره شوند.
3. **رعایت محدودهٔ ماژول و به‌روزرسانی هماهنگ:** در هر کار فقط فایل‌های ماژول درخواست‌شده (و در صورت عمومیت، `shared/`) را تغییر دهید و مستندات `README.md`، `SKILL.md` و `docs/logs/` را همزمان همگام نگه دارید.
4. **پاسخ‌گویی فارسی:** هنگام پاسخ به فارسی، محتوا را در `<div dir="rtl" ...>` با لینک‌های قابل کلیک قرار دهید.
