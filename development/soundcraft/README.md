# پچ‌ها و راهنمای کامل **SoundCraft 47** (`development/soundcraft/`)

نسخهٔ شخصی‌سازی‌شدهٔ **SoundCraft** برای ادیت فوق‌سریع پادکست و صدا در **Editor_47**، شامل **۱۸ پچ مستقل**، **آیکون اختصاصی `47`**، **سیستم بیلد یک‌دستوری روی هر کامپیوتر ویندوز** و **نگهداری مستقیم آخرین فایل اجرایی (`SoundCraft 47 v0.21.0-47.8.exe`) در همین پوشه**.

---

## ۰. نصب و اجرای سریع روی هر کامپیوتر جدید (به ساده‌ترین شکل ممکن)

برای استفاده از **SoundCraft 47** روی هر کامپیوتر ویندوز دیگر، **هیچ نیازی به نصب Rust یا کامپایل کردن نیست**؛ یکی از دو روش زیر را انجام دهید:

### روش ۱ — اگر مخزن `Editor_47` را کلون/آپدیت می‌کنید (ساده‌ترین و خودکارترین روش)
1. مخزن را بگیرید یا آپدیت کنید و یک‌بار هوک همگام‌سازی را فعال کنید:
   ```powershell
   git clone https://github.com/shahab47/Editor_47.git   # یا git pull origin main
   cd Editor_47
   git config core.hooksPath .githooks
   ```
2. وارد پوشهٔ **`development\soundcraft\`** شوید و فایل **`SoundCraft 47 v0.21.0-47.8.exe`** را مستقیم **دابل‌کلیک** کنید!
3. هر زمان در آینده نسخهٔ جدیدتری منتشر شود، فقط یک **`git pull`** بزنید تا فایل نسخهٔ قدیمی‌تر خودکار حذف و نسخهٔ جدیدتر در همین پوشه جایگزین شود.

### روش ۲ — دانلود مستقیم تکی بدون کلون مخزن (`SoundCraft 47 v0.21.0-47.8`)
- **فایل اجرایی مستقیم از همین پوشه:**
  [SoundCraft 47 v0.21.0-47.8.exe](https://github.com/shahab47/Editor_47/raw/main/development/soundcraft/SoundCraft%2047%20v0.21.0-47.8.exe)
- **صفحهٔ ریلیز (شامل نسخهٔ فشرده `~25 MB` ZIP و `SHA256SUMS.txt`):**
  [SoundCraft 47 v0.21.0-47.8](https://github.com/shahab47/Editor_47/releases/tag/soundcraft-v0.21.0-47.8) | [همهٔ ریلیزها](https://github.com/shahab47/Editor_47/releases)

### نکات اجرا
- اگر ویندوز برای بار اول پنجرهٔ آبی `Windows protected your PC` (SmartScreen) را نشان داد، روی **`More info`** و سپس **`Run anyway`** کلیک کنید.
- برنامه با تایتل **`SoundCraft 47`** و آیکون **`47`** باز می‌شود و تمام ۱۸ شخصی‌سازی و شورتکات‌ها (بخش ۲ و ۳ همین راهنما) از همان لحظهٔ اول فعال هستند.
- تنظیمات و پروژه‌های شما در همان پوشهٔ استاندارد `%APPDATA%\SoundCraft\` ذخیره می‌شوند؛ هیچ پروژه یا تنظیم قبلی از دست نمی‌رود.

> **قانون الزامی یک‌نسخهٔ نهایی در پوشهٔ برنامه (Single-Latest-Binary):**
> 1. فایل اجرایی نهایی باید همیشه مستقیماً داخل `development/soundcraft/` و با نام دقیق **`SoundCraft 47 v<version>.exe`** باشد (مثلاً `SoundCraft 47 v0.21.0-47.2.exe`) — هرگز پسوندهایی مانند `-new.exe`، تایم‌استمپ یا نام عمومی `soundcraft-47.exe` مجاز نیستند.
> 2. فقط **یک نسخه (جدیدترین نسخه)** در پوشه نگه داشته می‌شود: هنگام بیلد نسخهٔ جدیدتر، نسخهٔ قبلی خودکار حذف و جایگزین می‌شود؛ هنگام `git pull` اگر نسخهٔ گیت‌هاب جدیدتر باشد، خودکار جایگزین نسخهٔ محلی می‌شود.
> 3. پوشه‌های موقت `upstream_local/`، `build_local/`، `cargo_target_local/` و `dist/` در `.gitignore` مسدودند و هرگز کامیت نمی‌شوند.

---

## ۱. مشخصات ریپازیتوری اصلی (Upstream) و نسخه‌گذاری

- **نام نرم‌افزار پایه:** `SoundCraft` (`https://github.com/storytold/soundcraft.git`)
- **نام نسخهٔ شخصی‌سازی‌شده (`edition_name`):** `SoundCraft 47`
- **فایل اجرایی رسمی فعلی:** **`SoundCraft 47 v0.21.0-47.8.exe`**
- **نسخهٔ پایهٔ رسمی تست‌شده:** `v0.21.0` (`main` @ `b85d3a5325e4c412386b519c5ad357b980a56598`)
- **نسخهٔ فعلی SoundCraft 47:** **`0.21.0-47.8`** (تگ گیت: **`soundcraft-v0.21.0-47.8`**)
- **پوشه‌های کاری محلی (ایگنور خودکار در گیت):**
  - `upstream_local/` — کش سورس رسمی SoundCraft و ۵ وابستگی پین‌شدهٔ گیت‌هاب
  - `build_local/` — محیط تمیز اعمال پچ و کامپایل
  - `cargo_target_local/` — کش کامپایل Rust (`CARGO_TARGET_DIR`)
  - `dist/` — فایل متادیتای موقت `build-info.json` و خروجی موقت بسته‌بندی ریلیز

