# لاگ پیاده‌سازی بخش اتصالات سرویس‌ها و اتصال تلگرام (۱۴۰۵/۰۹/۲۸ — 2026-12-19)

- **دامنه:** `connections/` (`youtube/`، `telegram/`) · `shared/scripts/pkg.py` · `shared/scripts/upstream_check.py` · `docs/upstream-libraries/` (`upstreams.json`، `catalog.md`، `README.md`، `youtubeuploader.md`، `telethon.md`) · `AGENTS.md` · `README.md` · `packages/README.md` · `shared/README.md`
- **خلاصه:** جداسازی اتصال‌های سرویس‌های بیرونی از `packages/` در یک بخش مستقل `connections/`، انتقال اتصال یوتیوب به آن، و افزودن اتصال تلگرام با حساب کاربری (Telethon 1.46.0، منبع Codeberg/PyPI) همراه با رصد نسخه/به‌روزرسانی.

## ۱. تغییرات

- **بخش `connections/`:** پوشهٔ مستقل با [`connections/README.md`](../../connections/README.md)؛ هیچ اتصالی در `packages/` نمی‌ماند و در `docs/upstream-libraries/` دستهٔ مجزای `service-connections` دارد. رازها فقط در `*_local/` ایگنور (`channels_local/` برای کانال‌های یوتیوب، `connections_local/` برای پروفایل‌های تلگرام).
- **اتصال یوتیوب (`connections/youtube/`):** انتقال از `packages/youtube-upload/` (کپی کامل manifest/run.py/README و بازنصب/انتقال باینری `v1.26.0` در `connections/youtube/runtime_local`؛ هش باینری یکسان). Manifest با `kind: "connection"` و `connection.platform: "youtube"`؛ نام `@editor47/youtube-upload` حفظ شد تا مستعار `youtube-upload` در `pkg.py` کار کند و نام کوتاه پوشه `youtube` است. تمام ارجاع‌های مستندات/دستورها به `connections/youtube` به‌روز شد. پس از پایان اجرای آپلود اپیزود ۶ (که ناموفق بود) و همگام‌سازی توکن تازه به `channels_local/youtube/bistoori/`، پوشهٔ قدیمی `packages/youtube-upload/` کامل حذف شد.
- **اتصال تلگرام (`connections/telegram/`):**
  - Manifest با `kind: "connection"`، `connection.mode: "user_account"` (فقط حساب کاربری، نه ربات)، `upstreamId: "telethon"`، `version: "1.46.0"` و `runtime.type = "python-pip"` با `packages: ["Telethon==1.46.0"]` و `target: "runtime_local"`.
  - `run.py` با دستورهای `setup`، `login` (کد + رمز دومرحله‌ای)، `status [--online]`، `me`، `dialogs`، `send <target> <message|--file>`، `--version` و `--selftest` آفلاین (۳۱ بررسی).
  - پروفایل‌ها زیر `connections_local/telegram/<profile>/` (`config.json` شامل `api_id`/`api_hash`/شماره و `<profile>.session`)؛ `api_hash` فقط `present/missing` نمایش داده می‌شود و شماره ماسک می‌شود؛ `api_hash` با `getpass` گرفته می‌شود.
  - نصب واقعی `Telethon==1.46.0` (+ `pyaes 1.6.1`، `rsa 4.9.1`، `pyasn1 0.6.5`) در `connections/telegram/runtime_local/` با `pkg.py install telegram` و تست import/نسخه روی Python 3.13.5 ویندوز.
- **`shared/scripts/pkg.py`:** `iter_packages`/`find_package`/`search_packages` حالا چندبخشی هستند (`SECTIONS = ("connections", "packages")`، اتصال‌ها اول). `list` هر بخش را جدا نشان می‌دهد؛ `--section {connections,packages}` به `list/search/show/install/run` اضافه شد؛ `_public_package` فیلد `section` و مسیر واقعی `packageDir` را برمی‌گرداند. `--selftest` به ۲۱ بررسی رسید (شامل ساخت fixture در `connections/` و اجرای entrypoint آن).
- **`shared/scripts/upstream_check.py`:** پشتیبانی از `provider: "codeberg"` (Gitea API: آخرین commit شاخه، git tree اختیاری با صفحه‌بندی، raw فایل نسخه) و `provider: "pypi"`/فیلد `pypi_package` (نسخه و زمان انتشار از PyPI JSON). خطای 404 Releases در Codeberg به‌صورت نبود Release مدیریت می‌شود. `--selftest` به ۲۰ بررسی رسید (شامل `pick_head`، `pypi_release_from_payload` و `codeberg_raw_url`).
- **ثبت/رصد بالادستی:** `upstreams.json` به ۵۲ ورودی و ۸ دسته رسید؛ دستهٔ جدید `service-connections` با `youtubeuploader` (منتقل‌شده از `video-media-tools`، `package_dir: connections/youtube`) و `telethon` (Codeberg `Lonami/Telethon`، شاخهٔ `v1`، `pypi_package: Telethon`، `track_tree: false`، `watch_release: false`، `version_file: telethon/version.py`). Baseline تلگرام: commit `fe20d3ca8b` و نسخهٔ `1.46.0`. سند جدید [`docs/upstream-libraries/telethon.md`](../upstream-libraries/telethon.md) و به‌روزرسانی `catalog.md`، `README.md` و `youtubeuploader.md`.
- **مستندات ریشه:** `AGENTS.md` (بخش جدید ۷ برای `connections/` + به‌روزرسانی پکیج‌ها/وضعیت upstream)، `README.md` (درخت، قوانین و راه‌اندازی سریع)، `packages/README.md` (مرز با اتصالات و `--section`) و `shared/README.md` (`pkg.py`/`channels.py`).

