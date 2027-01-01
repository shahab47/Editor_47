# کاتالوگ دسته‌بندی‌شدهٔ کتابخانه‌ها و ریپازیتوری‌های بالا‌دستی (Upstream Catalog)

> **اسنپ‌شات:** 2026-12-29 · **۵۱ ریپازیتوری GitHub + ۱ ریپازیتوری Codeberg + ۲ مدل/مخزن HuggingFace = ۵۴ ورودی یکتا** در **۸ دسته**
> **ماشین‌خوان:** [`upstreams.json`](upstreams.json) · **قانون و خلاصه:** [`README.md`](README.md)
> **شش ریپوی/کتابخانهٔ بررسی‌شدهٔ تفصیلی:** [`opus-motion-library.md`](opus-motion-library.md)، [`rudywizz-motion.md`](rudywizz-motion.md)، [`openmotion.md`](openmotion.md)، [`youtubeuploader.md`](youtubeuploader.md)، [`telethon.md`](telethon.md)، [`tinyasr.md`](tinyasr.md)
> **وضعیت:** همه در سطح کاتالوگ بررسی شده‌اند؛ به‌جز موارد علامت‌خوردهٔ ادغام‌شده (`remotion`/`FFmpeg` زیرساخت موجود، پکیج‌های `yt-dlp` و `tinyasr`، و اتصال‌های `connections/youtube` و `connections/telegram`) بقیه هنوز نصب/ادغام نشده‌اند و کدی از آن‌ها وارد مخزن نشده است.

این سند «لیست تصمیم‌گیری» است تا از میان همهٔ ریپوهای معرفی‌شده انتخاب کنید کدام‌ها توسعه داده شوند. برای هر ورودی آدرس، مجوز، پشته/حجم/ستاره (در زمان بررسی)، ارزش برای Editor_47، مسیر ادغام پیشنهادی، محدودیت‌ها (شامل دروازهٔ فارسی/RTL) و پیشنهاد اولیه آمده است. پس از انتخاب هر مورد، سند تفصیلی `<id>.md` (مثل سندهای موجود) برایش نوشته می‌شود.

**راهنمای ستون «پیشنهاد اولیه»:** 🟢 کاندید جدی توسعه · 🟡 مکمل یا در صورت نیاز مشخص · 🔵 زیرساخت موجود/فقط رصد یا مرجع · 🔴 فعلاً توصیه نمی‌شود (مجوز، نگهداشت یا ریسک). اینها پیشنهاد کارشناسی برای اولویت‌بندی است، نه تصمیم نهایی.

---

## ۱) راهنمای انتخاب سریع بر اساس هدف

| اگر هدف شما این است… | گزینه‌های اول پیشنهادی | چرا |
|---|---|---|
| ارتقای موشن‌های **Remotion** استودیوهای فعلی | `opus-motion-library`، `rudywizz-motion`، `threejs-skills` | سازگارترین‌ها با Remotion 4 + React 19؛ کتابخانهٔ ۶۱۷ موشن و پک دانش سه‌بعدی |
| تولید خودکار **ریلز/شورت از ویدیوی بلند فارسی** | `reel-factory`، `claude-shorts`، `ghost-editor`، `video-use`، `herk-edit-kit`، `popost` | خطوط تولید ایجنت‌محور با برش بر اساس ترنسکریپت؛ `popost` ۲۰۰+ قالب و ۱۷ مثال کپشن متحرک HTML دارد؛ `reel-factory` از ابتدا فارسی/RTL است |
| اتوماسیون تدوین/ادیت با **FFmpeg و ایجنت** | `ffmpeg-skill`، `claude-eyes`، `iart-ai/motion-skills` | ابزار و قرارداد ماشین‌خوان محلی بدون ابر؛ دانش موشن/ویدیو برای ایجنت‌ها |
| **زیرنویس، رونویسی و Speaker** برای پادکست/ویدیو | `tinyasr` (اولویت ۱ سراسری)، `whisper.cpp` (اولویت ۳)، `whisperX`، `silero-vad` | سیاست سراسری ۳-سطحی: `TinyASR` (فارسی آفلاین ۵٫۵٪ WER، ~۳۴MB) ← مدل هوش مصنوعی فعال ← `Whisper` |
| **حذف سکوت/برش خودکار/تشخیص صحنه** | `auto-editor`، `silero-vad`، `PySceneDetect`، `lossless-cut` | ابزارهای CLI مستقل و سریع برای پیش‌برش یا اسکریپت پایپ‌لاین |
| **پاکسازی/تولید صدا و موسیقی** | `demucs`، `CLAP`، `audiocraft`، `Tone.js` | جداسازی وکال، جست‌وجوی صوت-متن، تولید موسیقی (با هشدار مجوز وزن‌ها) |
| **حذف پس‌زمینه/کاور و تصویر** | `rembg`، `ComfyUI` | حذف پس‌زمینهٔ سبک برای تامبنیل/پرس‌تولید؛ ComfyUI فقط با GPU و به‌صورت سرویس جدا |
| **سه‌بعدی/بلندر** | `sculta`، `blender-skills`، `threejs-skills`، `three.js`، `mcp-for-blender` | موتور Rust سبک، ۲۸ اسکیل بلندر، دانش Three.js؛ MCP بلندر فقط با درخواست صریح |
| **تبادل تایم‌لاین/تدوین حرفه‌ای** | `OpenTimelineIO`، `OpenCut`، `lossless-cut`، `davinci-resolve-mcp` | فرمت استاندارد میان NLEها، ادیتور مستقل و کنترل Resolve (مشروط به MCP و وجود Resolve Studio) |
| **آپلود/زمان‌بندی ویدیو در یوتیوب** | `youtubeuploader` | CLI سبک با متادیتای JSON، کاور/زیرنویس/پلی‌لیست و `publishAt`؛ اکنون اتصال [`connections/youtube`](../../connections/youtube/README.md) با رجیستری چندکاناله و سیاست `private_only` |
| **اتصال به حساب تلگرام (ورود/پیام/گفتگوها)** | `telethon` | کتابخانهٔ MTProto پایتون برای حساب کاربری؛ اکنون اتصال [`connections/telegram`](../../connections/telegram/README.md) با CLI امن و پروفایل‌های ایگنور |
| **مراجعه/آموزش دانش ویدیو برای ایجنت‌ها** | `awesome-claude-video-skills`، `iart-ai/motion-skills`، `remotion-dev/skills` | فهرست/پک اسکیل برای الهام و اقتباس؛ کپی خام ممنوع، مجوز هر کدام جدا بررسی شود |

---

## ۲) گزارش تکراری‌ها (Dedup)

- **تکراری‌های حذف‌شده (یک‌بار ثبت شدند):** `heygen-com/hyperframes` (در لیست اول دو بار و در لیست دوم یک بار)، `yt-dlp/yt-dlp` (دو بار)، `FFmpeg/FFmpeg` (دو بار)، `remotion-dev/remotion` (دو بار).
- **شبیه ولی غیرتکراری (همه ثبت شده‌اند):** `openai/whisper` (پیاده‌سازی اصلی پایتون) در برابر `whisper.cpp` (پورت C++) در برابر `whisperX` (تایم‌استمپ کلمه‌ای/دیاریزاسیون)؛ `reel-factory` / `ghost-editor` / `claude-shorts` / `video-use` / `herk-edit-kit` (خطوط تولید ایجنت‌محور با تمرکز و پشتهٔ متفاوت)؛ `iart-ai/motion-skills` در برابر `awesome-claude-video-skills` (فهرست مرجع)؛ `three.js` (کتابخانه) در برابر `threejs-skills` (دانش ایجنت)؛ `remotion` (فریم‌ورک) در برابر `remotion-dev/skills` (اسکیل‌های رسمی).
- **جمع یکتا:** ۵۴ ورودی (۵۱ گیت‌هاب + ۱ کدبرگ `Lonami/Telethon` + ۲ مخزن HuggingFace: `laion/clap-htsat-unfused` و `TelegramMessenger/TinyASR`).