### استاندارد نام‌گذاری نسخه‌ها (Version Control)
- قالب رسمی نسخه: **`<upstream_semver>-47.<patch_revision>`** | تگ گیت: **`soundcraft-v<upstream_semver>-47.<patch_revision>`** | نام فایل اجرایی: **`SoundCraft 47 v<upstream_semver>-47.<patch_revision>.exe`**.
- با هر اصلاح یا افزودن پچ روی همین پایه (`0.21.0`): عدد بعد از `47.` یک واحد بالا می‌رود (`0.21.0-47.1` ← `0.21.0-47.2` ← `0.21.0-47.3`).
- با انتشار نسخهٔ رسمی جدید SoundCraft (مثلاً `v0.22.0`): نسخهٔ پایه به‌روز و شمارنده به `1` بازنشانی می‌شود (`0.22.0-47.1`).
- مقدار `soundcraft47_version` در [`config.json`](config.json) هنگام بیلد از طریق `SOUNDCRAFT_47_VERSION` وارد `apps/soundcraft/build.rs` می‌شود تا پنجرهٔ **About SoundCraft 47**، متادیتای ویندوز (`ProductVersion`)، نام فایل اجرایی و `dist/build-info.json` دقیقاً یکسان باشند. تاریخچهٔ کامل در [`CHANGELOG.md`](CHANGELOG.md) ثبت است.

---

## ۲. قانون طلایی شورتکات‌ها و کلیدهای میانبر شخصی

> **قانون دائمی معماری:** هرگز هیچ شورتکات شخصی را در کد اصلی موتور یا منوهای SoundCraft هاردکد نکنید!
> تمام شورتکات‌های شخصی (چه تغییر شورتکات فرمان‌های پیش‌فرض و چه شورتکات فرمان‌های جدید) **فقط** از طریق [`patches/005_user_shortcuts.patch`](patches/005_user_shortcuts.patch) و [`overlay/crates/ui-egui/src/custom_keymap.rs`](overlay/crates/ui-egui/src/custom_keymap.rs) مدیریت می‌شوند، در `%APPDATA%\SoundCraft\ui.json` (بخش `shortcut_overrides`) ذخیره می‌شوند و هر لحظه در منوی **`Setup › Keyboard Shortcuts...`** به‌صورت زنده قابل جستجو، تغییر یا بازنشانی هستند.

