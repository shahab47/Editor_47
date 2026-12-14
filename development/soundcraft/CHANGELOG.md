# SoundCraft 47 — Changelog

قانون نسخه‌گذاری (Semantic Versioning):
- قالب نسخه: **`<upstream_semver>-47.<patch_revision>`** (تگ گیت: **`soundcraft-v<upstream_semver>-47.<patch_revision>`**)
- با هر اصلاح یا افزودن پچ روی همان نسخهٔ پایهٔ SoundCraft، عدد بعد از `47.` یک واحد افزایش می‌یابد (`0.21.0-47.1` → `0.21.0-47.2`).
- هنگام ارتقا به نسخهٔ رسمی جدید SoundCraft (مثلاً `0.22.0`)، عدد پایه به‌روز و شمارندهٔ پچ از `1` شروع می‌شود (`0.22.0-47.1`).

---

## `0.21.0-47.8` — 2026-12-15
- **پایهٔ رسمی (Upstream):** `storytold/soundcraft` — `v0.21.0` (`main` @ `b85d3a5325e4c412386b519c5ad357b980a56598`)
- **فایل اجرایی رسمی داخل پوشه:** `SoundCraft 47 v0.21.0-47.8.exe` (سیاست یک‌نسخهٔ نهایی: جایگزینی خودکار `v0.21.0-47.7`)
- **پچ‌های جدید اضافه‌شده (جمع کل: ۱۸ پچ مستقل):**
  - **`017_gap_check_ruler.patch` (+ `edit_window/custom_gap_ruler.rs`)**: افزودن گزینهٔ **`Gap Check`** در منوی **`Views ▾`** (فرمان `view.gap_check`) با رسم یک نوار سرتاسری باریک و قرمز در پایین‌ترین لایهٔ ردیف خط‌کش‌ها (هر جا کلیپ صوتی هست قرمز، هر جا گپ هست بی‌رنگ)؛ کلیک روی بازه یا درگ مستقیم آن قسمت را برای اکسپورت (`Export Range` + Selection) انتخاب می‌کند.
  - **`018_bounce_mp3_and_tags.patch` (+ `engine/src/custom_tags.rs` + `ui-egui/src/custom_tag_editor.rs`):**
    - رفع کامل مشکل خروجی **MP3** با فعال‌سازی `mp3-encode` روی `craft-audio` و فیلتر لیست فرمت‌ها به کدک‌های واقعی (`WAV`, `AIFF`, `FLAC`, `MP3`) همراه با انتخاب **MP3 Bitrate** (`128..320 kbps` پیش‌فرض `320`؛ تست‌شده با `SNR = 71.93 dB`).
    - افزودن **Tag & Cover Art Editor** کشویی داخل پنجرهٔ `Ctrl+M` که به‌طور **پیش‌فرض بسته** (`▸ Tags & Cover Art`) است و با کلیک باز می‌شود؛ پشتیبانی از تمام تگ‌ها، کاور آرت (PNG/JPG/JPEG/WebP/GIF/BMP/TIFF/ICO) و **پریست‌های ماندگار** (`tag_presets.json`، مثلاً `Sepanj`).
    - تزریق اتمی UTF-16 `ID3v2.3` + `APIC` روی MP3، `VORBIS_COMMENT` + `PICTURE` روی FLAC و `LIST-INFO` + `id3 ` روی WAV/AIFF از طریق درگاه امن `io.rs` بدون شکستن `file_access`.
    - نمایش زمان سپری‌شده (**Elapsed**) و باقی‌ماندهٔ تخمینی (**Remaining ETA**) حین Bounce، و نمایش پنجرهٔ گزارش پایان خروجی (**Bounce Complete**) شامل بررسی Clipping / NaN / پیک خام / True Peak / LUFS و دکمهٔ مستقیم **`Open Folder`**.

## `0.21.0-47.7` — 2026-12-14
- **پایهٔ رسمی (Upstream):** `storytold/soundcraft` — `v0.21.0` (`main` @ `b85d3a5325e4c412386b519c5ad357b980a56598`)
- **فایل اجرایی رسمی داخل پوشه:** `SoundCraft 47 v0.21.0-47.7.exe` (سیاست یک‌نسخهٔ نهایی: جایگزینی خودکار `v0.21.0-47.6`)
- **بهبودهای رابط کاربری (`002` + `016`):**
  - جابه‌جایی زیرمنوی **`Edit › Remove Gaps`** (`Single Track` / `Multi-Track (Keep Sync)`) به بالای منوی `Edit` درست بعد از **`Edit › Clear`** تا بلافاصله با باز کردن منو بدون نیاز به اسکرول دیده شود.
  - حذف کادر سفید Hover روی اعداد شمارنده‌های نوارابزار (`custom_counters.rs`) تا هنگام حرکت موس روی زمان‌ها رنگشان تغییر نکند و فقط با دابل‌کلیک ویرایش شوند.

