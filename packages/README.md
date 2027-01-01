# پکیج‌های عمومی Editor_47 (`packages/`)

این پوشه محل نگهداری **ابزارها، کتابخانه‌ها و اسکیل‌های عمومی** است که در چند پروژه قابل استفاده‌اند (مثل دانلود رسانه، یا روش عمومی «تدوین صدای سه‌نفره»). هر پکیج یک پوشهٔ مستقل با `package.json` است که مشخص می‌کند **برای چه کارهایی استفاده می‌شود** تا ایجنت‌ها بتوانند از روی خواستهٔ کاربر پکیج درست را پیدا کنند.

> **اتصال‌های سرویس‌های بیرونی اینجا نیستند:** کانکتورهای حساب‌ها/سرویس‌های بیرونی (مثل یوتیوب و تلگرام) در بخش مجزای [`connections/`](../connections/README.md) با `kind: "connection"` نگهداری می‌شوند تا دسته‌بندی ابزارهای عمومی با اتصال‌ها قاطی نشود. `shared/scripts/pkg.py` هر دو بخش را می‌شناسد (اتصال‌ها اول) و `pkg.py list --section connections` یا `pkg.py search ... --section connections` فقط در اتصال‌ها جست‌وجو می‌کند.

قواعد اختصاصی هر پروژه (مثل ترتیب صدای سپنج یا فاصلهٔ موسیقی) در پوشهٔ همان پروژه (`sepanj/podcast/` و…) می‌ماند و وارد این پوشه نمی‌شود.

## ساختار هر پکیج

```text
packages/
  README.md
  <id>/
    package.json      # manifest (اجباری)
    README.md         # راهنمای استفاده و قوانین (اجباری)
    run.py            # entrypoint ابزارها (در صورت kind=tool)
    SKILL.md          # entrypoint اسکیل‌ها (در صورت kind=skill)
    runtime_local/    # نصب محلی ابزار (ایگنور با **/*_local/؛ هرگز کامیت نشود)
```

### فیلدهای `package.json`

فیلدهای استاندارد npm به همراه فیلدهای ویژهٔ Editor_47:

| فیلد | اجباری | توضیح |
|---|---|---|
| `name` | ✅ | نام scoped مثل `@editor47/yt-dlp` |
| `version` | ✅ | نسخه؛ برای ابزارهای upstream هم‌راستا با Release ثبت‌شده |
| `description` | ✅ | توضیح کوتاه فارسی |
| `kind` | ✅ | در `packages/`: `tool` \| `library` \| `skill`؛ در `connections/`: `connection` |
| `license` | ✅ | مجوز (در صورت کپی/استفاده از upstream باید مجوز منبع رعایت شود) |
| `private` | پیشنهادی | همیشه `true` |
| `whenToUse` | ✅ | فهرست عبارت‌های فارسی/انگلیسی برای «چه زمانی استفاده شود» (ورودی جست‌وجو) |
| `tasks` | ✅ | شناسه‌های ماشین‌خوان مثل `media.download.video` |
| `entrypoint` | ✅ | فایل اجرایی داخل پوشهٔ پکیج (مثل `run.py` یا `SKILL.md`) |
| `doc` | پیشنهادی | مسیر مستند اصلی داخل پکیج (معمولاً `README.md`) |
| `runtime` | برای ابزارها | یکی از سه نوع: `python-pip` (`pip --target`)، `github-release-binary` (با SHA-256 پین‌شده)، یا `package-installer` (`{ "type": "package-installer", "script": "install.py", "target": "runtime_local", "verify_args": ["--version"] }`) |
| `upstreamId` | اگر از upstream است | شناسهٔ متناظر در `docs/upstream-libraries/upstreams.json` |

## ابزار پکیج‌ها: `shared/scripts/pkg.py`

```powershell
python shared/scripts/pkg.py list
python shared/scripts/pkg.py list --json
python shared/scripts/pkg.py list --section connections
python shared/scripts/pkg.py search "دانلود ویدیو"
python shared/scripts/pkg.py search "download video from url" --json
python shared/scripts/pkg.py search "اتصال تلگرام" --section connections
python shared/scripts/pkg.py show yt-dlp
python shared/scripts/pkg.py show telegram --section connections
python shared/scripts/pkg.py install yt-dlp
python shared/scripts/pkg.py run yt-dlp --version
python shared/scripts/pkg.py --selftest
```

- `list` هر بخش را جدا (`[connections]` / `[packages]`) نشان می‌دهد؛ `--section connections` یا `--section packages` دامنه را محدود می‌کند و `show`/`search` هم `--section` می‌پذیرند.
- manifest هر جزء فیلد `_section`/`section` را در خروجی `--json` دارد و مسیر واقعی آن (`connections/<id>` یا `packages/<id>`) گزارش می‌شود.