| فرمان | شورتکات پیش‌فرض SoundCraft 47 | توضیح |
|---|---|---|
| `Edit › Cut` / `Copy` / `Paste` | `Ctrl+X` / `Ctrl+C` / `Ctrl+V` | کات کامل بازهٔ بین اولین تا آخرین کلیپ انتخاب‌شده روی ویندوز |
| `Select From Event to End` | `A` | انتخاب از کلیپ فعلی تا انتهای تایم‌لاین (در صورت عضویت در Edit Group فعال فقط همان گروه، وگرنه کل تایم‌لاین) |
| `Select From Event to Start` | `Shift+A` | انتخاب از کلیپ فعلی تا ابتدای تایم‌لاین (با احترام به Edit Group فعال) |
| `Edit › Remove Gaps › Single Track` | `Shift+G` | حذف فضاهای خالی بین ≥۲ کلیپ انتخاب‌شده روی ۱ ترک در یک گام Undo (در منو فقط با ≥۲ کلیپ فعال است) |
| `Edit › Remove Gaps › Multi-Track (Keep Sync)` | `Alt+Shift+G` | حذف گپ‌های خالی مشترک بین ترک‌ها/گروه‌های انتخاب‌شده با حفظ ۱۰۰٪ سینک و اختلاف زمانی بین ترک‌ها |
| `Set Export Range from Selection` | `P` | ثبت محدودهٔ خروجی ماندگار (نوار سبز خط‌کش، ذخیره در `.scraft`) از روی کلیپ‌های انتخاب‌شده |
| `Bounce Mix` (اکسپورت) | `Ctrl+M` | باز کردن خروجی میکس با اعمال خودکار Export Range |
| `Mute Clips` | `Ctrl+Shift+M` | جابه‌جایی اصولی تداخل `Ctrl+M` بدون هاردکد |
| `Nudge Clip Gain Up` (افزایش صدای کلیپ) | `]` | سبک Premiere Pro (غیرهاردکد، گام قابل تنظیم در `Preferences > Editing > Clip Gain Nudge Value`) |
| `Nudge Clip Gain Down` (کاهش صدای کلیپ) | `[` | سبک Premiere Pro (غیرهاردکد، قابل تغییر در `Keyboard Shortcuts...`) |
| `Window › Mix in Separate Window` | `Ctrl+Shift+=` | باز/بستن پنجرهٔ مستقل سیستم‌عاملی Mix برای مانیتور دوم |
| `Toggle Mix / Edit` | `Ctrl+=` | در حالت چندمانیتوره، جابه‌جایی فوکوس دوطرفه بین پنجرهٔ Edit و Mix |
| شاتل ترانسپورت جلو / معکوس / توقف | `L` / `J` / `K` | سبک Premiere Pro: شاتل جلو (`1× → 1.25× → 1.5× → 1.75× → 2× → 3× → 4× → 8×`)، پخش شفاف معکوس به عقب (`-1× → -1.25× → ... → -8×`) بدون خش‌خش، توقف (`K`) و حرکت آهسته (`K + J/L` = `±0.5×`) — فعال حتی در `Commands Focus` |
| زوم نمایشی موج صدا (نوارابزار) | کلیک یا درگ عمودی **Waveform Zoom** | کلیک = باز شدن فیدر عمودی شناور هم‌شکل **Clip Gain Info** (`0.25×..=64×`، ریست با `Alt+Click`/دابل‌کلیک)؛ درگ مستقیم عمودی = تنظیم زنده با نمایش همان فیدر و دقت `Ctrl/Cmd` |
| ویرایش دستی زمان و بازه‌ها (نوارابزار) | `Double-Click` روی **Main / Start / End / Length / Sub** | تایپ مستقیم زمان/طول (`Enter` ثبت، `Escape` لغو) با حفظ عملکرد عادی فلش‌های کوچک `▼` منوی فرمت |
| `Options › Magnetic Clip Snap` | *(قابل تنظیم در Keyboard Shortcuts)* | روشن/خاموش کردن اسنپ مغناطیسی نرم در حالت `SLIP` (بای‌پس لحظه‌ای با نگه داشتن `Alt`) |
| جابه‌جایی / تعویض / کپی پلاگین در میکسر | `Drag` / `Alt + Drag` | درگ اسلات پلاگین (A–J) برای جابه‌جایی یا Swap روی همان ترک یا ترک دیگر؛ `Alt+Drag` برای کپی کامل همراه با پارامتر و وضعیت زنده |
| `Views ▾ › Gap Check` | *(نوار بررسی گپ‌ها)* | روشن/خاموش کردن نوار قرمز سرتاسری در پایین‌ترین ردیف خط‌کش‌ها (قرمز = وجود کلیپ صوتی، بی‌رنگ = گپ خالی)؛ کلیک/درگ مستقیم برای انتخاب + Export Range |
| خروجی **MP3** + تگ‌ها + گزارش خروجی | `Ctrl+M` | خروجی **MP3** فعال (`128..320 kbps`) همراه با **تگ‌ادیتور و پریست‌های کشویی پنهان** (پیش‌فرض بسته، جلد آلبوم، ذخیره در `tag_presets.json`)، نمایش Elapsed/ETA و بررسی Clipping/NaN/True Peak + دکمهٔ **Open Folder** در پایان |

---

## ۳. فهرست کامل پچ‌ها، نحوهٔ کارکرد و منطق فنی (مرجع Rebase)

تمام ۱۸ پچ به‌صورت **کاملاً مستقل (Zero Overlap)** ساخته شده‌اند و منطق اصلی هر ویژگی در ماژول اختصاصی خودش داخل `overlay/` قرار دارد تا در آپدیت‌های آیندهٔ SoundCraft کمترین احتمال تعارض (Conflict) وجود داشته باشد.

### `patches/001_clipboard_shortcuts.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/custom_shortcuts.rs`
- **مسئله و رفتار:** رفع باگ ویندوز در `egui` (`#1408`) برای رویدادهای `Event::Cut/Copy/Paste`، کات کامل بازهٔ بین کلیپ‌های انتخاب‌شده و پاک کردن `selected_clips` پس از کات.
- **فایل‌های تغییریافته:** `crates/engine/src/cmd/edit.rs`، `crates/ui-egui/src/lib.rs`، `shortcuts.rs`.
- **تست تایید:** `cargo test -p soundcraft-ui-egui --lib custom_shortcuts`

### `patches/002_custom_workflow_commands.patch`
- **ماژول‌های Overlay:** `overlay/crates/engine/src/cmd/custom_workflow.rs` و `overlay/crates/ui-egui/src/custom_export.rs`
- **مسئله و رفتار:** افزودن فرمان‌های `edit.select_from_event_to_end`، `edit.select_from_event_to_start` (با تشخیص Edit Group فعال)، زیرمنوی **`Edit › Remove Gaps`** شامل `Single Track` (`edit.remove_gaps`، فعال فقط با ≥۲ کلیپ قفل‌نشده روی ۱ ترک) و **`Multi-Track (Keep Sync)`** (`edit.remove_gaps_multitrack`، فعال فقط با ≥۲ ترک/گروه فعال و حذف گپ‌های مشترک با حفظ دقیق اختلاف سینک بین ترک‌ها)، و `Export Range` ماندگار در فایل `.scraft` (`edit.set_export_range` / `edit.clear_export_range`) با نوار سبز روی خط‌کش، نمایش در دیالوگ Bounce + دکمهٔ `Clear` و احترام خودکار در `Bounce Mix` و `Bounce Stems`.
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

