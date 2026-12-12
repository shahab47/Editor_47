# پچ‌های شخصی‌سازی **SoundCraft 47** (`development/soundcraft/`)

نسخهٔ شخصی‌سازی‌شدهٔ **SoundCraft** برای گردش‌کار سریع ادیت پادکست و صدا در **Editor_47**، با ساختار **۱۰۰٪ مبتنی بر پچ‌های مستقل (Patches + Modular Overlays)** تا بدون آپلود سورس کامل SoundCraft در گیت، روی هر کامپیوتر جدید قابل بازآفرینی باشد و همگام با آپدیت‌های رسمی SoundCraft به‌روز بماند.

---

## ۱. مشخصات ریپازیتوری اصلی (Upstream) و نسخه‌گذاری

- **نام نرم‌افزار پایه:** `SoundCraft`
- **نام نسخهٔ شخصی‌سازی‌شده:** `SoundCraft 47` (`soundcraft-47.exe`)
- **آدرس رسمی ریپازیتوری (Upstream):** `https://github.com/storytold/soundcraft.git`
- **نسخهٔ پایهٔ رسمی تست‌شده:** `v0.21.0` (`main` @ `b85d3a5325e4c412386b519c5ad357b980a56598`)
- **نسخهٔ فعلی SoundCraft 47:** **`0.21.0-47.1`**
- **پوشه‌های کاری محلی (ایگنور خودکار در `.gitignore` ریشه با `**/*_local/` و `**/dist/`):**
  - `upstream_local/` — کش سورس رسمی و وابستگی‌های پین‌شده
  - `build_local/` — محیط تمیز اعمال پچ و کامپایل
  - `cargo_target_local/` — کش کامپایل Rust (`CARGO_TARGET_DIR`)
  - `dist/` — خروجی نهایی اجرایی (`dist/soundcraft-47.exe` و `dist/build-info.json`)

### استاندارد نام‌گذاری نسخه‌ها (Versioning Policy)
قالب رسمی نسخه در این پروژه **`<upstream_semver>-47.<patch_revision>`** و قالب تگ گیت **`soundcraft-v<upstream_semver>-47.<patch_revision>`** است:
- **مثال فعلی:** `0.21.0-47.1` (تگ: `soundcraft-v0.21.0-47.1`)
- هنگام تغییر یا افزودن پچ روی همان نسخهٔ پایهٔ SoundCraft (`0.21.0`): عدد بعد از `47.` افزایش می‌یابد (`0.21.0-47.2`، `0.21.0-47.3`، …).
- هنگام ارتقا به نسخهٔ رسمی جدید SoundCraft (مثلاً `v0.22.0`): نسخهٔ پایه به‌روز شده و شمارنده به `1` بازنشانی می‌شود (`0.22.0-47.1`).
- نسخهٔ ثبت‌شده در [`config.json`](config.json) هنگام بیلد از طریق `SOUNDCRAFT_47_VERSION` وارد `apps/soundcraft/build.rs` می‌شود تا پنجرهٔ **About SoundCraft 47**، متادیتای PE ویندوز (`ProductVersion`) و فایل `dist/build-info.json` همگی دقیقاً یکسان باشند. تاریخچهٔ کامل تغییرات در [`CHANGELOG.md`](CHANGELOG.md) ثبت می‌شود.

---

## ۲. قانون طلایی معماری شورتکات‌ها (الزامی برای تمام پچ‌های آینده)

> **هرگز هیچ شورتکات شخصی را در کد اصلی موتور یا منوهای SoundCraft هاردکد نکنید!**
> تمام شورتکات‌های شخصی (چه تغییر شورتکات فرمان‌های پیش‌فرض SoundCraft و چه شورتکات فرمان‌های سفارشی جدید) **فقط** از طریق [`patches/005_user_shortcuts.patch`](patches/005_user_shortcuts.patch) و [`overlay/crates/ui-egui/src/custom_keymap.rs`](overlay/crates/ui-egui/src/custom_keymap.rs) تعریف می‌شوند، در `%APPDATA%\SoundCraft\ui.json` زیر کلید `shortcut_overrides` ذخیره می‌شوند و داخل `Setup › Keyboard Shortcuts...` به‌صورت زنده قابل تغییر یا بازنشانی هستند.

