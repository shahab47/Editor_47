# کتابخانه‌ها و ریپازیتوری‌های بالا‌دستی (`docs/upstream-libraries/`)

این پوشه «توسعهٔ کلی» و مرجع واحد **هر ریپازیتوری بیرونی** است که کاربر معرفی می‌کند و قرار است چیزی از آن (اسکیل، افکت، موشن، قالب، موتور یا مستندات) وارد Editor_47 شود.

> **وضعیت فعلی (2026-12-29):** **۵۱ ریپازیتوری GitHub + ۱ ریپازیتوری Codeberg (`Lonami/Telethon`) + ۲ مخزن HuggingFace = ۵۴ ورودی یکتا** در ۸ دسته ثبت و بررسی شده‌اند. **ادغام‌شده‌ها:** `remotion` و `FFmpeg` (از قبل زیرساخت پشتهٔ ما)، `yt-dlp` (پکیج عمومی در [`packages/yt-dlp/`](../../packages/yt-dlp/README.md))، `tinyasr` + `tinyasr-models` (پکیج عمومی در [`packages/tinyasr/`](../../packages/tinyasr/README.md) به‌عنوان اولویت ۱ سراسری ASR در [`shared/scripts/asr_transcribe.py`](../../shared/scripts/asr_transcribe.py))، `youtubeuploader` (اتصال سرویس در [`connections/youtube/`](../../connections/youtube/README.md)) و `telethon` (اتصال سرویس در [`connections/telegram/`](../../connections/telegram/README.md)؛ همه با نصب محلی در `runtime_local` و `integration_status = integrated`). بقیه هنوز نصب/ادغام نشده‌اند (`integration_status = evaluated-not-integrated`) و هیچ فایلی از آن‌ها وارد مخزن نشده است. فهرست کامل دسته‌بندی‌شده و پیشنهاد اولیهٔ هر مورد برای انتخاب: [`catalog.md`](catalog.md).

---

## ۱) قانون دائمی ثبت و رصد ریپازیتوری‌های بالا‌دستی

هر ریپازیتوری جدیدی که کاربر برای «ایمپورت/استفاده در برنامهٔ خودمان» معرفی کند، باید **در همان کار** این چرخه را طی کند:

1. **بررسی و ثبت آدرس:** آدرس ریپو (`url` / `slug`)، مجوز، نسخه/شاخهٔ مبنا، زبان و پشتهٔ فناوری، و اندازه/نیازمندی‌ها.
2. **نوشتن محدودیت‌ها:** محدودیت‌های فنی (نسخهٔ Node، مرورگر/GPU، سرویس‌های جانبی، حجم)، محدودیت‌های مجوزی، و **دروازهٔ فارسی/RTL** (آیا متن فارسی و چسبان/نیم‌فاصله/راست‌به‌چپ واقعاً تست شده؟).
3. **نوشتن بهترین راه‌های ادغام:** مسیرهای ممکن با پشتهٔ ما (Remotion 4/React 19 در `sepanj/video/studio` و `reels/voice_type_1/studio`، پایپ‌لاین پایتون + FFmpeg، برنامه‌های Rust/egui در `development/`، ایجنت‌ها در `.agents/skills/`) به ترتیب ریسک/اولویت، با دستورهای قابل اجرا.
4. **تعیین «چه چیزی را رصد کنیم»:** کالکشن‌های مهارت/افکت/موشن/قالب (با الگوی مسیر و نام استخراجی) + فایل‌های حساس (package.json، CHANGELOG، SKILL، INTEGRATION، …) + نسخه و آخرین Release؛ در `upstreams.json`.
5. **ثبت baseline:** یک بار `--update-baseline` تا وضعیت فعلی گیت‌هاب (commit، فهرست نام‌ها، نسخه) در `upstreams.json` ذخیره شود.
6. **سند بازبینی:** یک فایل `<id>.md` برای ریپوهای انتخاب‌شده/ادغام‌شده و یک ردیف در [`catalog.md`](catalog.md) برای همهٔ ورودی‌های تازه (آدرس، مجوز، محدودیت‌ها، دروازهٔ فارسی/RTL، مسیرهای ادغام، پیشنهاد اولیه)؛ همین `README.md` قانون و خلاصهٔ دسته‌ها را نگه می‌دارد.
7. **پس از هر تغییر upstream:** خروجی دستور رصد را بررسی کنید؛ در صورت `UPDATED`، سند `<id>.md` و در صورت ادغام واقعی کد/مستندات ماژول را به‌روز و سپس baseline را با `--update-baseline` بپذیرید. وضعیت `integration_status` را از `evaluated-not-integrated` به `integrated` تغییر دهید و محل مصرف (اسکریپت/ماژول) را ثبت کنید.