### `patches/009_hd_streamed_waveform.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/custom_waveform_hd.rs`
- **مسئله و رفتار:** در SoundCraft اصلی، فایل‌های طولانی‌تر از `8,388,608` سمپل (~۳ دقیقه در ۴۸ kHz) به‌صورت `AudioBacking::Streamed` خوانده می‌شوند و در حالت زوم بالا فقط از `overview` با بلوک ثابت `256` سمپل (`5.33 ms`) رسم می‌شدند که باعث ظاهر پله‌ای/پیکسلی می‌شد. این پچ وقتی `step < 256.0` باشد، تایل‌های هم‌تراز `65,536`-سمپلی را در یک Thread پس‌زمینه از طریق `StreamedAudio::decode_span` (بدون قفل کردن پخش زنده) دکد کرده، ساختار `craft_audio::peaks::Peaks` را در یک کش LRU محدود به ۳۲ مگابایت ذخیره می‌کند، تا آماده شدن تایل به‌صورت بی‌وقفه از `st.overview()` استفاده می‌کند و پس از آماده شدن، پیک‌های دقیق تک‌پیکسلی و در زوم خیلی زیاد (`step <= 1.0`) منحنی تک‌سمپلی نرم شبیه Studio One رسم می‌کند.
- **فایل‌های تغییریافته:** `crates/ui-egui/src/waveform.rs`.
- **تست تایید:** `cargo test -p soundcraft-ui-egui --lib custom_waveform_hd`

### `patches/010_direct_plugin_editor.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/custom_plugin_editor.rs`
- **مسئله و رفتار:** کلیک ساده روی هر اسلات پلاگین سوم‌شخص (VST3/CLAP/AU دارای رابط گرافیکی `has_editor`) یا درج یک پلاگین سوم‌شخص جدید از منو، مستقیماً پنجرهٔ گرافیکی بومی خود پلاگین را باز یا بسته می‌کند (بدون باز شدن پنجرهٔ میانی اسلایدرهای عمومی SoundCraft). پلاگین‌های داخلی (`Gain`, `Comp`, `EQ` و…) و پلاگین‌های بدون GUI همچنان با پنجرهٔ استاندارد باز می‌شوند. در منوی راست‌کلیک اسلات گزینهٔ `Open/Close Plugin Editor` و `Parameter Sliders…` اضافه شده و `close_all_plugin_windows` (`Hide All Floating Windows`) همهٔ پنجره‌های بازشدهٔ مستقیم را هم می‌بندد.
- **فایل‌های تغییریافته:** `crates/ui-egui/src/plugin_windows.rs`، `crates/ui-egui/src/app/plugins.rs`، `crates/ui-egui/src/mix_window/plugin_menu.rs`.
- **تست تایید:** `cargo test -p soundcraft-ui-egui --lib custom_plugin_editor`

### `patches/011_mixer_insert_drag.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/mix_window/custom_insert_drag.rs`
- **مسئله و رفتار:** گسترش فرمان `mix.insert_move` در `crates/engine/src/cmd/mix.rs` با پارامترهای اختیاری سازگار با قبل `to_track?` و `copy?: bool` (تک‌گام Undo) و اتصال Drag & Drop روی اسلات‌های پلاگین (A–J) در میکسر و ستون Insert پنجرهٔ ادیت. شامل آستانهٔ حرکت ۴ پیکسل (محافظت از کلیک ساده)، جابه‌جایی به اسلات خالی یا Swap دو پلاگین روی همان ترک یا بین دو ترک، کپی با **`Alt + Drag`** با حفظ تمام پارامترها، Bypass، Preset و وضعیت باینری زندهٔ پلاگین (`capture_plugin_states`)، به‌روزرسانی خودکار پنجره‌های باز پلاگین، جداسازی کامل وضعیت درگ بر اساس `ctx.viewport_id()` برای پنجرهٔ مستقل چندمانیتوره، کادر هایلایت مقصد و برچسب شناور.
- **فایل‌های تغییریافته:** `crates/engine/src/cmd/mix.rs`، `crates/ui-egui/src/mix_window.rs`، `crates/ui-egui/src/mix_window/slots.rs`.
- **تست تایید:** `cargo test -p soundcraft-ui-egui --lib custom_insert_drag` و `cargo test -p soundcraft-engine --lib mix`

### `patches/012_clip_gain_nudge_and_defaults.patch`
- **ماژول‌های Overlay:** `overlay/crates/engine/src/cmd/custom_clip_gain.rs` و `overlay/crates/ui-egui/src/custom_clip_gain.rs`
- **مسئله و رفتار:** واقعی‌سازی فیلد نمایشی `Setup › Preferences > Editing > Clip Gain Nudge Value` (`0.1` تا `24.0 dB`، پیش‌فرض `1.0 dB`) با ذخیره در `ui.json` و اتصال آن به `clip.gain_nudge_up` / `clip.gain_nudge_down`؛ همچنین روشن بودن پیش‌فرض `View › Clip › Clip Gain Info` هم برای نشست‌های جدید و هم فایل‌های `.scraft` بازشده/قدیمی (با حفظ انتخاب کاربر هنگام خاموش‌کردن).
- **فایل‌های تغییریافته:** `crates/engine/src/cmd.rs`، `cmd/clip.rs`، `cmd/view_more.rs`، `engine/src/lib.rs`، `crates/ui-egui/src/lib.rs`، `app.rs`، `app/commands.rs`، `menus.rs`، `preferences.rs`.
- **تست تایید:** `cargo test -p soundcraft-engine --lib custom_clip_gain` و `cargo test -p soundcraft-ui-egui --lib custom_clip_gain`

