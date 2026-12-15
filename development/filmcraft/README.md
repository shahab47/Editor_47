# پچ‌ها و راهنمای کامل **FilmCraft 47** (`development/filmcraft/`)

نسخهٔ شخصی‌سازی‌شدهٔ **FilmCraft** برای ادیت ویدیو در **Editor_47**، شامل **۹ پچ مستقل**، **آیکون اختصاصی `47`**، **سیستم بیلد یک‌دستوری روی ویندوز** و **انتشار در پوشهٔ برنامه (`FilmCraft 47 v0.21.1-47.2.exe`) و GitHub Releases**.

> **قانون یک‌نسخهٔ نهایی در پوشهٔ برنامه:** فایل اجرایی **`FilmCraft 47 v0.21.1-47.2.exe`** (`145.6 MB`) در پوشهٔ محلی کنار `.\build.cmd` نگهداری می‌شود و به‌دلیل سقف `100 MB` گیت برای کامیت مستقیم، نسخهٔ کامل `.exe` و بستهٔ فشردهٔ `.zip` (`60.13 MB`) به‌صورت مستقیم روی [**GitHub Releases**](https://github.com/shahab47/Editor_47/releases/tag/filmcraft-v0.21.1-47.2) منتشر می‌شوند؛ پوشه‌های `upstream_local/`، `build_local/`، `cargo_target_local/` و `dist/` نیز هرگز در گیت کامیت نمی‌شوند.

---

## ۱. مشخصات نسخه و پایهٔ رسمی (Upstream)

- **نرم‌افزار پایه:** `storytold/filmcraft` — نسخهٔ `v0.21.1` (`9edb9a5ab23a29b005b08f5a424a518af497aef3`)
- **نسخهٔ فعلی FilmCraft 47:** **`0.21.1-47.2`** (تگ گیت: **`filmcraft-v0.21.1-47.2`**)
- **فایل اجرایی رسمی فعلی:** **`FilmCraft 47 v0.21.1-47.2.exe`** ([GitHub Releases](https://github.com/shahab47/Editor_47/releases/tag/filmcraft-v0.21.1-47.2))
- **اسکریپت‌های بیلد و بررسی:**
  - بررسی اعمال تمیز پچ‌ها بدون کامپایل: `.\check-patches.cmd` (یا `.\check-patches.cmd -Offline`)
  - بیلد نسخهٔ Release، همگام‌سازی فایل نهایی و ساخت پکیج در `dist/release/`: `.\build.cmd`
  - تست و بیلد سفارشی: `powershell -NoProfile -ExecutionPolicy Bypass -File .\apply-and-build.ps1 -Test -TestLib -TestPackages filmcraft-media,filmcraft-engine,filmcraft-ui-egui`

---

## ۲. قانون شورتکات‌ها و پریست `FilmCraft 47`

تمام میانبرهای استاندارد **Premiere Pro Compatible** (از جمله `P` برای Pen Tool و `Shift+G` برای Audio Channels و `Alt+[`/`Alt+]` برای Work Area) کاملاً دست‌نخورده باقی مانده‌اند. فرمان‌های جدید روی کلیدهای بدون تداخل ثبت شده‌اند و در بخش `Edit › Keyboard Shortcuts...` پریست داخلی **`FilmCraft 47`** نیز قابل انتخاب است:

| فرمان | کلید میانبر پیش‌فرض (بدون تداخل) | کاربرد |
|---|---|---|
| `Sequence › Select From Clip to End` | `Alt+Shift+]` | انتخاب کلیپ‌ها از موقعیت فعلی تا انتهای ترک/تایم‌لاین |
| `Sequence › Select From Clip to Start` | `Alt+Shift+[` | انتخاب کلیپ‌ها از موقعیت فعلی تا ابتدای ترک/تایم‌لاین |
| `Sequence › Remove Gaps (Selected / Track)` | `Alt+Shift+G` | بستن پیوسته و تمیز فاصله‌های خالی بین کلیپ‌های انتخاب‌شده یا کل ترک در یک گام Undo |
| `Sequence › Magnetic Clip Snap Guide (47)` | `Alt+Shift+S` | فعال/غیرفعال‌سازی خط راهنمای مغناطیسی فیروزه‌ای هنگام تراز کلیپ‌ها |
| `File › Quick Export Work Area (47)` | `Alt+Shift+E` | ورود فوری به صفحهٔ Export روی محدودهٔ Work Area / In-Out و ذخیرهٔ انتخاب Export Range |
| `Window › Float / Dock Active Panel (47)` | `Alt+Shift+F` | جدا کردن یا داک کردن سریع پنل فعال در مانیتور دوم |
| `Window › Cycle Floating Windows (47)` | `Alt+F6` | جابه‌جایی فوکوس بین پنجره‌های شناور و پنل اصلی |
| `Window › Send Panel to Next Monitor (47)` | `Alt+F7` | انتقال مستقیم و DPI-aware پنل فعال به مانیتور بعدی |
| `Edit › Edit in SoundCraft / EffectCraft / PhotoCraft...` | *(در منوی راست‌کلیک کلیپ و پروژه)* | باز کردن مستقیم فایل صوتی، ویدیویی یا تصویری در ویرایشگر تخصصی به‌همراه بازخوانی زنده روی تایم‌لاین هنگام Save |

---

## ۳. خلاصهٔ پچ‌ها (`patches/`) و ماژول‌های `overlay/`

1. **`001_ruler_drag_zoom.patch`** ([`custom_ruler_zoom.rs`](overlay/crates/ui-egui/src/custom_ruler_zoom.rs)): زوم دوبعدی روی خط‌کش تایم‌لاین با درگ عمودی و قفل زمان کلیک‌شده زیر موس.
2. **`002_magnetic_clip_snap.patch`** ([`custom_snap.rs`](overlay/crates/ui-egui/src/custom_snap.rs)): هم‌ترازی مغناطیسی با خط راهنمای عمودی فیروزه‌ای بدون Self-Snap روی کلیپ‌های درحال جابه‌جایی.
3. **`003_custom_workflow_commands.patch`** ([`custom_workflow.rs`](overlay/crates/engine/src/custom_workflow.rs)، [`custom_export.rs`](overlay/crates/ui-egui/src/custom_export.rs)): فرمان‌های انتخاب به ابتدا/انتها، حذف گپ‌های انتخابی، Export سریع Work Area و حافظهٔ ماندگار بازهٔ خروجی.
4. **`004_multimonitor_windows.patch`** ([`custom_windows.rs`](overlay/crates/ui-egui/src/custom_windows.rs)): رهاسازی شناور پنل‌ها در چند مانیتور (`float_on_empty_drop(true)`) و میانبرهای شناورسازی/چرخش فوکوس.
5. **`005_user_shortcuts.patch`** ([`custom_shortcuts.rs`](overlay/crates/engine/src/custom_shortcuts.rs)): پریست داخلی **`FilmCraft 47`** و پشتیبانی از فایل اختیاری `<data_dir>/filmcraft47_shortcuts.json`.
6. **`006_branding_47.patch`** + [`overlay/assets/app-icon/`](overlay/assets/app-icon/): برند **FilmCraft 47** (`0.21.1-47.2`)، متادیتای EXE و آیکون اختصاصی `47`.
7. **`007_thin_orange_borders_and_monitors.patch`** ([`custom_windows.rs`](overlay/crates/ui-egui/src/custom_windows.rs)): کاهش فاصلهٔ پنل‌ها و خطوط به `1px` نارنجی (`#FF8C00`) در همهٔ پنجره‌ها و شناورهای سیستم‌عامل + جابه‌جایی مستقیم به مانیتور بعدی (`Alt+F7`).
8. **`008_html_media_input.patch`** ([`html_media.rs`](overlay/crates/media/src/html_media.rs)، استاندارد [`HTML_MEDIA_STANDARD.md`](../HTML_MEDIA_STANDARD.md)): ورود مستقیم فایل‌های `.html`/`.htm` در تایم‌لاین و مدیا براوزر به‌عنوان ویدیو یا تصویر ثابت با صدای `<meta name="craft:audio">` / `<audio>` / `<video>` یا بی‌صدا.
9. **`009_external_editors_and_live_reload.patch`**: گزینه‌های **`Edit in SoundCraft...`**، **`Edit in EffectCraft...`** و **`Edit in PhotoCraft...`** زیر **`Edit Original...`** با ذخیرهٔ مسیر `.exe`، آزادسازی هندل و بازخوانی زنده (`0.5s`) هنگام Save.