---

## ۳. فهرست کامل پچ‌ها و منطق فنی آن‌ها (مرجع بازآفرینی / Rebase)

تمام ۸ پچ زیر به‌صورت **کاملاً مستقل و بدون تداخل (Zero Overlap)** طراحی شده‌اند؛ هر پچ منطق اصلی خود را در یک ماژول جداگانه داخل `overlay/` نگه می‌دارد تا فایل‌های `.patch` بسیار کوچک، خوانا و مقاوم به آپدیت‌های آینده باشند.

### `patches/001_clipboard_shortcuts.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/custom_shortcuts.rs`
- **هدف و مسئله:** رفع باگ ویندوز در `egui` (`#1408`) که `Ctrl+X/C/V` را به‌صورت `Event::Cut/Copy/Paste` می‌فرستاد و باعث می‌شد کات/کپی/پیست کلیپ‌های انتخاب‌شده کار نکند؛ همچنین کات کردن **کل بازهٔ بین اولین تا آخرین کلیپ انتخاب‌شده** و پاک کردن `selected_clips` پس از کات.
- **منطق فنی تغییر:** در `crates/ui-egui/src/shortcuts.rs` و `app.rs` رویدادهای کلیپ‌بورد ویندوز وقتی تکست‌فیلدی فوکوس ندارد به `custom_shortcuts` مسیریابی می‌شوند و به `edit.cut` / `edit.copy` / `edit.paste` متصل می‌گردند.
- **نحوهٔ تست و تایید:**
  ```powershell
  cargo test -p soundcraft-ui-egui --lib custom_shortcuts
  ```

### `patches/002_custom_workflow_commands.patch`
- **ماژول‌های Overlay:** `overlay/crates/engine/src/cmd/custom_workflow.rs` و `overlay/crates/ui-egui/src/custom_export.rs`
- **هدف و مسئله:** افزودن ۳ ابزار کلیدی ادیت پادکست بدون شورتکات هاردکد:
  1. **`edit.select_from_event_to_end`** و **`edit.select_from_event_to_start`**: انتخاب از کلیپ فعلی تا انتها یا ابتدای تایم‌لاین؛ در صورت عضویت در Edit Group فعال فقط ترک‌های همان گروه، وگرنه کل تایم‌لاین.
  2. **`edit.remove_gaps`**: حذف تمام فضاهای خالی بین کلیپ‌های انتخاب‌شده روی **یک ترک واحد** در یک گام اتمیک Undo.
  3. **Export Range ماندگار (`edit.set_export_range` / `edit.clear_export_range`):** ذخیره در فایل `.scraft` (`Session.export_range`)، نمایش نوار سبز روی خط‌کش، نمایش در دیالوگ Bounce همراه با دکمهٔ `Clear`، و اعمال خودکار در `Bounce Mix` و `Bounce Stems`.
- **فایل‌های تغییریافته:** `crates/engine/src/cmd.rs`، `crates/engine/src/cmd/file.rs`، `crates/model/src/session.rs`، `crates/ui-egui/src/lib.rs`، `app.rs`، `menus.rs`، `bounce.rs`، `edit_window/rulers.rs`.
- **نحوهٔ تست و تایید:**
  ```powershell
  cargo test -p soundcraft-engine --lib custom_workflow
  cargo test -p soundcraft-ui-egui --lib custom_export
  ```

