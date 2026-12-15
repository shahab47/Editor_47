# بخش توسعه و پچ‌های شخصی‌سازی نرم‌افزارهای متن‌باز (`development/`)

این پوشه محل نگهداری **پچ‌های شخصی‌سازی** و **دقیقاً آخرین نسخهٔ بیلدشده** برای نرم‌افزارهای متن‌بازی است که در گردش‌کار **Editor_47** شخصی‌سازی می‌کنیم.

---

## ۰. نصب و اجرای سریع روی هر کامپیوتر جدید (به ساده‌ترین شکل ممکن)

برای استفاده روی یک کامپیوتر جدید **اصلاً نیازی به نصب Rust، کامپایلر یا بیلد کردن نیست**؛ کافی است مخزن را `clone` یا `pull` کنید — آخرین نسخهٔ بیلدشده مستقیم داخل پوشهٔ همان برنامه آمادهٔ اجراست:

### اجرای مستقیم **SoundCraft 47** (`v0.21.0-47.8` — ویندوز ۶۴ بیتی)
1. **روش اول (مستقیم داخل همین پوشه پس از `git clone` / `git pull` — پیشنهادی):**
   - وارد پوشهٔ [`development/soundcraft/`](soundcraft/) شوید و فایل **`SoundCraft 47 v0.21.0-47.8.exe`** را مستقیم دابل‌کلیک کنید!
   - هر زمان در آینده نسخهٔ جدیدتری روی گیت‌هاب منتشر شود، با یک **`git pull`** فایل قدیمی خودکار حذف شده و نسخهٔ جدیدتر جایگزین آن می‌شود.
   - برای فعال‌سازی خودکار همگام‌سازی و حذف فایل‌های قدیمی محلی پس از `pull`، یک‌بار روی هر سیستم این دستور را بزنید:
     ```powershell
     git config core.hooksPath .githooks
     ```
