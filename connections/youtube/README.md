# اتصال `youtube` — آپلود ویدیو در یوتیوب (چندکاناله)

اتصال سرویس بیرونی Editor_47 در بخش [`connections/`](../README.md) (و نه `packages/`، تا دسته‌بندی ابزارهای عمومی با اتصال‌ها قاطی نشود) برای آپلود ویدیوی خروجی روی **کانال یوتیوب تعیین‌شده** با ابزار خط فرمان [`youtubeuploader`](https://github.com/porjo/youtubeuploader) (مجوز Apache-2.0، نسخهٔ پین‌شدهٔ `1.26.0`). باینری نسخهٔ رسمی در `runtime_local/` نصب می‌شود (ایگنور، هرگز در گیت) و یک wrapper پایتون، متادیتای JSON کنار ویدیو را اعتبارسنجی، سیاست کانال را اعمال و پس از آپلود `channelId` را بررسی می‌کند.

## معماری کانال‌ها و نگاشت پروژه ← کانال

هر کانال جدا از پروژه تعریف می‌شود و چند پروژه می‌توانند به یک کانال متصل باشند:

```text
shared/channels/registry.json                  # گیت‌شده، فقط اطلاعات عمومی (بدون راز)
shared/scripts/channels.py                     # ابزار list / resolve / check / --selftest
channels_local/<platform>/<channel-id>/        # ایگنور با **/*_local/ (هرگز در گیت)
  ├── client_secrets.json                      # OAuth client مربوط به همان کانال
  └── request.token                            # توکن/کش OAuth همان کانال
```

نمونهٔ `shared/channels/registry.json`:

```json
{
  "version": 1,
  "channels": {
    "bistoori": {
      "name": "bistoori podcast",
      "platform": "youtube",
      "youtubeChannelId": "UCKIk_UQPNQRREkhPaLzfRCQ",
      "language": "fa",
      "privacyPolicy": "private_only"
    }
  },
  "projects": {
    "sepanj": "bistoori",
    "bistoori plus": "bistoori"
  }
}
```

- **تشخیص کانال:** اگر `--channel <id>` داده شود همان استفاده می‌شود. در غیر این صورت کانال از طولانی‌ترین پیشوند مسیر ویدیو/متادیتا در `projects` تشخیص داده می‌شود (مثلاً `sepanj/video` یا `atiye/reels`). اگر رجیستری بیش از یک کانال داشته باشد و پروژه در رجیستری bind نشده باشد، wrapper **حدس نمی‌زند** و با خطای واضح متوقف می‌شود. اگر فقط یک کانال ثبت شده باشد، همان پیش‌فرض است.
- **اعتبارنامهٔ هر کانال جداگانه است:** پیش‌فرض `--secrets` و `--cache` برای هر کانال از `channels_local/<platform>/<channel-id>/` خوانده می‌شود. گزینه/متادیتای `secrets`/`cache` یا متغیرهای محیطی `YOUTUBE_CLIENT_SECRETS`/`YOUTUBE_TOKEN_CACHE` همچنان می‌توانند مسیر را override کنند.
- **سیاست حریم خصوصی (`privacyPolicy`):**
  - `private_only`: فقط `privacyStatus: "private"` مجاز است و وجود `publishAt` (زمان‌بندی انتشار) رد می‌شود. کانال `bistoori` فعلاً همین سیاست را دارد.
  - `private_default`: اگر `privacyStatus` ننویسید `private` می‌شود، اما مقادیر صریح دیگر (طبق قوانین خود یوتیوب) مجاز است.
- **تأیید کانال پس از آپلود:** خروجی متادیتای برگشتی یوتیوب (`-metaJSONout`) بررسی می‌شود و `channelId` آن باید با `youtubeChannelId` همان کانال در رجیستری یکسان باشد؛ در غیر این صورت wrapper با خطا (`exit 1`) هشدار می‌دهد. اگر `metaJSONout` در متادیتا نباشد، wrapper برای همین بررسی یک فایل موقت می‌سازد.
- **ابزار رجیستری:**
  ```powershell
  python shared/scripts/channels.py list
  python shared/scripts/channels.py resolve --project "sepanj/video" --json
  python shared/scripts/channels.py check
  python shared/scripts/channels.py --selftest
  ```

## نصب و بررسی

```powershell
# دانلود باینری رسمی نسخهٔ 1.26.0 در connections/youtube/runtime_local (با بررسی SHA-256)
python shared/scripts/pkg.py install youtube

# باید چاپ کند: Youtubeuploader version: 1.26.0
python shared/scripts/pkg.py run youtube -version

# تست آفلاین منطق wrapper و کانال‌ها (نیازی به باینری/OAuth ندارد)
python shared/scripts/pkg.py run youtube --selftest
python shared/scripts/channels.py --selftest
```

نصب از نوع `github-release-binary` است: دارایی رسمی Release از حساب `porjo/youtubeuploader` دانلود و SHA-256 آن با مقدار پین‌شده در `package.json` مقایسه می‌شود؛ فقط همان یک فایل اجرایی از آرشیو استخراج می‌شود. در صورت نبود باینری، `pkg.py run` پیام راهنمای نصب می‌دهد. سیستم‌عامل‌های پشتیبانی‌شده در manifest: Windows x64، Linux x64/arm64 و macOS x64/arm64.

## راه‌اندازی یک‌بارهٔ OAuth (Google Cloud)

1. در [Google Cloud Console](https://console.cloud.google.com/) یک پروژه بسازید و **YouTube Data API v3** را فعال کنید.
2. در بخش **OAuth consent screen** یک اپ بسازید و در **Audience → Test users** همان حساب گوگلی را که کانال یوتیوب مالک آن است اضافه کنید.
   - وضعیت انتشار (**Publishing status**) باید **Testing** باشد نه Production؛ در غیر این صورت گزینهٔ Test users ممکن است نمایش داده نشود یا گوگل خطای `Access blocked: ... has not completed the Google verification process` بدهد. اگر اپ در حالت Production است، گزینهٔ **Back to testing** را بزنید و سپس حساب خود را در **Test users** اضافه کنید.
   - حساب واردشده در مرورگر باید **دقیقاً همان ایمیل موجود در Test users** باشد. برای اپ‌های شخصی، به‌جای Publish app همان حالت Testing کافی است (توکن ممکن است پس از مدتی منقضی شود و نیاز به ورود دوباره باشد).
3. در **Credentials → Create Credentials → OAuth client ID** نوع **Web application** را انتخاب کنید و در **Authorized redirect URIs** این آدرس را اضافه کنید:
   `http://localhost:8080/oauth2callback`

   > ⚠️ اگر فایل JSON دانلودشده در بالاترین سطح کلید `"installed"` دارد یا `redirect_uris` آن فقط `http://localhost` است، آن کلاینت از نوع **Desktop app** است و با این ابزار کار نمی‌کند (ابزار روی `http://localhost:8080/oauth2callback` منتظر callback می‌ماند). باید یک OAuth client جدید از نوع **Web application** با همان Redirect URI بسازید و فایل JSON آن را جایگزین کنید.
4. فایل JSON دانلودشده را برای **همان کانال** در مسیر اعتبارنامهٔ آن کانال ذخیره کنید؛ مثلاً برای کانال `bistoori`:
   `channels_local/youtube/bistoori/client_secrets.json`
   (پوشهٔ `channels_local/` با الگوی `**/*_local/` در `.gitignore` است؛ **هرگز** `client_secrets.json` یا `request.token` را در مسیر گیت‌ردیابی‌شده قرار ندهید.)
   می‌توانید فایل را جای دیگری بیرون از گیت نگه دارید و با `--secrets`، فیلد `secrets` در متادیتا یا محیط `YOUTUBE_CLIENT_SECRETS` بدهید.
5. در اولین آپلود واقعی روی هر کانال، مرورگر برای ورود و تأیید دسترسی باز می‌شود و توکن در `channels_local/youtube/<channel-id>/request.token` (یا مسیر `--cache`) ذخیره می‌شود. اگر اپ در حالت Testing باشد، ممکن است توکن پس از مدتی منقضی شود و نیاز به ورود دوباره باشد.

> **مهاجرت از نسخهٔ تک‌کاناله:** فایل‌های قبلی `packages/youtube-upload/runtime_local/client_secrets.json` و `request.token` به مسیر کانال `channels_local/youtube/bistoori/` منتقل شده‌اند (توکن تازه هم همگام شد و SHA-256 برابر بود) و پوشهٔ قدیمی `packages/youtube-upload/` کامل حذف شد. `runtime_local/` فقط محل باینری است؛ اگر رجیستری کانال‌ها موجود نباشد (مثلاً استفادهٔ مستقل از اتصال) wrapper به مسیر پیش‌فرض `runtime_local/` برمی‌گردد.

## متادیتای کنار ویدیو (`*.upload.json`)

فایل JSON را با کدگذاری UTF-8 کنار ویدیو یا در `scratch/` بگذارید؛ نام پیش‌فرض جست‌وجو:

1. `<نام-ویدیو>.upload.json` (مثلاً `episode6.mp4` → `episode6.upload.json`)
2. اگر نبود: `upload.json` در همان پوشه
3. یا صریح با `--meta <path>`

نمونه (سازگار با کانال `private_only`):

```json
{
  "title": "سپنج تصویری — قسمت ششم",
  "description": "توضیح ویدیو...\n\n#سپنج",
  "tags": ["سپنج", "پادکست", "یوتیوب"],
  "privacyStatus": "private",
  "categoryId": "22",
  "language": "fa",
  "madeForKids": false,
  "thumbnail": "episode6_cover.jpg",
  "caption": "episode6.srt",
  "metaJSONout": "episode6.youtube.json"
}
```

- **کلیدهای متادیتای YouTube** همان کلیدهای `-metaJSON` ابزار بالادستی هستند: `title` (اجباری)، `description`، `tags`، `privacyStatus`، `madeForKids`، `embeddable`، `license`، `publicStatsViewable`، `publishAt`، `categoryId`، `recordingDate`، `playlistIds`، `playlistTitles`، `language`، `localizations`، `containsSyntheticMedia`، `hasPaidProductPlacement`.
- **کلیدهای اختصاصی wrapper:** `thumbnail` و `caption` (فایل محلی یا URL)، `secrets`، `cache`، `metaJSONout`. `thumbnail`/`caption`/`secrets`/`cache`/`metaJSONout` اگر مسیر نسبی باشند نسبت به **پوشهٔ همان فایل متادیتا** حل می‌شوند.
- **قاعدهٔ کاور سپنج:** کاور همیشه از کامپوزیت همان فایل `.psd` اپیزود ساخته می‌شود؛ `python sepanj/video/scripts/make_cover.py --dir "sepanj/video/Episode <N>" --meta "sepanj/video/Episode <N>/scratch/podcast_ep<N>_full_1080p_1mbps.upload.json"` یک JPEG استاندارد `1280×720` (زیر ۲MB) در `scratch/` می‌سازد و فقط فیلد `thumbnail` را در متادیتا ست می‌کند. عنوان/توضیح/تگ‌ها/سایر فیلدهای استاندارد سپنج (`categoryId: 22`، `language: fa`، `madeForKids: false`، `containsSyntheticMedia: false`، `privacyStatus: private`) بدون تغییر می‌مانند.
- `privacyStatus` اگر ننویسید `private` می‌شود. برای **زمان‌بندی انتشار** (`publishAt`) باید `privacyStatus` برابر `private` باشد (ویدیو تا زمان موعود خصوصی می‌ماند و یوتیوب در زمان مقرر منتشر می‌کند)؛ این قابلیت فقط روی کانال‌هایی که `privacyPolicy` آن‌ها `private_only` نیست مجاز است. قالب زمان: `yyyy-mm-dd` یا `yyyy-mm-ddThh:mm:ss+zz:zz`.
- برای افزودن به پلی‌لیست، شناسهٔ پلی‌لیست‌ها را در `playlistIds` بگذارید.
- کلید ناشناخته یا تایپ اشتباه با خطای واضح رد می‌شود تا اشتباه تایپی مثل `privacy` به‌جای `privacyStatus` بی‌صدا نادیده نماند.

## آپلود

```powershell
# ۱) فقط اعتبارسنجی، تشخیص کانال و نمایش نقشهٔ آپلود (بدون تماس با یوتیوب)
python shared/scripts/pkg.py run youtube upload "sepanj\video\Episode 6\episode.mp4" --meta "sepanj\video\Episode 6\scratch\episode6.upload.json" --dry-run

# ۲) آپلود واقعی (اولین بار روی هر کانال مرورگر OAuth باز می‌شود)
python shared/scripts/pkg.py run youtube upload "sepanj\video\Episode 6\episode.mp4" --meta "sepanj\video\Episode 6\scratch\episode6.upload.json"

# گزینه‌ها:
# --channel bistoori            انتخاب صریح کانال (در غیر این صورت از مسیر/رجیستری تشخیص داده می‌شود)
# --meta "path\upload.json"
# --secrets "path\client_secrets.json" --cache "path\request.token"
# --meta-out "path\episode.youtube.json"
# -- <فلگ‌های اضافی youtubeuploader>  مثل: -- -notify=false -ratelimit 5000 -limitBetween 01:00-06:00
```

مسیرهای نسبی خط فرمان (`<video>`، `--meta`، `--secrets`، `--cache`) نسبت به **پوشهٔ فراخوانی** (محل اجرای دستور) حل می‌شوند، نه پوشهٔ پکیج.

### حالت خام (Pass-through)

هر آرگومانی که با `upload` شروع نشود، مستقیم به باینری بالادستی می‌رود؛ مثلاً:

```powershell
python shared/scripts/pkg.py run youtube -version
python shared/scripts/pkg.py run youtube --channel bistoori -filename "video.mp4" -metaJSON "metadata.json" -thumbnail "cover.jpg" -caption "subs.srt"
```

در حالت خام:
- گزینهٔ wrapper `--channel <id>` (پیش از فلگ‌ها یا در هر جای آرگومان‌ها) کانال را مشخص می‌کند و به باینری بالادستی فرستاده نمی‌شود؛ در غیر این صورت کانال از `-filename` و مسیر پروژه تشخیص داده می‌شود.
- اگر `-secrets` یا `-cache` نداده باشید، wrapper مسیرهای اعتبارنامهٔ همان کانال را تزریق می‌کند. اگر رجیستری موجود نباشد، مسیرهای قدیمی `runtime_local/client_secrets.json` و `runtime_local/request.token` تزریق می‌شوند.
- برای کانال‌های `private_only`، آپلود خام باید `-metaJSON` داشته باشد و متادیتای آن فقط `privacyStatus: "private"` بدون `publishAt` باشد؛ در غیر این صورت آپلود متوقف می‌شود.
- فلگ‌های `-filename`، `-metaJSON`، `-thumbnail`، `-caption`، `-secrets`، `-cache` و `-metaJSONout` در بخش `-- <extra flags>` حالت `upload` رزرو هستند و باید از طریق گزینه‌ها/متادیتا تنظیم شوند.

## نکات مهم، سهمیه و انطباق

- **سهمیهٔ YouTube Data API:** طبق مستندات فعلی گوگل (دسامبر ۲۰۲۶)، هر پروژهٔ Google Cloud به‌صورت پیش‌فرض **۱۰۰ فراخوان `videos.insert` در روز**، ۱۰۰ `search.list` در روز و ۱۰٬۰۰۰ واحد در روز برای سایر متدها دارد (ریست در نیمه‌شب Pacific Time). یادداشت قدیمی README بالادستی دربارهٔ «~۶ ویدیو در ۲۴ ساعت» مربوط به سهمیهٔ قدیمی است؛ سهمیهٔ واقعی پروژهٔ خود را در **Google Cloud Console → Quotas** ببینید. برای سهمیهٔ بیشتر باید فرآیند Audit گوگل طی شود.
- **وضعیت private برای پروژه‌های تأییدنشده:** README بالادستی هنوز هشدار قدیمی «محدودشدن آپلود پروژه‌های تأییدنشده به private» را دارد؛ صفحهٔ فعلی Google (Quota and Compliance Audits) می‌گوید آپلودهای `videos.insert` از پروژه‌های unverified دیگر به private محدود نیستند. با این حال پیش‌فرض امن این پکیج `private` است و کانال `bistoori` با `privacyPolicy: "private_only"` هرگز انتشار/زمان‌بندی عمومی را نمی‌پذیرد.
- **مجوز و حق نشر:** آپلود فقط برای محتوای متعلق به خودتان/دارای مجوز مجاز است. رعایت [YouTube API Services Terms](https://developers.google.com/youtube/terms/api-services-terms-of-service) و قوانین کانال با کاربر است. برای محتوای ساخته‌شده با ابزارهای مولد، فیلد `containsSyntheticMedia` و برای تبلیغات `hasPaidProductPlacement` را درست تنظیم کنید.
- **امنیت:** `client_secrets.json` و توکن‌ها محرمانه‌اند؛ فقط در `channels_local/` یا مسیرهای ایگنور/خارج از مخزن نگه دارید. `shared/channels/registry.json` هرگز نباید راز یا توکن داشته باشد و فقط متادیتای عمومی کانال/نگاشت پروژه را نگه می‌دارد. wrapper محتوای فایل‌ها را چاپ نمی‌کند و فقط مسیرهایشان را نشان می‌دهد.
- **فارسی/RTL:** آپلودر متنی رندر نمی‌کند؛ متادیتای فارسی از طریق فایل JSON با UTF-8 به API یوتیوب می‌رود تا مشکل کدگذاری آرگومان‌های کنسول ویندوز پیش نیاید. عنوان/توضیح/زیرنویس فارسی نهایتاً باید یک‌بار با آپلود واقعی روی کانال تست شود؛ رندر زیرنویس/کاور همچنان وظیفهٔ پایپ‌لاین ما (FFmpeg/Remotion) است. برای فایل زیرنویس، `.srt` استاندارد پروژه را بدهید.
- **تست‌شده در این محیط:** تست‌های آفلاین wrapper، تست رجیستری کانال‌ها، نصب باینری با بررسی SHA-256، اجرای `-version` و `--dry-run` روی متادیتای نمونه. تست واقعی OAuth/آپلود private با ویدیوی آزمایشی روی کانال `bistoori podcast` انجام شد؛ برای آپلود واقعی بعدی، اعتبارنامهٔ همان کانال در `channels_local/youtube/bistoori/` استفاده می‌شود.
- **محدودهٔ ابزار:** این ابزار یک ویدیو در هر فراخوانی آپلود می‌کند و داشبورد/تقویم چندشبکه‌ای نیست. مدیریت چند کانال در حد نگاشت کانال/پروژه، جداسازی اعتبارنامه‌ها، سیاست حریم خصوصی و تأیید `channelId` است؛ برای داشبورد/زمان‌بندی چندپلتفرمی باید ابزار جداگانه‌ای ارزیابی و طبق قانون ثبت شود.

## فایل‌ها و منبع

| فایل/مسیر | نقش |
|---|---|
| `package.json` | manifest اتصال، `kind: "connection"`، `whenToUse`، نسخهٔ پین‌شده و SHA-256 دارایی‌های رسمی |
| `run.py` | wrapper آپلود چندکاناله + حالت خام + `--selftest` |
| `runtime_local/` | باینری نصب‌شده (ایگنور) |
| `shared/channels/registry.json` | رجیستری عمومی کانال‌ها و نگاشت پروژه‌ها (گیت‌شده، بدون راز) |
| `shared/scripts/channels.py` | اعتبارسنجی/تشخیص کانال و مسیر اعتبارنامه‌ها |
| `channels_local/<platform>/<channel-id>/` | `client_secrets.json` و `request.token` هر کانال (ایگنور) |

منبع بالادستی: [`porjo/youtubeuploader`](https://github.com/porjo/youtubeuploader) · مجوز Apache-2.0 · سند بازبینی و رصد: [`docs/upstream-libraries/youtubeuploader.md`](../../docs/upstream-libraries/youtubeuploader.md).
