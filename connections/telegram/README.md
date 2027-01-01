# اتصال `telegram` — تلگرام با Telethon (حساب کاربری)

اتصال سرویس بیرونی Editor_47 در بخش [`connections/`](../README.md) برای اتصال به **تلگرام با حساب کاربری** (نه ربات) از طریق کتابخانهٔ [Telethon](https://codeberg.org/Lonami/Telethon) (مجوز MIT، نسخهٔ پین‌شدهٔ `1.46.0`). این اتصال یک CLI امن برای راه‌اندازی `api_id`/`api_hash`، ورود با کد/رمز دومرحله‌ای، بررسی وضعیت، نمایش حساب، فهرست گفتگوها و ارسال پیام فراهم می‌کند.

> **منبع رسمی:** توسعهٔ Telethon از GitHub به کدبرگ منتقل شده است (`https://codeberg.org/Lonami/Telethon`)؛ مخزن GitHub آرشیو شده است. ثبت/رصد بالادستی این اتصال روی **Codeberg** انجام می‌شود و نسخهٔ نصب‌شده از PyPI (`Telethon==1.46.0`) بررسی می‌شود.

## نصب و بررسی سریع

```powershell
# نصب Telethon 1.46.0 در connections/telegram/runtime_local (ایگنور، با pip --target)
python shared/scripts/pkg.py install telegram

# باید چاپ کند: Telethon 1.46.0
python shared/scripts/pkg.py run telegram --version

# تست آفلاین (بدون نیاز به Telethon/شبکه/api_id)
python shared/scripts/pkg.py run telegram --selftest
```

`pkg.py install telegram` بسته‌های `runtime.packages` را از manifest (`Telethon==1.46.0`) با `pip --target` داخل `runtime_local/` نصب می‌کند؛ هیچ نصب global انجام نمی‌شود. وابستگی‌های غیرمستقیم (`pyaes`، `rsa`، `pyasn1`) هم داخل همان پوشه نصب می‌شوند.

## پیش‌نیاز: گرفتن `api_id` و `api_hash`

1. به [my.telegram.org](https://my.telegram.org) بروید و با شمارهٔ تلگرام خود وارد شوید.
2. وارد **API development tools** شوید.
3. یک اپ بسازید (نام/نام کوتاه دلخواه، پلتفرم مثلاً `Desktop`) و مقادیر **App api_id** و **App api_hash** را بردارید.
4. این دو مقدار مثل رمز عبور هستند؛ آن‌ها را در چت، گیت یا اسکرین‌شات عمومی قرار ندهید. فقط از طریق دستور `setup` در مسیر ایگنور ذخیره کنید.

> حالت **ربات** (BotFather/token) عمداً پشتیبانی نمی‌شود؛ این اتصال فقط برای **حساب کاربری** است تا دسترسی کامل‌تری به گفتگوها/کانال‌ها با هویت خودتان داشته باشید.

## راه‌اندازی و ورود (یک‌بار)

```powershell
# ۱) ذخیرهٔ api_id / api_hash / شماره تلفن در connections_local/telegram/default/config.json
#    api_hash با ورودی مخفی پرسیده می‌شود و هیچ راز در خروجی چاپ نمی‌شود.
python shared/scripts/pkg.py run telegram setup

# ۲) ورود تعاملی: کد ارسال‌شده در تلگرام (برنامه/اس‌ام‌اس) و در صورت فعال بودن رمز دومرحله‌ای
python shared/scripts/pkg.py run telegram login

# ۳) بررسی وضعیت (آفلاین؛ با --online اتصال واقعی و نمایش حساب)
python shared/scripts/pkg.py run telegram status
python shared/scripts/pkg.py run telegram status --online

# ۴) نمایش حساب واردشده
python shared/scripts/pkg.py run telegram me
```

پس از `login`، فایل session در `connections_local/telegram/default/default.session` ساخته می‌شود. **فایل session معادل ورود به حساب است**؛ آن را محافظت کنید و هرگز در گیت/اشتراک‌گذاری قرار ندهید.

### پروفایل‌های جداگانه

برای چند حساب یا محیط، از نام پروفایل استفاده کنید:

```powershell
python shared/scripts/pkg.py run telegram setup --profile work
python shared/scripts/pkg.py run telegram login --profile work
python shared/scripts/pkg.py run telegram status --profile work --online
```

مسیرها: `connections_local/telegram/<profile>/config.json` و `connections_local/telegram/<profile>/<profile>.session`. پیش‌فرض پروفایل `default` است و با متغیر محیطی `TELEGRAM_PROFILE` هم قابل تغییر است.

## دستورها

| دستور | کار |
|---|---|
| `setup [--profile NAME] [--force]` | پرسش تعاملی `api_id`، `api_hash` (مخفی) و شماره (اختیاری) و ذخیره در `connections_local` |
| `login [--profile NAME] [--phone +98...]` | اتصال به تلگرام، دریافت کد و در صورت نیاز رمز دومرحله‌ای، ساخت session |
| `status [--profile NAME] [--online] [--json]` | نمایش وجود config/session، `api_id`، وضعیت `api_hash` (بدون افشا) و شماره ماسک‌شده؛ `--online` حساب را بررسی می‌کند |
| `me [--profile NAME] [--json]` | نمایش شناسه/نام/نام کاربری/شمارهٔ ماسک‌شدهٔ حساب |
| `dialogs [--profile NAME] [--limit N] [--json]` | فهرست گفتگوها (کاربر/گروه/کانال) با شناسه، نوع، نام و `@username` |
| `send <target> <message> [--profile NAME]` | ارسال پیام به `@username`، شماره، شناسهٔ کانال/کاربر یا لینک؛ پیام فارسی از آرگومان یا `--file message.txt` (UTF-8) |
| `--version` | نمایش نسخهٔ Telethon نصب‌شده |
| `--selftest` | بررسی آفلاین منطق config/ماسک/پارسر (بدون شبکه یا Telethon) |

نمونه‌ها:

```powershell
python shared/scripts/pkg.py run telegram dialogs --limit 10
python shared/scripts/pkg.py run telegram send @my_channel "سلام از Editor_47"
python shared/scripts/pkg.py run telegram send -1001234567890 --file "message.txt"
```

`target` عددی به‌صورت شناسهٔ عددی (Integer) تفسیر می‌شود؛ بقیه به‌صورت نام کاربری/شماره/نام کانال به Telethon داده می‌شوند. برای کانال‌ها معمولاً `@username` یا شناسهٔ عددی (`-100...`) پایدارتر است.

## نحوهٔ اتصال (بررسی فنی)

- **پروتکل:** Telethon یک کلاینت **MTProto** (API رسمی تلگرام برای کلاینت‌های شخص ثالث) است؛ نه Bot API. اتصال مستقیم به دیتاسنترهای تلگرام برقرار می‌شود و احراز هویت با `api_id`/`api_hash` + شماره + کد ورود (و در صورت فعال بودن، رمز دومرحله‌ای) انجام می‌شود.
- **جریان ورود:** `login` ابتدا `send_code_request` را برای شماره انجام می‌دهد؛ کد در برنامهٔ تلگرام (یا پیامک) نمایش داده می‌شود؛ سپس `sign_in` با کد و در صورت نیاز `CheckPasswordRequest` با رمز دومرحله‌ای اجرا می‌شود. Telethon این جریان را در `client.start(phone=..., password=callable, code_callback=...)` مدیریت می‌کند و تلاش‌های اشتباه کد را تا سه بار (پیش‌فرض) تکرار می‌کند.
- **ذخیرهٔ نشست:** فایل `SQLite` در `connections_local/telegram/<profile>/<profile>.session`؛ در فراخوانی‌های بعدی نیازی به کد نیست تا زمانی که نشست باطل/منقضی نشود.
- **محدودیت شبکه:** اتصال مستقیم است. اگر شبکهٔ شما اتصال به دیتاسنترهای تلگرام را مسدود می‌کند، باید در سطح سیستم/VPN یا با افزودن پشتیبانی proxy (در نسخه‌های بعدی) حل شود؛ این نسخه گزینهٔ proxy جداگانه ندارد.
- **نسخه و سازگاری:** روی Python 3.13.5 ویندوز نصب و import شد (`Telethon 1.46.0`)؛ `--selftest` آفلاین پاس می‌شود. ورود واقعی نیازمند `api_id`/`api_hash` و شمارهٔ شماست و در این محیط بدون تعامل کاربر انجام نشده است.

## امنیت و رازها

- مسیر رازها: `connections_local/telegram/<profile>/` که با الگوی `**/*_local/` در `.gitignore` است (ایگنور). با `git check-ignore -v connections_local/telegram/default/config.json` بررسی کنید.
- `config.json` شامل `api_id`، `api_hash` و optionally شماره است؛ فایل session حاوی کلیدهای نشست است. هیچ‌کدام نباید در گیت، لاگ یا خروجی چاپ شوند. `run.py` عمداً `api_hash` را فقط `present`/`missing` نشان می‌دهد و شماره را ماسک می‌کند.
- برای لغو دسترسی در صورت لو رفتن: در تلگرام **Settings → Devices/Sessions** نشست مشکوک را ببندید، فایل `*.session` محلی را حذف کنید و در صورت لو رفتن `api_hash` در my.telegram.org اپ را حذف/بازسازی کنید.
- `api_hash` را با `getpass` می‌گیریم تا در صفحهٔ ترمینال نمایش داده نشود؛ اما در محیط‌های ضبط‌شده/اشتراک‌گذاری صفحه احتیاط کنید.
- هرگز خروجی `--json` وضعیت را در جای عمومی قرار ندهید (اگرچه راز افشا نمی‌کند، `api_id` و شمارهٔ ماسک‌شده را دارد).

## سیاست نسخه و به‌روزرسانی

- نسخهٔ پین‌شده: `Telethon==1.46.0` در `package.json` (`version` و `runtime.packages`).
- بررسی به‌روزبودن:

  ```powershell
  python shared/scripts/upstream_check.py --repo telethon
  ```

  این دستور commit کدبرگ و نسخهٔ PyPI را با baseline مقایسه می‌کند. اگر `UPDATED` چاپ شد:
  1. تغییرات/مستندات Telethon را بخوانید (به‌خصوص سازگاری Python و تغییرات API).
  2. `package.json` (`version` و `runtime.packages`) و در صورت نیاز `run.py`/README را به‌روز کنید.
  3. `python shared/scripts/pkg.py install telegram` و `--selftest` و تست ورود/عملیات را اجرا کنید.
  4. `python shared/scripts/upstream_check.py --update-baseline --repo telethon` و سند [`docs/upstream-libraries/telethon.md`](../../docs/upstream-libraries/telethon.md) را همگام کنید.

## عیب‌یابی

| خطا | علت/راه‌حل |
|---|---|
| `Telethon is not installed. Run: python shared/scripts/pkg.py install telegram` | runtime_local نصب نیست؛ دستور install را اجرا کنید |
| `Telegram config not found or incomplete... Run: ... setup` | `config.json` نیست؛ `setup` را اجرا کنید |
| `Telegram session not found... Run: ... login` | هنوز وارد نشده‌اید؛ `login` را اجرا کنید |
| `session is not authorized; run login` | نشست باطل شده؛ دوباره `login` کنید یا فایل session را حذف کنید |
| `Telegram rate limit (FloodWait): retry after Ns` | محدودیت موقت تلگرام؛ بعد از زمان اعلام‌شده صبر کنید |
| کد نمی‌رسد | کد معمولاً در پیام‌های سرویس تلگرام/چت اعلان‌ها می‌آید؛ `login` را دوباره اجرا کنید؛ شماره را با `+` و کد کشور وارد کنید |
| خطای شبکه/تایم‌اوت | اتصال مستقیم به دیتاسنتر تلگرام برقرار نشده؛ اتصال اینترنت/VPN را بررسی کنید |
| `api_hash must be exactly 32 hexadecimal characters` | مقدار کپی‌شده ناقص/اضافی است؛ دوباره از my.telegram.org کپی کنید |

## فایل‌ها و منبع

| فایل/مسیر | نقش |
|---|---|
| `package.json` | manifest اتصال (`kind: "connection"`)، `whenToUse`، نسخهٔ پین‌شده و runtime `python-pip` |
| `run.py` | CLI اتصال تلگرام + `--selftest` |
| `runtime_local/` | بستهٔ Telethon نصب‌شده (ایگنور) |
| `connections_local/telegram/<profile>/` | `config.json` و `*.session` (ایگنور؛ هرگز در گیت) |
| `shared/scripts/upstream_check.py` | رصد commit کدبرگ و نسخهٔ PyPI |
| `docs/upstream-libraries/telethon.md` | سند بازبینی و رصد بالادستی |

منبع بالادستی: [`codeberg.org/Lonami/Telethon`](https://codeberg.org/Lonami/Telethon) · بستهٔ PyPI: [`Telethon 1.46.0`](https://pypi.org/project/Telethon/1.46.0/) · مجوز MIT · مستندات: [docs.telethon.dev](https://docs.telethon.dev) · سند بازبینی: [`docs/upstream-libraries/telethon.md`](../../docs/upstream-libraries/telethon.md).