## ۲. بررسی‌های اجراشده

| دستور | نتیجه |
|---|---|
| `python shared/scripts/pkg.py --selftest` | ✅ ۲۱ بررسی |
| `python shared/scripts/pkg.py run telegram --selftest` | ✅ ۳۱ بررسی آفلاین |
| `python shared/scripts/pkg.py run youtube --selftest` | ✅ ۲۲ بررسی آفلاین |
| `python shared/scripts/channels.py --selftest` | ✅ ۱۲ بررسی |
| `python shared/scripts/upstream_check.py --selftest` | ✅ ۲۰ بررسی |
| `python shared/scripts/pkg.py install telegram` | ✅ نصب `Telethon==1.46.0` در `connections/telegram/runtime_local` |
| `python shared/scripts/pkg.py run telegram --version` | ✅ `Telethon 1.46.0` |
| `python shared/scripts/pkg.py run youtube -version` | ✅ `Youtubeuploader version: 1.26.0` |
| `python shared/scripts/upstream_check.py --repo telethon --update-baseline` | ✅ baseline تلگرام ثبت شد (`fe20d3ca8b`، `1.46.0`) |
| `python shared/scripts/upstream_check.py --repo telethon` | ✅ `UP-TO-DATE` |
| `python shared/scripts/upstream_check.py --repo youtubeuploader` | ✅ `UP-TO-DATE` |
| `git check-ignore -v connections_local/telegram/default/config.json connections/telegram/runtime_local/x.py` | ✅ هر دو مطابق `**/*_local/` ایگنور هستند |
| ورود واقعی تلگرام | ⏳ انجام نشده؛ نیازمند `api_id`/`api_hash` از `my.telegram.org` و کد کاربر است (طبق تصمیم، فقط حساب کاربری) |

## ۳. نکات باز / کارهای وابسته

- ✅ آپلود اپیزود ۶ (از مسیر قدیمی) در `2026-12-19 19:15:34` در **۸۹٫۰٪** (`969,520k / 1,089,859k`) به‌دلیل خطای شبکهٔ `An existing connection was forcibly closed by the remote host` متوقف شد (exit 1)؛ هیچ خروجی/ویدیویی ایجاد نشد. توکن تازه‌شده (زمان `18:54:39`) به `channels_local/youtube/bistoori/request.token` همگام شد و پوشهٔ قدیمی `packages/youtube-upload/` حذف شد. اجرای مجدد (از ابتدا؛ بدون resume) منوط به تصمیم کاربر است و باید با `pkg.py run youtube upload ...` انجام شود.
- ورود واقعی تلگرام و ارسال آزمایشی پیام فارسی پس از تهیهٔ `api_id`/`api_hash` توسط کاربر انجام و در `docs/upstream-libraries/telethon.md` ثبت شود.
- **به‌روزرسانی بعدی (همان روز):** ابزار [`sepanj/video/scripts/make_cover.py`](../../sepanj/video/scripts/make_cover.py) اضافه شد تا کاور یوتیوب هر اپیزود از کامپوزیت همان فایل `.psd` (`1280×720`، JPEG زیر ۲MB) ساخته و فیلد `thumbnail` متادیتا را ست کند؛ قاعدهٔ کاور PSD در `sepanj/video/SKILL.md`، `sepanj/video/README.md` و `connections/youtube/README.md` ثبت شد. آپلود مجدد سپنج ۶ با کاور PSD در `19:25:14` آغاز شد و در `20:26:49` در ۶٫۳٪ با قطع اتصال شبکه توسط میزبان (`wsasend ... forcibly closed`) ناموفق ماند (لاگ: `sepanj/video/docs/logs/ep6_log.md`). پیاده‌سازی نهایی تلگرام نیز پس از ورود کاربر همان روز انجام شد.