---

## ۲) خلاصهٔ دسته‌بندی‌شدهٔ ورودی‌ها

فهرست کامل ۵۴ ورودی با ریپو، مجوز، حجم/ستاره، ارزش برای Editor_47، مسیر ادغام، محدودیت‌ها و پیشنهاد اولیه در [`catalog.md`](catalog.md) است. خلاصهٔ دسته‌ها:

| دسته (`category`) | تعداد | چه چیزی | نمونه‌ها | سند تفصیلی موجود |
|---|---|---|---|---|
| موتورهای رندر کدمحور (`motion-engines`) | ۶ | فریم‌ورک/موتور ساخت ویدیو و انیمیشن با کد | `remotion`، `hyperframes`، `motion-canvas`، `manim`، `moviepy`، `three.js` | — |
| کتابخانه‌های موشن آماده (`motion-libraries`) | ۲ | کتابخانه/CLI موشن‌گرافیک آماده | `opus-motion-library`، `rudywizz-motion` | [opus-motion-library.md](opus-motion-library.md)، [rudywizz-motion.md](rudywizz-motion.md) |
| خطوط تولید/ادیتورهای ایجنت‌محور (`agent-editors`) | ۱۰ | تبدیل ویدیوی خام به ریلز/شورت و تدوین با ایجنت | `reel-factory`، `claude-shorts`، `ghost-editor`، `video-use`، `herk-edit-kit`، `openmotion`، `popost` | [openmotion.md](openmotion.md) |
| پک‌های اسکیل و دانش ایجنت (`agent-skill-packs`) | ۶ | اسکیل/قرارداد ابزار برای ایجنت‌ها | `ffmpeg-skill`، `iart-ai/motion-skills`، `remotion-dev/skills`، `claude-eyes`، `threejs-skills`، `awesome-claude-video-skills` | — |
| صدا، گفتار، موسیقی و هوش صوتی (`audio-speech-music`) | ۱۳ | ASR/TTS/موسیقی/VAD/جداسازی/embedding صوت-متن (شامل مدل‌های HF) | `tinyasr`، `tinyasr-models`، `whisper.cpp`، `whisperX`، `silero-vad`، `demucs`، `CLAP`، `voicestudio`، `audiocraft` | [tinyasr.md](tinyasr.md) |
| ابزارها و زیرساخت ویدیو/مدیا (`video-media-tools`) | ۱۰ | FFmpeg، ابزار برش/تشخیص صحنه، دانلودر، تبادل تایم‌لاین و ادیتور مستقل | `FFmpeg`، `auto-editor`، `PySceneDetect`، `OpenTimelineIO`، `rembg`، `yt-dlp`، `OpenCut`، `lossless-cut` | — |
| سه‌بعدی و تولید مولد (`three-d-generative`) | ۵ | مدل‌سازی/اسکیل سه‌بعدی، diffusion و پژوهش انتقال حرکت | `sculta`، `blender-skills`، `mcp-for-blender`، `ComfyUI`، `MotionClone` | — |
| اتصالات سرویس‌های بیرونی (`service-connections`) | ۲ | اتصال به حساب‌های بیرونی و ابزار آپلود/پیام‌رسانی (جدا از `packages/`؛ رازها فقط در `*_local/` ایگنور) | `youtubeuploader`، `telethon` | [youtubeuploader.md](youtubeuploader.md)، [telethon.md](telethon.md) |