2. **روش دوم (دانلود مستقیم بدون کلون مخزن از GitHub Releases):**
   - **فایل اجرایی مستقیم بدون نصب (`~62 MB`):**
     [SoundCraft 47 v0.21.0-47.8.exe](https://github.com/shahab47/Editor_47/releases/tag/soundcraft-v0.21.0-47.8) *(یا [دانلود مستقیم از همین ریپو](soundcraft/SoundCraft%2047%20v0.21.0-47.8.exe))*
   - **نسخهٔ فشرده و سبک‌تر (`~25 MB`):**
     [soundcraft-47-v0.21.0-47.8-win-x64.zip](https://github.com/shahab47/Editor_47/releases/download/soundcraft-v0.21.0-47.8/soundcraft-47-v0.21.0-47.8-win-x64.zip)
   - **صفحهٔ همهٔ ریلیزها:** [GitHub Releases](https://github.com/shahab47/Editor_47/releases)
3. **نکتهٔ بار اول روی ویندوز:** اگر پیام امنیتی `Windows protected your PC` (SmartScreen) نمایش داده شد، روی **`More info`** و سپس **`Run anyway`** بزنید. تمام تنظیمات و پروژه‌های شما در `%APPDATA%\SoundCraft\` حفظ می‌شوند.

> راهنمای کامل شورتکات‌ها، امکانات هر ۱۸ پچ و نحوهٔ بیلد دستی از سورس: [`development/soundcraft/README.md`](soundcraft/README.md)

### اجرای مستقیم **FilmCraft 47** (`v0.21.1-47.2`) و **EffectCraft 47** (`v0.26.0-47.2`)
- **FilmCraft 47 (تدوین ویدیو):** فایل محلی `development/filmcraft/FilmCraft 47 v0.21.1-47.2.exe` (`~146 MB`) — تگ: `filmcraft-v0.21.1-47.2` | [GitHub Releases (.exe + .zip)](https://github.com/shahab47/Editor_47/releases/tag/filmcraft-v0.21.1-47.2) | [نسخهٔ ZIP (~60 MB)](https://github.com/shahab47/Editor_47/releases/download/filmcraft-v0.21.1-47.2/filmcraft-47-v0.21.1-47.2-win-x64.zip) | [راهنما](filmcraft/README.md)
- **EffectCraft 47 (موشن‌گرافیک و VFX):** فایل محلی `development/effectcraft/EffectCraft 47 v0.26.0-47.2.exe` (`~116 MB`) — تگ: `effectcraft-v0.26.0-47.2` | [GitHub Releases (.exe + .zip)](https://github.com/shahab47/Editor_47/releases/tag/effectcraft-v0.26.0-47.2) | [نسخهٔ ZIP (~49 MB)](https://github.com/shahab47/Editor_47/releases/download/effectcraft-v0.26.0-47.2/effectcraft-47-v0.26.0-47.2-win-x64.zip) | [راهنما](effectcraft/README.md)
- **نکتهٔ محدودیت ۱۰۰ مگابایت گیت‌هاب:** فایل اجرایی `SoundCraft 47` (`~62 MB`) مستقیم در گیت نگه‌داری می‌شود، اما به‌دلیل حجم بالای `100 MB` باینری‌های `FilmCraft 47` و `EffectCraft 47`، نسخهٔ `.exe` روی دیسک کنار پروژه ساخته شده و در گیت‌ایگنور است تا `git push` رد نشود؛ فایل‌های `.exe` و `.zip` هر دو برای دانلود مستقیم در **GitHub Releases** منتشر می‌شوند.
- **استاندارد فایل‌های HTML در تایم‌لاین (`HTML-MEDIA-1.0`):** [`HTML_MEDIA_STANDARD.md`](HTML_MEDIA_STANDARD.md)

---

## ۱. ساختار استاندارد هر برنامه داخل `development/`

برای هر نرم‌افزار متن‌باز یک پوشه به نام آن برنامه (با حروف کوچک و بدون فاصله) ساخته می‌شود (الگوی آماده در [`_template/`](_template/) موجود است):

```text
development/
├── README.md                                # [Git ✅] راهنما و قوانین کلان بخش توسعه (همین فایل)
├── HTML_MEDIA_STANDARD.md                   # [Git ✅] استاندارد HTML-MEDIA-1.0 برای ورود HTML به تایم‌لاین
├── _template/                               # [Git ✅] قالب استاندارد برای افزودن برنامهٔ جدید
│   ├── README.md
│   ├── upstream.json
│   └── patches/.gitkeep
│
├── filmcraft/                               # [فعال ✅ — FilmCraft 47 v0.21.1-47.2] ۹ پچ + آیکون ۴۷ + HTML-MEDIA-1.0
├── effectcraft/                             # [فعال ✅ — EffectCraft 47 v0.26.0-47.2] ۹ پچ + آیکون ۴۷ + HTML-MEDIA-1.0
└── soundcraft/                              # [فعال ✅ — SoundCraft 47 v0.21.0-47.8] ۱۸ پچ + آیکون ۴۷ + بیلد یک‌دستوری
    ├── SoundCraft 47 v0.21.0-47.8.exe       # [Git ✅] دقیقاً آخرین نسخهٔ بیلدشده با نام رسمی (قدیمی‌ها همیشه حذف می‌شوند!)
    ├── README.md                            # [Git ✅] راهنمای اجرا، شرح دقیق هر پچ، نکات استفاده، نحوهٔ بیلد و انتشار
    ├── upstream.json                        # [Git ✅] مشخصات ساختاریافته (ماشین‌خوان برای هوش مصنوعی)
    ├── config.json                          # [Git ✅] نسخهٔ پین‌شده، edition_name، نسخهٔ 47 و مسیرهای *_local/
    ├── CHANGELOG.md                         # [Git ✅] تاریخچهٔ نسخه‌ها (`<upstream>-47.<rev>`)
    ├── patches/                             # [Git ✅] فایل‌های پچ شماره‌گذاری‌شده (`001_...patch` تا `018_...patch`)
    ├── overlay/                             # [Git ✅] ماژول‌های جدید سبک و آیکون‌های اختصاصی 47
    ├── scripts/                             # [Git ✅] اسکریپت‌های پورتابل پچ، آیکون، مانیفست، همگام‌سازی و ریلیز
    ├── upstream_local/                      # [Git ❌ ایگنور توسط **/*_local/] کش محلی سورس اصلی و deps
    ├── build_local/                         # [Git ❌ ایگنور توسط **/*_local/] محیط موقت اعمال پچ و بیلد
    ├── cargo_target_local/                  # [Git ❌ ایگنور توسط **/*_local/] کش کامپایل محلی
    └── dist/                                # [Git ❌ ایگنور توسط **/dist/] متادیتای موقت و فایل‌های بسته‌بندی ریلیز
```

---

## ۲. قوانین طلایی بخش `development/` (الزامی برای کاربر و هر هوش مصنوعی)

1. **قانون یک‌نسخهٔ نهایی در پوشهٔ برنامه (Single-Latest-Binary Policy — الزامی!):**
   - ✅ **مکان دقیق آخرین نسخهٔ بیلدشده:** همیشه **آخرین نسخهٔ بیلدشدهٔ هر نرم‌افزار** باید مستقیماً داخل پوشهٔ خودش در `development/<app>/` قرار داشته باشد (مثلاً `development/soundcraft/SoundCraft 47 v0.21.0-47.2.exe`).
   - ✅ **نام‌گذاری دقیق و بدون استثنا:** نام فایل اجرایی باید **دقیقاً** مطابق نام رسمی نسخه در `config.json` باشد: **`<Edition Name> v<upstream_semver>-47.<patch_revision>.exe`** (مثلاً `SoundCraft 47 v0.21.0-47.2.exe`).
   - ❌ **ممنوعیت نام‌های موقت/اضافی:** هرگز فایل‌هایی با نام‌های `*-new.exe`، تایم‌استمپ (`*-123456.exe`) یا نام‌های عمومی بدون نسخه (`soundcraft-47.exe`) تولید یا کامیت نکنید. اگر همان نسخهٔ دقیق در حال اجرا و قفل باشد، یا آن را ببندید یا شمارهٔ نسخه (`soundcraft47_version`) را یک پله بالا ببرید.
   - ♻️ **قانون جایگزینی (فقط ۱ نسخه، بدون انباشت نسخه‌های قدیمی):**
     - اگر **نسخهٔ بیلدشدهٔ محلی جدیدتر** از نسخهٔ داخل پوشه / گیت‌هاب باشد: فایل نسخهٔ قبلی **حتماً حذف** (`git rm` + حذف فایل) و نسخهٔ جدیدتر جایگزین آن می‌شود. هرگز دو یا چند `.exe` همزمان در پوشه نگه داشته نمی‌شود.
     - اگر **نسخهٔ روی گیت‌هاب جدیدتر** باشد: پس از اجرای **`git pull`**، نسخهٔ جدیدتر به‌طور خودکار در همین پوشه جایگزین نسخهٔ قبلی می‌شود (و اسکریپت `Sync-LatestBinary.ps1` اجازهٔ Downgrade ناخواسته به نسخهٔ قدیمی‌تر را نمی‌دهد).
   - 🛡️ **اجرای خودکار توسط ریپازیتوری (Guardrails):**
     - هوک‌های [`.githooks/pre-commit`](../.githooks/pre-commit) (مسدودسازی نام‌های غیرمجاز و بیش از یک `.exe`)، [`.githooks/post-merge`](../.githooks/post-merge) و [`.githooks/post-checkout`](../.githooks/post-checkout) (پاکسازی خودکار فایل‌های محلی قدیمی‌تر پس از `git pull`) + اسکریپت `scripts/Sync-LatestBinary.ps1` این قانون را خودکار اعمال می‌کنند. *(فعال‌سازی یک‌باره روی هر کلون: `git config core.hooksPath .githooks`)*
   - ℹ️ **حداکثر حجم فایل در گیت‌هاب (`100 MB`):** فایل اجرایی در گیت باید زیر سقف `100 MB` گیت‌هاب بماند (فایل `SoundCraft 47` حدود `61 MB` است). علاوه بر فایل مستقیم داخل پوشه، هر تگ نسخه توسط GitHub Actions به‌صورت همزمان در [**GitHub Releases**](https://github.com/shahab47/Editor_47/releases) نیز با فایل فشرده `.zip` و `SHA256SUMS.txt` منتشر می‌شود.
2. **ممنوعیت آپلود سورس کامل برنامه‌های متن‌باز و پوشه‌های کش:**
   - هرگز کل کد منبع یک برنامهٔ متن‌باز را داخل `Editor_47` کامیت نکنید.
   - کلون/دانلود سورس اصلی و کش‌های کامپایل **فقط** در `upstream_local/`، `build_local/`، `cargo_target_local/` و فایل‌های موقت بیلد در `dist/` قرار می‌گیرند که در `.gitignore` ریشه مسدود هستند.
3. **استاندارد نام‌گذاری نسخه‌ها (Version Control Policy):**
   - قالب نسخه: **`<upstream_semver>-47.<patch_revision>`** (تگ گیت: **`<app>-v<upstream_semver>-47.<patch_revision>`**، فایل اجرایی: **`<Edition Name> v<upstream_semver>-47.<patch_revision>.exe`**).
   - با هر اصلاح یا افزودن پچ روی همان نسخهٔ پایهٔ Upstream، عدد بعد از `47.` یک واحد افزایش می‌یابد (`0.21.0-47.1` ← `0.21.0-47.2`).
   - هنگام ارتقا به نسخهٔ رسمی جدید Upstream (مثلاً `0.22.0`)، عدد پایه به‌روز و شمارندهٔ پچ به `1` بازنشانی می‌شود (`0.22.0-47.1`).
   - در هر انتشار نسخه باید همزمان `config.json`، `upstream.json`، `CHANGELOG.md` و لینک‌های نسخه در `README.md` به‌روزرسانی شوند.
4. **الزام ثبت آدرس ریپو اصلی، کامیت پین‌شده و شرح کامل منطق هر پچ:**
   - هر پوشهٔ برنامه باید دقیقاً `upstream_repo`، `tested_base_tag` و `tested_base_commit` را ثبت کند.
   - برای هر فایل در `patches/` (`001_...patch` و غیره) باید در `README.md` همان برنامه توضیح داده شود: **هدف/مسئله**، **فایل‌ها و منطق فنی دقیق** (برای بازآفرینی توسط هوش مصنوعی در نسخه‌های آیندهٔ Upstream)، و **دستور تست/Verify**.

---

## ۳. چرخهٔ استاندارد کار و انتشار نسخهٔ جدید (Release Workflow)

### الف) دریافت آخرین نسخه روی هر کامپیوتر (بدون بیلد)
```powershell
git pull origin main
```
پس از `pull`، آخرین نسخهٔ اجرایی (`development/soundcraft/SoundCraft 47 v0.21.0-47.7.exe`) خودکار جایگزین نسخهٔ قبلی شده و آمادهٔ اجراست.

### ب) بیلد از سورس و تست محلی
```powershell
cd development\<app-name>
.\check-patches.cmd      # تست خشک پچ‌ها بدون کامپایل
.\build.cmd              # دانلود سورس پین‌شده + اعمال پچ‌ها + تست + ساخت `<Edition> v<ver>.exe` و حذف نسخهٔ قدیمی
```

### ج) انتشار نسخهٔ جدید (جایگزینی در پوشه + گیت‌هاب + Releases)
```powershell
# ۱. نسخه را در config.json، upstream.json، CHANGELOG.md و README.md به‌روز کنید (مثلاً 0.21.0-47.3)
# ۲. بیلد بگیرید تا نسخهٔ جدید ساخته و فایل نسخهٔ قدیمی‌تر خودکار حذف شود:
cd development\soundcraft
.\build.cmd

# ۳. چک کنید در git status فقط یک .exe جدید اضافه و .exe قدیمی‌تر deleted شده و هیچ *_local/ یا dist/ نباشد:
cd ..\..
git status --short

# ۴. کامیت، ثبت تگ نسخه و پوش (pre-commit قانون یک‌نسخه را چک می‌کند و Actions ریلیز را هم خودکار می‌سازد):
git add development/soundcraft/
git commit -m "development/soundcraft: release SoundCraft 47 v0.21.0-47.3"
git tag -a "soundcraft-v0.21.0-47.3" -m "SoundCraft 47 v0.21.0-47.3"
git push origin main --tags
```