## `0.21.0-47.6` — 2026-12-14
- **پایهٔ رسمی (Upstream):** `storytold/soundcraft` — `v0.21.0` (`main` @ `b85d3a5325e4c412386b519c5ad357b980a56598`)
- **فایل اجرایی رسمی داخل پوشه:** `SoundCraft 47 v0.21.0-47.6.exe` (سیاست یک‌نسخهٔ نهایی: جایگزینی خودکار `v0.21.0-47.5`)
- **پچ‌های جدید و به‌روزشده (جمع کل: ۱۶ پچ مستقل):**
  - **`002_custom_workflow_commands.patch` (+ `005` `custom_keymap.rs`)**: افزودن زیرمنوی **`Edit › Remove Gaps`** با دو گزینهٔ **`Single Track`** (`Shift+G`، فعال فقط با انتخاب ≥۲ کلیپ قفل‌نشده روی ۱ ترک) و **`Multi-Track (Keep Sync)`** (`Alt+Shift+G` غیرهاردکد، فعال فقط با انتخاب ≥۲ ترک از `TRACKS` / کلیپ روی چند ترک یا `Group` فعال و حذف گپ‌های خالی مشترک بین ترک‌ها با حفظ دقیق اختلاف زمان/سینک و اتوماسیون بدون دست‌زدن به سکوت ابتدا).
  - **`014_waveform_zoom_handle.patch` (+ `custom_waveform_zoom_handle.rs`):** ارتقای دستگیرهٔ **Waveform Zoom** با نمایش فیدر عمودی شناور هم‌شکل **Clip Gain Info** هنگام کلیک روی آیکون (خط مبنای `1.0×`، کلاهک `22×9`، تنظیم با درگ/اسکرول، دقت `Ctrl/Cmd` و ریست `Alt+Click` یا دابل‌کلیک)، همراه با حفظ درگ مستقیم عمودی روی خود دکمه.
  - **`015_shuttle_controls.patch` (+ `custom_shuttle.rs` + `crates/mix` + `crates/playback`):**
    - اصلاح کامل خش‌خش صدای معکوس (`J`) و کلیک‌های بین بلوک‌ها در سرعت‌های کسری با اضافه شدن `MixEngine::render_reverse` (حفظ Gain/Fade/Pan/Mute/Solo/Aux بدون دیستورت فیلترهای stateful و PDC)، اولویت‌بندی معکوس پیش‌خوانی دیسک در `StreamedAudio` و استrapolation شیب خطی لبهٔ بلوک‌ها در `soundcraft-playback`.
    - اصلاح منحنی سرعت پریمیری J/K/L به `1× → 1.25× → 1.5× → 1.75× → 2× → 3× → 4× → 8×` (و معکوس `-1× → -1.25× → ... → -8×`)، حذف ریست خودکار ۱ ثانیه‌ای حین پخش، و انتقال روان از پخش عادی `1×` (`Space`) به `1.25×` با زدن `L`.
  - **`016_editable_counters.patch` (+ `custom_counters.rs`):** قابلیت **ویرایش دستی با دابل‌کلیک** روی تمام شمارنده‌های زمانی نوارابزار شامل **Main Counter**، **Start**، **End**، **Length** و **Sub Counter** (`Enter` ثبت، `Escape` لغو) **بدون دست‌زدن** به فلش‌های کوچک تغییر فرمت (`▼`) کنار Main/Sub و منوی راست‌کلیک.

