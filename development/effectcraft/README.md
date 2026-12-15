# پچ‌ها و راهنمای کامل **EffectCraft 47** (`development/effectcraft/`)

نسخهٔ شخصی‌سازی‌شدهٔ **EffectCraft** برای موشن‌گرافیک و جلوه‌های ویژه در **Editor_47**، شامل **۹ پچ مستقل**، **آیکون اختصاصی `47`**، **سیستم بیلد یک‌دستوری روی ویندوز** و **انتشار در پوشهٔ برنامه (`EffectCraft 47 v0.26.0-47.2.exe`) و GitHub Releases**.

> **قانون یک‌نسخهٔ نهایی در پوشهٔ برنامه:** فایل اجرایی **`EffectCraft 47 v0.26.0-47.2.exe`** (`115.59 MB`) در پوشهٔ محلی کنار `.\build.cmd` نگهداری می‌شود و به‌دلیل سقف `100 MB` گیت برای کامیت مستقیم، نسخهٔ کامل `.exe` و بستهٔ فشردهٔ `.zip` (`48.72 MB`) به‌صورت مستقیم روی [**GitHub Releases**](https://github.com/shahab47/Editor_47/releases/tag/effectcraft-v0.26.0-47.2) منتشر می‌شوند؛ پوشه‌های `upstream_local/`، `build_local/`، `cargo_target_local/` و `dist/` نیز هرگز در گیت کامیت نمی‌شوند.

---

## ۱. مشخصات نسخه و پایهٔ رسمی (Upstream)

- **نرم‌افزار پایه:** `storytold/effectcraft` — نسخهٔ `v0.26.0` (`776524b8940f5d82bc0b0e5100cbefaa00aa814f`)
- **نسخهٔ فعلی EffectCraft 47:** **`0.26.0-47.2`** (تگ گیت: **`effectcraft-v0.26.0-47.2`**)
- **فایل اجرایی رسمی فعلی:** **`EffectCraft 47 v0.26.0-47.2.exe`** ([GitHub Releases](https://github.com/shahab47/Editor_47/releases/tag/effectcraft-v0.26.0-47.2))
- **اسکریپت‌های بیلد و بررسی:**
  - بررسی اعمال تمیز پچ‌ها بدون کامپایل: `.\check-patches.cmd` (یا `.\check-patches.cmd -Offline`)
  - بیلد نسخهٔ Release، همگام‌سازی فایل نهایی و ساخت پکیج در `dist/release/`: `.\build.cmd`
  - تست و بیلد سفارشی: `powershell -NoProfile -ExecutionPolicy Bypass -File .\apply-and-build.ps1 -Test -TestLib -TestPackages effectcraft-media,effectcraft-engine,effectcraft-ui-egui`

---

## ۲. قانون شورتکات‌ها و پریست `EffectCraft 47`

تمام میانبرهای استاندارد **After Effects / EffectCraft Default** (از جمله `P` برای Position، `G` برای Pen Tool، `[`/`]` برای جابه‌جایی لایه و `Alt+Shift+S` برای کی‌فریم Scale) کاملاً حفظ شده‌اند. فرمان‌های جدید روی کلیدهای بدون تداخل ثبت شده‌اند و پریست داخلی **`EffectCraft 47`** نیز در `Edit › Keyboard Shortcuts` قابل انتخاب است:

| فرمان | کلید میانبر پیش‌فرض (بدون تداخل) | کاربرد |
|---|---|---|
| `Layer › Select Layers to End` | `Alt+Shift+]` | انتخاب لایه‌های قفل‌نشده از موقعیت فعلی تا انتهای کامپوزیشن |
| `Layer › Select Layers to Start` | `Alt+Shift+[` | انتخاب لایه‌های قفل‌نشده از ابتدا تا موقعیت فعلی |
| `Layer › Remove Gaps (Layers)` | `Alt+Shift+G` | بستن پیوستهٔ فاصله‌های زمانی خالی بین لایه‌ها در یک گام Undo |
| `View › Magnetic Layer Snap (47)` | `Alt+Shift+M` | اسنپ مغناطیسی خودکار نوار لایه‌ها + خط راهنمای فیروزه‌ای (نگه‌داشتن `Alt` = بای‌پس لحظه‌ای) |
| `Composition › Quick Render Work Area (47)` | `Alt+Shift+E` | افزودن سریع کامپوزیشن به Render Queue با محدودهٔ Work Area و باز کردن پنل صف رندر |
| `Window › Float / Dock Active Panel (47)` | `Alt+Shift+F` | جدا کردن یا داک کردن سریع پنل فعال در مانیتور دوم |
| `Window › Cycle Floating Windows (47)` | `Alt+F6` | جابه‌جایی فوکوس بین پنجره‌های بومی شناور و Timeline |
| `Window › Send Panel to Next Monitor (47)` | `Alt+F7` | انتقال مستقیم و DPI-aware پنل فعال به مانیتور بعدی |
| `Edit › Edit in SoundCraft / EffectCraft / PhotoCraft...` | *(بدون شورتکات اجباری)* | باز کردن مستقیم فایل صوتی، ویدیویی یا تصویری در ویرایشگر تخصصی به‌همراه بازخوانی زنده روی تایم‌لاین هنگام Save |

---

## ۳. خلاصهٔ پچ‌ها (`patches/`) و ماژول‌های `overlay/`

1. **`001_ruler_drag_zoom.patch`** ([`custom_ruler_zoom.rs`](overlay/crates/ui-egui/src/custom_ruler_zoom.rs)): زوم دوبعدی روی خط‌کش تایم‌لاین با درگ عمودی و قفل زمان کلیک‌شده زیر موس، بدون تداخل با اسکراب افقی CTI.
2. **`002_magnetic_layer_snap.patch`** ([`custom_snap.rs`](overlay/crates/ui-egui/src/custom_snap.rs)): اسنپ مغناطیسی دائمی نوار لایه‌ها با بای‌پس `Alt` و خط راهنمای عمودی فیروزه‌ای.
3. **`003_custom_workflow_commands.patch`** ([`custom_workflow.rs`](overlay/crates/engine/src/cmd/custom_workflow.rs)، [`custom_export.rs`](overlay/crates/ui-egui/src/custom_export.rs)): انتخاب لایه‌ها به ابتدا/انتها، حذف گپ بین لایه‌ها و ارسال سریع Work Area به Render Queue.
4. **`004_multimonitor_windows.patch`** ([`custom_windows.rs`](overlay/crates/ui-egui/src/custom_windows.rs)): کلیدهای شناورسازی سریع پنل فعال و چرخش فوکوس بین مانیتورها.
5. **`005_user_shortcuts.patch`** ([`custom_shortcuts.rs`](overlay/crates/engine/src/custom_shortcuts.rs)): پریست انتخابی **`EffectCraft 47`** در `Keymaps` و مسیر فایل قابل‌حمل `effectcraft47_shortcuts.json`.
6. **`006_branding_47.patch`** + [`overlay/assets/app-icon/`](overlay/assets/app-icon/): برند **EffectCraft 47** (`0.26.0-47.2`)، نشان `47` کنار لوگو، متادیتای EXE و آیکون اختصاصی `47`.
7. **`007_thin_orange_borders_and_monitors.patch`** ([`custom_windows.rs`](overlay/crates/ui-egui/src/custom_windows.rs)): حاشیهٔ نازک `1px` نارنجی (`#FF8C00`) در همهٔ پنجره‌ها (حذف کادر آبی و گپ ضخیم) + ارسال مستقیم پنل به مانیتور بعدی (`Alt+F7`) با پشتیبانی DPI مختلف و فوکوس OS.
8. **`008_html_media_input.patch`** ([`html_media.rs`](overlay/crates/media/src/html_media.rs)، استاندارد [`HTML_MEDIA_STANDARD.md`](../HTML_MEDIA_STANDARD.md)): ورود مستقیم فایل‌های `.html`/`.htm` به‌عنوان ویدیوی زمان‌دار یا تصویر ایستا همراه با صدای `<meta name="craft:audio">` / `<audio>` / `<video>` یا بی‌صدا.
9. **`009_external_editors_and_live_reload.patch`**: گزینه‌های **`Edit in SoundCraft...`**، **`Edit in EffectCraft...`** و **`Edit in PhotoCraft...`** زیر **`Edit Original...`** با انتخاب مسیر `.exe` در بار اول، آزادسازی قفل فایل و بازخوانی زنده (`450ms`) پس از هر Save.