**پیشنهادهای اولیه برای شروع (در صورت درخواست کاربر؛ جزئیات و باقی گزینه‌ها در `catalog.md`):**

1. `opus-motion-library` — هم‌خانوادهٔ Remotion 4/React 19؛ کم‌ریسک‌ترین شروع: `mgl export` برای چند کلیپ ۹:۱۶، سپس `mgl add` انتخابی در استودیو (در برنچ/ورک‌تری جدا).
2. `reel-factory` / `claude-shorts` / `ghost-editor` / `video-use` — خطوط تولید ریلز/شورت از ویدیوی بلند؛ `reel-factory` فارسی/RTL را از ابتدا هدف گرفته (ولی Mac-محور و جوان است).
3. `ffmpeg-skill` و `whisperX` / `whisper.cpp` / `silero-vad` — اتوماسیون تدوین محلی و زیرنویس/برش دقیق در پایپ‌لاین پایتون.
4. `demucs` (با ریسک آرشیو)، `CLAP` (قابلیت متمایز جست‌وجوی صوت-متن)، `rembg` — بهبودهای کاربردی صدا/تصویر.
5. `sculta` / `blender-skills` — اگر مسیر سه‌بعدی/بلندر هدف باشد (با توجه به GPL در `sculta`).
6. `rudywizz-motion` و `openmotion` — طبق سندهای تفصیلی: اولی پس از تست فارسی/کارایی، دومی فعلاً فقط مرجع دانش.

---

## ۳) دستور رصد آپدیت (مشترک برای همه)

ابزار: [`shared/scripts/upstream_check.py`](../../shared/scripts/upstream_check.py) — فقط کتابخانهٔ استاندارد پایتون، بدون وابستگی به `gh` یا `git`.

```powershell
# بررسی همهٔ ریپوها (خروجی انسانی فارسی/انگلیسی)
python shared/scripts/upstream_check.py

# فقط یک ریپو
python shared/scripts/upstream_check.py --repo opus-motion-library

# خروجی ماشین‌خوان (JSON) برای ایجنت‌ها — خلاصه و جمع‌وجور (تعداد کالکشن‌ها + فهرست تغییرات)
python shared/scripts/upstream_check.py --json

# همان JSON ولی با فهرست کامل نام‌های رصدشده (حجیم؛ فقط در صورت نیاز)
python shared/scripts/upstream_check.py --repo opus-motion-library --json --full

# برای CI/اسکریپت: خروج ۲ اگر هر ریپویی تغییر کرده باشد
python shared/scripts/upstream_check.py --strict

# فهرست ریپوها و baseline فعلی
python shared/scripts/upstream_check.py --list

# آزمون آفلاین خود ابزار (glob/diff/roundtrip)
python shared/scripts/upstream_check.py --selftest

# پذیرش وضعیت جدید به‌عنوان baseline — فقط بعد از بازبینی سند و تصمیم
python shared/scripts/upstream_check.py --update-baseline
python shared/scripts/upstream_check.py --update-baseline --repo rudywizz-motion
```

### چه چیزی مقایسه می‌شود؟

