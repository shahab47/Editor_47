# پچ‌ها و راهنمای کامل **SoundCraft 47** (`development/soundcraft/`)

نسخهٔ شخصی‌سازی‌شدهٔ **SoundCraft** برای ادیت فوق‌سریع پادکست و صدا در **Editor_47**، شامل **۸ پچ مستقل**، **آیکون اختصاصی `47`**، **سیستم بیلد یک‌دستوری روی هر کامپیوتر ویندوز** و **انتشار خودکار فایل اجرایی آماده روی GitHub Releases**.

---

## ۰. نصب و اجرای سریع روی هر کامپیوتر جدید (به ساده‌ترین شکل ممکن)

برای استفاده از **SoundCraft 47** روی هر کامپیوتر ویندوز دیگر، **هیچ نیازی به نصب Rust، Git یا کامپایل کردن نیست**؛ فقط این ۳ کار ساده را انجام دهید:

### گام ۱ — دانلود مستقیم فایل آماده (`SoundCraft 47 v0.21.0-47.1`)
- **فایل اجرایی مستقیم بدون نصب (`63.05 MB` — پیشنهادی):**
  [soundcraft-47-v0.21.0-47.1-win-x64.exe](https://github.com/shahab47/Editor_47/releases/download/soundcraft-v0.21.0-47.1/soundcraft-47-v0.21.0-47.1-win-x64.exe)
- **نسخهٔ فشرده و سبک‌تر (`24.98 MB` — برای اینترنت کندتر):**
  [soundcraft-47-v0.21.0-47.1-win-x64.zip](https://github.com/shahab47/Editor_47/releases/download/soundcraft-v0.21.0-47.1/soundcraft-47-v0.21.0-47.1-win-x64.zip) *(فایل را Extract کنید تا `soundcraft-47.exe` بیرون بیاید)*
- **فایل چک‌سام تایید اصالت:**
  [SHA256SUMS.txt](https://github.com/shahab47/Editor_47/releases/download/soundcraft-v0.21.0-47.1/SHA256SUMS.txt)
- **صفحهٔ ریلیز و نسخه‌های جدیدتر:**
  [SoundCraft 47 v0.21.0-47.1](https://github.com/shahab47/Editor_47/releases/tag/soundcraft-v0.21.0-47.1) | [همهٔ ریلیزها](https://github.com/shahab47/Editor_47/releases)

### گام ۲ — اجرا (بدون نیاز به نصب!)
- فایل `soundcraft-47-v0.21.0-47.1-win-x64.exe` (یا `soundcraft-47.exe` داخل فایل ZIP) را هر جا می‌خواهید (مثلاً دسکتاپ یا یک پوشهٔ دلخواه) کپی کنید و **دابل‌کلیک** کنید.
- اگر ویندوز برای بار اول پنجرهٔ آبی `Windows protected your PC` (SmartScreen) را نشان داد، روی **`More info`** و سپس **`Run anyway`** کلیک کنید.

### گام ۳ — آمادهٔ کار!
- برنامه با تایتل **`SoundCraft 47`** و آیکون **`47`** باز می‌شود و تمام ۸ شخصی‌سازی و شورتکات‌ها (بخش ۲ و ۳ همین راهنما) از همان لحظه اول فعال هستند.
- تنظیمات و پروژه‌های شما در همان پوشهٔ استاندارد `%APPDATA%\SoundCraft\` ذخیره می‌شوند؛ بنابراین هیچ پروژه یا تنظیم قبلی از دست نمی‌رود.
- **نسخه‌های بعدی:** هر زمان پچ جدیدی اضافه کردیم یا SoundCraft آپدیت داد، فقط با زدن تگ جدید (مثلاً `soundcraft-v0.21.0-47.2` یا `soundcraft-v0.22.0-47.1`) و `git push origin main --tags` نسخهٔ بعدی خودکار ساخته و در همین صفحهٔ [Releases](https://github.com/shahab47/Editor_47/releases) منتشر می‌شود.

> **قانون دائمی بخش `development/`:** فایل اجرایی بیلدشده هرگز داخل گیت کامیت نمی‌شود (`dist/` و `*_local/` در `.gitignore` مسدودند) تا مخزن گیت همیشه سبک بماند؛ محل رسمی دانلود نسخهٔ بیلدشده همیشه **GitHub Releases** است.

---

## ۱. مشخصات ریپازیتوری اصلی (Upstream) و نسخه‌گذاری

- **نام نرم‌افزار پایه:** `SoundCraft` (`https://github.com/storytold/soundcraft.git`)
- **نام نسخهٔ شخصی‌سازی‌شده:** `SoundCraft 47` (`soundcraft-47.exe`)
- **نسخهٔ پایهٔ رسمی تست‌شده:** `v0.21.0` (`main` @ `b85d3a5325e4c412386b519c5ad357b980a56598`)
- **نسخهٔ فعلی SoundCraft 47:** **`0.21.0-47.1`** (تگ گیت: **`soundcraft-v0.21.0-47.1`**)
- **پوشه‌های کاری محلی (ایگنور خودکار در گیت):**
  - `upstream_local/` — کش سورس رسمی SoundCraft و ۵ وابستگی پین‌شدهٔ گیت‌هاب
  - `build_local/` — محیط تمیز اعمال پچ و کامپایل
  - `cargo_target_local/` — کش کامپایل Rust (`CARGO_TARGET_DIR`)
  - `dist/` — خروجی محلی (`dist/soundcraft-47.exe`، `dist/build-info.json` و `dist/release/`)

### استاندارد نام‌گذاری نسخه‌ها (Version Control)
- قالب رسمی نسخه: **`<upstream_semver>-47.<patch_revision>`** و تگ گیت: **`soundcraft-v<upstream_semver>-47.<patch_revision>`**.
- با هر اصلاح یا افزودن پچ روی همین پایه (`0.21.0`): عدد بعد از `47.` یک واحد بالا می‌رود (`0.21.0-47.1` ← `0.21.0-47.2`).
- با انتشار نسخهٔ رسمی جدید SoundCraft (مثلاً `v0.22.0`): نسخهٔ پایه به‌روز و شمارنده به `1` بازنشانی می‌شود (`0.22.0-47.1`).
- مقدار `soundcraft47_version` در [`config.json`](config.json) هنگام بیلد از طریق `SOUNDCRAFT_47_VERSION` وارد `apps/soundcraft/build.rs` می‌شود تا پنجرهٔ **About SoundCraft 47**، متادیتای ویندوز (`ProductVersion`) و `dist/build-info.json` دقیقاً یکسان باشند. تاریخچهٔ کامل در [`CHANGELOG.md`](CHANGELOG.md) ثبت است.

---

## ۲. قانون طلایی شورتکات‌ها و کلیدهای میانبر شخصی

> **قانون دائمی معماری:** هرگز هیچ شورتکات شخصی را در کد اصلی موتور یا منوهای SoundCraft هاردکد نکنید!
> تمام شورتکات‌های شخصی (چه تغییر شورتکات فرمان‌های پیش‌فرض و چه شورتکات فرمان‌های جدید) **فقط** از طریق [`patches/005_user_shortcuts.patch`](patches/005_user_shortcuts.patch) و [`overlay/crates/ui-egui/src/custom_keymap.rs`](overlay/crates/ui-egui/src/custom_keymap.rs) مدیریت می‌شوند، در `%APPDATA%\SoundCraft\ui.json` (بخش `shortcut_overrides`) ذخیره می‌شوند و هر لحظه در منوی **`Setup › Keyboard Shortcuts...`** به‌صورت زنده قابل جستجو، تغییر یا بازنشانی هستند.

| فرمان | شورتکات پیش‌فرض SoundCraft 47 | توضیح |
|---|---|---|
| `Edit › Cut` / `Copy` / `Paste` | `Ctrl+X` / `Ctrl+C` / `Ctrl+V` | کات کامل بازهٔ بین اولین تا آخرین کلیپ انتخاب‌شده روی ویندوز |
| `Select From Event to End` | `A` | انتخاب از کلیپ فعلی تا انتهای تایم‌لاین (در صورت عضویت در Edit Group فعال فقط همان گروه، وگرنه کل تایم‌لاین) |
| `Select From Event to Start` | `Shift+A` | انتخاب از کلیپ فعلی تا ابتدای تایم‌لاین (با احترام به Edit Group فعال) |
| `Remove Gaps` | `Shift+G` | حذف تمام فضاهای خالی بین کلیپ‌های انتخاب‌شده روی یک ترک در یک مرحله Undo |
| `Set Export Range from Selection` | `P` | ثبت محدودهٔ خروجی ماندگار (نوار سبز خط‌کش، ذخیره در `.scraft`) از روی کلیپ‌های انتخاب‌شده |
| `Bounce Mix` (اکسپورت) | `Ctrl+M` | باز کردن خروجی میکس با اعمال خودکار Export Range |
| `Mute Clips` | `Ctrl+Shift+M` | جابه‌جایی اصولی تداخل `Ctrl+M` بدون هاردکد |
| `Window › Mix in Separate Window` | `Ctrl+Shift+=` | باز/بستن پنجرهٔ مستقل سیستم‌عاملی Mix برای مانیتور دوم |
| `Toggle Mix / Edit` | `Ctrl+=` | در حالت چندمانیتوره، جابه‌جایی فوکوس دوطرفه بین پنجرهٔ Edit و Mix |
| `Options › Magnetic Clip Snap` | *(قابل تنظیم در Keyboard Shortcuts)* | روشن/خاموش کردن اسنپ مغناطیسی نرم در حالت `SLIP` (بای‌پس لحظه‌ای با نگه داشتن `Alt`) |

---

## ۳. فهرست کامل پچ‌ها، نحوهٔ کارکرد و منطق فنی (مرجع Rebase)

تمام ۸ پچ به‌صورت **کاملاً مستقل (Zero Overlap)** ساخته شده‌اند و منطق اصلی هر ویژگی در ماژول اختصاصی خودش داخل `overlay/` قرار دارد تا در آپدیت‌های آیندهٔ SoundCraft کمترین احتمال تعارض (Conflict) وجود داشته باشد.

### `patches/001_clipboard_shortcuts.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/custom_shortcuts.rs`
- **مسئله و رفتار:** رفع باگ ویندوز در `egui` (`#1408`) برای رویدادهای `Event::Cut/Copy/Paste`، کات کامل بازهٔ بین کلیپ‌های انتخاب‌شده و پاک کردن `selected_clips` پس از کات.
- **فایل‌های تغییریافته:** `crates/ui-egui/src/lib.rs`، `app.rs`، `shortcuts.rs`.
- **تست تایید:** `cargo test -p soundcraft-ui-egui --lib custom_shortcuts`

### `patches/002_custom_workflow_commands.patch`
- **ماژول‌های Overlay:** `overlay/crates/engine/src/cmd/custom_workflow.rs` و `overlay/crates/ui-egui/src/custom_export.rs`
- **مسئله و رفتار:** افزودن فرمان‌های `edit.select_from_event_to_end`، `edit.select_from_event_to_start` (با تشخیص Edit Group فعال)، `edit.remove_gaps` (تک‌ترکه با یک گام Undo)، و `Export Range` ماندگار در فایل `.scraft` (`edit.set_export_range` / `edit.clear_export_range`) با نوار سبز روی خط‌کش، نمایش در دیالوگ Bounce + دکمهٔ `Clear` و احترام خودکار در `Bounce Mix` و `Bounce Stems`.
- **فایل‌های تغییریافته:** `crates/engine/src/cmd.rs`، `cmd/file.rs`، `crates/model/src/session.rs`، `crates/ui-egui/src/lib.rs`، `app.rs`، `menus.rs`، `bounce.rs`، `edit_window/rulers.rs`.
- **تست تایید:** `cargo test -p soundcraft-engine --lib custom_workflow` و `cargo test -p soundcraft-ui-egui --lib custom_export`

### `patches/003_multimonitor_windows.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/custom_windows.rs`
- **مسئله و رفتار:** پشتیبانی واقعی چندمانیتوره: پنجرهٔ مستقل سیستم‌عاملی Mix (`Window › Mix in Separate Window` درست زیر `Window › Edit`) با ذخیرهٔ مختصات مانیتور/ابعاد/Maximize در `ui.json`، فعال ماندن شورتکات‌ها هنگام فوکوس روی پنجره‌های جداشده، جابه‌جایی فوکوس دوطرفه با `Ctrl+=`، پنل‌های داک بومی (`DockConfig::default().native_windows(true)`) و پنجره‌های جداشوندهٔ بومی برای Transport، Big Counter، Video، Video Universe و پلاگین‌های داخلی.
- **فایل‌های تغییریافته:** `crates/ui-egui/src/lib.rs`، `app.rs`، `menus.rs`، `panels/windows.rs`، `panels/extra_windows.rs`، `panels/video_window.rs`، `plugin_windows.rs`، `docking.rs`.
- **تست تایید:** `cargo test -p soundcraft-ui-egui --lib custom_windows`

### `patches/004_ruler_drag_zoom.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/custom_ruler_zoom.rs`
- **مسئله و رفتار:** ناوبری دوبعدی شبیه **Studio One** روی خط‌کش تایم‌لاین: کلیک و نگه داشتن روی خط‌کش، **زمان دقیق تایم‌لاین** (مثلاً دقیقهٔ ۲:۰۰) را زیر موس قفل می‌کند بدون اینکه خود موس روی صفحه قفل شود؛ کشیدن به پایین = زوم این (+20% حساسیت بیشتر، `RULER_ZOOM_RATE = 0.0144`)، کشیدن به بالا = زوم اوت، کشیدن به چپ = حرکت به سمت انتهای پروژه، کشیدن به راست = بازگشت به ابتدا؛ کلیک ساده بدون درگ Playhead را جابه‌جا می‌کند. کرسرهای مجزای ویندوز: فلش عادی (`Default`) هنگام Hover، دست واقعی (`PointingHand` / `IDC_HAND`) هنگام پن افقی و فلش عمودی (`ResizeVertical` / `IDC_SIZENS`) هنگام زوم.
- **فایل‌های تغییریافته:** `crates/ui-egui/src/lib.rs`، `crates/ui-egui/src/edit_window/rulers.rs`.
- **تست تایید:** `cargo test -p soundcraft-ui-egui --lib custom_ruler_zoom`

### `patches/005_user_shortcuts.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/custom_keymap.rs`
- **مسئله و رفتار:** لایهٔ غیرهاردکد شخصی‌سازی شورتکات‌ها (`UiState.shortcut_overrides` در `ui.json`) همراه با پنجرهٔ ویرایش زنده در `Setup › Keyboard Shortcuts...` و همگام‌سازی فوری با منوها و Command Palette.
- **فایل‌های تغییریافته:** `crates/ui-egui/src/lib.rs`، `app.rs`، `shortcuts.rs`، `menus.rs`، `panels/windows.rs`، `dialogs/shortcuts.rs`.
- **تست تایید:** `cargo test -p soundcraft-ui-egui --lib custom_keymap`

### `patches/006_ruler_selector.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/edit_window/custom_rulers.rs`
- **مسئله و رفتار:** انتخابگر خط‌کش‌ها به سبک **Pro Tools**: دکمهٔ `▼` در گوشهٔ بالا-راست سرستون خط‌کش‌ها و راست‌کلیک روی نام هر خط‌کش منوی چک‌لیست باز-مانا برای همهٔ ۱۰ خط‌کش همراه با پریست‌های `All` و `Minimal` باز می‌کند (آخرین خط‌کش باقی‌مانده هرگز مخفی نمی‌شود). کلیک چپ روی خط‌کش زمانی Main Timebase را عوض می‌کند و `Alt+Click` خط‌کش را مخفی می‌کند.
- **فایل‌های تغییریافته:** `crates/ui-egui/src/edit_window/rulers.rs`.
- **تست تایید:** `cargo test -p soundcraft-ui-egui --lib custom_rulers`

### `patches/007_magnetic_clip_snap.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/edit_window/custom_snap.rs`
- **مسئله و رفتار:** اسنپ مغناطیسی نرم در حالت **`SLIP`** (شبیه Studio One و Premiere): وقتی یک کلیپ یا دسته کلیپ را درگ می‌کنید (یا لبه را Trim می‌کنید)، اگر **ابتدا**، **انتها** یا لبه‌های کلیپ مستقیم‌گرفته‌شده تا شعاع **۸ پیکسل** روی صفحه به لبه‌های کلیپ‌های دیگر (همان ترک یا سایر ترک‌های قابل مشاهده)، مارکرها یا `0` نزدیک شود به‌صورت نرم می‌چسبد (با اولویت جزئی برای همان ترک مقصد) و خط راهنمای عمودی فیروزه‌ای نمایش می‌دهد. با نگه داشتن `Alt` موقتاً بای‌پس می‌شود، با `Ctrl` به `GRID` سوییچ می‌کند، از `Options › Magnetic Clip Snap` قابل روشن/خاموش شدن است و کلیک ساده بدون درگ (`delta == 0`) هیچ اسنپ ناخواسته‌ای ایجاد نمی‌کند.
- **فایل‌های تغییریافته:** `crates/ui-egui/src/lib.rs`، `edit_window.rs`، `edit_window/drag.rs`، `edit_window/overlay.rs`، `menus.rs`.
- **تست تایید:** `cargo test -p soundcraft-ui-egui --lib custom_snap`

### `patches/008_branding_47.patch`
- **دارایی‌های Overlay:** آیکون‌های SoundCraft 47 در `overlay/assets/app-icon/` (`icon.svg`، `soundcraft.ico` چندسایزی 16..256px، `soundcraft-1024.png`، `soundcraft-macos-512.png`، `hicolor/128x128/...png` و `hicolor/256x256/...png`) + اسکریپت بازتولید [`scripts/Generate-Icon47.ps1`](scripts/Generate-Icon47.ps1).
- **مسئله و رفتار:** تغییر عنوان پنجره‌ها، منو، About و متادیتای PE به **`SoundCraft 47`**، تزریق نسخهٔ `SOUNDCRAFT_47_VERSION` در `apps/soundcraft/build.rs` و تزریق بومی مانیفست + آیکون `.ico` در فایل اجرایی توسط [`scripts/Embed-WinManifest.ps1`](scripts/Embed-WinManifest.ps1).
- **فایل‌های تغییریافته:** `crates/ui-egui/src/os_window.rs`، `panels/about.rs`، `menus.rs`، `preferences.rs`، `apps/soundcraft/build.rs`، `apps/soundcraft/src/native_menu.rs`.
- **تست تایید:** `cargo test -p soundcraft-ui-egui --lib custom_branding_47`

---

## ۴. راهنمای کامل بیلد از سورس روی هر کامپیوتر جدید (ویندوز)

### پیش‌نیازها (یک‌بار روی سیستم جدید)
1. نصب **Rust** نسخهٔ `1.95` یا بالاتر از [rustup.rs](https://rustup.rs/) (با یکی از دو toolchain زیر):
   - **پیشنهادی (MSVC):** `stable-x86_64-pc-windows-msvc` همراه با Visual Studio C++ Build Tools
   - **یا MinGW GNU:** `stable-x86_64-pc-windows-gnu` همراه با WinLibs MinGW64
2. PowerShell (پیش‌فرض ویندوز) — **حتی بدون نیاز به `git.exe`!** اسکریپت [`scripts/Resolve-GitDeps.ps1`](scripts/Resolve-GitDeps.ps1) هر ۵ وابستگی پین‌شدهٔ گیت‌هاب را با فایل ZIP تک‌کامیت (~۱۳ مگابایت به جای ۲۵۰+ مگابایت تاریخچهٔ گیت) خودکار دانلود و کش می‌کند.

### مراحل بیلد یک‌دستوری (گام‌به‌گام)
```powershell
# ۱. کلون مخزن و ورود به پوشهٔ SoundCraft 47:
git clone https://github.com/shahab47/Editor_47.git
cd Editor_47\development\soundcraft

# ۲. تست خشک سازگاری هر ۸ پچ با کامیت پین‌شده در config.json (سریع، بدون کامپایل):
.\check-patches.cmd

# ۳. بیلد کامل (دانلود سورس و deps، اعمال ۸ پچ، اجرای تست‌های سفارشی، کامپایل Release، تزریق مانیفست و آیکون ۴۷):
.\build.cmd
```
خروجی نهایی آمادهٔ اجرا در **`dist\soundcraft-47.exe`** ساخته می‌شود.

### سوییچ‌ها و دستورهای کاربردی هنگام توسعه و آپدیت
```powershell
# بیلد سریع آفلاین (وقتی کش upstream_local و cargo_target_local از قبل وجود دارد):
.\build.cmd -Offline

# بیلد بدون اجرای تست‌ها (فقط برای تست سریع محلی):
.\build.cmd -Offline -SkipTests

# تست سازگاری پچ‌ها با آخرین نسخهٔ رسمی جدید SoundCraft پیش از ارتقا:
.\check-patches.cmd -LatestRelease

# تست سازگاری با یک تگ یا برنچ مشخص (مثلاً v0.22.0 یا main):
.\check-patches.cmd -Ref v0.22.0

# بیلد روی آخرین نسخهٔ رسمی جدید SoundCraft:
.\build.cmd -LatestRelease

# ساخت بسته‌های آمادهٔ انتشار (.exe + .zip + SHA256SUMS.txt) داخل dist\release\:
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\Package-Release.ps1
```

### نکات مهم فنی و عیب‌یابی بیلد روی ویندوز
- **قفل بودن فایل هنگام بیلد:** اگر `dist\soundcraft-47.exe` هنگام بیلد باز باشد، `apply-and-build.ps1` برنامهٔ باز شما را نمی‌بندد و بیلد جدید را خودکار با نام `dist\soundcraft-47-new.exe` یا `dist\soundcraft-47-HHmmss.exe` ذخیره و در `dist\build-info.json` ثبت می‌کند.
- **سازگاری کامل با هر دو کامپایلر MSVC و MinGW GNU:**
  - روی MSVC، ابزار `winresource` داخل `build.rs` هم آیکون `47` و هم `VERSIONINFO` را در فایل اجرایی می‌نشاند و `Embed-WinManifest.ps1` با تشخیص دقیق منابع موجود، آیکون را حفظ و فقط مانیفست ComCtl v6 + PerMonitorV2 را همگام می‌کند.
  - روی MinGW GNU (به‌ویژه در مسیرهای دارای فاصله)، `Embed-WinManifest.ps1` هر دو منبع `RT_MANIFEST` (برای جلوگیری از خطای `0xc0000139` در `TaskDialogIndirect`) و `RT_GROUP_ICON` / `RT_ICON` (آیکون `47`) را مستقیماً با API بومی ویندوز در `.exe` تزریق می‌کند و ۶ بار در برابر قفل لحظه‌ای Windows Defender تلاش مجدد انجام می‌دهد.
- **اجرای تست‌های تکی بدون دستکاری تنظیمات شخصی کاربر:** برای تست زندهٔ GUI همیشه پیش از اجرا `$env:SOUNDCRAFT_NO_PREFS = "1"` بگذارید و با `--demo --no-audio` اجرا کنید تا فایل `%APPDATA%\SoundCraft\ui.json` تغییر نکند.
- **بازتولید آیکون `47` در صورت تغییر آیکون پایهٔ SoundCraft:** اسکریپت [`scripts/Generate-Icon47.ps1`](scripts/Generate-Icon47.ps1) به‌صورت خودکار از روی `assets/app-icon/soundcraft-1024.png` و `icon.svg` جدیدِ Upstream کل ۶ فایل آیکون `47` را بازتولید می‌کند.

### اعمال دستی پچ‌ها با Git (در صورت نیاز روی لینوکس/مک یا دیباگ)
```bash
cd development/soundcraft
git clone https://github.com/storytold/soundcraft.git upstream_local
cd upstream_local
git checkout b85d3a5325e4c412386b519c5ad357b980a56598

# کپی پوشهٔ ../overlay/* به داخل upstream_local/
for p in ../patches/*.patch; do git apply --check "$p" && git apply "$p"; done

SOUNDCRAFT_47_VERSION=0.21.0-47.1 cargo test -p soundcraft-engine --lib custom_workflow
SOUNDCRAFT_47_VERSION=0.21.0-47.1 cargo test -p soundcraft-ui-egui --lib
SOUNDCRAFT_47_VERSION=0.21.0-47.1 cargo build --release -p soundcraft
```

---

## ۵. راهنمای انتشار نسخهٔ جدید روی GitHub Releases (خودکار)

هر زمان پچ جدیدی اضافه کردید یا روی نسخهٔ رسمی جدید SoundCraft ارتقا دادید:
1. پچ جدید را با شمارهٔ بعدی در `patches/` ذخیره و با `.\check-patches.cmd` و `.\build.cmd` محلی تست کنید.
2. نسخهٔ جدید (مثلاً `0.21.0-47.2` یا `0.22.0-47.1`) را در این ۳ فایل ثبت کنید:
   - [`config.json`](config.json) (`soundcraft47_version` و در صورت ارتقای پایه، `ref` و `upstream_version`)
   - [`upstream.json`](upstream.json) (`soundcraft47_version`، `tested_base_tag`، `tested_base_commit` و لیست `patches`)
   - [`CHANGELOG.md`](CHANGELOG.md)
3. مطمئن شوید هیچ پوشهٔ `*_local/` یا `dist/` در گیت نیست، کامیت کنید، تگ نسخه را بزنید و پوش کنید:
```powershell
git status --short
git add development/soundcraft/
git commit -m "development/soundcraft: release SoundCraft 47 v0.21.0-47.2"
git tag -a "soundcraft-v0.21.0-47.2" -m "SoundCraft 47 v0.21.0-47.2"
git push origin main --tags
```
4. **انتشار خودکار:** بلافاصله پس از پوش تگ، ورک‌فلو [`.github/workflows/release-soundcraft-47.yml`](../../.github/workflows/release-soundcraft-47.yml) روی Runner رایگان `windows-latest` گیت‌هاب اجرا می‌شود، پچ‌ها را اعمال، تست‌ها را پاس، بیلد Release را تولید و فایل‌های `.exe`، `.zip` و `SHA256SUMS.txt` را خودکار در [**GitHub Releases**](https://github.com/shahab47/Editor_47/releases) منتشر می‌کند. *(از تب Actions گیت‌هاب با دکمهٔ **Run workflow** هم هر زمان قابل اجراست.)*

---

## ۶. تاریخچهٔ نسخه‌ها
- **`2026-12-12` (`0.21.0-47.1`):** انتشار اولیهٔ **SoundCraft 47** شامل ۸ پچ مستقل، آیکون اختصاصی `47`، سیستم بیلد پورتابل و انتشار خودکار در GitHub Releases. (جزئیات کامل در [`CHANGELOG.md`](CHANGELOG.md))