### `patches/003_multimonitor_windows.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/custom_windows.rs`
- **هدف و مسئله:** پشتیبانی واقعی از چند مانیتور:
  - پنجرهٔ مستقل سیستم‌عاملی **Mix** (`Window › Mix in Separate Window` درست زیر `Window › Edit`) با ذخیرهٔ موقعیت، ابعاد و وضعیت Maximize در `ui.json`.
  - فعال ماندن تمام شورتکات‌ها هنگام فوکوس روی پنجره‌های جداشده.
  - جابه‌جایی فوکوس دوطرفه بین Edit و Mix با `Ctrl+=` و بازگشت به Edit هنگام بستن Mix.
  - فعال‌سازی پنجره‌های بومی سیستم‌عاملی برای پنل‌های داک شناور (`DockConfig::default().native_windows(true)`) و جداسازی پنجره‌های **Transport**، **Big Counter**، **Video**، **Video Universe** و **پلاگین‌های داخلی**.
- **فایل‌های تغییریافته:** `crates/ui-egui/src/lib.rs`، `app.rs`، `menus.rs`، `panels/windows.rs`، `panels/extra_windows.rs`، `panels/video_window.rs`، `plugin_windows.rs`، `docking.rs`.
- **نحوهٔ تست و تایید:**
  ```powershell
  cargo test -p soundcraft-ui-egui --lib custom_windows
  ```

### `patches/004_ruler_drag_zoom.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/custom_ruler_zoom.rs`
- **هدف و مسئله:** ناوبری دوبعدی یکپارچه روی خط‌کش تایم‌لاین دقیقاً به سبک **Studio One**:
  - قفل شدن روی **زمان کلیک‌شده در تایم‌لاین** (مثلاً دقیقهٔ ۲:۰۰) بدون قفل کردن کرسر روی صفحه.
  - درگ به پایین = زوم افقی به داخل، درگ به بالا = زوم افقی به بیرون (`RULER_ZOOM_RATE = 0.0144`، +20% حساسیت بیشتر).
  - درگ افقی طبیعی (کشیدن به چپ = حرکت به سمت انتهای پروژه، کشیدن به راست = بازگشت به ابتدا).
  - کلیک ساده بدون درگ همچنان Playhead را جابه‌جا می‌کند.
  - کرسرهای مجزای ویندوز: فلش عادی روی Hover (`Default`)، دست واقعی هنگام پن (`PointingHand` / `IDC_HAND`) و فلش عمودی هنگام زوم (`ResizeVertical` / `IDC_SIZENS`).
- **فایل‌های تغییریافته:** `crates/ui-egui/src/lib.rs`، `crates/ui-egui/src/edit_window/rulers.rs`.
- **نحوهٔ تست و تایید:**
  ```powershell
  cargo test -p soundcraft-ui-egui --lib custom_ruler_zoom
  ```

### `patches/005_user_shortcuts.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/custom_keymap.rs`
- **هدف و مسئله:** لایهٔ غیرهاردکد شخصی‌سازی شورتکات‌ها در `UiState.shortcut_overrides` (`ui.json`) همراه با ویرایشگر زنده، جستجوپذیر و کلیک-برای-ثبت داخل `Setup › Keyboard Shortcuts...` و همگام‌سازی فوری با منوها و Command Palette (`craft_keymap::Overrides`).
- **پروفایل پیش‌فرض کاربر (فقط یک‌بار Seed می‌شود و بعداً کاملاً قابل ویرایش است):**
  - `file.bounce_mix` → `Cmd+M` (و `edit.mute_clips` → `Cmd+Shift+M`)
  - `edit.select_from_event_to_end` → `A` (و `track.bypass_inserts` → بدون شورتکات)
  - `edit.select_from_event_to_start` → `Shift+A`
  - `edit.remove_gaps` → `Shift+G`
  - `edit.set_export_range` → `P`
  - `window.mix_separate` → `Cmd+Shift+=`
- **فایل‌های تغییریافته:** `crates/ui-egui/src/lib.rs`، `app.rs`، `shortcuts.rs`، `menus.rs`، `panels/windows.rs`، `dialogs/shortcuts.rs`.
- **نحوهٔ تست و تایید:**
  ```powershell
  cargo test -p soundcraft-ui-egui --lib custom_keymap
  ```

