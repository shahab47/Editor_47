# بخش توسعه و پچ‌های شخصی‌سازی نرم‌افزارهای متن‌باز (`development/`)

این پوشه محل نگهداری **پچ‌های شخصی‌سازی** و **نسخه‌های آمادهٔ اجرا** برای نرم‌افزارهای متن‌بازی است که در گردش‌کار **Editor_47** شخصی‌سازی می‌کنیم.

---

## ۰. نصب و اجرای سریع روی هر کامپیوتر جدید (به ساده‌ترین شکل ممکن)

برای استفاده روی یک کامپیوتر جدید **اصلاً نیازی به نصب Rust، Git یا بیلد کردن نیست**؛ کافی است فایل آماده را دانلود و اجرا کنید:

### دانلود مستقیم **SoundCraft 47** (`v0.21.0-47.1` — ویندوز ۶۴ بیتی)
1. **یکی از دو لینک زیر را کلیک و دانلود کنید:**
   - **فایل اجرایی مستقیم بدون نصب (`63.05 MB` — ساده‌ترین روش):**
     [soundcraft-47-v0.21.0-47.1-win-x64.exe](https://github.com/shahab47/Editor_47/releases/download/soundcraft-v0.21.0-47.1/soundcraft-47-v0.21.0-47.1-win-x64.exe)
   - **نسخهٔ فشرده و سبک‌تر (`24.98 MB` — برای اینترنت کندتر):**
     [soundcraft-47-v0.21.0-47.1-win-x64.zip](https://github.com/shahab47/Editor_47/releases/download/soundcraft-v0.21.0-47.1/soundcraft-47-v0.21.0-47.1-win-x64.zip) *(پس از دانلود، اکسترکت کنید و `soundcraft-47.exe` را اجرا کنید)*
   - **فایل چک‌سام تایید اصالت:** [SHA256SUMS.txt](https://github.com/shahab47/Editor_47/releases/download/soundcraft-v0.21.0-47.1/SHA256SUMS.txt)
   - **صفحهٔ کامل ریلیز و نسخه‌های بعدی:** [SoundCraft 47 v0.21.0-47.1](https://github.com/shahab47/Editor_47/releases/tag/soundcraft-v0.21.0-47.1) | [همهٔ ریلیزها](https://github.com/shahab47/Editor_47/releases)
2. **فایل را هر جا دوست دارید (مثلاً دسکتاپ) بگذارید و دابل‌کلیک کنید تا باز شود.**
   - اگر ویندوز پیام امنیتی `Windows protected your PC` (SmartScreen) نشان داد، روی **`More info`** و سپس **`Run anyway`** بزنید.
   - برنامه هیچ نصبی نمی‌خواهد و تمام تنظیمات و پروژه‌های قبلی شما در `%APPDATA%\SoundCraft\` به‌صورت خودکار حفظ می‌شوند.
3. **آپدیت‌های آینده:** هر زمان پچ جدیدی اضافه کردیم یا SoundCraft آپدیت داد، فقط با زدن تگ جدید (مثلاً `soundcraft-v0.21.0-47.2` یا `soundcraft-v0.22.0-47.1`) و اجرای `git push origin main --tags` نسخهٔ بعدی به‌صورت خودکار توسط GitHub Actions ساخته شده و در همان صفحهٔ [Releases](https://github.com/shahab47/Editor_47/releases) برای دانلود قرار می‌گیرد.

> راهنمای کامل شورتکات‌ها، امکانات هر ۸ پچ و نحوهٔ بیلد دستی از سورس: [`development/soundcraft/README.md`](soundcraft/README.md)

---

## ۱. ساختار استاندارد هر برنامه داخل `development/`

برای هر نرم‌افزار متن‌باز یک پوشه به نام آن برنامه (با حروف کوچک و بدون فاصله) ساخته می‌شود (الگوی آماده در [`_template/`](_template/) موجود است):

```text
development/
├── README.md                         # [Git ✅] راهنما و قوانین کلان بخش توسعه (همین فایل)
├── _template/                        # [Git ✅] قالب استاندارد برای افزودن برنامهٔ جدید
│   ├── README.md
│   ├── upstream.json
│   └── patches/.gitkeep
│
└── soundcraft/                       # [فعال ✅ — SoundCraft 47 v0.21.0-47.1] ۸ پچ شخصی‌سازی + آیکون ۴۷ + بیلد یک‌دستوری
    ├── README.md                     # [Git ✅] لینک دانلود آماده، شرح دقیق هر پچ، نکات استفاده، نحوهٔ بیلد و انتشار
    ├── upstream.json                 # [Git ✅] مشخصات ساختاریافته (ماشین‌خوان برای هوش مصنوعی)
    ├── config.json                   # [Git ✅] نسخهٔ پین‌شده، نسخهٔ 47 و مسیرهای *_local/
    ├── CHANGELOG.md                  # [Git ✅] تاریخچهٔ نسخه‌ها (`<upstream>-47.<rev>`)
    ├── patches/                      # [Git ✅] فایل‌های پچ شماره‌گذاری‌شده (`001_...patch` تا `008_...patch`)
    ├── overlay/                      # [Git ✅] ماژول‌های جدید سبک و آیکون‌های اختصاصی 47
    ├── scripts/                      # [Git ✅] اسکریپت‌های پورتابل پچ، آیکون، مانیفست و بسته‌بندی ریلیز
    ├── upstream_local/               # [Git ❌ ایگنور توسط **/*_local/] کش محلی سورس اصلی و deps
    ├── build_local/                  # [Git ❌ ایگنور توسط **/*_local/] محیط موقت اعمال پچ و بیلد
    ├── cargo_target_local/           # [Git ❌ ایگنور توسط **/*_local/] کش کامپایل محلی
    └── dist/                         # [Git ❌ ایگنور توسط **/dist/] خروجی محلی فایل اجرایی (منتشر در GitHub Releases)
```

---

## ۲. قوانین طلایی بخش `development/` (الزامی برای کاربر و هر هوش مصنوعی)

1. **فقط پچ و فایل‌های سبک در گیت (ممنوعیت آپلود سورس کامل برنامه‌های اپن‌سورس):**
   - هرگز کل کد منبع یک برنامهٔ متن‌باز را داخل `Editor_47` کامیت نکنید.
   - کلون یا دانلود سورس اصلی و کش‌های بیلد **فقط** در پوشه‌های `*_local/` (مانند `upstream_local/`، `build_local/`، `cargo_target_local/`) قرار می‌گیرند که به‌طور خودکار توسط `**/*_local/` در `.gitignore` ریشه مسدود هستند.
2. **قانون دائمی نسخه‌های بیلدشده (Binary Releases Policy — الزامی!):**
   - ❌ **هرگز فایل‌های اجرایی بیلدشده (`.exe`، `.zip`، `.msi`، `.dmg`، `.AppImage`) یا پوشهٔ `dist/` را داخل تاریخچهٔ گیت کامیت نکنید.** (ذخیرهٔ مکرر فایل‌های ۶۰ مگابایتی در `.git` باعث سنگین شدن دائمی `git clone` و رسیدن به سقف حجم مخزن گیت‌هاب می‌شود.)
   - ✅ **محل رسمی و دائمی دانلود نسخه‌های آماده = [`GitHub Releases`](https://github.com/shahab47/Editor_47/releases):**
     - هر نسخهٔ آمادهٔ اجرا برای هر نرم‌افزار در `development/<app>/` با تگ رسمی **`<app>-v<upstream_semver>-47.<rev>`** (مثلاً `soundcraft-v0.21.0-47.1`) روی **GitHub Releases** منتشر می‌شود تا از هر کامپیوتری با یک کلیک (حتی بدون `git` یا کامپایلر) قابل دانلود باشد.
     - فایل‌های استاندارد هر ریلیز ویندوز شامل ۳ مورد است:
       1. **`<app>-47-v<version>-win-x64.exe`** — فایل اجرایی مستقیم (آمادهٔ اجرا بدون نصب)
       2. **`<app>-47-v<version>-win-x64.zip`** — نسخهٔ فشردهٔ سبک‌تر (برای دانلود سریع‌تر، شامل `.exe` + `build-info.json`)
       3. **`SHA256SUMS.txt`** — هش `SHA-256` برای تایید سلامت و اصالت فایل دانلودشده
   - ✅ **اتوماسیون الزامی با GitHub Actions:** هر برنامهٔ فعال در `development/` باید یک ورک‌فلو در `.github/workflows/release-<app>-47.yml` داشته باشد تا با پوش هر تگ `<app>-v*` (یا اجرای دستی `Run workflow` از تب Actions گیت‌هاب)، به‌صورت خودکار روی سیستم تمیز بیلد، تست و روی **GitHub Releases** منتشر شود.
3. **استاندارد نام‌گذاری نسخه‌ها (Version Control Policy):**
   - قالب نسخه: **`<upstream_semver>-47.<patch_revision>`** (تگ گیت: **`<app>-v<upstream_semver>-47.<patch_revision>`**).
   - با هر اصلاح یا افزودن پچ روی همان نسخهٔ پایهٔ Upstream، عدد بعد از `47.` یک واحد افزایش می‌یابد (`0.21.0-47.1` ← `0.21.0-47.2`).
   - هنگام ارتقا به نسخهٔ رسمی جدید Upstream (مثلاً `0.22.0`)، عدد پایه به‌روز و شمارندهٔ پچ به `1` بازنشانی می‌شود (`0.22.0-47.1`).
   - در هر انتشار نسخه باید همزمان `config.json`، `upstream.json` و `CHANGELOG.md` همان برنامه به‌روزرسانی شوند.
4. **الزام ثبت آدرس ریپو اصلی، کامیت پین‌شده و شرح کامل منطق هر پچ:**
   - هر پوشهٔ برنامه باید دقیقاً `upstream_repo`، `tested_base_tag` و `tested_base_commit` را ثبت کند.
   - برای هر فایل در `patches/` (`001_...patch` و غیره) باید در `README.md` همان برنامه توضیح داده شود: **هدف/مسئله**، **فایل‌ها و منطق فنی دقیق** (برای بازنویسی/Rebase توسط هوش مصنوعی در نسخه‌های آیندهٔ Upstream)، و **دستور تست/Verify**.

---

## ۳. چرخهٔ استاندارد کار و انتشار نسخهٔ جدید (Release Workflow)

### الف) استفاده سریع روی کامپیوتر جدید (بدون بیلد)
به صفحهٔ [**GitHub Releases**](https://github.com/shahab47/Editor_47/releases) بروید، آخرین تگ برنامه (مثلاً `soundcraft-v0.21.0-47.1`) را باز کنید و فایل `.exe` یا `.zip` را مستقیم دانلود و اجرا کنید.

### ب) بیلد از سورس و تست محلی
```powershell
cd development\<app-name>
.\check-patches.cmd      # تست خشک پچ‌ها بدون کامپایل
.\build.cmd              # دانلود خودکار سورس پین‌شده + اعمال پچ‌ها + تست + بیلد Release در dist\
```
یا به‌صورت دستی با Git:
```bash
cd development/<app-name>
git clone <upstream_repo_url> upstream_local
cd upstream_local
git checkout <tested_base_tag_or_commit>
# کپی فایل‌های overlay/ به داخل upstream_local/ (در صورت وجود)
git apply --check ../patches/001_*.patch
git apply ../patches/001_*.patch
```

### ج) انتشار نسخهٔ بیلدشدهٔ جدید روی GitHub Releases (خودکار)
```powershell
# ۱. پس از تست کامل پچ‌ها، نسخه را در config.json، upstream.json، CHANGELOG.md و لینک‌های دانلود بالای README.md به‌روز کنید (مثلاً 0.21.0-47.2)
# ۲. مطمئن شوید هیچ پوشهٔ *_local/ یا dist/ در گیت نیست:
git status --short

# ۳. کامیت، ثبت تگ نسخه و پوش (GitHub Actions بلافاصله بیلد و ریلیز را خودکار می‌سازد):
git add development/<app-name>/
git commit -m "development/<app-name>: release v0.21.0-47.2"
git tag -a "<app-name>-v0.21.0-47.2" -m "<App> 47 v0.21.0-47.2"
git push origin main --tags
```
- پس از پوش تگ، در تب **Actions** مخزن `Editor_47` بیلد خودکار ویندوز اجرا شده و پس از اتمام، فایل‌های `.exe`، `.zip` و `SHA256SUMS.txt` خودکار در صفحهٔ **Releases** قرار می‌گیرند.
