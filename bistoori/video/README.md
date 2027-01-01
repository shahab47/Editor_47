# Bistoori Video Editor (`Editor_47 / bistoori/video`)

ماژول تدوین **نسخهٔ تصویری پادکست بیستوری** (مولتی‌کمرا، ۱۰۰٪ غیرمخرب در **DaVinci Resolve Studio** با `davinci-resolve-mcp` یا **FilmCraft 47**) با استاندارد صوتی پادکست‌های `Editor_47`، قاب‌بندی استاندارد تلویزیونی، پروکسی ۴۸۰p، زیرنویس فارسی تک‌خطی دقیق و تحویل تمیز به خط تولید نسخهٔ صوتی (`bistoori/`).

> **قانون دائمی:** نسخهٔ صوتی بیستوری **همیشه پس از تدوین نسخهٔ تصویری** استخراج و تکمیل می‌شود (مگر اپیزودی نسخهٔ تصویری نداشته باشد). در نسخهٔ تصویری موسیقی میانی وسط مصاحبه قرار نمی‌گیرد.

## ساختار پوشهٔ هر اپیزود تصویری (روی دیسک محلی، ایگنور در گیت)

```text
<episode_dir>/
├── 01_raw/
│   ├── cam1_guest_side/           # دوربین ۱ (مهمان نمای نزدیک + میکروفون اصلی)
│   ├── cam2_guest_front/          # دوربین ۲ (مهمان نمای باز)
│   ├── cam3_siamak_sony4k/        # دوربین ۳ (دکتر سیامک شایان، حفظ ساختار کارت سونی)
│   └── duplicates_and_outtakes/   # فایل‌های تکراری/تست (هرگز حذف نمی‌شوند!)
├── 02_assets/                     # لوگو دندانه/اسپانسر، تیتراژ، اوترو
├── 03_project/                    # پروژه‌های تدوین: FilmCraft (.fcproj)، بکاپ DaVinci Resolve (.drp در davinci/) و پروکسی‌های 480p (proxies/)
├── 04_transcripts/                # زیرنویس خام/زنده (.srt + .json) + چانک‌های شنیدار بومی هوش مصنوعی
├── 05_exports/                    # خروجی ویدیوی نهایی و استم‌های صوتی برای نسخهٔ صوتی
└── scratch/                       # کش ۸kHz، project_state.json (مرجع پروژهٔ زنده Resolve/FilmCraft)، _raw_manifest.json
```

## ساختار ماژول در گیت

| مسیر | نقش | گیت |
|---|---|---|
| `SKILL.md` | قوانین غیرقابل‌مذاکره و Quick Start | ✅ |
| `README.md` | راهنمای راه‌اندازی و ساختار پوشه‌بندی | ✅ |
| `docs/ROADMAP_TAXONOMY.md` | رودمپ جامع `A..G` (اقتباس هوشمند از سپنج، بیستوری، بیستوری پلاس و آتیه) | ✅ |
| `docs/logs/` | لاگ اجرایی هر اپیزود (`bistoori_online_03_log.md`...) | ✅ |
| `assets/` | دارایی‌های برندینگ ثابت و سبک (`< 15 MB`): `intro/logo_intro_dandane.mp4`، `outro/logo_outro_bistoori.mp4`، `logo/logo_bistoori.psd`، `logo/bistoori_watermark_1080p.png` و `titraj/aep_keyframes.json` → [`assets/README.md`](assets/README.md) | ✅ |
| `assets_local/` | قالب‌های سنگین (`> 15 MB`): پروژهٔ After Effects تیتراژ (`titraj/Titrajh Eslah Shode .Finalaep folder/`) و آرشیو `.rar` | ❌ ایگنور (`**/*_local/`) |
| `scripts/` | ابزارهای پورتابل (`build_multicam_episode.py`، `fcproj_to_resolve_multicam.py`، `build_episode_titraj.py`، `reframe_multicam.py`، `match_multicam_color.py`، `build_proxies.py`، `fc_subtitles.py`) | ✅ |
| `../../shared/scripts/fcproj_twin.py` | دوقلوی دیجیتال عمومی FilmCraft + نگاشت `raw ↔ live` و بازنگاشت زیرنویس | ✅ |

## پیش‌نیازها
- **DaVinci Resolve Studio (`21.1+`)** + **`davinci-resolve-mcp` (`v11.18.13`)** در `C:\Users\shkh\AppData\Local\davinci-resolve-mcp` (فعال‌سازی فقط هنگام کار طبق سیاست On-Demand MCP؛ دیتابیس محلی پروژه‌ها: `%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Resolve Project Library` + خروجی `.drp` در `03_project/davinci/`)
- *(گزینهٔ جایگزین/مکمل)* **FilmCraft 47 (`v0.21.1-47.2+`)** و **`filmcraft-cli`** (`C:\Program Files\FilmCraft\filmcraft-cli.exe`)
- **FFmpeg / FFprobe** (با شتاب `h264_nvenc` برای پروکسی)
- **Python 3.10+** (`numpy`, `PIL`)
