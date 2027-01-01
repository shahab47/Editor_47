# بخش اتصالات سرویس‌های بیرونی (`connections/`)

این پوشه محل نگهداری **کانکتورهای سرویس‌های بیرونی** است؛ یعنی ابزارهایی که Editor_47 را به یک سرویس/حساب بیرونی وصل می‌کنند (مثل یوتیوب و تلگرام). این بخش عمداً از `packages/` (ابزارها/کتابخانه‌ها/اسکیل‌های عمومی) و از پوشهٔ پروژه‌ها (`<project>/<medium>/`) جدا است تا **دسته‌بندی فریم‌ورک قاطی نشود**.

## چرا بخش جدا؟

- `packages/` = ابزارها و کتابخانه‌های عمومی برای تولید/تدوین محتوا.
- `connections/` = اتصال به حساب‌ها/سرویس‌های بیرونی و اعتبارنامه‌هایشان.
- در `docs/upstream-libraries/` هم این‌ها در دستهٔ مجزای **`service-connections`** ثبت می‌شوند، نه در دسته‌های ویدیو/صدا/موشن.

## ساختار

```text
connections/
├── README.md                       # همین فایل
├── youtube/                        # اتصال یوتیوب (youtubeuploader، نسخهٔ پین‌شدهٔ 1.26.0)
│   ├── package.json                # kind: "connection" + runtime
│   ├── run.py                      # wrapper آپلود چندکاناله + --selftest
│   ├── README.md                   # راه‌اندازی OAuth، کانال‌ها و متادیتای JSON
│   └── runtime_local/              # [ایگنور] باینری رسمی نصب‌شده
└── telegram/                       # اتصال تلگرام (Telethon، نسخهٔ پین‌شدهٔ 1.46.0، حساب کاربری)
    ├── package.json                # kind: "connection" + runtime python-pip
    ├── run.py                      # CLI: setup / login / status / me / dialogs / send + --selftest
    ├── README.md                   # راه‌اندازی api_id/api_hash، ورود و امنیت
    └── runtime_local/              # [ایگنور] بستهٔ Telethon نصب‌شده
```

همهٔ پوشه‌های `*_local/` با الگوی `**/*_local/` در `.gitignore` هستند و **هرگز** نباید در گیت ثبت شوند.

## رازها و اعتبارنامه‌ها

| اتصال | محل نگهداری راز/توکن | توضیح |
|---|---|---|
| یوتیوب | `channels_local/youtube/<channel-id>/` | `client_secrets.json` و `request.token` هر کانال؛ نگاشت کانال‌ها در `shared/channels/registry.json` (عمومی، بدون راز) |
| تلگرام | `connections_local/telegram/<profile>/` | `config.json` (شامل `api_id`/`api_hash`/`phone`) و فایل `*.session` هر پروفایل |

قواعد امنیتی:

- هیچ راز، توکن، `api_hash`، کد ورود یا محتوای session در گیت، لاگ یا خروجی چاپ نمی‌شود.
- `connections_local/` و `channels_local/` هر دو با الگوی `**/*_local/` ایگنور هستند؛ با `git check-ignore -v <path>` بررسی کنید.
- در صورت لو رفتن اعتبارنامه، آن را در سرویس مبدأ باطل/تجدید کنید (Google Cloud OAuth client / my.telegram.org) و فایل‌های محلی را جایگزین کنید.

## اجرا با ابزار مشترک `pkg.py`

`shared/scripts/pkg.py` علاوه بر `packages/`، بخش `connections/` را هم می‌شناسد. برای جلوگیری از قاطی‌شدن خروجی‌ها، دستور `list` بخش‌ها را جدا نشان می‌دهد و `--section connections` جست‌وجو/نمایش را فقط در اتصالات محدود می‌کند.

```powershell
# فهرست جداگانهٔ اتصالات
python shared/scripts/pkg.py list --section connections

# جست‌وجو فقط در اتصالات
python shared/scripts/pkg.py search "اتصال تلگرام" --section connections

# نمایش manifest
python shared/scripts/pkg.py show telegram --section connections

# نصب runtime محلی (Telethon 1.46.0 یا باینری youtubeuploader 1.26.0)
python shared/scripts/pkg.py install telegram
python shared/scripts/pkg.py install youtube

# اجرا
python shared/scripts/pkg.py run telegram --version
python shared/scripts/pkg.py run telegram --selftest
python shared/scripts/pkg.py run youtube -version
python shared/scripts/pkg.py run youtube --selftest
```

نام پوشهٔ یوتیوب `youtube` است؛ نام قدیمی/مستعار `youtube-upload` هم به‌خاطر `name` در manifest همچنان کار می‌کند.

## سیاست نسخه و به‌روزرسانی (اجباری)

1. هر اتصال باید نسخهٔ دقیق بالادستی را در `package.json` پین کند:
   - `runtime.packages` برای `python-pip` (مثل `Telethon==1.46.0`).
   - `runtime.tag` و SHA-256 برای `github-release-binary` (مثل `v1.26.0`).
   - فیلد `version` در manifest هم‌راستا با همان نسخه باشد.
2. شناسهٔ اتصال در `docs/upstream-libraries/upstreams.json` ثبت و `integration_status` آن `integrated` باشد؛ سند بازبینی `<id>.md` در همان پوشه نوشته شود.
3. برای بررسی به‌روزبودن:

   ```powershell
   python shared/scripts/upstream_check.py --repo telethon
   python shared/scripts/upstream_check.py --repo youtubeuploader
   ```

   اگر خروجی `UPDATED` بود، ابتدا تغییرات را بررسی کنید، سند بازبینی و در صورت نیاز `package.json`/کد مصرف‌کننده را به‌روز کنید، سپس baseline را بپذیرید:

   ```powershell
   python shared/scripts/upstream_check.py --update-baseline --repo telethon
   ```

4. هرگز نسخهٔ جدید را بدون تست آفلاین (`--selftest`) و بررسی مجوز/تغییرات شکستن‌دهنده جایگزین نکنید.

## افزودن اتصال جدید

1. پوشهٔ `connections/<id>/` با `package.json` (فیلد `kind: "connection"`)، `run.py` و `README.md` بسازید.
2. رازها را فقط زیر `connections_local/<service>/<profile>/` یا `channels_local/<platform>/<channel-id>/` (برای کانال‌های ثبت‌شده) نگه دارید.
3. ورودی `upstreams.json` با `category: "service-connections"` و `package_dir: "connections/<id>"` اضافه کنید و سند `<id>.md` را بنویسید.
4. ورودی کاتالوگ `docs/upstream-libraries/catalog.md` را در بخش دستهٔ اتصالات اضافه کنید.
5. `--selftest` آفلاین بنویسید و آن را در بررسی‌ها و مستندات ثبت کنید.
