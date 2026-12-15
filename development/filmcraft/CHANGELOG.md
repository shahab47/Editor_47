# FilmCraft 47 — Changelog

قانون نسخه‌گذاری (Semantic Versioning):
- قالب نسخه: **`<upstream_semver>-47.<patch_revision>`** (تگ گیت: **`filmcraft-v<upstream_semver>-47.<patch_revision>`**)
- با هر اصلاح یا افزودن پچ روی همان نسخهٔ پایهٔ FilmCraft، عدد بعد از `47.` یک واحد افزایش می‌یابد (`0.21.1-47.1` ← `0.21.1-47.2`).
- هنگام ارتقا به نسخهٔ رسمی جدید FilmCraft، عدد پایه به‌روز و شمارندهٔ پچ از `1` شروع می‌شود.

---

## `0.21.1-47.2` — 2026-12-15
- **حاشیهٔ نارنجی ۱ پیکسل و کاربری چندمانیتوره (`007_thin_orange_borders_and_monitors.patch`):**
  - کوچک‌سازی فاصلهٔ پنل‌ها به `1px` و ضخامت خطوط (`stroke.thin`/`medium`/`focus` = `1px`) در `sizes.json` و پین رنگ نارنجی (`#FF8C00` / `#E87E00` / `#D87400`) در `appearance.rs`، `framework.rs`، `dock_ui.rs` و `app/frame.rs` برای حذف کادرهای ضخیم و خطوط فوکوس آبی در تمام پنجره‌های داک و شناور.
  - افزودن فرمان **`Window › Send Panel to Next Monitor (47)`** (`Alt+F7`، `window.moveToNextMonitor`) با جایابی DPI-aware (`apply_pending_monitor_move`) و بهبود `Cycle Floating Windows (47)` (`Alt+F6`) و وضعیت پنجره‌های viewer در مانیتورهای چندگانه (`custom_windows.rs`).
- **پشتیبانی استاندارد از ورودی فایل‌های HTML در تایم‌لاین (`008_html_media_input.patch` + استاندارد [`HTML_MEDIA_STANDARD.md`](../HTML_MEDIA_STANDARD.md)):**
  - ایمپورت مستقیم فایل‌های `.html` / `.htm` در تایم‌لاین و مدیا براوزر به‌عنوان کلیپ ویدیویی زمان‌دار (`MediaKind::Movie`) یا تصویر ثابت (`MediaKind::Still`) طبق `HTML-MEDIA-1.0` به‌همراه استریم صدای همگام (`<meta name="craft:audio">`، `<audio>`، `<video>`، `<source>` یا `data:audio/...`) یا بی‌صدا، با حفظ مسیر کامل فایل برای دسترسی به منابع نسبی.
- **ویرایشگرهای بیرونی + بازخوانی زنده هنگام باز بودن (`009_external_editors_and_live_reload.patch`):**
  - افزودن گزینه‌های **`Edit in SoundCraft...`**، **`Edit in EffectCraft...`** و **`Edit in PhotoCraft...`** دقیقاً زیر **`Edit Original...`** در منوهای راست‌کلیک تایم‌لاین، پنل پروژه و فرمان‌های منو متناسب با نوع فایل (صوت، ویدیو، عکس).
  - انتخاب فایل `.exe` در اولین اجرا و ذخیره در `prefs.general` (`soundcraft_path`، `effectcraft_path`، `photocraft_path`)، آزادسازی فوری قفل و هندل‌های دیکدر (`MediaPool::forget_items`)، و پایش خودکار `0.5s` روی فایل‌های بازشده (`media_watch::watch_external_path`) به‌همراه پاکسازی موج صدا (`peaks.forget`) و کش تصاویر هنگام `Save`.
  - بروزرسانی اسکریپت‌های `Resolve-GitDeps.ps1`، `Embed-WinManifest.ps1`، `Sync-LatestBinary.ps1` و `Package-Release.ps1` برای هم‌ترازی کامل با استاندارد انتشار `SoundCraft 47`.

## `0.21.1-47.1` — 2026-12-13
- **پایهٔ رسمی (Upstream):** `storytold/filmcraft` — `v0.21.1` (`main` @ `9edb9a5ab23a29b005b08f5a424a518af497aef3`)
- **پچ‌های فعال (۶ پچ مستقل):**
  - `001_ruler_drag_zoom.patch`: زوم عمودی روی خط‌کش تایم‌لاین (شبیه Studio One) با قفل دقیق زمان کلیک‌شده زیر کرسر.
  - `002_magnetic_clip_snap.patch`: کلید `Sequence › Magnetic Clip Snap Guide (47)` (`Alt+Shift+S`) همراه با خط راهنمای عمودی فیروزه‌ای هنگام درگ و هم‌راستایی کلیپ‌ها با Playhead، برش‌ها و مارکرها (بدون Self-Snap).
  - `003_custom_workflow_commands.patch`: فرمان‌های گردش‌کار سریع شامل `Select From Clip to End` (`Alt+Shift+]`)، `Select From Clip to Start` (`Alt+Shift+[`)، `Remove Gaps (Selected / Track)` (`Alt+Shift+G`)، `Quick Export Work Area (47)` (`Alt+Shift+E`) و حافظهٔ ماندگار Export Range.
  - `004_multimonitor_windows.patch`: فعال‌سازی `float_on_empty_drop` برای رهاسازی شناور پنل‌ها در چند مانیتور به علاوهٔ `Float / Dock Active Panel (47)` (`Alt+Shift+F`) و `Cycle Floating Windows (47)` (`Alt+F6`).
  - `005_user_shortcuts.patch`: حفظ کامل شورتکات‌های Premiere Pro (مانند `P` برای Pen Tool)، ثبت فرمان‌های جدید بدون تداخل، و افزودن پریست انتخابی **`FilmCraft 47`** در لیست پریست‌های Keyboard Shortcuts + مسیر قابل‌حمل `filmcraft47_shortcuts.json`.
  - `006_branding_47.patch`: برندسازی **FilmCraft 47** در پنجره‌ها، منوی `Help › About FilmCraft 47`، متادیتای اجرایی ویندوز و نشان `47` روی آیکون برنامه (`filmcraft.ico` و PNGهای `16..1024`).
