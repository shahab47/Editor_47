# بازبینی ریپوی `porjo/youtubeuploader`

> **اسنپ‌شات:** 2026-12-19 · **وضعیت ادغام:** ✅ `integrated` در [`connections/youtube/`](../../connections/youtube/README.md) · **دسته:** `service-connections`
>
> **مخزن:** [github.com/porjo/youtubeuploader](https://github.com/porjo/youtubeuploader) · **مجوز:** Apache-2.0 · **زبان:** Go · **شاخهٔ پیش‌فرض:** `master`
> **آخرین Release در زمان بررسی:** `v1.26.0` (منتشرشده 2026-12-15) · **Commit مبنا:** `c111535d5a` (2026-12-15) · ~۹۰۲★ · ~۱۱۶ Fork · حجم سورس ~۴۳۶KB

## ۱) این ریپو چیست؟

`youtubeuploader` یک ابزار خط فرمان تک‌فایلی (Go، بدون نیاز به سرور یا دیتابیس) برای **آپلود اسکریپت‌شدهٔ ویدیو روی یوتیوب از طریق YouTube Data API v3** است. تمرکز آن دقیقاً روی «ویدیوی خروجی را با عنوان/توضیح/کاور/زیرنویس/پلی‌لیست/زمان انتشار بفرست» است، نه مدیریت کامل کانال یا تقویم چندشبکه‌ای.

### قابلیت‌های تأییدشده (از README و سورس)

- آپلود **Resumable** فایل محلی، URL یا stdin (`-filename`).
- متادیتای کامل از طریق `-metaJSON` (کلیدهای `title`، `description`، `tags`، `privacyStatus`، `madeForKids`، `embeddable`، `license`، `publicStatsViewable`، `publishAt`، `categoryId`، `recordingDate`، `playlistIds`، `playlistTitles`، `language`، `localizations`، `containsSyntheticMedia`، `hasPaidProductPlacement`).
- **زمان‌بندی انتشار** با `publishAt` (`yyyy-mm-dd` یا ISO 8601 با آفست) در کنار `privacyStatus: private`.
- **کاور** (`-thumbnail`)، **زیرنویس** (`-caption`)، افزودن به **پلی‌لیست** (`-playlistID` یا `playlistIds`)، و خروجی متادیتای آپلودشده (`-metaJSONout`).
- کنترل سرعت (`-ratelimit`) و محدودکردن پنجرهٔ آپلود (`-limitBetween`)، اندازهٔ chunk، اطلاع‌رسانی به مشترکان (`-notify`)، پورت OAuth (`-oAuthPort`).
- OAuth2 با کش توکن (`-cache`، پیش‌فرض `request.token`) و فایل client secrets (`-secrets`، پیش‌فرض `client_secrets.json`).
- باینری‌های آمادهٔ رسمی برای Windows x64 (zip)، Linux amd64/arm64/armv6/armv7، macOS amd64/arm64 و BSD؛ فایل `checksums.txt` همراه Release.

## ۲) محدودیت‌ها و ریسک‌ها

- **OAuth و Google Cloud:** بدون پروژهٔ Google Cloud، فعال‌سازی YouTube Data API v3، OAuth consent screen و `client_secrets.json` کار نمی‌کند. طبق README بالادستی، OAuth client از نوع **Web application** با Redirect URI `http://localhost:8080/oauth2callback` ساخته می‌شود و در اولین اجرا مرورگر باز می‌شود.
- **محرمانگی:** `client_secrets.json` و `request.token` اطلاعات حساس‌اند. پیش‌فرض خود ابزار آن‌ها را در پوشهٔ جاری می‌سازد/می‌خواند؛ در اتصال ما اعتبارنامهٔ هر کانال فقط در `channels_local/<platform>/<channel-id>/` (ایگنور با `**/*_local/`) نگه داشته می‌شود و `shared/channels/registry.json` فقط متادیتای عمومی کانال/نگاشت پروژه را دارد تا رازها هرگز وارد گیت نشوند.
- **سهمیهٔ Google:** مستندات فعلی گوگل (دسامبر ۲۰۲۶) پیش‌فرض هر پروژه را **۱۰۰ فراخوان `videos.insert` در روز**، ۱۰۰ `search.list` و ۱۰٬۰۰۰ واحد برای سایر متدها اعلام می‌کند. یادداشت قدیمی README بالادستی («~۶ ویدیو در ۲۴ ساعت») به سهمیهٔ قدیمی اشاره دارد؛ سهمیهٔ واقعی در Google Cloud Console → Quotas دیده می‌شود. برای افزایش سهمیه باید Audit گوگل طی شود.
- **سیاست private برای پروژه‌های unverified:** README بالادستی هشدار قدیمی محدودشدن آپلودهای پروژه‌های تأییدنشده به private را دارد؛ صفحهٔ فعلی Google (Quota and Compliance Audits) می‌گوید این محدودیت دیگر اعمال نمی‌شود. با این حال پیش‌فرض اتصال `private` است و کاربر باید قبل از انتشار عمومی، سیاست فعلی را بررسی کند.
- **حالت Testing اپ OAuth:** ممکن است توکن پس از مدتی منقضی شود و نیاز به ورود مجدد باشد.
- **محدوده:** در هر اجرا یک ویدیو آپلود می‌شود؛ خود ابزار داشبورد، تقویم بصری، مدیریت چندکاناله/چندشبکه‌ای، تحلیل آمار یا صف‌بندی پیشرفته ندارد. wrapper ما مدیریت چند کانال را در سطح نگاشت کانال/پروژه، جداسازی اعتبارنامه‌ها، سیاست حریم خصوصی و تأیید `channelId` اضافه کرده است؛ برای داشبورد/زمان‌بندی چندپلتفرمی باید ابزار جداگانه‌ای ارزیابی و ثبت شود.
- **ویندوز و متن فارسی:** آپلود متن را رندر نمی‌کند، اما اگر عنوان/توضیح فارسی را به‌عنوان آرگومان کنسول بدهید ممکن است درگیر کدگذاری کنسول شوید. به همین دلیل wrapper اتصال متادیتا را از فایل JSON با UTF-8 می‌خواند و به‌صورت `-metaJSON` می‌دهد؛ نام‌های طولانی فارسی در خط فرمان لازم نیست.
- **درگاه فارسی/RTL:** رندر متن/زیرنویس/کاور وظیفهٔ این ابزار نیست و در پایپ‌لاین ما (FFmpeg/Remotion) انجام می‌شود. خود عنوان/توضیح/زیرنویس فارسی باید یک‌بار با آپلود آزمایشی (private) روی کانال تست شود تا نمایش صحیح آن تأیید شود.
- **مجوز:** Apache-2.0؛ کد/باینری در مخزن ما کپی نمی‌شود. نصب‌کننده فقط باینری رسمی Release را با SHA-256 پین‌شده در `runtime_local` دانلود می‌کند. اگر روزی باینری/کد توزیع شود، متن مجوز Apache-2.0 و اطلاع‌رسانی‌ها باید رعایت شود.

## ۳) مسیر ادغام انتخاب‌شده (پیاده‌سازی‌شده)

اتصال سرویس بیرونی [`connections/youtube/`](../../connections/youtube/README.md) (در بخش مجزای [`connections/`](../../connections/README.md) تا با پکیج‌های عمومی قاطی نشود):

- `runtime.type = "github-release-binary"` در `shared/scripts/pkg.py`: انتخاب دارایی بر اساس سیستم‌عامل/معماری، دانلود از Release رسمی `v1.26.0`، بررسی **SHA-256 پین‌شده**، و استخراج امن تنها همان فایل اجرایی (بدون `extractall`) در `runtime_local/`.
- wrapper پایتون `run.py`:
  - زیرفرمان `upload <video>`: کشف خودکار `<stem>.upload.json` یا `upload.json`، اعتبارسنجی کلیدها/تایپ‌ها/زمان‌بندی، حل مسیر نسبی کاور/زیرنویس/سکرت نسبت به پوشهٔ متادیتا، ساخت موقت `metaJSON` و فراخوانی باینری.
  - معماری چندکاناله: رجیستری عمومی `shared/channels/registry.json` + ابزار `shared/scripts/channels.py`؛ تشخیص کانال با `--channel` یا طولانی‌ترین پیشوند مسیر پروژه (خطای صریح در ابهام چندکاناله)، اعتبارنامهٔ جدا در `channels_local/<platform>/<channel-id>/`، سیاست `private_only` (فقط `private` بدون `publishAt`) یا `private_default`، و تأیید `channelId` خروجی یوتیوب با `youtubeChannelId` رجیستری.
  - پیش‌فرض امن `privacyStatus = private`، اجبار `private` هنگام وجود `publishAt` (در کانال‌های غیر `private_only`)، ممنوعیت فلگ‌های رزرو در آرگومان‌های اضافی، و `--dry-run` برای بررسی بدون تماس با یوتیوب.
  - حالت خام (pass-through) برای همهٔ فلگ‌های بالادستی؛ `--channel` را می‌پذیرد، اعتبارنامهٔ کانال را تزریق می‌کند و در کانال‌های `private_only` بدون `-metaJSON` معتبر آپلود را رد می‌کند.
  - `--selftest` آفلاین (۲۲ بررسی wrapper + ۱۲ بررسی رجیستری کانال‌ها).
- `package.json` شامل `kind: "connection"`، `upstreamId: "youtubeuploader"`، `whenToUse` فارسی/انگلیسی، `tasks` و SHA-256 دارایی‌ها برای Windows/Linux/macOS. نام manifest `@editor47/youtube-upload` است، پس مسیر قدیمی/مستعار `youtube-upload` هم در `pkg.py` کار می‌کند و نام کوتاه پوشه `youtube` است.

### نمونهٔ استفاده در پایپ‌لاین

```powershell
python shared/scripts/pkg.py install youtube
python shared/scripts/pkg.py run youtube upload "sepanj/video/episodes/<episode>/output.mp4" --dry-run
python shared/scripts/pkg.py run youtube upload "sepanj/video/episodes/<episode>/output.mp4"
```

فعلاً هیچ اسکریپت رندر (سپنج تصویری/ریلز) به‌صورت خودکار آپلود را صدا نمی‌زند؛ این تصمیم باید آگاهانه و با تأیید کاربر باشد. گام بعدی احتمالی: یک مرحلهٔ اختیاری در انتهای اسکریپت‌های رندر با فلگ صریح (مثلاً `--upload-youtube`) و خواندن متادیتای همان اپیزود.

### جایگزین‌ها (فقط جهت تصمیم‌گیری؛ ثبت/نصب نشده‌اند)

- ابزارهای CLI مشابه: `DraconDev/youtube-video-uploader` (Rust، MIT، جوان)، `aryan877/youtube-uploader` (Python، MIT، جوان).
- پلتفرم‌های مدیریت/زمان‌بندی چندشبکه‌ای (مثل Postiz) زیرساخت سنگین‌تر (Docker/سرور) و مجوز AGPL دارند و برای نیاز فعلی «یک ویدیو → آپلود در کانال» ضروری نیستند؛ در صورت نیاز آینده باید جداگانه بررسی و طبق قانون ثبت شوند.

## ۴) چه چیزی را رصد می‌کنیم؟

در `docs/upstream-libraries/upstreams.json` ثبت شده است:

- `track_tree: true`، `watch_release: true` (بدون `collections`؛ ریپو کالکشن اسکیل/موشن ندارد).
- فایل‌های حساس رصدشده: `LICENSE`، `README.md`، `.goreleaser.yaml`، `go.mod`، `run.go`، `oauth.go`، `files.go`، `cmd/youtubeuploader/main.go`.
- Baseline: commit `c111535d5a`، آخرین Release `v1.26.0`؛ نسخهٔ Release با `watch_release` رصد می‌شود (نسخه در `main.go` هنگام build با ldflags ست می‌شود، پس `version_file` ندارد).

```powershell
python shared/scripts/upstream_check.py --repo youtubeuploader
# پس از بررسی تغییرات:
python shared/scripts/upstream_check.py --update-baseline --repo youtubeuploader
```

### رویهٔ به‌روزرسانی در صورت `UPDATED`

1. تفاوت commitها/فایل‌ها و Release جدید را بررسی کنید (`compare` گیت‌هاب).
2. در صورت تغییر دارایی‌های Release یا نسخه، SHA-256های جدید `checksums.txt` را در `connections/youtube/package.json` به‌روز و README/سند را همگام کنید.
3. `pkg.py install youtube` و selftestها را اجرا کنید.
4. baseline را با `--update-baseline --repo youtubeuploader` بپذیرید.

## ۵) وضعیت تست در این مخزن (2026-12-19)

| بررسی | نتیجه |
|---|---|
| `python shared/scripts/pkg.py --selftest` | ✅ ۲۱ بررسی (شامل بخش `connections/`، استخراج امن آرشیو، سقف حجم و رد مسیر خارج از `_local`) |
| `python shared/scripts/pkg.py run youtube --selftest` | ✅ ۲۲ بررسی آفلاین wrapper (شامل تشخیص کانال، سیاست `private_only`، تأیید `channelId` و حالت خام) |
| `python shared/scripts/channels.py --selftest` | ✅ ۱۲ بررسی رجیستری کانال‌ها و مسیر اعتبارنامه‌های هر کانال |
| `python shared/scripts/pkg.py install youtube` | ✅ نصب باینری `v1.26.0` در `connections/youtube/runtime_local/` با تطابق SHA-256 |
| `python shared/scripts/pkg.py run youtube -version` | ✅ `Youtubeuploader version: 1.26.0` |
| `--dry-run` روی متادیتای فارسی نمونه | ✅ (بدون تماس با یوتیوب) |
| آپلود واقعی/OAuth (تست) | ✅ آپلود آزمایشی private با شناسهٔ `iAtXe2vx_Tc` روی کانال `bistoori podcast` (`UCKIk_UQPNQRREkhPaLzfRCQ`)؛ توکن/رازها در مسیر ایگنور |
| آپلود واقعی/OAuth (سپنج ۶) | ❌ ناموفق در ۸۹٫۰٪ (`969,520k / 1,089,859k`) پس از `1h 16m` با خطای شبکهٔ `wsasend: An existing connection was forcibly closed by the remote host` (exit 1)؛ خروجی/ویدیویی ایجاد نشد و نیازمند اجرای مجدد از ابتدا است (بدون resume) |
| مهاجرت/پاک‌سازی | ✅ توکن تازه به `channels_local/youtube/bistoori/request.token` همگام شد؛ `packages/youtube-upload/` حذف و اتصال فقط در `connections/youtube/` باقی ماند |