## `0.21.0-47.5` — 2026-12-14
- **پایهٔ رسمی (Upstream):** `storytold/soundcraft` — `v0.21.0` (`main` @ `b85d3a5325e4c412386b519c5ad357b980a56598`)
- **فایل اجرایی رسمی داخل پوشه:** `SoundCraft 47 v0.21.0-47.5.exe` (سیاست یک‌نسخهٔ نهایی: جایگزینی خودکار نسخهٔ قبلی داخل پوشه)
- **پچ‌های جدید و به‌روزشده (جمع کل: ۱۵ پچ مستقل):**
  - **`015_shuttle_controls.patch` (+ `custom_shuttle.rs`)**: کنترل‌های شاتل ترانسپورت J/K/L به سبک Premiere Pro: کلید **L** پخش به جلو (۱× → ۲× → ۴× → ۸× با ضربات سریع متوالی)، کلید **J** پخش واقعی معکوس به عقب (−۱× → −۲× → −۴× → −۸× همراه با بازتولید معکوس بافر صدا در `soundcraft-playback`)، کلید **K** توقف پخش، بازگشت نرخ به ۱× و پاک‌سازی شمارندهٔ شاتل؛ نگه داشتن همزمان `K` به همراه ضربهٔ `L` یا `J` پخش آهسته (Slow Motion ±۰.۵×) را فعال می‌کند. شمارندهٔ ضربات پس از ۱ ثانیه بازنشانی می‌شود و نرخ پخش از طریق `transport.set_rate` در محدودهٔ `-8.0..=8.0` کنترل می‌گردد.

## `0.21.0-47.4` — 2026-12-13
- **پایهٔ رسمی (Upstream):** `storytold/soundcraft` — `v0.21.0` (`main` @ `b85d3a5325e4c412386b519c5ad357b980a56598`)
- **پچ اضافه‌شده (جمع کل: ۱۴ پچ مستقل):**
  - **`014_waveform_zoom_handle.patch` (+ `custom_waveform_zoom_handle.rs`)**: دکمهٔ نوارابزار **Waveform Zoom** را به یک دستگیرهٔ کششی تبدیل می‌کند؛ کشیدن عمودی دستگیره به بالا/پایین بزرگنمایی نمایشی موج صدا (`view.waveform_zoom`) را در محدودهٔ `0.25..=64.0` تنظیم می‌کند (بالا = زوم این، پایین = زوم اوت)، نگه داشتن `Ctrl`/`Cmd` تنظیم دقیق و آهسته می‌دهد و کلیک ساده بدون درگ همان زوم ۲× را انجام می‌دهد. متن راهنمای Hover به انگلیسی کوتاه، شورتکات‌های Zoom in / Zoom out و نکتهٔ نگه‌داشتن `Ctrl` برای تغییر آهسته را نمایش می‌دهد.

## `0.21.0-47.3` — 2026-12-13
- **پایهٔ رسمی (Upstream):** `storytold/soundcraft` — `v0.21.0` (`main` @ `b85d3a5325e4c412386b519c5ad357b980a56598`)
- **فایل اجرایی رسمی داخل پوشه:** `SoundCraft 47 v0.21.0-47.3.exe` (سیاست یک‌نسخهٔ نهایی: جایگزینی خودکار `v0.21.0-47.2`)
- **پچ‌های جدید و به‌روزشده (جمع کل: ۱۳ پچ مستقل):**
  - **شورتکات‌های پریمیری صدای کلیپ (`005_user_shortcuts.patch` + `custom_keymap.rs`)**: افزودن کلیدهای پیش‌فرض شخصی **غیرهاردکد** (ذخیره در `ui.json` و قابل تغییر/حذف از `Setup › Keyboard Shortcuts...`) شامل `]` برای افزایش ولوم کلیپ (`clip.gain_nudge_up`) و `[` برای کاهش ولوم کلیپ (`clip.gain_nudge_down`)؛ شورتکات رسمی `Ctrl+Shift+Up/Down` در نبود Override همچنان محترم می‌ماند.
  - **`012_clip_gain_nudge_and_defaults.patch` (+ `engine/.../custom_clip_gain.rs`, `ui-egui/.../custom_clip_gain.rs`)**:
    - واقعی‌سازی فیلد نمایشی `Setup › Preferences > Editing > Clip Gain Nudge Value` با `DragValue` قابل ویرایش (`0.1` تا `24.0 dB`، پیش‌فرض `1.0 dB`)، دکمه‌های `OK`/`Cancel`، ذخیرهٔ پایدار در `ui.json` (`clip_gain_nudge_db`)، فرمان `ui.clip_gain_nudge` و تزریق خودکار گام dB به `clip.gain_nudge_up` / `clip.gain_nudge_down`.
    - روشن بودن پیش‌فرض `View › Clip › Clip Gain Info` (`view.clip.gain_info`) هم برای نشست‌های جدید و هم هنگام باز کردن فایل‌های قدیمی/ذخیره‌شدهٔ `.scraft` (بدون Dirty کردن فایل)، همراه با ثبت `view.clip.gain_info.user_off` در صورت خاموش‌کردن دستی کاربر.
  - **`013_clip_gain_line_edit.patch` (+ `edit_window/custom_clip_gain_line.rs`)**: رفع محدودیت `View › Clip › Clip Gain Line` در نمای عادی `waveform` تا خط `Clip Gain Line` روی **تمام کلیپ‌های صوتی** (حتی کلیپ‌های `0.0 dB`) نمایش داده شود و مستقیماً قابل ویرایش باشد (درگ عمودی خط، `Ctrl+Click`/مداد برای Breakpoint، درگ Breakpoint، `Alt+Click` حذف، به همراه بج زندهٔ `dB` حین درگ).