- **commit سرشاخه** (`git` head) در برابر commit ذخیره‌شده؛ اگر یکی بود، ریپو تغییری ندارد و فقط **۱ درخواست API** مصرف می‌شود. برای مدل HuggingFace (`provider: "huggingface"`) به‌جای commit، `sha` نسخه مقایسه می‌شود. برای ریپوهای **Codeberg** (`provider: "codeberg"`، مثل `telethon`) از Gitea API (`codeberg.org/api/v1`) استفاده می‌شود و در صورت وجود `pypi_package` نسخهٔ منتشرشدهٔ PyPI JSON هم در `version`/`latest_release` مقایسه و ثبت می‌شود؛ `provider: "pypi"` هم فقط آخرین نسخهٔ PyPI را رصد می‌کند. `track_tree: false` یعنی درخت/فایل‌های حساس دریافت نمی‌شود و فقط commit/نسخه دیده می‌شود.
- اگر تغییر کرده باشد: برای ریپوهایی که `track_tree` آن‌ها روشن است درخت کامل ریپو دریافت و این‌ها مقایسه می‌شوند (ریپوهای بزرگ/مرجع فقط commit/نسخه/Release را رصد می‌کنند):
  - `collections` — فهرست نام اسکیل‌ها/استایل‌ها/قالب‌ها/موشن‌ها/رسپی‌ها/تعداد کاتالوگ (اضافه‌شده‌ها و حذف‌شده‌ها با `+`/`-`).
  - `watched_files` — هش گیت‌بلاب فایل‌های حساس (`package.json`، `CHANGELOG`، `LICENSE`، `SKILL.md`، `INTEGRATION.md` و…).
  - `version_file` — مقدار `version` از `package.json` (یا با `version_regex` از فایل متنی مثل `pyproject.toml`) و در صورت وجود، `latest_release` (تگ و تاریخ آخرین GitHub Release).

### محدودیت‌ها و نکات اجرایی

- **سقف نرخ GitHub بدون توکن:** ۶۰ درخواست در ساعت برای هر IP. در صورت سقف خوردن، ابزار پیام روشن می‌دهد (بدون تلاش مجدد). برای بررسی‌های زیاد، در همان ترمینال یک توکن عمومی ست کنید:
  ```powershell
  $env:GITHUB_TOKEN = "<token>"   # یا $env:GH_TOKEN
  ```
  (برای ریپوهای عمومی هیچ scope خاصی لازم نیست.)
- **هیچ تلاشی مجدد خودکاری وجود ندارد**؛ طبق قانون «توقف پس از دو خطا»، خطا را گزارش دهید و منتظر تصمیم کاربر بمانید.
- در صورت تغییر commit، دریافت درخت `openmotion` ممکن است چند ده ثانیه طول بکشد؛ از `--timeout 120` استفاده کنید.
- **پس از `UPDATED`:** فقط با خواندن تغییرات و به‌روزرسانی `<id>.md` (و در صورت لزوم کد/اسکیل ماژول) دستور `--update-baseline` را اجرا کنید؛ `--update-baseline` خودش کاری در مستندات انجام نمی‌دهد.

### قالبی که ایجنت پس از دیدن `UPDATED` باید اجرا کند

1. آدرس `compare` ریپو را از commit قدیم به جدید باز کنید: `https://github.com/<slug>/compare/<old>...<new>`.
2. مشخص کنید کدام آیتم‌های جدید/تغییریافته برای پلتفرم ما مفیدند (طبق اولویت‌های سند همان ریپو).
3. محدودیت‌های جدید را بررسی کنید: نسخهٔ Node/وابستگی‌ها (`package.json`)، مجوز (`LICENSE`/`NOTICE`)، تغییر فونت‌ها.
4. سند `docs/upstream-libraries/<id>.md` را به‌روز کنید (اعداد و فهرست‌ها و تصمیم‌ها).
5. baseline را بپذیرید: `python shared/scripts/upstream_check.py --update-baseline --repo <id>`.
6. اگر واقعاً چیزی وارد برنامه شد، `integration_status` را در `upstreams.json` به `integrated` تغییر دهید و README ماژول مصرف‌کننده را هم به‌روز کنید.

---

## ۴) قراردادهای پشتهٔ ما (برای نوشتن صحیح مسیرهای ادغام)