### `patches/013_clip_gain_line_edit.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/edit_window/custom_clip_gain_line.rs`
- **مسئله و رفتار:** نمایش `View › Clip › Clip Gain Line` روی تمام کلیپ‌های صوتی (حتی کلیپ‌های `0.0 dB` در نمای عادی `waveform`) و فعال‌سازی ویرایش مستقیم (درگ عمودی خط، `Ctrl+Click`/مداد برای افزودن Breakpoint، درگ Breakpoint، `Alt+Click` حذف، همراه با بج زندهٔ مقدار `dB` هنگام درگ).
- **فایل‌های تغییریافته:** `crates/ui-egui/src/edit_window.rs`، `edit_window/clips.rs`، `edit_window/gain_line.rs`، `edit_window/overlay.rs`، `edit_window/tests.rs`.
- **تست تایید:** `cargo test -p soundcraft-ui-egui --lib custom_clip_gain_line`

### `patches/014_waveform_zoom_handle.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/custom_waveform_zoom_handle.rs`
- **مسئله و رفتار:** کلیک روی دکمهٔ نوارابزار **Waveform Zoom** یک فیدر عمودی شناور هم‌شکل **Clip Gain Info** باز می‌کند (پس‌زمینهٔ تیره، شیار مرکزی، خط مبنای `1.0×` و کلاهک `22×9` با قرائت زندهٔ ضریب بزرگنمایی از `0.25×` تا `64.0×`، تغییر با درگ یا اسکرول، دقت `Ctrl/Cmd`، ریست `1.0×` با `Alt+Click` یا دابل‌کلیک). کشیدن عمودی مستقیم روی خود آیکون نیز همان فیدر را زنده نمایش داده و همزمان بزرگنمایی را تنظیم می‌کند. هنگام Hover روی دکمه، راهنمای کوتاه انگلیسی شامل شورتکات‌های Zoom in / Zoom out و نکتهٔ نگه‌داشتن `Ctrl` نمایش داده می‌شود.
- **فایل‌های تغییریافته:** `crates/ui-egui/src/lib.rs`، `crates/ui-egui/src/toolbar.rs`.
- **تست تایید:** `cargo test -p soundcraft-ui-egui --lib custom_waveform_zoom_handle`

### `patches/015_shuttle_controls.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/custom_shuttle.rs`
- **مسئله و رفتار:** کنترل‌های شاتل ترانسپورت J/K/L به سبک Premiere Pro با صدای کاملاً شفاف: کلید **L** شاتل جلو (`1×` → `1.25×` → `1.5×` → `1.75×` → `2×` → `3×` → `4×` → `8×` و انتقال فوری به `1.25×` در صورت پخش عادی با `Space`)، کلید **J** شاتل معکوس (`-1×` → `-1.25×` → ... → `-8×`)، کلید **K** توقف پخش و بازگشت به `1×`؛ نگه داشتن `K` همراه با `L` یا `J` پخش آهسته (`±0.5×`) را فعال می‌کند. بدون ریست ۱ ثانیه‌ای حین پخش، و با مسیر اختصاصی `MixEngine::render_reverse` (حفظ Gain/Fade/Pan/Mute/Solo/Aux بدون اعوجاج فیلترهای stateful و PDC)، اولویت معکوس پیش‌خوانی دیسک در `StreamedAudio` و extrapolation شیب خطی لبهٔ بلوک‌ها در `soundcraft-playback` برای حذف خش‌خش و کلیک‌های سرعت کسری.
- **فایل‌های تغییریافته:** `crates/engine/src/lib.rs`، `crates/engine/src/cmd/transport.rs`، `crates/mix/src/lib.rs`، `crates/mix/src/stream.rs`، `crates/mix/src/stream_wasm.rs`، `crates/mix/src/strip.rs`، `crates/playback/src/lib.rs`، `crates/playback/src/callback.rs`، `crates/playback/src/tests.rs`، `crates/ui-egui/src/lib.rs`، `crates/ui-egui/src/app.rs`، `crates/ui-egui/src/app/playback.rs`، `crates/ui-egui/src/shortcuts.rs`.
- **تست تایید:** `cargo test -p soundcraft-ui-egui --lib custom_shuttle && cargo test -p soundcraft-mix --lib && cargo test -p soundcraft-playback --lib`

### `patches/016_editable_counters.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/custom_counters.rs`
- **مسئله و رفتار:** امکان **دابل‌کلیک** روی اعداد زمان در کادر شمارنده‌های نوارابزار (**Main Counter**، **Start**، **End**، **Length** و **Sub Counter**) برای باز شدن ویرایشگر خطی و وارد کردن دستی زمان یا طول (`Enter` ثبت، `Escape` لغو)؛ فلش‌های کوچک تغییر فرمت (`▼`) کنار Main/Sub و منوی راست‌کلیک دست‌نخورده و مثل قبل عمل می‌کنند.
- **فایل‌های تغییریافته:** `crates/ui-egui/src/lib.rs`، `crates/ui-egui/src/toolbar.rs`.
- **تست تایید:** `cargo test -p soundcraft-ui-egui --lib custom_counters`

