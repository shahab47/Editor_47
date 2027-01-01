# طراحی: پکیج‌های عمومی Editor_47 و اولین پکیج `yt-dlp`

- **تاریخ:** 2026-12-16
- **وضعیت:** تأییدشده توسط کاربر (گزینهٔ ۱)
- **محدوده:** زیرساخت پکیج عمومی + نصب/پیاده‌سازی `yt-dlp` به‌عنوان اولین پکیج + به‌روزرسانی قوانین توسعه
- **مرتبط:** `packages/`، `shared/scripts/pkg.py`، `packages/yt-dlp/`، `AGENTS.md`، `README.md`، `shared/README.md`، `docs/upstream-libraries/`

---

## ۱. هدف

هر ابزار، کتابخانه یا اسکیل **عمومی و قابل‌استفاده در چند پروژه** باید مثل پکیج‌های Node/Next.js یک فولدر مستقل و یک `package.json` داشته باشد، با این تفاوت که در مشخصاتش صریحاً بیاید **برای چه کارهایی استفاده می‌شود** (`whenToUse` / `tasks`). سپس هوش مصنوعی می‌تواند از روی خواستهٔ کاربر (مثلاً «تدوین ویدیوی سه‌دوربینه» یا «این ویدیو را از سایت دانلود کن») پکیج درست را پیدا کند، دستور/اسکیل آن را بخواند و اجرا کند.

همزمان، **دانش عمومی** (مثلاً روش تدوین صدای سه‌نفره) در پکیج‌ها قرار می‌گیرد و **مشخصات خصوصی هر پروژه** (مثلاً ترتیب صدای سپنج یا فاصلهٔ موسیقی) در پوشهٔ همان پروژه (`sepanj/podcast/`) باقی می‌ماند.

## ۲. ساختار پکیج‌ها

```text
packages/
  README.md                 # قانون پکیج، فیلدهای manifest و مرز عمومی/خصوصی
  yt-dlp/
    package.json            # manifest استاندارد + فیلدهای Editor_47
    README.md               # دستورها، محل ذخیرهٔ خروجی و محدودیت‌ها
    run.py                  # اجراکنندهٔ نازک برای runtime_local
    runtime_local/          # نصب محلی pip (با **/*_local/ در gitignore است)
shared/scripts/pkg.py       # جست‌وجو/نمایش/نصب/اجرای پکیج‌ها + selftest
```

هر پکیج یک `package.json` معتبر با فیلدهای استاندارد (`name`, `version`, `description`, `license`, `private`) و فیلدهای Editor_47 دارد:

- `kind`: یکی از `tool` | `library` | `skill`
- `whenToUse`: فهرست عبارات فارسی/انگلیسی برای «چه زمانی استفاده شود» (ورودی جست‌وجوی ایجنت)
- `tasks`: شناسه‌های ماشین‌خوان وظیفه (مثل `media.download.video`)
- `entrypoint`: فایل اجرایی یا `SKILL.md`
- `runtime` (برای ابزارها): نوع، بسته/نسخهٔ نصب، پوشهٔ نصب (`runtime_local`)
- `upstreamId` (اختیاری): شناسهٔ متناظر در `docs/upstream-libraries/upstreams.json`
- `doc`: مسیر مستند اصلی داخل پوشهٔ پکیج

اسکیل عمومی (`kind: "skill"`) در همین ساختار قرار می‌گیرد و `entrypoint` آن `SKILL.md` است. کپی خام اسکیل‌های upstream در `.agents/skills/` همچنان ممنوع است؛ `.agents/skills/` فقط مسیر‌یاب/آداپتور پروژه‌ای می‌ماند.

## ۳. ابزار `shared/scripts/pkg.py`

فقط کتابخانه استاندارد پایتون؛ شبیه ابزارهای موجود `shared/scripts/` با `--selftest`:

```powershell
python shared/scripts/pkg.py list
python shared/scripts/pkg.py search "دانلود ویدیو"
python shared/scripts/pkg.py show yt-dlp
python shared/scripts/pkg.py install yt-dlp
python shared/scripts/pkg.py run yt-dlp --version
python shared/scripts/pkg.py --selftest
```

- `search` روی `name`, `description`, `whenToUse`, `tasks` با توکن‌بندی فارسی/انگلیسی و نرمال‌سازی نیم‌فاصله امتیازدهی می‌کند و بهترین تطبیق‌ها را برمی‌گرداند (`--json` برای مصرف ماشین‌خوان).
- `install` فقط نصب‌های تعریف‌شده در manifest را در پوشه‌ای با پسوند `_local` داخل همان پکیج انجام می‌دهد تا هیچ باینری/بستهٔ سنگینی وارد گیت نشود؛ نصب را با `--target` انجام می‌دهد و از اجرای global خودداری می‌کند.
- `run` فقط `entrypoint` داخل همان پوشهٔ پکیج را با آرگومان‌های کاربر اجرا می‌کند.
- `list`/`show` برای ایجنت‌ها خروجی خوانا و اختیاری JSON می‌دهند.

## ۴. پکیج اول: `yt-dlp`