| بخش پلتفرم | مسیر | نکتهٔ مهم برای ادغام |
|---|---|---|
| استودیوی ویدیوی سپنج | `sepanj/video/studio/` | Remotion `4.0.538` + React `19.2.3`؛ `build` = `remotion bundle`؛ خروجی نهایی از پایپ‌لاین پایتون `sepanj/video/scripts/render_sepanj.py` |
| استودیوی ریلز صوتی تیپ ۱ | `reels/voice_type_1/studio/` | همان Remotion `4.0.538` + React `19.2.3`؛ خروجی از `reels/voice_type_1/scripts/render_reel.py` |
| پایپ‌لاین پایتون | `shared/scripts/` و `scripts/` ماژول‌ها | ترکیب لایه‌های آلفا با FFmpeg؛ ابزار مشترک جدید فقط در `shared/scripts/` |
| برنامه‌های دسکتاپ Rust/egui | `development/soundcraft/`، `development/filmcraft/`، `development/effectcraft/` | ویدیوی استاندارد یا `HTML-MEDIA-1.0` (`development/HTML_MEDIA_STANDARD.md`)؛ پروژه‌های Node/بسته‌های npm را نمی‌توان مستقیم داخل آن‌ها اجرا کرد مگر به‌صورت sidecar |
| ایجنت‌ها | `.agents/skills/` | فقط مسیر‌یاب‌های تک‌مرجعی خودمان؛ کپی خام اسکیل‌های upstream ممنوع (در صورت اقتباس، مجوز/ذکر منبع رعایت شود) |
| فایل‌های موقت و کلون‌ها | پوشه‌های `*_local/` یا `episodes/` (در `.gitignore`) | هرگز کلون/نصب/خروجی سنگین upstream داخل مسیر گیت‌ردیابی‌شده نسازید |

**دروازهٔ فارسی/RTL برای همه:** از میان ۵۲ ورودی فعلی، فقط `reel-factory` خودش فارسی/RTL را به‌عنوان هدف اصلی پوشش می‌دهد (با محدودیت Mac/ایجنت). هیچ‌یک از بقیه پشتیبانی مستند فارسی/راست‌به‌چپ ندارند (فونت‌های پیش‌فرض لاتین/ترکی/چینی یا Canvas/HTML/بلیندر). هر متن فارسی (چسبان‌شدن حروف، نیم‌فاصله، اعداد فارسی، جهت) باید پیش از استفاده روی خروجی واقعی تست شود؛ برای افکت‌های غیرمتنی/صوتی این ریسک وجود ندارد. `youtubeuploader` متنی رندر نمی‌کند و متادیتای فارسی را از طریق JSON با UTF-8 می‌فرستد (با آپلود آزمایشی خصوصی تأیید شد). `telethon` هم متن Unicode را برای تلگرام می‌فرستد و رندر سمت اپ تلگرام است؛ ارسال واقعی پیام فارسی پس از ورود کاربر باید یک‌بار تست شود. محدودیت‌های مجوزی هر ورودی (GPL/AGPL، وزن مدل‌ها، مجوز اعلام‌نشده و Fish Audio) در `catalog.md` فهرست شده است.

---

## ۵) فایل‌های این پوشه

| فایل | نقش |
|---|---|
| `README.md` | همین سند: قانون، خلاصهٔ دسته‌ها، دستور رصد، قراردادهای پشته |
| [`catalog.md`](catalog.md) | کاتالوگ دسته‌بندی‌شدهٔ ۵۲ ورودی: ارزش، مسیر ادغام، محدودیت‌ها، دروازهٔ فارسی/RTL و پیشنهاد اولیه |
| `rudywizz-motion.md` | بازبینی کامل ریپو `Rudywizz/rudywizz-motion` |
| `openmotion.md` | بازبینی کامل ریپو `nexu-io/openmotion` |
| `opus-motion-library.md` | بازبینی کامل ریپو `GovinduSasanka/opus-motion-library` |
| [`youtubeuploader.md`](youtubeuploader.md) | بازبینی کامل ریپو `porjo/youtubeuploader` (اتصال `connections/youtube`) |
| [`telethon.md`](telethon.md) | بازبینی کامل کتابخانهٔ `Lonami/Telethon` (اتصال `connections/telegram`) |
| [`tinyasr.md`](tinyasr.md) | بازبینی کامل کتابخانهٔ `dkaraush/tinyasr` و مدل‌های `TelegramMessenger/TinyASR` (پکیج `packages/tinyasr`) |
| `upstreams.json` | رجیستری ماشین‌خوان + baseline (commit، نسخه، فهرست کالکشن‌ها، هش فایل‌های حساس) — توسط `--update-baseline` به‌روز می‌شود |
