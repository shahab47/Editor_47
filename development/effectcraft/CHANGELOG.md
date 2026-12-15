# EffectCraft 47 — Changelog

قانون نسخه‌گذاری (Semantic Versioning):
- قالب نسخه: **`<upstream_semver>-47.<patch_revision>`** (تگ گیت: **`effectcraft-v<upstream_semver>-47.<patch_revision>`**)
- با هر اصلاح یا افزودن پچ روی همان نسخهٔ پایهٔ EffectCraft، عدد بعد از `47.` یک واحد افزایش می‌یابد (`0.26.0-47.1` ← `0.26.0-47.2`).
- هنگام ارتقا به نسخهٔ رسمی جدید EffectCraft، عدد پایه به‌روز و شمارندهٔ پچ از `1` شروع می‌شود.

---

## `0.26.0-47.2` — 2026-12-15
- **حاشیهٔ نارنجی ۱ پیکسل و کاربری چندمانیتوره (`007_thin_orange_borders_and_monitors.patch`):**
  - جایگزینی حاشیه‌های ضخیم و کادرهای آبی فوکوس با خط نارنجی دقیق `1px` (`#FF8C00` / `#E87E00` / `#D87400`) در سراسر پنجرهٔ اصلی، پنل‌های داک‌شده، پنجره‌های بومی شناور، دیالوگ‌ها و منوها (`dock_ui.rs`، `framework.rs`، `theme.rs`، `app/frame.rs`).
  - افزودن فرمان **`Window › Send Panel to Next Monitor (47)`** (`Alt+F7`، `window.moveToNextMonitor`) با محاسبهٔ DPI-aware (`Monitor::work_px` / `points_at`) و رفع کامل فوکوس/بازیابی پنجرهٔ بومی سیستم‌عامل در `custom_windows.rs` (از جمله روی مانیتورهایی با مختصات منفی یا مقیاس متفاوت).
- **پشتیبانی استاندارد از ورودی فایل‌های HTML در تایم‌لاین (`008_html_media_input.patch` + استاندارد [`HTML_MEDIA_STANDARD.md`](../HTML_MEDIA_STANDARD.md)):**
  - امکان ایمپورت مستقیم فایل‌های `.html` / `.htm` به‌عنوان فوتیج ویدیویی زمان‌دار (`FootageKind::Video`) یا تصویر ایستا (`FootageKind::Still`) طبق مشخصات `HTML-MEDIA-1.0` با رندر مرورگر headless (Edge/Chrome CDP) و Fallback نرم‌افزاری، به‌همراه پشتیبانی کامل از صدای همراه (`<meta name="craft:audio">`، `<audio>`، `<video>`، `<source>` یا `data:audio/...`) یا بدون صدا.
- **ویرایشگرهای بیرونی + بازخوانی زنده هنگام باز بودن (`009_external_editors_and_live_reload.patch`):**
  - افزودن سه فرمان **`Edit in SoundCraft...`**، **`Edit in EffectCraft...`** و **`Edit in PhotoCraft...`** درست زیر **`Edit Original...`** در منوی `Edit`، منوی راست‌کلیک پروژه (`Project`) و منوی راست‌کلیک لایه‌های تایم‌لاین (`Timeline` / `Layer`) با فعال‌سازی خودکار متناسب با نوع فایل (صوت، ویدیو، تصویر ایستا).
  - در اولین اجرا پنجرهٔ انتخاب `.exe` باز شده و مسیر در `prefs.general` ذخیره می‌شود؛ پیش از اجرا قفل/کش فایل آزاد و واچر بازخوانی زنده هر `450ms` فعال می‌شود تا با هر بار `Save` حتی در حین باز ماندن نرم‌افزار دوم، فریم‌ها، موج صدا و تامبنیل‌ها خودکار تازه شوند.
  - اصلاح متد قدیمی `g.tm.time(x)` ← `g.tm.t(x)` در `001_ruler_drag_zoom.patch`، افزودن `waveform::Cache::clear()` و بروزرسانی اسکریپت‌های `Resolve-GitDeps.ps1` (جداسازی خودکار نسخه در `craft-exr` و `craft-xml`), `Embed-WinManifest.ps1`، `Sync-LatestBinary.ps1` و `Package-Release.ps1`.

## `0.26.0-47.1` — 2026-12-13
- **پایهٔ رسمی (Upstream):** `storytold/effectcraft` — `v0.26.0` (`main` @ `776524b8940f5d82bc0b0e5100cbefaa00aa814f`)
- **پچ‌های فعال (۶ پچ مستقل):**
  - `001_ruler_drag_zoom.patch`: زوم عمودی روی خط‌کش تایم‌لاین (شبیه Studio One) با قفل دقیق زمان کلیک‌شده زیر کرسر، همزمان با حفظ اسکرول افقی CTI.
  - `002_magnetic_layer_snap.patch`: کلید `View › Magnetic Layer Snap (47)` (`Alt+Shift+M`)، بای‌پس لحظه‌ای با `Alt` و نمایش خط راهنمای عمودی فیروزه‌ای روی نوار لایه‌ها هنگام درگ و تریم.
  - `003_custom_workflow_commands.patch`: فرمان‌های `Layer › Select Layers to End` (`Alt+Shift+]`)، `Layer › Select Layers to Start` (`Alt+Shift+[`)، `Layer › Remove Gaps (Layers)` (`Alt+Shift+G`) در یک گام Undo و `Composition › Quick Render Work Area (47)` (`Alt+Shift+E`) با ذخیرهٔ ترجیح محدودهٔ رندر.
  - `004_multimonitor_windows.patch`: میانبرهای چندمانیتوره روی پنل‌های بومی شناور شامل `Window › Float / Dock Active Panel (47)` (`Alt+Shift+F`) و `Window › Cycle Floating Windows (47)` (`Alt+F6`).
  - `005_user_shortcuts.patch`: حفظ کامل شورتکات‌های After Effects (مانند `P` برای Position و `G` برای Pen)، ثبت کلیدهای بدون تداخل و افزودن پریست انتخابی **`EffectCraft 47`** در Keyboard Shortcuts + مسیر قابل‌حمل `effectcraft47_shortcuts.json`.
  - `006_branding_47.patch`: برندسازی **EffectCraft 47** در پنجره، منو و About، نشان `47` در کنار لوگو، متادیتای اجرایی ویندوز و آیکون اختصاصی `47` (`effectcraft.ico` و PNGهای `16..1024`).
