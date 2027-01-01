# لاگ پیاده‌سازی معماری چندکانالهٔ آپلود یوتیوب (۱۴۰۵/۰۹/۲۸ — 2026-12-19)

- **دامنه:** `packages/youtube-upload/` · `shared/channels/registry.json` · `shared/scripts/channels.py` · مستندات `shared/README.md`، `packages/README.md`، `README.md`، `AGENTS.md`، `docs/upstream-libraries/youtubeuploader.md`
- **خلاصه:** جداسازی کانال از پروژه، جداسازی رازهای OAuth به‌ازای هر کانال، اعمال سیاست حریم خصوصی و تأیید کانال پس از آپلود.

## ۱. تغییرات

- **رجیستری عمومی:** `shared/channels/registry.json` با ساختار `version: 1`، `channels` (نام، پلتفرم، `youtubeChannelId`، `language`، `privacyPolicy`) و `projects` (نگاشت پیشوند مسیر پروژه ← کانال). کانال `bistoori` با `youtubeChannelId: UCKIk_UQPNQRREkhPaLzfRCQ` و `privacyPolicy: private_only`؛ پروژه‌های `sepanj` و `bistoori plus` به آن متصل‌اند.
- **ابزار رجیستری:** `shared/scripts/channels.py` با دستورهای `list`، `resolve --project ...`، `check`، `--json` و `--selftest` (۱۲ بررسی)؛ مسیر اعتبارنامهٔ هر کانال `channels_local/<platform>/<channel-id>/{client_secrets.json,request.token}` است که با `**/*_local/` در گیت ایگنور می‌شود.
- **wrapper آپلود (`packages/youtube-upload/run.py`):**
  - گزینهٔ `--channel <id>` و تشخیص خودکار از مسیر ویدیو/متادیتا با طولانی‌ترین پیشوند پروژه؛ در ابهام چندکاناله خطای صریح (بدون حدس‌زدن).
  - استفاده از اعتبارنامهٔ کانال به‌جای مسیر ثابت پکیج؛ حفظ override با `--secrets`/`--cache`/متادیتا/متغیر محیطی.
  - سیاست `private_only`: رد `privacyStatus` غیر از `private` و رد `publishAt`؛ سیاست `private_default`: پیش‌فرض private با اجازهٔ مقادیر صریح دیگر.
  - تأیید `channelId` خروجی یوتیوب در `metaJSONout` (ساخت فایل موقت در صورت نبودن مسیر خروجی) و خطای `exit 1` در عدم تطابق.
  - حالت خام: پذیرش `--channel`، تزریق اعتبارنامهٔ کانال، و الزام `-metaJSON` معتبر در کانال‌های `private_only`.
  - `--selftest` به ۲۲ بررسی افزایش یافت.
- **مهاجرت اعتبارنامه‌ها:** `client_secrets.json` و `request.token` فعلی به `channels_local/youtube/bistoori/` کپی شدند (هر دو ایگنور؛ مقایسهٔ SHA-256 برابر). فایل‌های قدیمی `packages/youtube-upload/runtime_local/` پس از پایان آپلود در حال اجرای اپیزود ۶ همگام‌سازی/پاک‌سازی می‌شوند.

## ۲. بررسی‌های اجراشده

| دستور | نتیجه |
|---|---|
| `python shared/scripts/channels.py --selftest` | ✅ ۱۲ بررسی |
| `python shared/scripts/pkg.py run youtube-upload --selftest` | ✅ ۲۲ بررسی |
| `python shared/scripts/channels.py check` | ✅ رجیستری معتبر؛ `secrets=present`، `token=present` |
| `python shared/scripts/pkg.py run youtube-upload upload "<Episode 6 video>" --meta "<...upload.json>" --dry-run` | ✅ کانال `bistoori` تشخیص داده شد؛ مسیر اعتبارنامهٔ کانال استفاده شد؛ `privacyStatus: private` |
| `git check-ignore -v channels_local\youtube\bistoori\client_secrets.json` | ✅ مطابق الگوی `**/*_local/` ایگنور است |
| تست OAuth/آپلود قبلی | ✅ ویدیوی آزمایشی private با شناسهٔ `iAtXe2vx_Tc` روی کانال `bistoori podcast` |
| آپلود واقعی سپنج ۶ | ❌ ناموفق در ۸۹٫۰٪ (`969,520k / 1,089,859k`) پس از `1h 16m` با خطای شبکهٔ `wsasend: An existing connection was forcibly closed by the remote host` (exit 1)؛ خروجی/ویدیویی ایجاد نشد و نیازمند اجرای مجدد است |

## ۳. نکات باز / تکمیل‌شده

- ✅ پس از پایان اجرای اپیزود ۶، توکن تازه‌شده از مسیر قدیمی به `channels_local/youtube/bistoori/request.token` همگام شد (SHA-256 برابر) و فایل‌های راز قدیمی حذف شدند؛ سپس کل پوشهٔ قدیمی `packages/youtube-upload/` حذف شد تا فقط `connections/youtube/` بماند.
- آپلود اپیزود ۶ ناموفق بود و ویدیویی در یوتیوب ساخته نشد؛ نتیجهٔ دقیق در `sepanj/video/docs/logs/ep6_log.md` ثبت شد و اجرای مجدد منوط به تصمیم کاربر است (بدون resume، از ابتدا).
- **به‌روزرسانی بعدی (همان روز):** اتصال یوتیوب از `packages/youtube-upload/` به بخش مجزای `connections/youtube/` منتقل شد و اتصال تلگرام اضافه گردید؛ جزئیات در [`2026-12-19_service-connections.md`](2026-12-19_service-connections.md).
