# بازبینی کتابخانهٔ `Lonami/Telethon`

> **اسنپ‌شات:** 2026-12-19 · **وضعیت ادغام:** ✅ `integrated` در [`connections/telegram/`](../../connections/telegram/README.md) · **دسته:** `service-connections`
>
> **مخزن رسمی:** [codeberg.org/Lonami/Telethon](https://codeberg.org/Lonami/Telethon) (مخزن GitHub آرشیو شده است) · **مجوز:** MIT · **زبان:** Python (خالص) · **شاخهٔ پیش‌فرض:** `v1`
> **آخرین انتشار PyPI در زمان بررسی:** `1.46.0` (نسخهٔ `telethon/version.py` روی `v1` هم `1.46.0`) · **Commit مبنا:** `fe20d3ca8b` (2026-12-12) · نیازمندی: Python `>=3.5` · وابستگی‌ها: `pyaes`، `rsa`

## ۱) این کتابخانه چیست؟

**Telethon** یک کتابخانهٔ پایتون برای API تلگرام (MTProto) است که هم با **حساب کاربری** و هم با ربات کار می‌کند. در Editor_47 از آن فقط برای **اتصال حساب کاربری** (نه ربات) استفاده می‌شود: ورود با شماره/کد/رمز دومرحله‌ای، نگهداری نشست، خواندن حساب و گفتگوها و ارسال پیام.

### قابلیت‌های تأییدشده (از مخزن/نسخهٔ نصب‌شده)

- کلاینت ناهمگام (async/await) و همگام برای پروتکل MTProto؛ اتصال مستقیم به دیتاسنترهای تلگرام.
- ورود با `client.start(phone=..., code_callback=..., password=...)` شامل کد ورود و رمز دومرحله‌ای (`cloud password`).
- ذخیرهٔ نشست در فایل SQLite (`.session`) تا تماس‌های بعدی بدون کد کار کنند.
- متدهای پرکاربرد: `get_me()`، `iter_dialogs()`، `send_message()`، `is_user_authorized()` و دسترسی کامل به `telethon.tl` (در صورت نیاز آینده).
- انتشار روی PyPI با نام `Telethon` (نسخهٔ `1.46.0` در زمان بررسی).
- مخزن توسعه و انتشار سورس به Codeberg منتقل شده؛ GitHub آرشیو است. در Codeberg endpoint رسمی Releases پاسخ 404 می‌دهد، بنابراین نسخه از **PyPI** و commit/فایل نسخه از **Codeberg API** رصد می‌شود.

## ۲) محدودیت‌ها و ریسک‌ها

- **امنیت رازها:** `api_id` و `api_hash` (از `my.telegram.org`) و فایل `.session` مثل رمز عبور هستند. در اتصال ما فقط در مسیر ایگنور `connections_local/telegram/<profile>/` ذخیره می‌شوند و `run.py` عمداً `api_hash` را چاپ نمی‌کند و شماره را ماسک می‌کند. `api_hash` با `getpass` گرفته می‌شود.
- **ورود تعاملی:** ورود واقعی نیازمند `api_id`/`api_hash` متعلق به کاربر و دریافت کد در برنامهٔ تلگرام است؛ در محیط خودکار/بدون کاربر قابل انجام نیست. این ورود در این مخزن انجام نشده و فقط بخش آفلاین/نصب تست شده است.
- **حساب کاربری در برابر ربات:** طبق درخواست کاربر، این اتصال فقط حساب کاربری است؛ Bot API/BotFather عمداً پشتیبانی نمی‌شود. استفادهٔ خودکار/انبوه از حساب کاربری باید با احتیاط و رعایت قوانین تلگرام باشد (محدودیت `FloodWaitError` و ریسک محدودشدن حساب).
- **شبکه:** اتصال مستقیم MTProto است؛ در شبکه‌هایی که دسترسی به دیتاسنترهای تلگرام مسدود است باید در سطح سیستم/VPN حل شود. نسخهٔ فعلی CLI گزینهٔ proxy جداگانه ندارد (قابل افزودن در آینده).
- **محدودیت‌های API:** `send_message` به هدف/دسترسی نیاز دارد؛ ارسال به کانال‌ها معمولاً با `@username` یا شناسهٔ عددی (`-100...`) پایدارتر است. برای کانال‌هایی که حساب عضو/ادمین آن‌ها نیست ارسال ممکن نیست.
- **مجوز:** MIT؛ کتابخانه از PyPI با نسخهٔ پین‌شده در `runtime_local/` نصب می‌شود (کد آن کپی/کامیت نمی‌شود). در صورت توزیع مجدد، متن مجوز MIT و اطلاع‌رسانی آن باید حفظ شود.
- **دروازهٔ فارسی/RTL:** Telethon متن را به‌صورت Unicode می‌فرستد و راست‌به‌چپ/چسبان‌شدن حروف را خودش رندر نمی‌کند؛ نمایش در اپ تلگرام سمت کلاینت انجام می‌شود. CLI ما روی ویندوز خروجی/ورودی UTF-8 را `reconfigure` می‌کند و پیام فارسی از آرگومان یا فایل UTF-8 (`--file`) خوانده می‌شود؛ ارسال واقعی فارسی پس از ورود کاربر باید یک‌بار آزمایش شود.

## ۳) مسیر ادغام انتخاب‌شده (پیاده‌سازی‌شده)

اتصال سرویس بیرونی در بخش مجزای [`connections/`](../../connections/README.md) (نه `packages/`):

- `connections/telegram/package.json`: `kind: "connection"`، `upstreamId: "telethon"`، `version: "1.46.0"`، `runtime.type = "python-pip"` با `packages: ["Telethon==1.46.0"]` و `target: "runtime_local"` (نصب با `pip --target` در پوشهٔ ایگنور).
- `connections/telegram/run.py`:
  - `setup [--profile NAME] [--force]`: پرسش `api_id`، `api_hash` (مخفی) و شمارهٔ اختیاری و ذخیره در `connections_local/telegram/<profile>/config.json`.
  - `login [--profile NAME] [--phone +98...]`: ورود تعاملی با کد و رمز دومرحله‌ای، ساخت `<profile>.session`.
  - `status [--profile NAME] [--online] [--json]`: وضعیت config/session، `api_hash: present/missing`، شمارهٔ ماسک‌شده؛ `--online` حساب را بررسی می‌کند.
  - `me [--profile NAME] [--json]`، `dialogs [--profile NAME] [--limit N] [--json]`، `send <target> <message|--file FILE> [--profile NAME]`.
  - `--version` نسخهٔ Telethon نصب‌شده را نشان می‌دهد؛ `--selftest` آفلاین (بدون Telethon/شبکه) منطق config/اعتبارسنجی/ماسک/پارسر را می‌سنجد.
  - پروفایل‌های جداگانه زیر `connections_local/telegram/<profile>/` و پشتیبانی از متغیر محیطی `TELEGRAM_PROFILE`.
- `shared/scripts/pkg.py` بخش `connections/` را به‌صورت بخش جدا (اولویت اول) در کنار `packages/` می‌شناسد؛ `list` بخش‌ها را جدا نشان می‌دهد و `--section connections` جست‌وجو/نمایش را محدود می‌کند.

### نمونهٔ استفاده

```powershell
python shared/scripts/pkg.py install telegram
python shared/scripts/pkg.py run telegram --version
python shared/scripts/pkg.py run telegram --selftest

# پس از گرفتن api_id/api_hash از https://my.telegram.org
python shared/scripts/pkg.py run telegram setup
python shared/scripts/pkg.py run telegram login
python shared/scripts/pkg.py run telegram status --online
python shared/scripts/pkg.py run telegram me
python shared/scripts/pkg.py run telegram dialogs --limit 10
python shared/scripts/pkg.py run telegram send @my_channel "سلام از Editor_47"
python shared/scripts/pkg.py run telegram send -1001234567890 --file message.txt
```

## ۴) چه چیزی را رصد می‌کنیم؟

در `docs/upstream-libraries/upstreams.json` ثبت شده است:

- `provider: "codeberg"` با `slug: "Lonami/Telethon"`، `branch: "v1"` و `pypi_package: "Telethon"`.
- `track_tree: false` (ریپوی بزرگ؛ فقط commit/نسخه رصد می‌شود)، `watch_release: false` (Codeberg Releases ندارد؛ نسخه از PyPI می‌آید).
- `version_file: "telethon/version.py"` با `version_regex` (پشتیبان در صورت نبود PyPI).
- Baseline: commit `fe20d3ca8b` (2026-12-12) و نسخهٔ PyPI `1.46.0`؛ وضعیت فعلی `UP-TO-DATE`.

```powershell
python shared/scripts/upstream_check.py --repo telethon
# پس از بررسی تغییرات و به‌روزرسانی کد/سند:
python shared/scripts/upstream_check.py --update-baseline --repo telethon
```

`shared/scripts/upstream_check.py` برای این نوع ورودی‌ها دو provider جدید دارد: `codeberg` (Gitea API: commit/آخرین شاخه، raw فایل نسخه) و `pypi` (آخرین نسخه/زمان انتشار از `pypi.org/pypi/<name>/json`).

### رویهٔ به‌روزرسانی در صورت `UPDATED`

1. تفاوت commitهای Codeberg (`https://codeberg.org/Lonami/Telethon/compare/<old>...<new>`) و یادداشت انتشار نسخهٔ جدید PyPI را بررسی کنید (سازگاری Python، تغییر API ورود/پیام‌ها).
2. در صورت انتشار نسخهٔ جدید: `version` و `runtime.packages` (`Telethon==x.y.z`) را در `connections/telegram/package.json` به‌روز و README/سند را همگام کنید.
3. `pkg.py install telegram` (نصب در `runtime_local`)، `pkg.py run telegram --version` و `--selftest` را اجرا کنید؛ در صورت تغییر API، `run.py` را به‌روز و تست کنید.
4. baseline را با `--update-baseline --repo telethon` بپذیرید.

## ۵) وضعیت تست در این مخزن (2026-12-19)

| بررسی | نتیجه |
|---|---|
| `python shared/scripts/pkg.py install telegram` | ✅ نصب `Telethon==1.46.0` (+ `pyaes 1.6.1`، `rsa 4.9.1`، `pyasn1 0.6.5`) در `connections/telegram/runtime_local/`؛ import سالم روی Python 3.13.5 ویندوز |
| `python shared/scripts/pkg.py run telegram --version` | ✅ `Telethon 1.46.0` |
| `python shared/scripts/pkg.py run telegram --selftest` | ✅ ۳۱ بررسی آفلاین (اعتبارسنجی `api_id`/`api_hash`/پروفایل، مسیر config/session، ماسک شماره، عدم افشای `api_hash`، پارسر و فایل پیام) |
| `python shared/scripts/upstream_check.py --selftest` | ✅ ۲۰ بررسی (شامل تست‌های جدید `pick_head`، PyPI و URL خام Codeberg) |
| `python shared/scripts/upstream_check.py --repo telethon` | ✅ `UP-TO-DATE` (commit `fe20d3ca8b`، نسخه `1.46.0`) |
| ورود واقعی/ارسال پیام | ⏳ نیازمند `api_id`/`api_hash` و شمارهٔ کاربر؛ عمداً آفلاین نگه داشته شد |