### `patches/006_ruler_selector.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/edit_window/custom_rulers.rs`
- **هدف و مسئله:** انتخابگر خط‌کش‌ها به سبک **Pro Tools**: دکمهٔ کوچک `▼` در گوشهٔ بالا-راست سرستون خط‌کش‌ها + راست‌کلیک روی نام هر خط‌کش، چک‌لیست باز-مانا برای هر ۱۰ خط‌کش همراه با پریست‌های `All` و `Minimal` (جلوگیری از مخفی شدن آخرین خط‌کش باقی‌مانده)، کلیک چپ روی خط‌کش‌های زمانی برای تنظیم Main Timebase، و `Alt+Click` برای مخفی کردن سریع خط‌کش.
- **فایل‌های تغییریافته:** `crates/ui-egui/src/edit_window/rulers.rs`.
- **نحوهٔ تست و تایید:**
  ```powershell
  cargo test -p soundcraft-ui-egui --lib custom_rulers
  ```

### `patches/007_magnetic_clip_snap.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/edit_window/custom_snap.rs`
- **هدف و مسئله:** اسنپ مغناطیسی نرم در حالت `SLIP` (شبیه Studio One و Premiere):
  - فقط در `EditMode::Slip` و زمانی که `Options › Magnetic Clip Snap` (`ui.magnetic_clip_snap`، پیش‌فرض روشن) فعال است عمل می‌کند؛ با نگه داشتن `Alt` موقتاً بای‌پس و با `Ctrl` به `GRID` سوییچ می‌شود.
  - در شعاع **۸ پیکسل** روی صفحه، هم **ابتدا**، هم **انتها** و هم لبه‌های کلیپ مستقیم‌گرفته‌شده (در جابه‌جایی تک‌کلیپ، چندکلیپ و Trim) به لبه‌های کلیپ‌های دیگر در ترک جاری و سایر ترک‌های قابل مشاهده، مارکرها و `0` می‌چسبد (با اولویت جزئی برای همان ترک مقصد).
  - هنگام اسنپ خط عمودی فیروزه‌ای روی تایم‌لاین رسم می‌کند و روی کلیک ساده بدون درگ (`delta == 0`) هیچ اسنپ ناخواسته‌ای انجام نمی‌دهد.
- **فایل‌های تغییریافته:** `crates/ui-egui/src/lib.rs`، `edit_window.rs`، `edit_window/drag.rs`، `edit_window/overlay.rs`، `menus.rs`.
- **نحوهٔ تست و تایید:**
  ```powershell
  cargo test -p soundcraft-ui-egui --lib custom_snap
  ```