- نسخهٔ پین‌شده: `yt-dlp==2026.12.12` (هم‌راستا با آخرین Release ثبت‌شده در `upstreams.json`).
- نصب: `python -m pip install --target packages/yt-dlp/runtime_local yt-dlp==2026.12.12` با Python موجود (۳٫۱۳ کافی است؛ نیازمندی بالادست `>=3.11`).
- اجرا: `python packages/yt-dlp/run.py <args>` یا `python shared/scripts/pkg.py run yt-dlp <args>`. `run.py` مسیر `runtime_local` را به `sys.path` اضافه می‌کند و در صورت نبود نصب، پیام راهنمای `pkg.py install yt-dlp` می‌دهد.
- قوانین استفاده در manifest/README:
  - فقط با درخواست/لینک صریح کاربر و با رعایت حق نشر و قوانین سایت؛ بدون دانلود خودکار تبلیغاتی.
  - خروجی باید در مسیر خام همان اپیزود (`<module>/episodes/<episode>/...` یا `*_local/` / `scratch/`) ذخیره شود، هرگز در `assets/` یا مسیر گیت‌ردیابی‌شده.
  - برای استخراج صدا از FFmpeg موجود (`env_config.py`) و گزینهٔ `-x --audio-format wav` (یا فرمت موردنیاز پروژه) استفاده شود.
  - مسیر خروجی پیش‌فرض خودسرانه تعیین نمی‌شود؛ ایجنت از روی قوانین پروژه‌ای مسیر را تعیین و در دستور `-P` می‌دهد.

## ۵. مرز عمومی/خصوصی و قوانین توسعه

در `AGENTS.md` و `README.md` این قوانین اضافه می‌شود:

1. ابزارها/کتابخانه‌ها/اسکیل‌های عمومی جدید در `packages/<id>/` با `package.json` دارای `whenToUse` می‌آیند، نه در `shared/scripts/` یا فقط در یک پروژه.
2. پیش از هر کار، اگر ماهیت کار عمومی است، ایجنت اول `pkg.py search` می‌زند و پکیج مناسب را پیدا/مطالعه می‌کند؛ اگر کار خصوصی پروژه است، entrypoint همان پروژه را می‌خواند.
3. دانش عمومی (روش کار) در پکیج می‌ماند؛ قواعد اختصاصی برند/اپیزود (ترتیب، کادانس، مسیرها، نام‌ها) در `<project>/<medium>/` می‌ماند و می‌تواند در `package.json`/SKILL پروژه به شناسهٔ پکیج عمومی ارجاع دهد.
4. نصب‌ها و runtimeها فقط در پوشه‌های `*_local/` یا `episodes/` (ایگنور)؛ پکیج‌های سنگین/کلون upstream داخل مسیر گیت‌ردیابی‌شده ممنوع است.
5. هر پکیجی که از upstream می‌آید باید `upstreamId` داشته باشد و در `upstreams.json` وضعیت `integrated` و مسیر پکیج ثبت شود؛ لایسنس و دروازهٔ RTL/فارسی همچنان طبق بخش ۵ `AGENTS.md` رعایت می‌شود.

## ۶. گزینه‌های بررسی‌شده

- **گزینهٔ ۱ (انتخاب‌شده):** پوشهٔ `packages/` + `package.json` هر پکیج + `pkg.py` + نصب محلی در `*_local/`. مزیت: یک فولدر مرکزی، manifest قابل‌جست‌وجو، جداسازی کامل عمومی/خصوصی و سازگار با قوانین ایگنور فعلی.
- **گزینهٔ ۲:** فقط گسترش `.agents/skills/` و manifest در `shared/`. مزیت کشف خودکار اسکیل‌ها؛ عیب: قاطی‌شدن ابزار و اسکیل و دانش خصوصی/عمومی و عدم وجود فولدر واحد.
- **گزینهٔ ۳:** کلون کامل upstream در `packages/`. عیب: سنگین، ریسک لایسنس/گیت و نقض قانون `*_local/`.

## ۷. خارج از محدوده

- تبدیل خودکار همهٔ ۴۹ ورودی فعلی `upstreams.json` به پکیج (فقط `yt-dlp` اکنون اضافه می‌شود؛ بقیه در کارهای بعدی و فقط با درخواست کاربر).
- ساخت اسکیل عمومی نمونه (مثل تدوین صدای سه‌نفره) در این مرحله؛ فقط ساختار و قانونش آماده می‌شود.
- تغییر در ماژول‌های صوتی/تصویری موجود یا فایل‌های نامرتبط کاری.

## ۸. معیار پذیرش

- `python shared/scripts/pkg.py --selftest` خروج موفق دهد.
- `pkg.py search "دانلود ویدیو"` و `pkg.py search "download video"` پکیج `yt-dlp` را پیدا کنند.
- `pkg.py install yt-dlp` نسخهٔ پین‌شده را فقط داخل `packages/yt-dlp/runtime_local/` نصب کند و `pkg.py run yt-dlp --version` نسخه `2026.12.12` را چاپ کند.
- `runtime_local` در `git status` دیده نشود (ایگنور باشد).
- `upstream_check.py --repo yt-dlp` همچنان `UP-TO-DATE` باشد و `upstreams.json` وضعیت `integrated` + `package_dir` را داشته باشد.
- مستندات `packages/README.md`، `packages/yt-dlp/README.md`، `AGENTS.md`، `README.md`، `shared/README.md` و `docs/upstream-libraries/README.md` همگام باشند.