---

## ۳) دستهٔ ۱ — موتورها و فریم‌ورک‌های رندر کدمحور (`motion-engines`)

| ریپو | مجوز · پشته · حجم/ستاره | چه می‌دهد / ارزش برای Editor_47 | مسیر ادغام و محدودیت‌ها | پیشنهاد |
|---|---|---|---|---|
| [remotion](https://github.com/remotion-dev/remotion) | Remotion License (منبع‌باز محدود؛ رایگان برای افراد و شرکت‌های تا ۳ کارمند، بالاتر نیازمند لایسنس شرکتی) · TS/React · ۴٫۴GB · ~۷۹٫۸k★ | موتور اصلی استودیوهای Remotion فعلی ما (نسخهٔ ۴٫۰٫۵۳۸ در `sepanj/video/studio` و `reels/voice_type_1/studio`). ارزش = رصد نسخه/قابلیت‌ها و ارتقای امن. | فقط به‌روزرسانی وابستگی در استودیوها پس از تست `remotion bundle`؛ تغییر در APIهای رندر/کدک‌ها. مجوز شرکتی بالای ۳ کارمند باید لحاظ شود. RTL با React/CSS قابل کنترل است ولی فونت/جهت فارسی در کد باید رعایت و تست شود. | 🔵 زیرساخت موجود (رصد) |
| [hyperframes](https://github.com/heygen-com/hyperframes) | Apache-2.0 · TypeScript · ۵۷۳٫۵MB · ~۱۰۸٫۳k★ | ادیتور ویدیوی عاملیتی HeyGen: HTML/CSS بنویس، MP4 بگیر؛ همان لایهٔ رندر پشت OpenMotion. ارزش = رندر قالب‌های HTML/موشن‌های وب و الگوی ایجنت‌محور. | به‌صورت CLI/سرویس جدا یا الهام برای پایپ‌لاین HTML؛ جایگزین Remotion نیست. ریپوی بزرگ با Node/Chromium، هم‌پوشانی با OpenMotion؛ یادگیری/بهره‌برداری سنگین. HTML/CSS می‌تواند RTL باشد اما باید در خروجی واقعی تست شود. | 🟡 مکمل در صورت نیاز HTML rendering |
| [motion-canvas](https://github.com/motion-canvas/motion-canvas) | MIT · TypeScript/Canvas · ۱۰٫۸MB · ~۲۱٫۲k★ | فریم‌ورک انیمیشن کدمحور با ادیتور گرافیکی و خروجی FFmpeg؛ سبک‌تر از Remotion برای اینفوگرافیک/انیمیشن‌های ۲بعدی. | پروژه/CLI جدا؛ در Remotion embed نمی‌شود. آخرین push حدود ۲۰۲۶-۰۷ (توسعه کندتر)، اکوسیستم کوچک‌تر و صدا محدود. شکل‌دهی متن فارسی در Canvas باید با فونت واقعی تست شود. | 🟡 جایگزین/مکمل |
| [manim](https://github.com/ManimCommunity/manim) | MIT · Python · ۵۰٫۳MB · ~۴۴٫۳k★ | انیمیشن‌های ریاضی/فنی با کد پایتون (معادلات، توضیحی، نمودار). ارزش = ویدیوهای آموزشی/تحلیلی در پایپ‌لاین پایتون ما. | اجرای زیرپروسه CLI از اسکریپت‌های پایتون و خروجی در `scratch/` اپیزود سپس ترکیب FFmpeg. رندر کند، نیاز به LaTeX/Cairo، مناسب موشن عمومی نیست. متن فارسی با Pango/LaTeX باید جدا تست شود. | 🟢 برای محتوای آموزشی/فنی |
| [moviepy](https://github.com/Zulko/moviepy) | MIT · Python · ۱۶۶MB · ~۱۵٫۳k★ | ویرایش و ترکیب ویدیو در پایتون (برش، overlay، متن، افکت) روی FFmpeg. ارزش = اسکریپت‌های ویرایش خودکار سبک بدون Node/Chromium. | افزودن به venv پایپ‌لاین‌ها و نوشتن helper مشترک در `shared/scripts/`؛ جایگزین FFmpeg خام یا Remotion برای تایم‌لاین پیچیده نیست. متن فارسی/فونت باید تست شود. | 🟢 برای اتوماسیون سبک |
| [three.js](https://github.com/mrdoob/three.js) | MIT · JavaScript/WebGL · ۱٫۶۸GB · ~۱۲۱٫۴k★ | کتابخانهٔ سه‌بعدی وب؛ لایهٔ رندر سه‌بعدی در کتابخانه‌های موشن (Opus/Rudywizz) و موردنیاز برای صحنه‌های 3D در Remotion. | فقط به‌عنوان وابستگی/زیرساخت (نسخهٔ `three` باید با پک‌ها هماهنگ باشد)، نه پروژهٔ مستقل. رندر headless نیازمند GPU/WebGL مناسب است. RTL مرتبط با متن نیست. | 🔵 زیرساخت/وابستگی |

---

## ۴) دستهٔ ۲ — کتابخانه‌های موشن آماده (`motion-libraries`)

| ریپو | مجوز · پشته · حجم/ستاره | چه می‌دهد / ارزش برای Editor_47 | مسیر ادغام و محدودیت‌ها | پیشنهاد |
|---|---|---|---|---|
| [opus-motion-library](https://github.com/GovinduSasanka/opus-motion-library) | MIT (مجوز Remotion هم اعمال می‌شود) · Remotion 4 + React 19 + TS · ~۹۷MB · ~۷۹★ | ۶۱۷ موشن پارامتری Remotion، ۳۳ رسپی، ۱۴۸ استایل، ۹۷ ترنزیشن، CLI/HTTP API/MCP و پلیر وب؛ سازگارترین گزینه با استودیوهای Remotion ما. | اولویت ۱: `mgl export` آلفا + overlay در FFmpeg؛ سپس `mgl add` فقط برای چند موشن منتخب؛ `dist` در گیت نیست (`build:lib` لازم). peer deps سنگین، فونت‌های Google در زمان اجرا، RTL فارسی تست نشده. جزئیات: [opus-motion-library.md](opus-motion-library.md) | 🟢 اولویت ۱ |
| [rudywizz-motion](https://github.com/Rudywizz/rudywizz-motion) | MIT · Node + Playwright/Chromium + FFmpeg · ~۶۵MB · ~۱۴★ | CLI/پلاگین سینمایی با ۴۵ اسکیل، ۴۲ استایل، ۲۱ قالب، دوربین/ترنزیشن/SFX و خروجی آلفا ProRes 4444/WebM. ارزش = لایه‌های موزن‌گرافیک مستقل و نقشه/تایتل. | CLI جداگانه با Playwright + overlay در FFmpeg یا آداپتور اسکیل بومی؛ مرورگر و WebGL2 می‌خواهد و فونت‌های همراه فارسی نیستند (دروازهٔ RTL جدی). جزئیات: [rudywizz-motion.md](rudywizz-motion.md) | 🟡 پس از تست فارسی/کارایی |

---

## ۵) دستهٔ ۳ — خطوط تولید و ادیتورهای ایجنت‌محور (`agent-editors`)

| ریپو | مجوز · پشته · حجم/ستاره | چه می‌دهد / ارزش برای Editor_47 | مسیر ادغام و محدودیت‌ها | پیشنهاد |
|---|---|---|---|---|
| [openmotion](https://github.com/nexu-io/openmotion) | Apache-2.0 (پوشهٔ `library/design` نوتیس/مجوز جدا دارد) · Node/TS full-stack روی HyperFrames · ~۱GB · ~۲۰k★ | استودیوی عاملیتی کامل + Motion.md + ۱۰۴ اسکیل کتابخانه + ۱۵۷ اسکیل طراحی + ۱۵۴ قالب طراحی + ۲۸۷ قالب کاتالوگ. ارزش = Motion.md و اسکیل‌های دانشی. | اجرای کامل نیازمند Node ≥22.18، Postgres/Redis/S3 و منابع سنگین است؛ پیشنهاد فعلی = مرجع/اقتباس اسکیل با رعایت Apache/NOTICE. RTL فارسی تأیید نشده. جزئیات: [openmotion.md](openmotion.md) | 🟡 بیشتر مرجع دانش |
| [reel-factory](https://github.com/ashkanRmk/reel-factory) | MIT · Python + ایجنت‌های Claude Code/Codex · ۰٫۵MB · ~۱۸★ | تبدیل یک ویدیوی طولانی talking-head **فارسی** به تا ۱۰ ریلز اینستاگرام: ۱۰۸۰×۱۹۲۰ H.264، لودنس −۱۴ LUFS، کاور با ۱۰ قالب/۴۱ آیکون، `subtitles.srt` + `words.json`، عنوان/کپشن فارسی با RTL و اصطلاحات انگلیسی. | ارزش بالا برای جریان ریلز/کلیپ فارسی؛ استفاده به‌عنوان مرجع/آداپتور خط تولید در ابزارهای ما (اسکیل بومی + FFmpeg + Remotion). طبق README روی Mac و داخل Claude Code/Codex اجرا می‌شود؛ سازگاری ویندوز و بلوغ (۱۸ ستاره) باید بررسی شود. | 🟢 کاندید جدی (فارسی‌محور) |
| [claude-shorts](https://github.com/AgriciDaniel/claude-shorts) | MIT · Python + Remotion · ۱MB · ~۸۶۳★ | اسکیل Claude Code برای تبدیل ویدیوی بلند به شورت: کپشن متحرک با Remotion، امتیازدهی AI به بخش‌ها، دنبال‌کردن نشانگر ماوس و برش روی مرزهای صوتی. | الهام/اقتباس از scoring و کپشن‌های Remotion در پایپ‌لاین ما؛ برای فارسی/RTL باید کپشن و فونت جدا تست شود. وابسته به ایجنت و رندر Remotion. | 🟢 کاندید بررسی |
| [ghost-editor](https://github.com/kurbaitaev/ghost-editor) | MIT · Python · ۴۶٫۶MB · ~۱٫۴k★ | ادیتور ویدیوی متن‌باز برای Claude Code: ورودی talking-head خام، خروجی ریلز تمام‌شده با ۲۱ استایل. | رقیب/هم‌خانوادهٔ reel-factory؛ ارزش = بررسی ۲۱ استایل و منطق برش/کپشن برای آداپتور بومی. پشتیبانی فارسی/RTL آن باید تست شود؛ وابسته به Claude Code. | 🟢 کاندید بررسی |
| [video-use](https://github.com/browser-use/video-use) | MIT · Python · ۰٫۹MB · ~۳۲٫۴k★ | ادیت ویدیو با ایجنت‌های کدنویس از روی ترنسکریپت: حذف مکث/فیلر و افزودن کالرگرید، زیرنویس و انیمیشن. | بررسی معماری ترنسکریپت‌محور و دستورهای FFmpeg آن برای بازاستفاده در اسکیل/اسکریپت‌های ما؛ صحت فارسی/RTL و نیازهای محیط اجرا باید بررسی شود. | 🟢 کاندید بررسی |
| [herk-edit-kit](https://github.com/nateherkai/herk-edit-kit) | MIT (فایل LICENSE؛ API قبلاً NOASSERTION گزارش کرد) · HTML/JS + HyperFrames/GSAP + Codex/Claude Code · ۴۴۹MB · ~۳٫۶k★ | کیت ادیت ویدیو/ریلز/شورت: ۱۵ اسکیل، برش ترنسکریپت‌محور، استوری‌تلینگ و ۴۰۶ کارت موشن‌گرافیک با قالب‌های HyperFrames. | پک غنی ولی سنگین (۴۴۹MB) و وابسته به استک HyperFrames/GSAP؛ برای اقتباس کارت‌های موشن یا الگوی استوری‌تلینگ مفید است. RTL متن‌های فارسی در HTML/GSAP باید تست شود. | 🟡 پک سنگین؛ در صورت نیاز موشن HTML |
| [take-one](https://github.com/talsiach/take-one) | MIT · HTML/JS + Claude Code · ۶٫۹MB · ~۵۵۸★ | اسکیل Claude Code که از یک جمله، ویدیوی معرفی/تبلیغ/موزیک‌ویدیو می‌سازد؛ شامل ایده، اسکریپت، بصری، صدا، موسیقی، تدوین و اتاق بازبینی. | الگوی جریان تولید/بازبینی؛ اجرای آن به سرویس‌های پولی تصویر/ویدیو/صدا/موسیقی وابسته است. فارسی/RTL و هزینهٔ API باید بررسی شود. | 🟡 مرجع جریان/با سرویس‌های پولی |
| [yap-studio](https://github.com/cathrynlavery/yap-studio) | Apache-2.0 · Python + ایجنت Claude Code · ۲۴٫۴MB · ~۹۶★ | ادیتور ویدیوی مبتنی بر ایجنت روی Mac: ویرایش با Claude Code و ثبت یادداشت بازبینی از موبایل. | فقط macOS و وابسته به ایجنت؛ برای توسعهٔ ما (ویندوز) ادغام مستقیم ندارد؛ ارزش = الگوی UX بازبینی موبایلی. | 🟡 مرجع UX (Mac-only) |
| [uncut](https://github.com/blazejkustra/uncut) | MIT · TypeScript · ۳۱٫۴MB · ~۴۴★ | ادیتور ویدیوی AI متن‌باز برای macOS: Claude Code/Codex روی تایم‌لاین واقعی ادیت می‌کنند. | macOS-only و کم‌ستاره (۴۴)؛ بیشتر الگوی تایم‌لاین ایجنت‌محور برای FilmCraft/پنل آینده است تا ادغام مستقیم. | 🟡 مرجع UX (Mac-only) |
| [popost](https://github.com/PopostAI/popost) | Popost License (Apache-2.0 + شرایط تجاری تکمیلی؛ API: NOASSERTION) · Node ≥20.19/TS + HTML/Chromium + FFmpeg · ۱۶٫۷MB · ~۴٫۰k★ | اسکیل ایجنت‌محور (۲۰+ ایجنت) برای بازسازی ویدیو/پست تصویری ویروسی از لینک ۱۰+ پلتفرم با ۲۰۰+ قالب (۱۹۹ فایل `TEMPLATE.md`)، ۴۵ مرجع، کانواس/استودیوی قابل‌ادیت و **۱۷ مثال کپشن متحرک HTML** (`caption-pill-karaoke`، `caption-kinetic-slam`، `caption-neon-glow` و…) به‌همراه مفاهیم caption در سورس ویدیو. ارزش = مرجع/قالب برای کپشن گرافیکی، موشن تایپوگرافی و جریان ادیت ایجنت‌محور. | نصب با `npm install -g popost && popost install`؛ اجرای محلی/رندر با Node ≥20.19، Chromium و FFmpeg ممکن است، اما پارس لینک/مدل‌های AI/ذخیرهٔ الهام به حساب Popost، اعتبار ابری و شرایط پلتفرم‌ها وابسته‌اند. **مجوز:** Apache-2.0 + شرایط Popost؛ سرویس‌دهی/فروش به اشخاص ثالث نیازمند مجوز تجاری کتبی است. فارسی/RTL تأیید نشده (مستندات انگلیسی/چینی) و باید با رندر واقعی تست شود. | 🟢 کاندید بررسی (با احتیاط مجوز/سرویس ابری) |

---

## ۶) دستهٔ ۴ — پک‌های اسکیل و دانش ایجنت (`agent-skill-packs`)

| ریپو | مجوز · پشته · حجم/ستاره | چه می‌دهد / ارزش برای Editor_47 | مسیر ادغام و محدودیت‌ها | پیشنهاد |
|---|---|---|---|---|
| [iart-ai/motion-skills](https://github.com/iart-ai/motion-skills) | MIT · JavaScript/HTML · ۱۰٫۵MB · ~۳٫۲k★ | ۵۶ اسکیل در ۱۹ پک برای موشن‌گرافیک/انیمیشن: تایپوگرافی متحرک، داده‌نما، توضیحی، TikTok/Reels، WebGL و Manim. | منبع خوب برای اقتباس آداپتورهای بومی در `.agents/skills/` با ذکر منبع/MIT؛ کپی خام پک‌ها در مخزن ممنوع. پشتیبانی RTL/فارسی در اسکیل‌ها ادعا نشده و باید تست شود. | 🟢 برای مطالعه/اقتباس |
| [remotion-dev/skills](https://github.com/remotion-dev/skills) | مجوز اعلام‌نشده (فایل LICENSE یافت نشد؛ API: null) · TypeScript · ۰٫۸MB · ~۹٫۶k★ | اسکیل‌های رسمی Remotion برای بهترین‌تجربه‌های ایجنت‌ها در پروژه‌های Remotion؛ نصب با `npx remotion skills add`. | مستقیماً به بهبود کار ایجنت روی استودیوهای Remotion ما مربوط است؛ اما تا روشن‌شدن مجوز/شرایط، کپی مستقیم در مخزن انجام نشود. نصب از CLI رسمی و بررسی شرایط باید با احتیاط انجام شود. RTL بخشی از دانش آن نیست. | 🟡 با احتیاط مجوز |
| [ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill) | MIT · Python stdlib + FFmpeg · ۱۳۲٫۵MB · ~۱۷٫۲k★ | ادیتور محلی ویدیو برای ایجنت‌ها: ۴۱ ابزار FFmpeg با قرارداد ماشین‌خوان و سرور MCP برای برش، کپشن، تغییر قاب، لودنس و خروجی پلتفرم‌ها؛ بدون ابر/کلید API. | کاندید قوی برای اقتباس قرارداد ابزارها در `shared/scripts/`/اسکیل بومی و استفادهٔ CLI. بخش MCP فقط با درخواست صریح کاربر فعال شود. مسیرهای ویندوز/PowerShell و متن فارسی در کپشن/فیلتر باید تست شود. | 🟢 کاندید جدی |
| [claude-eyes](https://github.com/moritzkremb/claude-eyes) | MIT · Python · ۱۱MB · ~۲۳۰★ | ابزار محلی برای «دیدن» ویدیو توسط ایجنت: ایندکس فریم‌ها، ترنسکریپت، متن روی صفحه، کات‌ها و صدا برای مرور/جست‌وجو/زوم/اندازه‌گیری سبک تدوین. | می‌تواند در تحلیل مرجع، انتخاب سگمنت ریلز و QC به کار آید (زیرپروسه/ابزار جدا). نیاز به فضای ایندکس محلی و مدل‌ها/OCR دارد؛ پشتیبانی متن روی صفحهٔ فارسی باید تست شود. | 🟡 ابزار تحلیل/QC در صورت نیاز |
| [threejs-skills](https://github.com/CloudAI-X/threejs-skills) | MIT · دانش اسکیل (three.js r186 / R3F / drei / gltf-transform) · ۰٫۲MB · ~۵٫۳k★ | فایل‌های اسکیل برای نوشتن کد درست Three.js/صحنه و انیمیشن سه‌بعدی توسط ایجنت‌ها؛ به‌روز برای نسخه‌های جدید. | اقتباس/استفاده در کنار `three.js` و موشن‌های 3D؛ هدف اصلی Claude Code است و باید با مسیریابی اسکیل ما آداپتور شود. RTL مربوط به متن نیست؛ صحنه‌های سنگین GPU باید مدیریت شود. | 🟡 در صورت نیاز 3D/WebGL |
| [awesome-claude-video-skills](https://github.com/zhuyansen/awesome-claude-video-skills) | CC0-1.0 برای خود فهرست (ریپوهای فهرست‌شده مجوز خودشان را دارند) · Markdown · ۵۲٫۸MB · ~۳٫۹k★ | فهرست امنیت‌سنجی‌شدهٔ ۱۸۰ ریپوی اسکیل/ابزار ویدیو برای Claude Code/Codex به تفکیک نوع. | فقط برای کشف و مرجع؛ کد/اسکریپت قابل نصب ندارد و محتوای هر ریپو باید مستقلاً بررسی و مجوزش رعایت شود. | 🔵 فقط مرجع/کشف |

---

## ۷) دستهٔ ۵ — صدا، گفتار، موسیقی و هوش صوتی (`audio-speech-music`)

| ریپو / مدل | مجوز · پشته · حجم/ستاره | چه می‌دهد / ارزش برای Editor_47 | مسیر ادغام و محدودیت‌ها | پیشنهاد |
|---|---|---|---|---|
| [tinyasr](https://github.com/dkaraush/tinyasr) | GPL-3.0-or-later · Rust (صفر وابستگی) · ~۳٫۱k★ | موتور ASR آفلاین فوق‌سریع تلگرام با مدل‌های INT4 (~۳۴MB، مصرف رم ~۴۶MB)، ۷۵ زبان از جمله **فارسی `fa` (FLEURS WER 5.5% / CER 1.9%)** و دوزبانهٔ `en-fa`، تایم‌استمپ کلمه‌ای، نقطه‌گذاری، Silero VAD، `tinypar`، `tinylid` و Context Biasing. | ✅ **ادغام‌شده به‌صورت پکیج عمومی** در [`packages/tinyasr/`](../../packages/tinyasr/README.md) و **اولویت ۱ سراسری ASR** در [`shared/scripts/asr_transcribe.py`](../../shared/scripts/asr_transcribe.py) (`TinyASR → Active AI Model → Whisper`). بیلد نیتیو `tinyasr-cli` و مدل‌ها فقط در `runtime_local/` ایگنور؛ مجوز GPL-3.0-or-later با فراخوانی subprocess رعایت شده است. خروجی UTF-8 فارسی با نرمال‌سازی نیم‌فاصله/ارقام فارسی تست شده. جزئیات: [tinyasr.md](tinyasr.md) | 🟢 ادغام‌شده (اولویت ۱ ASR) |
| [TelegramMessenger/TinyASR](https://huggingface.co/TelegramMessenger/TinyASR) (مدل HF) | GPL-3.0-or-later · INT4 `.tzf.gz` / float32 · revision `7a22af6ecb` | مخزن رسمی مدل‌های کوانتیزهٔ TinyASR تلگرام شامل `fa.tzf.gz` (~۳۵٫۸MB)، `en-fa.tzf.gz` (~۳۰٫۱MB)، `silero_vad.onnx.gz`، `tinypar.tpar.gz` و `tinylid.bin.gz`. | ✅ **ادغام‌شده همراه با [`packages/tinyasr/`](../../packages/tinyasr/README.md):** دانلود و استخراج خودکار فقط در `packages/tinyasr/runtime_local/models/` (ایگنور در گیت). جزئیات: [tinyasr.md](tinyasr.md) | 🟢 ادغام‌شده (مدل‌های TinyASR) |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp) | MIT · C/C++ (ggml) · ۵۵٫۷MB · ~۵۶٫۲k★ | پیاده‌سازی محلی Whisper: رونویسی گفتار چندزبانه از جمله فارسی، CPU/GPU و آفلاین. | باینری sidecar در اسکریپت‌های زیرنویس/ریلز/پادکست با مدل‌های GGML در پوشهٔ ایگنور (**اولویت ۳ / Fallback نهایی** در `shared/scripts/asr_transcribe.py` پس از TinyASR و مدل هوش مصنوعی فعال)؛ بدون diarization و نیازمند ساخت/دانلود باینری. دقت فارسی و پاکسازی نیم‌فاصله/جهت باید تست شود. | 🟢 کاندید جدی (پشتیبان Tier 3) |
| [openai/whisper](https://github.com/openai/whisper) | MIT · Python/PyTorch · ۱۲٫۵MB · ~۱۱۴٫۹k★ | پیاده‌سازی اصلی Whisper برای ASR و ترجمه؛ مرجع مدل‌ها و کد پژوهشی. | برای تولید، `whisper.cpp` (سبک/آفلاین) یا `whisperX` (تایم‌استمپ کلمه‌ای/دیاریزاسیون) مناسب‌ترند؛ این ریپو به‌عنوان مرجع/پژوهش و مدل‌ها کاربرد دارد. سنگین‌تر و کندتر روی CPU. | 🟡 مرجع/پژوهش |
| [whisperX](https://github.com/m-bain/whisperX) | BSD-2-Clause · Python (faster-whisper + alignment + diarization) · ۴۱MB · ~۲۶٫۹k★ | Whisper سریع‌تر با تایم‌استمپ در سطح کلمه و تشخیص گوینده؛ دقیقاً مناسب زیرنویس SRT و تفکیک گویندگان پادکست. | افزودن به venv اسکریپت‌های زیرنویس/پادکست و تولید SRT/words JSON؛ GPU توصیه می‌شود و بخش diarization ممکن است به مدل/توکن HuggingFace و رعایت شرایط آن نیاز داشته باشد. متن فارسی خروجی نیاز به پاکسازی/تست RTL دارد. | 🟢 کاندید جدی |
| [silero-vad](https://github.com/snakers4/silero-vad) | MIT · Python/PyTorch/ONNX · ۱۲۲٫۴MB · ~۱۰٫۹k★ | تشخیص فعالیت گفتار (VAD) سبک و دقیق؛ پیدا کردن نواحی گفتار و سکوت. | استفاده در پایپ‌لاین حذف سکوت/فیلر، برش خودکار و هم‌ترازی؛ خروجی‌اش R/G/زمان‌بندی است و ASR نیست. مدل کوچک و قابل اجرا روی CPU؛ نسخهٔ ONNX برای سبکی. | 🟢 کاندید جدی |
| [voicestudio](https://github.com/debpalash/voicestudio) | AGPL-3.0 · Python · ۲۳۱٫۹MB · ~۱۲۸٫۹k★ | استودیوی صوتی کاملاً محلی: کلون صدا، طراحی صدا، دوبله ویدیو، دیکته، رونویسی و کتاب صوتی؛ ادعای ۶۴۶ زبان. | قابلیت ارزشمند برای دوبله/روایت؛ اما AGPL-3.0 است (در صورت ارائهٔ سرویس شبکه‌ای یا توزیع تغییر یافته، تعهدات سورس دارد) و ریپو/مدل‌ها سنگین‌اند. کیفیت فارسی باید جدا تست شود؛ بهتر است سرویس/CLI جدا بماند. | 🟡 با احتیاط AGPL |
| [fish-speech](https://github.com/fishaudio/fish-speech) | Fish Audio Community License v1.0 (غیراستاندارد: رایگان پژوهشی/غیرتجاری؛ تجاری محدود زیر آستانهٔ درآمد؛ سرویس میزبانی‌شده نیازمند قرارداد جدا) · Python · ۳۲٫۵MB · ~۳۴٫۲k★ | TTS و کلون صدای بسیار طبیعی (SOTA). | ارزش صوتی بالا ولی مانع اصلی مجوز است؛ برای محصول تجاری/سرویس باید بررسی حقوقی و قرارداد Fish Audio انجام شود. GPU قوی می‌خواهد و فارسی باید تست شود. | 🔴 فعلاً توصیه نمی‌شود (مجوز) |
| [chatterbox](https://github.com/resemble-ai/chatterbox) | MIT (کد؛ طبق README از آگوست ۲۰۲۶ «پژوهش بازنشسته» و بدون نگهداری) · Python · ۱٫۵MB · ~۲۸٫۹k★ | TTS چندزبانه متن‌باز (نسخهٔ Multilingual). | ریپو آرشیو پژوهشی شده و پشتیبانی/آپدیت ندارد؛ برای کار جدید ریسک نگهداشت بالا. اگر استفاده شد فقط به‌عنوان مرجع/آزمایش و با بررسی مجوز وزن‌ها و کیفیت فارسی. | 🔴 فعلاً توصیه نمی‌شود (retired) |
| [audiocraft](https://github.com/facebookresearch/audiocraft) | MIT برای کد؛ وزن‌های مدل شرایط جدا (`LICENSE_weights`) دارند · Python/PyTorch · ۲۴٫۴MB · ~۲۴k★ | EnCodec + MusicGen (تولید موسیقی با متن/ملودی) + AudioGen (افکت صوتی). | برای ساخت موسیقی/افکت پس‌زمینه در اسکریپت GPU (خروجی WAV در ایگنور) جذاب است؛ اما مجوز وزن‌ها (معمولاً غیرتجاری) باید قبل از استفادهٔ تجاری بررسی شود. GPU/VRAM قابل توجه، فارسی/دستور فارسی مسئله‌دار. | 🟡 فقط با بررسی مجوز وزن‌ها و GPU |
| [demucs](https://github.com/facebookresearch/demucs) | MIT (ریپو از ۲۰۲۴ آرشیو شده) · Python/PyTorch · ۷۶٫۷MB · ~۱۰٫۵k★ | جداسازی منبع صوتی به وکال/درامز/باس/سایر؛ حذف موسیقی، استخراج وکال تمیز، کارائوکه و کمک به پاکسازی پادکست. | کاندید کاربردی در پایپ‌لاین صوتی (CLI/کتابخانه روی فایل موقت اپیزود)؛ اما آرشیو شده و وزن‌ها/نگهداری باید بررسی شود. CPU کند است، GPU توصیه می‌شود. | 🟡 کاندید کاربردی با ریسک آرشیو |
| [Tone.js](https://github.com/Tonejs/Tone.js) | MIT · TypeScript/Web Audio · ۲۶٫۶MB · ~۱۵٫۱k★ | فریم‌ورک Web Audio برای موسیقی تعاملی، سینت و افکت در مرورگر. | فقط در بستر وب/مرورگر (برای رندر آفلاین نیاز به مرورگر headless/ضبط دارد)؛ برای پایپ‌لاین Python/FFmpeg مستقیم نیست. RTL ارتباطی ندارد. | 🟡 مکمل تخصصی وب |
| [laion/clap-htsat-unfused](https://huggingface.co/laion/clap-htsat-unfused) (مدل HF) | Apache-2.0 · PyTorch/transformers · sha `8fa0f1c` · ~۹۶۲k دانلود | مدل CLAP (Contrastive Language-Audio Pretraining): بردار embedding برای صوت و متن؛ تطبیق متن با صدا و دسته‌بندی صفر-شات صدا. ارزش = جست‌وجو/برچسب‌گذاری هوشمند کتابخانهٔ افکت و موسیقی، دسته‌بندی/شباهت صحنه‌های صوتی پادکست. | ساخت ایندکس embedding برای آرشیو افکت/موسیقی در پوشهٔ ایگنور با اسکریپت پایتون (transformers یا ONNX) و API جست‌وجو؛ مدل متن‌محور عمدتاً انگلیسی آموزش دیده (پرسش فارسی باید ترجمه/تست شود)، سنگین‌تر در CPU، نیاز به GPU برای سرعت. حقوق استفاده از آرشیو صوتی باید رعایت شود. | 🟢 کاندید جذاب (قابلیت متمایز) |

---

## ۸) دستهٔ ۶ — ابزارها و زیرساخت ویدیو و مدیا (`video-media-tools`)

| ریپو | مجوز · پشته · حجم/ستاره | چه می‌دهد / ارزش برای Editor_47 | مسیر ادغام و محدودیت‌ها | پیشنهاد |
|---|---|---|---|---|
| [FFmpeg](https://github.com/FFmpeg/FFmpeg) | LGPL/GPL بسته به بیلد (API: NOASSERTION) · C · ۵۱۲٫۹MB · ~۶۹٫۶k★ | هستهٔ پردازش صدا/ویدیو (کدک، فیلتر، overlay، ترنسکد، مکس) که از قبل در پایپ‌لاین ما استفاده می‌شود. | فقط رصد نسخه/انتشار و ارتقای امن؛ توزیع باینری تابع مجوز بیلد (GPL در صورت فعال بودن کدک‌های GPL) است. فیلترهای متنی فارسی به libfribidi/harfbuzz و فونت فارسی نیاز دارند و باید تست شوند. | 🔵 زیرساخت موجود (رصد) |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Unlicense · Python · ۶۴٫۲MB · ~۲۱۶k★ | دانلودر خط فرمان ویدیو/صدا از هزاران سایت. | ✅ **ادغام‌شده به‌صورت پکیج عمومی** در [`packages/yt-dlp/`](../../packages/yt-dlp/README.md) (نسخهٔ پین‌شدهٔ `2026.12.12`، نصب محلی در `runtime_local` ایگنور، اجرا با `python shared/scripts/pkg.py run yt-dlp -- <args>`). ابزار کمکی ingestion برای محتوای مجاز/کاربر در پوشهٔ ایگنور؛ مسئولیت کپی‌رایت و قوانین سایت‌ها با کاربر است و نباید در پایپ‌لاین خودکار بدون تأیید اجرا شود. به‌روزرسانی بسیار سریع؛ وابستگی/ریسک اجرای لینک خارجی. RTL ارتباطی ندارد. | 🟡 ابزار کمکی مشروط (اکنون پکیج فعال) |
| [OpenCut](https://github.com/OpenCut-app/OpenCut) | MIT · TypeScript/Web · ۲۷٫۶MB · ~۱۰۰٫۶k★ | ادیتور ویدیوی متن‌باز وب/دسکتاپ (جایگزین CapCut). | پروژه/اپ مستقل و monorepo است و کتابخانهٔ قابل embed نیست؛ ارزش = الگوی UX/تایم‌لاین یا ابزار کنار FilmCraft. رندر/ادغام مستقیم با پایپ‌لاین Remotion ندارد؛ RTL در UI خودش باید تست شود. | 🟡 ابزار مستقل/مرجع UX |
| [lossless-cut](https://github.com/mifi/lossless-cut) | GPL-2.0 · TypeScript/Electron · ۲۷٫۵MB · ~۴۷٫۲k★ | ابزار برش و تریم بدون افت (lossless) صدا/ویدیو روی FFmpeg. | نصب به‌عنوان ابزار خارجی در کنار FilmCraft/پایپ‌لاین؛ کد آن کتابخانه نیست و GPL-2.0 است. Electron و GUI محور؛ RTL در UI خودش. | 🟡 ابزار خارجی/مرجع |
| [rembg](https://github.com/danielgatis/rembg) | MIT برای کد؛ مجوز وزن‌های هر مدل جداست · Python · ۸۸MB · ~۲۶٫۲k★ | حذف پس‌زمینهٔ تصویر با CLI، کتابخانه پایتون، سرور HTTP و Docker. | نصب در venv/سرویس محلی و استفاده در اسکریپت‌های کاور/تامبنیل/پرتره با خروجی در `scratch/`؛ مجوز مدل‌ها (u2net و…) قبل از توزیع تجاری بررسی شود. کیفیت روی مو/لبه متغیر؛ RTL ارتباطی ندارد. | 🟢 ابزار کاربردی سبک |
| [auto-editor](https://github.com/WyattBlue/auto-editor) | Unlicense · Nim (باینری/CLI) · ۱۱۹٫۳MB · ~۶٫۵k★ | حذف خودکار سکوت/بخش‌های مرده و برش بر اساس حرکت؛ خروجی برای Premiere/Resolve. | ابزار CLI مستقل برای پیش‌برش پادکست/ویدیو؛ باینری آماده/ساخت Nim و سازگاری ویندوز باید بررسی شود. خروجی آن با سیاست خروجی/زیرنویس ما یکپارچه نیاز به اسکریپت wrapper دارد. RTL ارتباطی ندارد. | 🟢 ابزار CLI ارزشمند |
| [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) | BSD-3-Clause · Python/OpenCV · ۲۰۸MB · ~۵٫۸k★ | تشخیص کات/تغییر صحنه در ویدیو (CLI و کتابخانه). | استفاده در پایپ‌لاین برای تقسیم ویدیو، انتخاب ب‌رول و تحلیل مرجع؛ نیاز به OpenCV و پردازش فریم‌ها. RTL ارتباطی ندارد. | 🟡 ابزار تحلیل/برش |
| [editly](https://github.com/mifi/editly) | MIT · TypeScript/Node + FFmpeg · ۰٫۷MB · ~۵٫۷k★ | ادیت ویدیوی declarative با فایل JSON/CLI و ترنزیشن/متن/صدا. | نمونهٔ ایده برای spec-editing سبک؛ آخرین push حدود ۲۰۲۵-۰۵ (توسعه کم) و جایگاهش مشابه Remotion/FFmpeg ماست. متن فارسی باید تست شود. | 🟡 مرجع/جایگزین سبک |
| [OpenTimelineIO](https://github.com/AcademySoftwareFoundation/OpenTimelineIO) | Apache-2.0 · C++/Python API + فرمت OTIO · ۲۴٫۹MB · ~۲٫۲k★ | API و فرمت تبادل تایم‌لاین تدوین بین NLEها (Premiere، Resolve، Avid و…). | ارزش راهبردی برای آیندهٔ FilmCraft/ادیتور ما: ورود/خروج تایم‌لاین و همکاری با Resolve/OpenCut؛ engine رندر نیست. C++/Python، نیاز به adapter در کد ما؛ RTL در متادیتای متن باید تست شود. | 🟢 راهبردی برای تدوین/تبادل |
| [davinci-resolve-mcp](https://github.com/samuelgursky/davinci-resolve-mcp) | MIT · Python/MCP · ۶۷٫۵MB · ~۴٫۸k★ | سرور MCP برای کنترل DaVinci Resolve Studio با ایجنت‌ها. | طبق سیاست MCP، فقط با درخواست صریح کاربر فعال شود؛ نیازمند نصب DaVinci Resolve Studio (محلی) و پایداری وابسته به نسخهٔ Resolve است. ادغام کد ندارد؛ RTL در Resolve مدیریت می‌شود. | 🟡 مشروط (MCP و Resolve Studio) |

---

## ۹) دستهٔ ۷ — سه‌بعدی و تولید مولد (`three-d-generative`)

| ریپو | مجوز · پشته · حجم/ستاره | چه می‌دهد / ارزش برای Editor_47 | مسیر ادغام و محدودیت‌ها | پیشنهاد |
|---|---|---|---|---|
| [sculta](https://github.com/wrong-nebula/sculta) | GPL-3.0 · Rust · ۳۰٫۴MB · ~۲۹٫۸k★ | موتور مدل‌سازی سه‌بعدی headless خالص Rust (~۱٫۷MB native/~۰٫۸MB WASM): زبان pipe، B-rep، خروجی GLB/STEP/3MF/STL/OBJ/BLEND، پیش‌نمایش ۴ویو PNG و بلوپرینت SVG؛ CLI/WASM/MCP. | برای تولید پراپ/قطعات سه‌بعدی و پیش‌نمایش بدون GPU عالی است و با اکوسیستم Rust ما هم‌خانواده است؛ اما GPL-3.0 است (لینک به کد داخلی copyleft ایجاد می‌کند؛ CLI/سرویس جدا امن‌تر است). فقط مدل‌سازی polyhedral/CAD است نه انیمیشن سینمایی. RTL متنی ندارد. | 🟢 با هشدار مجوز GPL |
| [blender-skills](https://github.com/EL4CTEO/blender-skills) | MIT · Python (bpy) + Node CLI · ۲۴٫۵MB · ~۶٫۵k★ | ۲۸ اسکیل حرفه‌ای Blender 5.2/5.3 + ابزارهای headless (ادعای README: ۴۵) + CLI `@el4cteo/blender-skills` v2.1.1؛ مدل‌سازی، UV، PBR، بیک، ریگ، انیمیشن، خروجی و QA. | نیازمند نصب Blender 5.2/5.3 و Node ≥18 است؛ استفاده در تولید دارایی/صحنه/کاور از طریق CLI یا اقتباس آداپتور اسکیل بومی (کپی خام اسکیل ممنوع). متن فارسی در Blender باید با فونت/شکل‌دهی تست شود. | 🟢 اگر مسیر سه‌بعدی هدف است |
| [mcp-for-blender](https://github.com/ahujasid/mcp-for-blender) | GPL-3.0 (بخش‌هایی MIT نیز دارد) · Python + Blender addon/MCP · ۵٫۴MB · ~۳۹٫۵k★ | پلاگین Blender + سرور MCP برای مدل‌سازی/صحنه‌سازی با LLM (سابقاً blender-mcp). | فقط با درخواست صریح کاربر و فعال‌سازی MCP-on-demand مجاز است؛ نیاز به Blender باز و ایجنت MCP دارد و GPL است. برای خط تولید خودکار ما پیش‌فرض نیست. RTL ارتباطی ندارد. | 🟡 مشروط (MCP صریح) |
| [ComfyUI](https://github.com/Comfy-Org/ComfyUI) | GPL-3.0 · Python + node graph · ۱۰۸٫۵MB · ~۱۵۱٫۶k★ | GUI/API/بک‌اند گراف‌محور مدل‌های diffusion برای تولید تصویر/ویدیوی مولد. | سرویس جداگانه با GPU و دانلود مدل‌های سنگین؛ خروجی از طریق HTTP API در پوشهٔ اپیزود/scratch. GPL-3.0 (کپی/لینک مستقیم کد در بستهٔ ما احتیاط دارد)، پیچیدگی/نسخه‌های متغیر و مسئولیت محتوا/مجوز مدل‌ها. RTL متن در تصویر تولیدی قابل اتکا نیست. | 🟡 فقط در صورت نیاز تولید مولد |
| [MotionClone](https://github.com/LPengYang/MotionClone) | مجوز اعلام‌نشده (API: null) · Python/PyTorch/تحقیقاتی · ۵۹٫۲MB · ~۷۵۵★ | پیاده‌سازی تحقیقاتی ICLR 2025 برای انتقال حرکت ویدیوی مرجع به ویدیوی تولیدشده بدون آموزش مجدد. | صرفاً پژوهشی/آخرین push ۲۰۲۵-۰۶؛ بدون مجوز روشن نمی‌توان کد را وارد مخزن/محصول کرد؛ نیاز به GPU و مدل‌های diffusion. فقط جهت مطالعه در آیندهٔ قابلیت control motion. | 🔴 فعلاً مرجع/بدون مجوز |

---

## ۱۰) دستهٔ ۸ — اتصالات سرویس‌های بیرونی (`service-connections`)

این دسته در بخش مجزای [`connections/`](../../connections/README.md) نگهداری می‌شود (نه `packages/` و نه دسته‌های موتور/ویدیو/صدا) تا اتصال به حساب‌ها/سرویس‌های بیرونی و رازهایشان با ابزارهای عمومی تولید محتوا قاطی نشود. رازها/توکن‌ها فقط در پوشه‌های ایگنور `channels_local/` (کانال‌های ثبت‌شده) یا `connections_local/` (پروفایل‌های اتصال) می‌مانند.

| ورودی | مجوز · پشته · حجم/ستاره | چه می‌دهد / ارزش برای Editor_47 | مسیر ادغام و محدودیت‌ها | پیشنهاد |
|---|---|---|---|---|
| [youtubeuploader](https://github.com/porjo/youtubeuploader) | Apache-2.0 · Go (تک‌باینری) · ۰٫۴MB · ~۹۰۲★ | آپلود اسکریپت‌شدهٔ ویدیو در یوتیوب با YouTube Data API v3: آپلود Resumable، متادیتای JSON کامل (عنوان/توضیح/تگ/زمان‌بندی `publishAt`/پلی‌لیست/بومی‌سازی)، کاور، زیرنویس و OAuth. | ✅ **ادغام‌شده به‌صورت اتصال سرویس** در [`connections/youtube/`](../../connections/youtube/README.md) با باینری رسمی پین‌شدهٔ `v1.26.0` (بررسی SHA-256، نصب محلی در `runtime_local` ایگنور) و wrapper چندکاناله/متادیتای JSON؛ اجرا با `python shared/scripts/pkg.py install youtube` و سپس `run youtube upload <video>` (مستعار `youtube-upload` هم کار می‌کند). نگاشت کانال/پروژه در `shared/channels/registry.json`؛ سیاست `private_only` فقط `private` بدون `publishAt` را می‌پذیرد و `channelId` خروجی را تأیید می‌کند. نیازمند Google Cloud/OAuth و `client_secrets.json` (فقط در `channels_local/youtube/<channel-id>/` ایگنور)؛ سهمیهٔ روزانهٔ API و قوانین یوتیوب باید رعایت شود. فارسی: متادیتا از JSON با UTF-8 می‌رود و با آپلود آزمایشی خصوصی تأیید شد. جزئیات: [youtubeuploader.md](youtubeuploader.md) | 🟡 اتصال فعال (آپلود private) |
| [telethon](https://codeberg.org/Lonami/Telethon) | MIT · Python خالص · نسخهٔ PyPI `1.46.0` · مخزن اصلی منتقل‌شده به کدبرگ | کلاینت MTProto تلگرام برای **حساب کاربری** و ربات: ورود با کد/رمز دومرحله‌ای، نشست SQLite، حساب/گفتگوها/ارسال پیام. ارزش = اتصال رسمی Editor_47 به تلگرام برای اعلان/هماهنگی/ارسال گزارش با هویت حساب کاربر. | ✅ **ادغام‌شده به‌صورت اتصال سرویس** در [`connections/telegram/`](../../connections/telegram/README.md): پین `Telethon==1.46.0` در `runtime_local` با `pip --target`، CLI امن `setup/login/status/me/dialogs/send` و `--selftest` آفلاین. فقط حساب کاربری (نه ربات) طبق تصمیم کاربر؛ `api_id`/`api_hash`/`session` فقط در `connections_local/telegram/<profile>/` ایگنور. نیازمند ورود تعاملی؛ محدودیت `FloodWait` و قوانین تلگرام؛ بدون proxy داخلی. فارسی: Unicode ارسال می‌شود و نمایش سمت اپ تلگرام است؛ ارسال واقعی فارسی پس از ورود باید تست شود. جزئیات: [telethon.md](telethon.md) | 🟢 اتصال فعال (نیازمند ورود کاربر) |

---

## ۱۱) نکات کلیدی مجوز، انطباق و دروازهٔ فارسی/RTL

1. **GPL/AGPL (احتیاط در ادغام):** `voicestudio` (AGPL-3.0)، `sculta` / `mcp-for-blender` / `ComfyUI` (GPL-3.0)، `lossless-cut` (GPL-2.0). برای این‌ها «ابزار/CLI/سرویس جدا» کم‌ریسک‌تر از لینک‌شدن کد به برنامهٔ داخلی است؛ در صورت توزیع، مسئولیت‌های مجوز را بررسی کنید.
2. **مجوز غیراستاندارد یا اعلام‌نشده:** `fish-speech` (Fish Audio Community License با محدودیت تجاری/میزبانی)، `remotion-dev/skills` و `MotionClone` (بدون فایل مجوز)، `chatterbox` (بازنشسته)، `remotion` (Remotion License؛ آستانهٔ ۳ کارمند). `herk-edit-kit` فایل LICENSE با MIT دارد (API قبلاً NOASSERTION داده بود).
3. **مجوز وزن‌های مدل:** `audiocraft` (`LICENSE_weights`)، `rembg`، `voicestudio`، `demucs`، `chatterbox`، `fish-speech` ممکن است شرایط جدا از کد داشته باشند؛ پیش از استفادهٔ تجاری/توزیع بررسی شود. مدل `CLAP` با مجوز Apache-2.0 ثبت شده است.
4. **سرویس‌های ابری/پولی و کلید API:** `take-one`، بخشی از `OpenMotion`/`hyperframes` و مدل‌های مولد به سرویس/کلید/هزینه وابسته‌اند؛ استفاده در مسیر خودکار فقط با تصمیم و کنترل هزینه. `youtubeuploader` به OAuth و پروژهٔ Google Cloud نیاز دارد (بدون سرویس پولی، اما با سهمیهٔ روزانهٔ YouTube Data API و الزامات Terms)؛ `client_secrets.json` و توکن فقط در `channels_local/` ایگنور نگه داشته شوند. `telethon` به `api_id`/`api_hash` از `my.telegram.org` و ورود با کد نیاز دارد و فایل session آن معادل ورود به حساب است؛ هر دو فقط در `connections_local/` ایگنور نگه داشته شوند و استفادهٔ خودکار از حساب کاربری باید با رعایت قوانین تلگرام/ضد اسپم باشد.
5. **سیاست MCP-on-demand:** `mcp-for-blender`، `davinci-resolve-mcp`، بخش MCP `ffmpeg-skill` و MCPهای `OpenMotion`/`opus-motion-library` فقط با درخواست صریح کاربر فعال شوند؛ پیش‌فرض همه غیرفعال است.
6. **دروازهٔ فارسی/RTL:** هیچ‌کدام از این ریپوها به‌جز `reel-factory` (که خودش فارسی/RTL را هدف گرفته) پشتیبانی فارسی مستند ندارند. هر افکت/زیرنویس/فونت/قالب متنی فارسی پیش از استفاده باید با رندر واقعی (چسبان‌شدن حروف، نیم‌فاصله، اعداد فارسی، جهت راست‌به‌چپ) تست شود. افکت‌های غیرمتنی/صوتی این ریسک را ندارند.
7. **حجم/کلون:** هیچ‌کدام از این ریپوها نباید داخل `assets/` یا مسیرهای گیت‌ردیابی‌شده کلون/کپی شوند؛ کلون محلی و مدل‌ها فقط در پوشهٔ ایگنور `*_local/` (مثل `docs/upstream-libraries/<id>_local/`) و خروجی‌ها در `episodes/<episode>/scratch/`.

---

## ۱۲) رصد آپدیت همهٔ ۵۲ ورودی

همهٔ ورودی‌های این کاتالوگ در [`upstreams.json`](upstreams.json) ثبت شده‌اند (دسته، مجوز، آدرس، نسخه/کالکشن‌ها و baseline). ابزار رصد: [`shared/scripts/upstream_check.py`](../../shared/scripts/upstream_check.py).

```powershell
# فهرست دسته‌بندی‌شده و baseline همه
python shared/scripts/upstream_check.py --list

# بررسی آپدیت همه (فقط ریپوهای تغییرکرده درخت/فایل را می‌خوانند)
python shared/scripts/upstream_check.py

# فقط یک ریپو یا یک دسته‌بندی
python shared/scripts/upstream_check.py --repo opus-motion-library
python shared/scripts/upstream_check.py --json --strict

# آزمون آفلاین خود ابزار
python shared/scripts/upstream_check.py --selftest
```

- برای ریپوهای بزرگ/مرجع، `track_tree` خاموش است و فقط commit/نسخه/آخرین Release رصد می‌شود (سریع و بدون دریافت درخت حجیم). برای کاندیدهای ادغام و پکیج‌های فعال (`rudywizz-motion`، `opus-motion-library`، `openmotion`، `reel-factory`، `popost`، `youtubeuploader`، `sculta`، `blender-skills`) درخت/کالکشن‌ها/فایل‌های حساس هم رصد می‌شوند.
- مدل HuggingFace (`clap-htsat-unfused`) با `provider: "huggingface"` و مقایسهٔ `sha` نسخه رصد می‌شود.
- `telethon` با `provider: "codeberg"` و `pypi_package: "Telethon"` رصد می‌شود: commit/شاخهٔ `v1` و فایل `telethon/version.py` از Codeberg API و نسخهٔ منتشرشده از PyPI JSON (چون Codeberg Releases ندارد) مقایسه می‌شوند؛ `track_tree: false` است.
- **پس از دیدن `UPDATED`:** ابتدا commitها/فایل‌های تغییرکرده را در `https://github.com/<slug>/compare/<old>...<new>` ببینید، جدول‌های همین کاتالوگ/سند تفصیلی را به‌روز کنید و سپس baseline را بپذیرید:
  `python shared/scripts/upstream_check.py --update-baseline [--repo <id>]`.
- اگر سقف نرخ GitHub خورد، در همان ترمینال `$env:GITHUB_TOKEN` یا `$env:GH_TOKEN` را تنظیم کنید (برای ریپوهای عمومی هیچ scopeی لازم نیست).

---

## ۱۳) فایل‌های مرتبط

| فایل | نقش |
|---|---|
| [`catalog.md`](catalog.md) | همین کاتالوگ دسته‌بندی‌شدهٔ ۵۲ ورودی |
| [`README.md`](README.md) | قانون دائمی ثبت/رصد، خلاصهٔ دسته‌ها و دستورهای رصد |
| [`upstreams.json`](upstreams.json) | رجیستری ماشین‌خوان و baseline (توسط `--update-baseline` به‌روز می‌شود) |
| [`rudywizz-motion.md`](rudywizz-motion.md) | بازبینی تفصیلی ریپوی Rudywizz/rudywizz-motion |
| [`openmotion.md`](openmotion.md) | بازبینی تفصیلی ریپوی nexu-io/openmotion |
| [`opus-motion-library.md`](opus-motion-library.md) | بازبینی تفصیلی ریپوی GovinduSasanka/opus-motion-library |
| [`youtubeuploader.md`](youtubeuploader.md) | بازبینی تفصیلی ریپوی porjo/youtubeuploader (اتصال `connections/youtube`) |
| [`telethon.md`](telethon.md) | بازبینی تفصیلی کتابخانهٔ Lonami/Telethon (اتصال `connections/telegram`) |