- `search` روی `name`، `description`، `whenToUse`، `tasks` و `tags` با نرمال‌سازی فارسی/نیم‌فاصله و انگلیسی امتیازدهی می‌کند و بهترین تطبیق را می‌دهد.
- `install` فقط runtime تعریف‌شده در manifest را داخل پوشه‌ای با پسوند `_local` در همان پکیج نصب می‌کند؛ هدف باید مستقیماً داخل پوشهٔ پکیج باشد و به `_local` ختم شود. هیچ نصب global انجام نمی‌شود:
  - `python-pip`: نصب پین‌شده با `pip --target`.
  - `github-release-binary`: دانلود دارایی رسمی GitHub Release (بر اساس سیستم‌عامل/معماری)، بررسی **SHA-256 پین‌شده در manifest**، و استخراج امن تنها همان فایل اجرایی از zip/tar.gz (بدون `extractall`)؛ دارایی/آرشیو ناشناخته یا checksum نامطابق رد می‌شود.
  - `package-installer`: اجرای اسکریپت نصاب محلی داخل همان پوشهٔ پکیج (`--target <*_local>`) برای بیلدهای نیتیو یا دانلود مدل‌های محلی (مانند `packages/tinyasr/install.py`).
- `run` فقط `entrypoint` داخل همان پوشهٔ پکیج را اجرا می‌کند و مسیر فراخوانی اصلی را در متغیر محیطی `EDITOR47_PKG_CALLER_CWD` به entrypoint می‌دهد تا مسیرهای نسبی کاربر درست حل شوند (cwd خود entrypoint داخل پوشهٔ پکیج می‌ماند).
- `list`/`show` خروجی خوانا و اختیاری `--json` می‌دهند.

## قانون مسیریابی برای ایجنت‌ها

1. اگر ماهیت کار **عمومی** است (دانلود رسانه از سایت، ویرایش عمومی سه‌نفره و…)، اول `python shared/scripts/pkg.py search "<خواستهٔ کاربر>"` را بزن؛ پکیج مناسب را پیدا کن، `README.md` و در صورت وجود `SKILL.md` را بخوان، سپس اجرا کن.
2. اگر کار **اختصاصی یک پروژه** است (ترتیب صدای سپنج، کادانس موزیک، مسیر اپیزود خاص و…)، مستند پروژه در `<project>/<medium>/` مرجع است؛ پکیج عمومی فقط ابزار/روش پایه را می‌دهد.
3. اگر پکیجی موردنیاز است ولی وجود ندارد، با `kind` مناسب بساز و `whenToUse` را دقیق بنویس؛ برای tools از upstream `upstreamId` و رکورد `integration_status: "integrated"` در `upstreams.json` ثبت کن.

## قوانین ساخت پکیج جدید

- نام پوشه: `lowercase` و بدون فاصله/scope (`yt-dlp`, `skill-audio-panel-3`).
- هیچ فایل سنگین/باینری/محصول نصب داخل پوشهٔ ردیابی‌شده نگذار؛ runtime فقط در `*_local/`.
- کپی خام اسکیل‌های upstream در `.agents/skills/` ممنوع است؛ اسکیل‌های عمومی در `packages/<id>/SKILL.md` و `.agents/skills/` فقط آداپتور پروژه‌ها است.
- برای هر پکیج جدید، پوشه‌اش (`packages/<id>/`) و ورودی‌های لازم این README را به‌روز نگه دار.

## پکیج‌های فعال

| شناسه (`id`) | نوع (`kind`) | توضیح |
|---|---|---|
| [`color-grading`](color-grading/README.md) | `skill` | سیستم چندمرحله‌ای و ماژولار کالرگریدینگ هوشمند با دروازهٔ Opt-In یک‌باره، برنامه‌ریز ضدتکرار و پشتیبانی بومی DaVinci Resolve / Premiere / After Effects / FilmCraft / Remotion (`shared/scripts/color_grading_gate.py`) |
| [`tinyasr`](tinyasr/README.md) | `tool` | تبدیل گفتار به متن آفلاین و فوق‌سریع تلگرام (اولویت ۱ سراسری ASR از طریق `shared/scripts/asr_transcribe.py`) |
| [`yt-dlp`](yt-dlp/README.md) | `tool` | دانلود ویدیو/صدا از سایت‌ها و استخراج صدا در `runtime_local` |
- نگاشت عمومی «کانال ← پروژه» و متادیتای عمومی کانال‌ها در `shared/channels/registry.json` نگهداری می‌شود؛ رازها/توکن‌های OAuth (مثل `client_secrets.json` و `request.token`) هرگز داخل پکیج یا مسیر گیت‌ردابی‌شده قرار نمی‌گیرند و فقط در مسیر ایگنور `channels_local/<platform>/<channel-id>/` (یا `*_local/` پکیج/خارج از مخزن) می‌مانند. ابزار مشترک: `shared/scripts/channels.py`. اتصال‌های سرویس‌های بیرونی (یوتیوب، تلگرام) در [`connections/`](../connections/README.md) هستند، نه در این پوشه.