## `0.21.0-47.2` — 2026-12-13
- **پایهٔ رسمی (Upstream):** `storytold/soundcraft` — `v0.21.0` (`main` @ `b85d3a5325e4c412386b519c5ad357b980a56598`)
- **فایل اجرایی رسمی داخل پوشه:** `SoundCraft 47 v0.21.0-47.2.exe` (سیاست یک‌نسخهٔ نهایی: جایگزینی خودکار نسخهٔ قدیمی با نسخهٔ جدیدتر و همگام‌سازی خودکار با `git pull`)
- **پچ‌های جدید اضافه‌شده (جمع کل: ۱۱ پچ مستقل):**
  - `009_hd_streamed_waveform.patch` (+ `custom_waveform_hd.rs`): رفع مشکل پیکسلی و پله‌ای شدن موج صدای فایل‌های طولانی استریم‌شده از دیسک (`> 8,388,608` سمپل / ~۳ دقیقه، جایی که SoundCraft روی رزولوشن ثابت `256` سمپل = `5.33 ms` گیر می‌کرد). اضافه کردن کش تایل‌های ۶۵,۵۳۶ سمپلی با دکد پس‌زمینه از طریق `StreamedAudio::decode_span`، بودجهٔ حافظهٔ کنترل‌شدهٔ ۳۲ مگابایت (LRU)، نمایش بی‌وقفه با Fallback روی `overview` هنگام دکد، و رسم موج فوق‌دقیق تا سطح تک‌سمپل شبیه Studio One.
  - `010_direct_plugin_editor.patch` (+ `custom_plugin_editor.rs`): باز کردن مستقیم پنجرهٔ گرافیکی اصلی پلاگین‌های VST3/CLAP/AU با کلیک ساده روی اسلات میکسر/ادیت یا بلافاصله پس از درج پلاگین جدید (حذف پنجرهٔ میانی اسلایدرهای عمومی SoundCraft). پلاگین‌های داخلی و پلاگین‌های بدون GUI همچنان با پنجرهٔ استاندارد باز می‌شوند؛ در منوی راست‌کلیک اسلات گزینهٔ `Open/Close Plugin Editor` و `Parameter Sliders…` اضافه شد و `Hide All Floating Windows` همهٔ پنجره‌های بازشدهٔ مستقیم را نیز می‌بندد.
  - `011_mixer_insert_drag.patch` (+ `mix_window/custom_insert_drag.rs`): قابلیت Drag & Drop اسلات‌های پلاگین (A–J) در میکسر و پنجرهٔ ادیت (پشتیبانی کامل از پنجرهٔ مجزای چندمانیتوره با تفکیک `viewport_id`): جابه‌جایی به اسلات خالی، تعویض دو پلاگین با هم (Swap)، انتقال بین ترک‌های مختلف، و کپی کامل با **`Alt + Drag`** با حفظ تمام پارامترها، وضعیت Bypass، نام Preset و وضعیت باینری زندهٔ پلاگین‌های VST3/CLAP (`capture_plugin_states`) در یک مرحلهٔ Undo، همراه با آستانهٔ ۴ پیکسل، کادر هایلایت مقصد و برچسب شناور.
- **سیاست بیلد و مدیریت فایل اجرایی:** اضافه شدن `scripts/Sync-LatestBinary.ps1` و هوک‌های `.githooks/` (`pre-commit`, `post-merge`, `post-checkout`) برای نام‌گذاری دقیق `SoundCraft 47 v<version>.exe`، حذف خودکار نسخه‌های قدیمی‌تر و جایگزینی خودکار هنگام `git pull`.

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