### `patches/017_gap_check_ruler.patch`
- **ماژول Overlay:** `overlay/crates/ui-egui/src/edit_window/custom_gap_ruler.rs`
- **مسئله و رفتار:** افزودن گزینهٔ **`Gap Check`** در منوی کشویی **`Views ▾`** (با فرمان `view.gap_check`) که یک نوار سرتاسری باریک (`12px`) را به‌عنوان زیرین‌ترین لایهٔ بخش خط‌کش‌ها نمایش می‌دهد: هر محدوده‌ای که کلیپ صوتی روی ترک‌های صوتیِ دیده‌شده (یا ترک‌های/گروه انتخاب‌شده) وجود دارد به رنگ **قرمز** و جاهای خالی **بی‌رنگ** نمایش داده می‌شوند. کلیک روی هر بازه یا درگ روی نوار، هم Selection و هم **Export Range** ماندگار را ست می‌کند تا با `Ctrl+M` مستقیم خروجی گرفته شود.
- **فایل‌های تغییریافته:** `crates/engine/src/cmd/view.rs`، `crates/ui-egui/src/edit_window.rs`، `crates/ui-egui/src/edit_window/rulers.rs`.
- **تست تایید:** `cargo test -p soundcraft-ui-egui --lib custom_gap_ruler`

### `patches/018_bounce_mp3_and_tags.patch`
- **ماژول‌های Overlay:** `overlay/crates/engine/src/custom_tags.rs` و `overlay/crates/ui-egui/src/custom_tag_editor.rs`
- **مسئله و رفتار:**
  - فعال‌سازی کامل **`mp3-encode`** در `craft-audio` و فیلتر لیست فرمت‌های Bounce به فرمت‌های فعال (`WAV`, `AIFF`, `FLAC`, `MP3`) به همراه انتخاب **MP3 Bitrate** (`128 / 192 / 256 / 320 kbps` پیش‌فرض `320`).
  - افزودن **Tag Editor** جمع‌شونده (`▸ Tags & Cover Art`) در پنجرهٔ `Ctrl+M` که به‌صورت **پیش‌فرض بسته** است و فقط با کلیک روی فلش باز می‌شود؛ شامل تگ‌های `Title / Artist / Album / Year / Track / Genre / Comment`، انتخاب عکس کاور (PNG/JPG/JPEG/WebP/GIF/BMP/TIFF/ICO با پیش‌نمایش بندانگشتی) و **سیستم پریست ماندگار** در `tag_presets.json` (مثلاً ساخت پریست `Sepanj`).
  - تزریق اتمی UTF-16 `ID3v2.3` + `APIC` روی MP3، `VORBIS_COMMENT` + `PICTURE` روی FLAC و `LIST-INFO` + `id3 ` روی WAV/AIFF بدون نیاز به کتابخانهٔ خارجی.
  - نمایش زمان سپری‌شده (**Elapsed**) و زمان باقی‌ماندهٔ تخمینی (**Remaining ETA**) حین خروجی گرفتن، و نمایش پنجرهٔ گزارش پایان خروجی (**Bounce Complete Report**) شامل حجم، فرمت، وضعیت تگ‌ها، تعداد سمپل‌های Clip شده / NaN، پیک خام (`raw_peak_db`), True Peak, LUFS و دکمهٔ مستقیم **`Open Folder`**.
- **فایل‌های تغییریافته:** `Cargo.toml`، `apps/soundcraft/src/main.rs`، `crates/engine/src/lib.rs`، `io.rs`، `cmd/file.rs`، `crates/ui-egui/src/lib.rs`، `dialogs.rs`، `bounce.rs`.
- **تست تایید:** `cargo test -p soundcraft-engine --lib custom_tags` و `cargo test -p soundcraft-ui-egui --lib custom_tag_editor`

---

## ۴. راهنمای کامل بیلد از سورس روی هر کامپیوتر جدید (ویندوز)

