# SoundCraft 47 — Changelog

قانون نسخه‌گذاری (Semantic Versioning):
- قالب نسخه: **`<upstream_semver>-47.<patch_revision>`** (تگ گیت: **`soundcraft-v<upstream_semver>-47.<patch_revision>`**)
- با هر اصلاح یا افزودن پچ روی همان نسخهٔ پایهٔ SoundCraft، عدد بعد از `47.` یک واحد افزایش می‌یابد (`0.21.0-47.1` → `0.21.0-47.2`).
- هنگام ارتقا به نسخهٔ رسمی جدید SoundCraft (مثلاً `0.22.0`)، عدد پایه به‌روز و شمارندهٔ پچ از `1` شروع می‌شود (`0.22.0-47.1`).

---

## `0.21.0-47.1` — 2026-12-12
- **پایهٔ رسمی (Upstream):** `storytold/soundcraft` — `v0.21.0` (`main` @ `b85d3a5325e4c412386b519c5ad357b980a56598`)
- **پچ‌های فعال (۸ پچ مستقل):**
  - `001_clipboard_shortcuts.patch`: رفع باگ `Ctrl+X/C/V` در ویندوز (`#1408`)، کات کامل بازه بین کلیپ‌های انتخاب‌شده و پاکسازی `selected_clips`.
  - `002_custom_workflow_commands.patch`: افزودن `Select From Event to End/Start` (با احترام به Edit Group فعال)، `Remove Gaps` تک‌ترکه با یک مرحله Undo، و `Export Range` ماندگار در فایل `.scraft` همراه با نوار سبز تایم‌لاین و یکپارچگی با Bounce Mix و Bounce Stems.
  - `003_multimonitor_windows.patch`: پنجرهٔ مستقل سیستم‌عاملی Mix با ذخیرهٔ موقعیت و مانیتور در `ui.json`، جابه‌جایی فوکوس دوطرفه با `Ctrl+=`، پنل‌های شناور بومی (`DockConfig::native_windows(true)`) و پنجره‌های مستقل برای Transport، Big Counter، Video، Video Universe و پلاگین‌های داخلی.
  - `004_ruler_drag_zoom.patch`: ناوبری دوبعدی شبیه Studio One روی خط‌کش تایم‌لاین (قفل روی زمان کلیک‌شده بدون قفل کرسر روی صفحه، زوم عمودی با حساسیت +20%، پن افقی طبیعی، و کرسرهای مجزای ویندوز برای hover / pan / zoom).
  - `005_user_shortcuts.patch`: لایهٔ غیرهاردکد شخصی‌سازی شورتکات‌ها در `ui.json` (`shortcut_overrides`) با ویرایشگر زنده در `Setup › Keyboard Shortcuts...` و پروفایل پیش‌فرض شخصی (`A`, `Shift+A`, `Shift+G`, `P`, `Ctrl+M`, `Ctrl+Shift+M`, `Ctrl+Shift+=`).
  - `006_ruler_selector.patch`: انتخابگر خط‌کش‌ها به سبک Pro Tools (`▼` و راست‌کلیک روی سرستون خط‌کش‌ها) با پریست‌های `All` / `Minimal` و `Alt+Click` برای مخفی کردن.
  - `007_magnetic_clip_snap.patch`: اسنپ مغناطیسی نرم در حالت `SLIP` (شعاع ۸ پیکسل برای لبهٔ شروع، پایان و کلیپ درگ‌شده، روی همان ترک و ترک‌های دیگر، خط راهنمای فیروزه‌ای، بای‌پس لحظه‌ای با `Alt` و کلید منو در `Options › Magnetic Clip Snap`).
  - `008_branding_47.patch`: تغییر نام تایتل پنجره‌ها، منو، About و متادیتای اجرایی به **SoundCraft 47** (`0.21.0-47.1`) همراه با آیکون اختصاصی `47` روی آیکون اصلی SoundCraft و تزریق بومی `.ico` + مانیفست در `.exe`.