### `patches/008_branding_47.patch`
- **دارایی‌های Overlay:** آیکون‌های تولیدشده از آیکون اصلی SoundCraft با عدد **`47`** در `overlay/assets/app-icon/` (`icon.svg`، `soundcraft.ico` چندسایزی 16..256px، `soundcraft-1024.png`، `soundcraft-macos-512.png`، `hicolor/128x128/...png` و `hicolor/256x256/...png`) + اسکریپت بازتولید [`scripts/Generate-Icon47.ps1`](scripts/Generate-Icon47.ps1).
- **هدف و مسئله:**
  - تغییر عنوان پنجرهٔ اصلی، پنجرهٔ جداشدهٔ Mix، منوی برنامه و پنجرهٔ About از `SoundCraft` به **`SoundCraft 47`** (با حفظ مسیر تنظیمات `%APPDATA%\SoundCraft\` تا پروژه‌ها و تنظیمات قبلی بی‌دردسر کار کنند).
  - خواندن نسخهٔ اختصاصی `SOUNDCRAFT_47_VERSION` (پیش‌فرض `0.21.0-47.1`) در `apps/soundcraft/build.rs` برای نمایش در About و متادیتای ویندوز.
  - تزریق بومی هر دو منبع `RT_MANIFEST` (ComCtl v6 + PerMonitorV2) و `RT_GROUP_ICON` / `RT_ICON` (آیکون 47) در `dist/soundcraft-47.exe` توسط [`scripts/Embed-WinManifest.ps1`](scripts/Embed-WinManifest.ps1).
- **فایل‌های تغییریافته:** `crates/ui-egui/src/os_window.rs`، `crates/ui-egui/src/panels/about.rs`، `crates/ui-egui/src/menus.rs`، `crates/ui-egui/src/preferences.rs`، `apps/soundcraft/build.rs`، `apps/soundcraft/src/native_menu.rs`.
- **نحوهٔ تست و تایید:**
  ```powershell
  cargo test -p soundcraft-ui-egui --lib custom_branding_47
  ```

---

## ۴. راه‌اندازی و بیلد روی هر کامپیوتر جدید (ویندوز)

### پیش‌نیازها
1. **Rust Toolchain** (`rustup` — ویندوز MSVC یا `stable-x86_64-pc-windows-gnu` به همراه WinLibs MinGW64)
2. PowerShell (پیش‌فرض ویندوز) — **حتی بدون نیاز به `git.exe`!**

### روش ۱ — بیلد خودکار یک‌دستوری (پیشنهادی)
```powershell
cd Editor_47\development\soundcraft

# بررسی سریع سازگاری هر ۸ پچ با نسخهٔ پین‌شده در config.json (بدون کامپایل):
.\check-patches.cmd

# دانلود خودکار سورس پایه + وابستگی‌های پین‌شده، اعمال پچ‌ها، اجرای تست‌ها و بیلد Release:
.\build.cmd
```
خروجی نهایی آمادهٔ اجرا در **`dist\soundcraft-47.exe`** ساخته می‌شود (و تمام پوشه‌های موقت در `*_local/` و `dist/` به‌صورت خودکار توسط `.gitignore` ایگنور می‌شوند).

### دستورهای کاربردی دیگر
```powershell
# تست سازگاری پچ‌ها با آخرین نسخهٔ رسمی جدید SoundCraft پیش از ارتقا:
.\check-patches.cmd -LatestRelease

# تست روی یک تگ مشخص (مثلاً v0.22.0):
.\check-patches.cmd -Ref v0.22.0

# بیلد کامل روی آخرین نسخهٔ رسمی:
.\build.cmd -LatestRelease

# بیلد سریع آفلاین (وقتی کش محلی از قبل دانلود شده):
.\build.cmd -Offline
```

### روش ۲ — اعمال دستی با Git (مطابق استاندارد `development/README.md`)
```bash
cd development/soundcraft
git clone https://github.com/storytold/soundcraft.git upstream_local
cd upstream_local
git checkout b85d3a5325e4c412386b519c5ad357b980a56598

# کپی فایل‌های overlay/ به داخل upstream_local/
# سپس تست خشک و اعمال پچ‌ها به ترتیب شماره:
for p in ../patches/*.patch; do git apply --check "$p" && git apply "$p"; done

# بیلد و تست:
SOUNDCRAFT_47_VERSION=0.21.0-47.1 cargo test -p soundcraft-engine --lib custom_workflow
SOUNDCRAFT_47_VERSION=0.21.0-47.1 cargo test -p soundcraft-ui-egui --lib
SOUNDCRAFT_47_VERSION=0.21.0-47.1 cargo build --release -p soundcraft
```

---

## ۵. تاریخچهٔ به‌روزرسانی پچ‌ها
- **`2026-12-12` (`0.21.0-47.1`):** انتشار اولیهٔ مجموعهٔ ۸ پچ مستقل **SoundCraft 47** روی `storytold/soundcraft` پایهٔ `v0.21.0` (`b85d3a5325e4`) همراه با آیکون اختصاصی `47` و سیستم بیلد قابل تکرار روی هر سیستم.