### پیش‌نیازها (یک‌بار روی سیستم جدید)
1. نصب **Rust** نسخهٔ `1.95` یا بالاتر از [rustup.rs](https://rustup.rs/) (با یکی از دو toolchain زیر):
   - **پیشنهادی (MSVC):** `stable-x86_64-pc-windows-msvc` همراه با Visual Studio C++ Build Tools
   - **یا MinGW GNU:** `stable-x86_64-pc-windows-gnu` همراه با WinLibs MinGW64
2. PowerShell (پیش‌فرض ویندوز) — **حتی بدون نیاز به `git.exe`!** اسکریپت [`scripts/Resolve-GitDeps.ps1`](scripts/Resolve-GitDeps.ps1) هر ۵ وابستگی پین‌شدهٔ گیت‌هاب را با فایل ZIP تک‌کامیت (~۱۳ مگابایت به جای ۲۵۰+ مگابایت تاریخچهٔ گیت) خودکار دانلود و کش می‌کند.

### مراحل بیلد یک‌دستوری (گام‌به‌گام)
```powershell
# ۱. کلون مخزن، فعال‌سازی هوک‌ها و ورود به پوشهٔ SoundCraft 47:
git clone https://github.com/shahab47/Editor_47.git
cd Editor_47
git config core.hooksPath .githooks
cd development\soundcraft

# ۲. تست خشک سازگاری هر ۱۸ پچ با کامیت پین‌شده در config.json (سریع، بدون کامپایل):
.\check-patches.cmd

# ۳. بیلد کامل (دانلود سورس و deps، اعمال ۱۸ پچ، اجرای تست‌های سفارشی، کامپایل Release، تزریق مانیفست و آیکون ۴۷، جایگزینی دقیق آخرین نسخه):
.\build.cmd
```
خروجی نهایی آمادهٔ اجرا با نام دقیق **`SoundCraft 47 v0.21.0-47.8.exe`** مستقیماً در همین پوشه ساخته شده و هر نسخهٔ قدیمی‌تر خودکار حذف می‌شود.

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

# همگام‌سازی و حذف فایل‌های قدیمی‌تر محلی پس از pull (در صورت فعال نبودن git hook):
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\Sync-LatestBinary.ps1 -PruneOnly

# ساخت بسته‌های آمادهٔ انتشار (.exe + .zip + SHA256SUMS.txt) داخل dist\release\:
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\Package-Release.ps1
```

### نکات مهم فنی و عیب‌یابی بیلد روی ویندوز
- **جلوگیری از نام‌های موقت (`-new.exe`) و جلوگیری از Downgrade:** اسکریپت [`scripts/Sync-LatestBinary.ps1`](scripts/Sync-LatestBinary.ps1) خروجی را **فقط** با نام رسمی `SoundCraft 47 v<version>.exe` ذخیره می‌کند، نسخه‌های قدیمی‌تر را حذف می‌کند و اگر نسخهٔ جدیدتری در پوشه باشد (مثلاً پس از `git pull`) اجازهٔ جایگزینی با نسخهٔ قدیمی‌تر را نمی‌دهد. اگر دقیقاً همان نسخه در حال اجرا باشد، به‌جای ساخت فایل `-new.exe` خطای شفاف می‌دهد تا آن نسخه را ببندید یا شمارهٔ `soundcraft47_version` را در `config.json` یک پله بالا ببرید.
- **سازگاری کامل با هر دو کامپایلر MSVC و MinGW GNU:**
  - روی MSVC، ابزار `winresource` داخل `build.rs` هم آیکون `47` و هم `VERSIONINFO` را در فایل اجرایی می‌نشاند و `Embed-WinManifest.ps1` با تشخیص دقیق منابع موجود، آیکون را حفظ و فقط مانیفست ComCtl v6 + PerMonitorV2 را همگام می‌کند.
  - روی MinGW GNU (به‌ویژه در مسیرهای دارای فاصله)، `Embed-WinManifest.ps1` هر دو منبع `RT_MANIFEST` (برای جلوگیری از خطای `0xc0000139` در `TaskDialogIndirect`) و `RT_GROUP_ICON` / `RT_ICON` (آیکون `47`) را مستقیماً با API بومی ویندوز در `.exe` تزریق می‌کند و ۶ بار در برابر قفل لحظه‌ای Windows Defender تلاش مجدد انجام می‌دهد.
- **اجرای تست‌های تکی بدون دستکاری تنظیمات شخصی کاربر:** برای تست زندهٔ GUI همیشه پیش از اجرا `$env:SOUNDCRAFT_NO_PREFS = "1"` بگذارید و با `--demo --no-audio` اجرا کنید تا فایل `%APPDATA%\SoundCraft\ui.json` تغییر نکند.
- **بازتولید آیکون `47` در صورت تغییر آیکون پایهٔ SoundCraft:** اسکریپت [`scripts/Generate-Icon47.ps1`](scripts/Generate-Icon47.ps1) به‌صورت خودکار از روی `assets/app-icon/soundcraft-1024.png` و `icon.svg` جدیدِ Upstream کل ۶ فایل آیکون `47` را بازتولید می‌کند.

---

## ۵. راهنمای انتشار نسخهٔ جدید (جایگزینی در پوشه + گیت‌هاب + GitHub Releases)

هر زمان پچ جدیدی اضافه کردید یا روی نسخهٔ رسمی جدید SoundCraft ارتقا دادید:
1. نسخهٔ جدید (مثلاً `0.21.0-47.3` یا `0.22.0-47.1`) را در این ۴ فایل ثبت کنید:
   - [`config.json`](config.json) (`soundcraft47_version`، `binary_name` و در صورت ارتقای پایه، `ref` و `upstream_version`)
   - [`upstream.json`](upstream.json) (`soundcraft47_version`، `binary_policy.location`، `tested_base_tag`، `tested_base_commit` و لیست `patches`)
   - [`CHANGELOG.md`](CHANGELOG.md)
   - [`README.md`](README.md) (لینک و نام فایل جدید در بخش ۰)
2. بیلد بگیرید تا **`SoundCraft 47 v<new-version>.exe`** ساخته شده و نسخهٔ قدیمی‌تر خودکار حذف شود:
   ```powershell
   .\check-patches.cmd
   .\build.cmd
   ```
3. مطمئن شوید در `git status --short` فایل قدیمی‌تر به‌صورت `D` (حذف‌شده) و فقط یک فایل جدید `SoundCraft 47 v<new-version>.exe` به‌صورت `A` وجود دارد و هیچ پوشهٔ `*_local/` یا `dist/` در گیت نیست؛ سپس کامیت، تگ و پوش کنید:
```powershell
cd ..\..
git status --short
git add development/soundcraft/
git commit -m "development/soundcraft: release SoundCraft 47 v0.21.0-47.3"
git tag -a "soundcraft-v0.21.0-47.3" -m "SoundCraft 47 v0.21.0-47.3"
git push origin main --tags
```
4. **همگام‌سازی خودکار در سیستم‌های دیگر + Releases:** روی هر کامپیوتر دیگر فقط با **`git pull`** فایل نسخهٔ جدید مستقیم در `development/soundcraft/` جایگزین قبلی می‌شود؛ علاوه بر آن ورک‌فلو [`.github/workflows/release-soundcraft-47.yml`](../../.github/workflows/release-soundcraft-47.yml) نیز نسخهٔ ZIP و `SHA256SUMS.txt` را خودکار در [**GitHub Releases**](https://github.com/shahab47/Editor_47/releases) منتشر می‌کند.

---

## ۶. تاریخچهٔ نسخه‌ها
- **`2026-12-15` (`0.21.0-47.8`):** افزودن پچ `017` (نوار قرمز **`Gap Check`** در `Views ▾` برای تشخیص سریع کلیپ‌ها در برابر گپ‌های خالی + کلیک/درگ مستقیم برای انتخاب و تنظیم Export Range) و پچ `018` (رفع و فعال‌سازی خروجی **MP3** تا `320 kbps` با کیفیت تأییدشده `SNR > 71 dB`، تگ‌ادیتور و پریست‌های کشویی پنهان در پنجرهٔ `Ctrl+M` با کاور آرت، نمایش Elapsed/ETA هنگام خروجی و گزارش کامل پایان خروجی شامل بررسی Clipping/NaN/True Peak + دکمهٔ **Open Folder**).
- **`2026-12-14` (`0.21.0-47.7`):** جابه‌جایی زیرمنوی **`Edit › Remove Gaps`** به بالای منوی `Edit` درست بعد از **`Edit › Clear`** برای دیده شدن فوری بدون اسکرول، و حذف کادر/تغییر رنگ سفید Hover روی اعداد شمارنده‌های نوارابزار.
- **`2026-12-14` (`0.21.0-47.6`):** افزودن زیرمنوی **`Edit › Remove Gaps`** (`Single Track [Shift+G]` با شرط ≥۲ کلیپ + **`Multi-Track (Keep Sync) [Alt+Shift+G]`** با حفظ سینک بین ترک‌ها/گروه‌ها)، ارتقای `014` (پاپ‌آپ فیدر عمودی **Waveform Zoom** هم‌شکل Clip Gain Info روی کلیک + درگ زنده)، بازنویسی و اصلاح کامل `015` (رفع خش‌خش صدای معکوس و کلیک سرعت کسری با `MixEngine::render_reverse` + پیش‌خوانی معکوس + منحنی پریمیری `1× → 1.25× → 1.5× → 1.75× → 2× → 3× → 4× → 8×` بدون ریست ۱ ثانیه‌ای) و افزودن پچ `016` (ویرایش دستی با دابل‌کلیک روی شمارنده‌های **Main / Start / End / Length / Sub** با حفظ فلش‌های `▼`).
- **`2026-12-14` (`0.21.0-47.5`):** افزودن پچ‌های `014` (دستگیرهٔ کششی **Waveform Zoom** در نوارابزار با درگ عمودی و دقت `Ctrl`/`Cmd`) و `015` (کنترل‌های شاتل ترانسپورت **J / K / L** به سبک Premiere Pro شامل شتاب `1×` تا `8×`، پخش واقعی معکوس صدا `-1×..-8×` در `soundcraft-playback`، توقف با `K`، Slow Motion با `K+J/L` و کارکرد بدون تداخل حتی در `Commands Focus`).
- **`2026-12-13` (`0.21.0-47.3`):** تنظیم شورتکات‌های پریمیری غیرهاردکد صدای کلیپ (`]` افزایش، `[` کاهش در `005`)، واقعی‌سازی و ذخیرهٔ تنظیم `Clip Gain Nudge Value` و روشن بودن پیش‌فرض `Clip Gain Info` (`012`)، و نمایش + ویرایش مستقیم `Clip Gain Line` روی تمام کلیپ‌ها از جمله `0.0 dB` در نمای عادی `waveform` (`013`).
- **`2026-12-13` (`0.21.0-47.2`):** افزودن پچ‌های `009` (موج صدای HD فایل‌های استریم‌شدهٔ طولانی)، `010` (باز کردن مستقیم پنجرهٔ گرافیکی پلاگین‌های VST3/CLAP/AU)، `011` (Drag & Drop و `Alt+Drag` کپی پلاگین‌های میکسر)، و استقرار قانون نگهداری دقیقاً آخرین نسخه (`SoundCraft 47 v0.21.0-47.2.exe`) در پوشه با همگام‌سازی خودکار `git pull`.
- **`2026-12-12` (`0.21.0-47.1`):** انتشار اولیهٔ **SoundCraft 47** شامل ۸ پچ مستقل، آیکون اختصاصی `47`، سیستم بیلد پورتابل و انتشار خودکار در GitHub Releases. (جزئیات کامل در [`CHANGELOG.md`](CHANGELOG.md))
